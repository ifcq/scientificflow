"""Session 10. Exercise the actual project, desktop file and graph paths."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from scientificflow.desktop import dispatch
from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.project_manager import ProjectFormatError, ProjectManager


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []

        @self.lib.node(id="input")
        def source(value: int = 2) -> int:
            self.calls.append("a")
            return value

        @self.lib.node(id="add")
        def add(value: int, amount: int = 3) -> int:
            self.calls.append("b")
            return value + amount

        @self.lib.node(id="times")
        def scale(value: int, factor: int = 4) -> int:
            self.calls.append("c")
            return value * factor

        self.p = ProjectManager(self.lib)
        self.board = self.p._board()
        self.g = self.board.graph
        self.a, self.b, self.c = [self.board.place(label, i*320, 45*i)
                                   for i, label in enumerate(("input", "add", "times"))]
        self.board.connect(self.a, "result", self.b, "value")
        self.board.connect(self.b, "result", self.c, "value")
        self.board.set_expanded(self.b, True)
        self.g.run_all()
        self.calls.clear()
        self.addCleanup(self.p.wait_all)
        self.addCleanup(self.p.stop_all)

    def test_snapshot_fanout_reuse_and_detachment(self):
        self.board.connect(self.a, "result", self.c, "factor")
        self.g.run_all()
        self.calls.clear()
        data = self.p.export_flow([self.b, self.c], "snapshot")
        self.g.set_parameter(self.a, "value", 100)
        other = ProjectManager(self.lib)
        result = other.import_flow(data, "snapshot", 17, 23)
        b, c, pin = result["created_nodes"]
        nodes = result["view"]["nodes"]
        self.assertEqual(nodes[1]["x"] - nodes[0]["x"], 320)
        self.assertEqual(nodes[1]["y"] - nodes[0]["y"], 45)
        self.assertTrue(nodes[0]["expanded"])
        self.assertTrue(nodes[2]["source"])
        self.assertEqual(nodes[2]["results"]["result"], "2")
        self.assertEqual(sum(link["source_node"] == pin for link in result["view"]["connections"]), 2)
        self.assertEqual(other._board().graph.last_result(c), {"result": 10})
        self.assertEqual(other._board().graph.run_all().executed, ())
        other.open_project(other.export_project())
        self.assertEqual(other._board().graph.run_all().executed, ())
        self.assertEqual(self.calls, [])
        other._board().graph.set_parameter(b, "amount", 12)
        self.assertEqual(self.g.parameter_value(self.b, "amount"), 3)

    def test_clipboard_snapshot_and_regular_copy_have_distinct_boundaries(self):
        self.p.command("copy_snapshot", {"nodes": [self.b, self.c]})
        self.p.command("new_board", {"name": "Another"})
        target = self.p._board("board-2")
        b, c, pin = self.p.command("paste_nodes", {"x": 0, "y": 0}, target.id)["created_nodes"]
        self.assertNotIn(b, (self.b,self.c))
        self.assertEqual(target.graph.last_result(pin), {"result": 2})
        self.assertEqual(target.graph.run_all().executed, ())
        self.assertEqual(self.calls, [])
        self.p.command("copy_nodes", {"nodes": [self.b, self.c]})
        self.assertEqual(self.p.catalog()["clipboard_count"], 2)

    def test_stale_never_certified_against_new_boundary_value(self):
        self.g.set_parameter(self.a, "value", 9)
        self.g.run_node(self.a)
        self.calls.clear()
        data = self.p.export_flow([self.b, self.c], "snapshot")
        target = ProjectManager(self.lib)
        b,c,pin = target.import_flow(data,"snapshot",0,0)["created_nodes"]
        g = target._board().graph
        self.assertEqual(g.last_result(pin), {"result": 9})
        self.assertTrue(g.state(b).dirty)
        self.assertTrue(g.state(c).dirty)
        self.assertEqual(g.last_result(c), {"result": 20})
        self.assertEqual(self.calls, [])
        self.assertEqual(g.run_all().executed, (b,c))
        self.assertEqual(g.last_result(c), {"result": 48})
        self.assertEqual(self.calls, ["b","c"])

    def test_unrelated_branch_retains_signature_when_another_input_is_pinned(self):
        separate = self.board.place("input", 300, 400)
        self.g.run_node(separate)
        self.g.set_parameter(separate, "value", 9)
        self.calls.clear()
        data = self.p.export_flow([self.b, separate], "snapshot")
        target = ProjectManager(self.lib)
        _, restored, _ = target.import_flow(data, "snapshot", 0, 0)["created_nodes"]
        graph = target._board().graph
        self.assertTrue(graph.state(restored).dirty)
        graph.set_parameter(restored, "value", 2)
        self.assertFalse(graph.state(restored).dirty)
        self.assertEqual(graph.run_all().executed, ())
        self.assertEqual(self.calls, [])

    def test_missing_and_deliberately_omitted_inputs(self):
        data = self.p.export_flow([self.b], "snapshot")
        no_pin = self.p.export_flow([self.b], "snapshot", include_inputs=False)
        self.g.set_parameter(self.a, "value", 6)
        stale_driver = self.p.export_flow([self.b], "snapshot")
        for blob, include in [(data, False), (no_pin, True), (stale_driver, True)]:
            result = self.p.import_flow(blob, "snapshot", 0, 0, include_inputs=include)
            n, = result["created_nodes"]
            self.assertEqual(self.g.state(n).missing_inputs, ("value",))
            self.assertEqual(self.g.last_result(n), {"result": 5})
            with self.assertRaises(GraphValidationError):
                self.g.run_node(n)
        self.assertFalse(self.calls)

    def test_template_has_no_success_and_no_implicit_local_fallback(self):
        self.board.connect(self.a, "result", self.b, "amount")
        data = self.p.export_flow([self.b, self.c], "template")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            manifest = json.loads(z.read("project.json"))
            self.assertEqual(manifest["format"], "scientificflow.template")
            self.assertEqual(len(z.namelist()), 3)  # manifest and two parameter values
            for node in manifest["boards"][0]["nodes"]:
                self.assertIsNone(node["last"])
                self.assertFalse(node["cancelled"])
                self.assertIsNone(node["error"])
        other = ProjectManager(self.lib)
        b,c = other.import_flow(data, "template", 30, 50)["created_nodes"]
        other.open_project(other.export_project())
        board = other._board()
        self.assertEqual(board.graph.state(b).missing_inputs, ("value","amount"))
        self.assertIsNone(board.graph.last_result(c))
        a = board.place("input", 0, 0)
        board.connect(a, "result", b, "value")
        with self.assertRaises(GraphValidationError):
            board.graph.run_all()
        self.assertFalse(self.calls)
        other.board_command("use_local", {"node_id": b, "name": "amount"})
        board.graph.run_all()
        self.assertEqual(board.graph.last_result(c), {"result":20})

    def test_template_data_source_becomes_typed_input(self):
        source = self.board.copy_result(self.a, "result", 0, 0)
        self.board.disconnect(self.b, "value")
        self.board.connect(source, "result", self.b, "value")
        data = self.p.export_flow([source, self.b], "template")
        target = ProjectManager(self.lib)
        result = target.import_flow(data, "template", 0, 0)
        self.assertFalse(any(n["state"]["has_result"] for n in result["view"]["nodes"]))
        inlet = next(n["id"] for n in result["view"]["nodes"] if n["definition"]["name"] == "External input")
        target.open_project(target.export_project())
        b = target._board()
        self.assertEqual(b.graph.state(inlet).missing_inputs, ("value",))
        a = b.place("input", 0, 0)
        b.connect(a, "result", inlet, "value")
        self.assertEqual(self.calls, [])
        self.assertEqual(b.graph.run_all().outcome, "completed")

    def test_missing_definitions_retain_standard_results(self):
        data = self.p.export_flow([self.b,self.c], "snapshot")
        other = ProjectManager(FunctionLibrary())
        b,c,_ = other.import_flow(data, "snapshot", 0, 0)["created_nodes"]
        self.assertTrue(other.view()["nodes"][0]["unavailable"])
        self.assertEqual(other._board().graph.preview_result(c,"result")["text"], "20")
        with self.assertRaises(GraphValidationError):
            other._board().graph.run_node(c)
        self.assertEqual(self.calls, [])

    def test_invalid_import_is_atomic_and_formats_are_distinct(self):
        data = self.p.export_flow([self.b],"snapshot")
        before = self.p.view()
        bad = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(bad,"w") as dst:
            manifest = json.loads(src.read("project.json"))
            manifest["pins"] = [self.b]
            dst.writestr("project.json",json.dumps(manifest))
            for member in src.namelist()[1:]:
                dst.writestr(member,src.read(member))
        for blob, kind, x in [(bad.getvalue(),"snapshot",0), (data,"template",0),
                              (data,"snapshot",10_000_000), (self.p.export_project(),"snapshot",0),
                              (b"not a package","snapshot",0)]:
            with self.assertRaises((ProjectFormatError,GraphValidationError)):
                self.p.import_flow(blob,kind,x,0)
            self.assertEqual(before,self.p.view())
        with self.assertRaises(ProjectFormatError):
            self.p.open_project(data)
        self.assertEqual(before,self.p.view())

    def test_explicit_instance_update_and_incompatible_rejection(self):
        saved = self.p.export_flow([self.b,self.c],"snapshot")
        v2 = FunctionLibrary()
        @v2.node(id="add",version="2")
        def add(value:int,amount:int=12)->int:
            return value+amount+100
        other = ProjectManager(v2)
        a = other.import_flow(saved,"snapshot",0,0)["created_nodes"][0]
        b = other.import_flow(saved,"snapshot",0,100)["created_nodes"][0]
        graph = other._board().graph
        self.assertEqual(graph.definition(a).version, "1")
        payload = {"node":a,"previous":"1","version":"2"}
        other.command("update_instance", payload)
        self.assertEqual(graph.definition(b).version,"1")
        self.assertTrue(graph.state(a).dirty)
        self.assertEqual(graph.last_result(a),{"result":5})
        self.assertEqual(graph.parameter_value(a,"amount"),3)
        self.assertFalse(self.calls)
        self.assertEqual(graph.run_node(a).executed,(a,))
        self.assertEqual(graph.last_result(a),{"result":105})
        with self.assertRaises(GraphValidationError):
            other.command("update_instance",payload)
        incompatible = FunctionLibrary()
        @incompatible.node(id="add",version="3")
        def changed(value:str)->str:
            return value
        other = ProjectManager(incompatible)
        a = other.import_flow(saved,"snapshot",0,0)["created_nodes"][0]
        before = other.view()
        with self.assertRaises(GraphValidationError):
            other.command("update_instance",dict(payload,node=a,version="3"))
        self.assertEqual(before,other.view())

    def test_active_plan_locks_selection_and_definition_changes(self):
        data = self.p.export_flow([self.c],"snapshot")
        self.g.set_parameter(self.a,"value",9)
        self.board.step([self.c])
        with self.assertRaises(GraphBusyError):
            self.p.export_flow([self.c],"template")
        with self.assertRaises(GraphBusyError):
            self.p.import_flow(data,"snapshot",0,0)
        for action in ("copy_snapshot","update_instance"):
            with self.assertRaises(GraphBusyError):
                self.p.command(action,{})

    def test_native_grants_and_overwrite(self):
        scope = dict(board=self.board.id,project=self.p.catalog()["id"])
        def call(op,args,grant):
            return dispatch(self.p,dict(id=1,op=op,args=args,scope=scope),grant)
        with TemporaryDirectory() as folder:
            for kind,ext in [("snapshot","sfsnapshot"),("template","sftemplate")]:
                dest = Path(folder)/("局部."+ext)
                grant = dict(path=str(dest),overwrite=False)
                args = dict(nodes=[self.b],include_inputs=kind=="snapshot")
                self.assertEqual(call("save_"+kind,args,grant),dest.name)
                with self.assertRaises(FileExistsError):
                    call("save_"+kind,args,grant)
                with self.assertRaises(ValueError):
                    call("save_"+kind,dict(args,path=str(dest)),None)
                created = call("import_flow",dict(x=50,y=80,include_inputs=True),grant)["created_nodes"]
                self.assertEqual(len(created),2 if kind=="snapshot" else 1)
        self.assertFalse(self.calls)

    def test_real_script_library_change_never_replaces_live_instances(self):
        folder = Path(__file__).resolve().parents[1] / "examples"
        m = ProjectManager()
        b = m._board()
        m.load_python(folder/"python_nodes.py", b.id, m.catalog()["id"])
        a,c = (b.place("example.linear", x, 0) for x in (100,500))
        g = b.graph
        g.run_all()
        self.assertEqual(g.last_result(a), {"result":7.0})
        m.load_python(folder/"linear_v2.py", b.id, m.catalog()["id"])
        self.assertEqual(m.functions.get("example.linear").version,"2")
        self.assertEqual([g.definition(n).version for n in (a,c)], ["1","1"])
        self.assertEqual(g.run_all().executed, ())
        m.command("update_instance", {"node":a,"previous":"1","version":"2"})
        self.assertTrue(g.state(a).dirty)
        self.assertFalse(g.state(c).dirty)
        self.assertEqual(g.run_all().executed,(a,))
        self.assertIn("v2:", g.run_log()[0]["detail"])
        self.assertEqual(g.run_node(c).executed,(c,))
        self.assertNotIn("v2:", g.run_log()[-2]["detail"])
        m.open_project(m.export_project())
        nodes = m.view()["nodes"]
        self.assertIsNone(nodes[0]["unavailable"])
        self.assertTrue(nodes[1]["unavailable"])
        self.assertEqual(nodes[1]["results"]["result"],"7.0")
