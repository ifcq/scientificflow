"""Session 09: one locked execution plan, stepping, pause, and one-call approval."""
import time
import unittest
from threading import Event

from scientificflow.function_library import FunctionLibrary, RegistrationError
from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError, invoke_node
from scientificflow.object_system import ExecutionReceipt
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object


def await_phase(board, phase):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        view = board.view()
        if view["execution"]["phase"] == phase:
            return view
        time.sleep(.005)
    raise AssertionError(f"expected {phase}, got {board.view()['execution']}")


class ExecutionControlTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []
        self.manager = ProjectManager(self.lib)
        self.board = self.manager._board()

        @self.lib.node(id="source")
        def source(value: int = 2) -> int:
            self.calls.append("source")
            return value

        @self.lib.node(id="offset")
        def offset(value: int, amount: int = 3) -> int:
            self.calls.append("offset")
            return value + amount

        @self.lib.node(id="double")
        def double(value: int) -> int:
            self.calls.append("double")
            return value * 2

    def tearDown(self):
        self.manager.stop_all()
        self.manager.wait_all()

    def chain(self):
        a = self.board.place("source", 0, 0)
        b = self.board.place("offset", 250, 0)
        c = self.board.place("double", 500, 0)
        self.board.connect(a, "result", b, "value")
        self.board.connect(b, "result", c, "value")
        return a,b,c

    def test_run_selected_deduplicates_shared_dependency_and_ignores_unrelated_missing(self):
        a,b,c = self.chain()
        d = self.board.place("double", 500, 200)
        self.board.connect(b, "result", d, "value")
        missing = self.board.place("double", 100, 400)
        self.board.run_selected([d,c])
        self.board.wait(5)
        view = self.board.view()
        self.assertEqual(view["report"]["executed"], (a,b,c,d))
        self.assertEqual(view["report"]["plan"]["targets"], (c,d))
        self.assertEqual(self.calls, ["source","offset","double","double"])
        self.assertIsNone(self.board.graph.last_result(missing))
        self.board.run_selected([d,c]); self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["skipped"], (a,b))
        self.assertEqual(self.board.view()["report"]["executed"], (c,d))
        with self.assertRaises(GraphValidationError): self.board.run_selected([c,c])
        with self.assertRaises(GraphValidationError): self.board.run_selected([])

    def test_step_skips_current_upstream_locks_all_mutations_and_resumes_same_plan(self):
        a,b,c = self.chain()
        self.board.run(a); self.board.wait(5)
        self.manager.command("new_board", {"name":"Other"})
        other = self.manager._board("board-2")
        other_id = other.place("source",0,0)
        self.board.step([c])
        view = await_phase(self.board,"paused")
        self.assertEqual(view["execution"]["executed"], (b,))
        self.assertEqual(view["execution"]["skipped"], (a,))
        self.assertEqual(view["execution"]["next_node"], c)
        self.assertEqual(self.board.graph.last_result(b)["result"],5)
        self.assertIsNone(self.board.graph.last_result(c))
        self.assertTrue(view["active"])
        self.assertFalse(view["nodes"][0]["parameters"][0]["editable"])
        self.assertFalse(self.manager.view("board-2")["nodes"][0]["parameters"][0]["editable"])
        key = self.manager.view("board-2")["execution"]["poll_key"]
        self.assertIsNotNone(key)
        self.assertIsNone(self.manager.view("board-2", since=key))
        for edit in (lambda:self.board.set_parameter(a,"value","9"),
                     lambda:self.board.disconnect(b,"value"),
                     lambda:self.board.connect(a,"result",c,"value"),
                     lambda:self.board.move(a,100,100),
                     lambda:self.board.set_expanded(b,True),
                     lambda:self.board.place("source",0,0),
                     lambda:self.board.remove(c),
                     lambda:self.manager.board_command("parameter",{"node_id":other_id,"name":"value","text":"9"},"board-2"),
                     lambda:self.manager.command("new_board",{"name":"No"}),
                     lambda:self.manager.export_project()):
            with self.assertRaises(GraphBusyError): edit()
        with self.assertRaises(GraphValidationError): self.board.step([a])
        self.board.continue_step(view["execution"]["pause_id"]); self.board.wait(5)
        self.assertTrue(self.manager.view("board-2", since=key)["nodes"][0]["parameters"][0]["editable"])
        self.assertEqual(self.board.view()["report"]["outcome"],"completed")
        self.assertEqual(self.board.graph.last_result(c)["result"],10)
        self.assertEqual(self.calls,["source","offset","double"])
        self.board.set_parameter(a,"value","9")
        self.assertEqual(self.board.graph.parameter_value(a,"value"),9)
        self.assertTrue(self.board.graph.state(c).dirty)

    def test_step_all_and_stop_at_paused_boundary_without_losing_committed_result(self):
        a,b,c = self.chain()
        self.board.step([])
        view = await_phase(self.board,"paused")
        self.assertEqual(view["execution"]["executed"],(a,))
        self.assertTrue(self.board.stop())
        self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["outcome"],"cancelled")
        self.assertEqual(self.board.graph.last_result(a)["result"],2)
        self.assertFalse(self.board.graph.state(a).cancelled)
        self.assertIsNone(self.board.graph.last_result(b))
        self.assertIsNone(self.board.graph.last_result(c))
        # Single Run All continues only missing/dirty nodes, no hidden work.
        self.board.run(None); self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["skipped"],(a,))
        self.assertEqual(self.calls,["source","offset","double"])
        self.board.step([]); self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["executed"],())

    def test_pause_during_current_call_then_resume_no_edit_or_late_execution(self):
        entered,release=Event(),Event()
        @self.lib.node(id="slow")
        def slow(value:int=2)->int:
            entered.set(); self.calls.append("slow")
            if not release.wait(4): raise TimeoutError()
            return value
        a=self.board.place("slow",0,0)
        b=self.board.place("offset",300,0)
        self.board.connect(a,"result",b,"value")
        self.board.run(b)
        try:
            self.assertTrue(entered.wait(2))
            self.board.pause()
            self.assertEqual(self.board.view()["execution"]["phase"],"pausing")
            self.assertTrue(self.board.graph.state(a).running)
            self.assertEqual(self.calls,["slow"])
            with self.assertRaises(GraphBusyError): self.board.set_parameter(a,"value","8")
        finally: release.set()
        paused=await_phase(self.board,"paused")
        self.assertEqual(paused["execution"]["next_node"],b)
        self.assertEqual(self.board.graph.last_result(a)["result"],2)
        self.assertIsNone(self.board.graph.last_result(b))
        self.board.resume(); self.board.wait(5)
        self.assertEqual(self.calls,["slow","offset"])
        self.assertEqual(self.board.graph.last_result(b)["result"],5)

    def test_pause_during_input_copy_prevents_call_until_resumed(self):
        copying, release = Event(), Event()

        class Sample:
            pass

        def copy_sample(value):
            copying.set()
            if not release.wait(5):
                raise TimeoutError("delayed input copy")
            return Sample()

        spec = self.lib.types.register(Sample, "test.Sample", copier=copy_sample,
                                       fingerprinter=lambda _: b"sample")

        @self.lib.node(id="consume")
        def consume(value: Sample) -> int:
            self.calls.append("consume")
            return 42

        release.set()
        source = self.board.graph.add_source("data", spec, Sample())
        target = self.board.graph.add_node("target", self.lib.get("consume"))
        graph = self.board.graph
        graph.connect(source, "result", target, "value")
        copying.clear()
        release.clear()
        reports = []
        worker = graph.start_run(target, reports.append)
        try:
            self.assertTrue(copying.wait(2))
            graph.request_pause()
            release.set()
            deadline = time.monotonic() + 3
            while graph.execution_progress().phase == "pausing" and time.monotonic() < deadline:
                time.sleep(.005)
            self.assertEqual(graph.execution_progress().phase, "paused")
            self.assertEqual(self.calls, [])
            with self.assertRaises(GraphBusyError):
                graph.disconnect(target, "value")
            graph.resume()
            worker.join(3)
            self.assertEqual(reports[0].executed, (target,))
            self.assertEqual(self.calls, ["consume"])
        finally:
            release.set()
            graph.request_stop()
            worker.join(5)

    def test_authorization_per_effect_call_receipt_dependency_and_roundtrip(self):
        @self.lib.node(id="first", effect="Record a synthetic operation; no external IO")
        def first(value:int=2)->ExecutionReceipt:
            self.calls.append(("first",value))
            return ExecutionReceipt("first complete")
        @self.lib.node(id="second", effect="Record a second synthetic operation")
        def second(receipt:ExecutionReceipt, label:str="next")->int:
            self.calls.append(("second",receipt.detail,label))
            return 42
        a=self.board.place("first",0,0); b=self.board.place("second",300,0)
        self.board.connect(a,"result",b,"receipt")
        self.board.run(b)
        pending=await_phase(self.board,"awaiting_authorization")["execution"]["authorization"]
        self.assertEqual(pending["node_id"],a)
        self.assertEqual(pending["inputs"],(("value","int","2"),))
        self.assertEqual(self.calls,[])
        with self.assertRaises(GraphValidationError): self.board.authorize_effect(pending["id"],b)
        with self.assertRaises(GraphBusyError): self.board.set_parameter(a,"value","3")
        self.board.authorize_effect(pending["id"],a)
        # Wait for the next request, not the already-granted first request.
        pending2=await_phase(self.board,"awaiting_authorization")["execution"]["authorization"]
        self.assertEqual(pending2["node_id"],b)
        self.assertNotEqual(pending2["id"],pending["id"])
        self.assertEqual(self.calls,[("first",2)])
        with self.assertRaises(GraphValidationError): self.board.authorize_effect(pending["id"],b)
        self.board.authorize_effect(pending2["id"],b)
        self.board.wait(5)
        self.assertEqual(self.calls,[("first",2),("second","first complete","next")])
        self.assertEqual(self.board.graph.last_result(b)["result"],42)
        spec=self.lib.types.resolve(ExecutionReceipt)
        self.assertEqual(loads_object(dumps_object(spec,ExecutionReceipt("first complete")))[1],ExecutionReceipt("first complete"))
        data=self.manager.export_project(); self.manager.open_project(data)
        self.board=self.manager._board()
        self.assertFalse(self.board.graph.state(b).dirty)
        self.assertEqual(self.board.graph.definition(b).effect,"Record a second synthetic operation")
        self.board.run(None); self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["skipped"],(a,b))
        # Forcing the effect again requires a new token, never stored authorization.
        self.board.run(b)
        pending3=await_phase(self.board,"awaiting_authorization")["execution"]["authorization"]
        self.assertNotEqual(pending2["id"],pending3["id"])
        self.board.stop(); self.board.wait(5)
        self.assertEqual(self.board.view()["report"]["outcome"],"cancelled")
        self.assertEqual(len(self.calls),2)

    def test_effect_before_approval_stop_and_synchronous_invocation_never_execute(self):
        @self.lib.node(id="effect",effect="Synthetic effect")
        def effect()->int:
            self.calls.append("effect"); return 1
        a=self.board.place("effect",0,0)
        self.assertEqual(self.board.graph.run_node(a).outcome,"failed")
        with self.assertRaises(GraphValidationError): invoke_node(self.lib.get("effect").instantiate("direct"),{})
        self.assertEqual(self.calls,[])
        self.board.run(a)
        pending=await_phase(self.board,"awaiting_authorization")["execution"]["authorization"]
        self.assertTrue(self.board.stop()); self.board.wait(5)
        self.assertEqual(self.calls,[])
        self.assertIsNone(self.board.graph.last_result(a))
        with self.assertRaises(GraphValidationError): self.board.authorize_effect(pending["id"],a)
        self.assertFalse(self.board.active)

    def test_effect_registration_and_changed_contract_never_treated_as_pure(self):
        with self.assertRaises(RegistrationError):
            @self.lib.node(effect=True)
            def invalid()->int: return 1
        a=self.board.place("source",0,0)
        self.board.run(a); self.board.wait(5)
        saved=self.manager.export_project()
        new=FunctionLibrary()
        @new.node(id="source",effect="Declared external operation")
        def source(value:int=2)->int: return value
        other=ProjectManager(new); other.open_project(saved)
        self.assertIsNotNone(other._board().view()["nodes"][0]["unavailable"])
        self.assertEqual(other._board().graph.last_result(a)["result"],2)
        with self.assertRaises(GraphValidationError): other._board().run(a)


if __name__ == "__main__":
    unittest.main()
