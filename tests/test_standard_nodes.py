"""Session 08: typed Groups and actual parameter subgraph bindings."""
import io
import json
import unittest
import zipfile

from scientificflow.function_library import FunctionLibrary, Fixed, library
from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import GraphValidationError
from scientificflow.object_system import Group
from scientificflow.project_manager import ProjectManager
from scientificflow.standard_nodes import group_definition
from scientificflow.subgraph import Endpoint, InternalLink, Member, Subgraph


class ParameterSubgraphTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []
        @self.lib.node(id="calc", inputs={"fixed":Fixed()})
        def calc(x: int, offset: int = 3, fixed: int = 2) -> int:
            self.calls.append((x,offset,fixed))
            return x + offset + fixed

        @self.lib.node(id="input")
        def input_value(v: int = 4) -> int:
            self.calls.append(v)
            return v

    def test_actual_shared_constant_and_mapping(self):
        definition = self.lib.get("calc")
        one, two = definition.instantiate("one"), definition.instantiate("two")
        inner = one.subgraph
        self.assertIs(inner.members["const:offset"].constant, one.constants["offset"])
        self.assertIs(inner.local_constant("offset"), one.constants["offset"])
        self.assertIn(InternalLink(Endpoint("const:offset","value"),Endpoint("raw","offset")), inner.links)
        self.assertNotIn("fixed", inner.inputs)
        self.assertNotIn("fixed", inner.controls)
        inner.members["const:offset"].constant.set(11)
        self.assertEqual(one.bind({"x":4}), {"x":4,"offset":11,"fixed":2})
        self.assertEqual(two.bind({"x":4})["offset"],3)
        self.assertEqual(one.bind({"x":4,"offset":7})["offset"],7)
        self.assertEqual(self.calls,[])

    def test_expansion_edits_and_external_override_no_implicit_calls(self):
        board = BoardEditor(self.lib)
        src = board.place("input", 0, 0)
        target = board.place("calc", 300,0)
        override = board.place("input",0,300)
        board.set_parameter(override,"v","10")
        board.connect(src,"result",target,"x")
        board.graph.run_node(target)
        self.assertEqual(board.graph.last_result(target),{"result":9})
        calls = list(self.calls)
        before = board.graph.capture()[0][1].signature
        board.command("set_expanded",{"node_id":target,"expanded":True})
        node = board.view()["nodes"][1]
        self.assertTrue(node["expanded"])
        self.assertEqual(node["subgraph"]["controls"],{"offset":"const:offset"})
        self.assertTrue(node["subgraph"]["links"][0]["active"])
        self.assertFalse(node["state"]["dirty"])
        self.assertEqual(board.graph.capture()[0][1].signature,before)
        board.set_parameter(target,"offset","7")
        board.set_expanded(target,False)
        self.assertEqual(board.view()["nodes"][1]["parameters"][0]["value"],"7")
        self.assertEqual(board.graph.last_result(target),{"result":9})
        board.connect(override,"result",target,"offset")
        board.set_expanded(target,True)
        node = board.view()["nodes"][1]
        self.assertTrue(node["parameters"][0]["connected"])
        self.assertFalse(node["parameters"][0]["editable"])
        self.assertFalse(node["subgraph"]["links"][0]["active"])
        with self.assertRaises(GraphValidationError):
            board.set_parameter(target,"offset","8")
        self.assertEqual(self.calls,calls)
        board.graph.run_node(target)
        self.assertEqual(board.graph.last_result(target),{"result":16})
        board.disconnect(target,"offset")
        self.assertEqual(board.graph.parameter_value(target,"offset"),7)
        self.assertTrue(board.graph.state(target).dirty)
        self.assertTrue(board.view()["nodes"][1]["subgraph"]["links"][0]["active"])
        board.graph.run_node(target)
        self.assertEqual(board.graph.last_result(target),{"result":13})

    def test_general_subgraph_topology_rejects_cycle_and_occupied_target(self):
        d = self.lib.get("calc")
        members = (Member("a",function=d),Member("b",function=d))
        first = InternalLink(Endpoint("a","result"),Endpoint("b","x"))
        second = InternalLink(Endpoint("b","result"),Endpoint("a","x"))
        with self.assertRaisesRegex(ValueError,"cycle"):
            Subgraph(members,(first,second),{}, {}, {})
        with self.assertRaisesRegex(ValueError,"already"):
            Subgraph(members,(first,first),{}, {}, {})

    def test_expanded_layout_roundtrip_copy_and_v1_compatibility(self):
        manager = ProjectManager(self.lib)
        b=manager._board()
        n=b.place("calc",10,20)
        b.set_expanded(n,True)
        manager.command("copy_nodes",{"nodes":[n]})
        manager.command("new_board",{"name":"copy"})
        other=manager.command("paste_nodes",{"x":0,"y":0},"board-2")["created_nodes"][0]
        data=manager.export_project()
        manager.open_project(data)
        self.assertTrue(manager.view("board-1")["nodes"][0]["expanded"])
        self.assertTrue(manager.view("board-2")["nodes"][0]["expanded"])
        self.assertEqual(manager.view("board-2")["nodes"][0]["id"],other)
        self.assertEqual(self.calls,[])
        result=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(result,"w") as dst:
            manifest=json.loads(src.read("project.json"))
            manifest["version"]=1
            for board in manifest["boards"]:
                for node in board["nodes"]:
                    del node["expanded"]
                    del node["definition"]["effect"]
            dst.writestr("project.json",json.dumps(manifest))
            for name in src.namelist():
                if name!="project.json":
                    dst.writestr(name,src.read(name))
        manager.open_project(result.getvalue())
        self.assertFalse(manager.view("board-1")["nodes"][0]["expanded"])
        self.assertEqual(self.calls,[])


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.board = BoardEditor()

    def source(self, value, x=0):
        node=self.board.place("scientificflow.function_library.integer_input",x,0)
        self.board.set_parameter(node,"value",str(value))
        return node

    def op(self, operation, element="int", count=0):
        return self.board.place_group(operation,element,count,0,0)

    def link(self, src, dst, port, output="result"):
        self.board.connect(src,output,dst,port)

    def result(self,node,port="result"):
        return self.board.graph.last_result(node)[port]

    def test_create_order_select_append_merge_length_sort_unpack(self):
        a,b,c=[self.source(v) for v in (9,2,5)]
        group=self.op("create",count=3)
        for i,src in reversed(list(enumerate((a,b,c),1))):
            self.link(src,group,f"item_{i}")
        self.board.graph.run_node(group)
        self.assertEqual(self.result(group),Group("int",(9,2,5)))
        select=self.op("select")
        self.link(group,select,"group")
        self.board.set_parameter(select,"indices","[2,0,2]")
        append=self.op("append")
        self.link(select,append,"group")
        self.link(b,append,"item")
        merge=self.op("merge")
        self.link(append,merge,"group")
        self.link(group,merge,"other")
        length=self.op("length")
        self.link(merge,length,"group")
        self.board.graph.run_node(length)
        self.assertEqual(self.result(select).members,(5,9,5))
        self.assertEqual(self.result(append).members,(5,9,5,2))
        self.assertEqual(self.result(length),7)
        self.assertEqual(self.result(group).members,(9,2,5))
        sort=self.op("sort")
        self.link(group,sort,"group")
        self.board.set_parameter(sort,"descending","true")
        unpack=self.op("unpack",count=3)
        self.link(sort,unpack,"group")
        self.board.graph.run_node(unpack)
        self.assertEqual([self.result(unpack,f"item_{i}") for i in (1,2,3)],[9,5,2])
        get=self.op("get")
        self.link(group,get,"group")
        self.board.set_parameter(get,"index","1")
        self.board.graph.run_node(get)
        self.assertEqual(self.result(get),2)

    def test_typed_empty_nested_and_wrong_type(self):
        empty=self.op("create",count=0)
        nested=self.op("create",element="group[int]",count=1)
        self.link(empty,nested,"item_1")
        self.board.graph.run_node(nested)
        self.assertEqual(self.result(empty),Group("int",()))
        self.assertEqual(self.result(nested),Group("group[int]",(Group("int",()),)))
        text=self.board.place("scientificflow.function_library.text_input",0,0)
        create=self.op("create",count=1)
        with self.assertRaises(GraphValidationError):
            self.link(text,create,"item_1")
        with self.assertRaises(GraphValidationError):
            self.board.place_group("create","int",33,0,0)

    def test_explicit_unpack_mismatch_and_atomic_old_results(self):
        src=self.source(7)
        create=self.op("create",count=1)
        self.link(src,create,"item_1")
        unpack=self.op("unpack",count=1)
        self.link(create,unpack,"group")
        self.board.graph.run_node(unpack)
        self.assertEqual(self.result(unpack,"item_1"),7)
        two=self.op("create",count=2)
        self.link(src,two,"item_1")
        self.link(src,two,"item_2")
        self.board.disconnect(unpack,"group")
        self.link(two,unpack,"group")
        report=self.board.graph.run_node(unpack)
        self.assertEqual(report.outcome,"failed")
        self.assertEqual(self.result(unpack,"item_1"),7)

    def test_dynamic_group_definition_project_restores_current(self):
        mgr=ProjectManager()
        board=mgr._board()
        group=board.place_group("create","int",0,0,0)
        length=board.place_group("length","int",0,240,0)
        board.connect(group,"result",length,"group")
        board.graph.run_node(length)
        mgr.open_project(mgr.export_project())
        board=mgr._board()
        self.assertIsNone(board.view()["nodes"][0]["unavailable"])
        self.assertEqual(board.graph.last_result(group),{"result":Group("int",())})
        self.assertEqual(board.graph.run_all().executed,())

    def test_numeric_list_controls_reject_invalid_items(self):
        name=next(d.id for d in library.definitions if d.name=="Integer list")
        node=self.board.place(name,0,0)
        self.board.set_parameter(node,"value","[7,1,8]")
        self.assertEqual(self.board.view()["nodes"][0]["parameters"][0]["value"],"[7,1,8]")
        with self.assertRaises(GraphValidationError):
            self.board.set_parameter(node,"value","[true]")
        self.board.graph.run_node(node)
        self.assertEqual(self.result(node),[7,1,8])


if __name__=="__main__":
    unittest.main()
