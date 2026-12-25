"""Disk-backed library behaviour with real reviewed Python and result-free compounds."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from scientificflow.desktop import DesktopSession
from scientificflow.graph_runtime import GraphBusyError
from scientificflow.project_manager import ProjectManager
from scientificflow.standard_nodes import GROUP_OPERATIONS

SOURCE = '''from scientificflow.function_library import node

@node(id="example.double", name="Double", version="1")
def double(n: int = 3) -> int:
    return 2 * n
'''


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.local = Path(tmp.name)
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": tmp.name}))
        self.root = self.local / "Nodes"
        self.m = ProjectManager(node_dir=self.root, template_dir=self.local/"Compounds")
        self.disk = self.m.disk
        self.ui = DesktopSession(self.m)
        self.addCleanup(self.ui.close)
        self.addCleanup(self.m.wait_all)
        self.addCleanup(self.m.stop_all)
        self.scope = dict(board="board-1", project=self.m.catalog()["id"])

    def send(self, op, grant=None, **args):
        return self.ui.handle(dict(id=1, scope=self.scope, op=op, args=args), grant)

    def change(self, action, path="", **extra):
        return self.send("library", action=action, payload=dict(path=path, version=self.disk.version, **extra))

    def script(self, source=SOURCE, name="UserNodes/分析工具.py"):
        (self.root/name).write_text(source, encoding="utf8")
        self.change("refresh")
        return name

    def approve(self, path, digest=None):
        digest = digest or self.change("review", path)["digest"]
        return self.send("library_trust", dict(trusted=True), action="approve",
                         payload=dict(path=path,version=self.disk.version,digest=digest))

    def test_real_builtin_indices_cover_nodes_and_special_items(self):
        inventory = self.m.bootstrap()["files"]
        keys = set(inventory["builtin"])
        self.assertTrue({d.id for d in self.m.functions.definitions} <= keys)
        self.assertTrue({"frame:each","frame:if","frame:range"} <= keys)
        self.assertTrue({"group:"+op for op in GROUP_OPERATIONS} <= keys)
        self.assertEqual(inventory["builtin"]["scientificflow.function_library.offset"],"Builtin/Math")

    def test_import_review_move_restart_and_no_code_during_scan_or_open(self):
        marker = self.local / "marker"
        source = (f"from pathlib import Path\np=Path({str(marker)!r})\n"
                  "p.write_text((p.read_text() if p.exists() else '')+'x')\n"+SOURCE)
        path = self.local/"script.py"
        path.write_text(source,encoding="utf8")
        folder = "Libraries/滤波"
        self.change("mkdir", folder)
        self.change("mkdir", folder+"/子目录")
        dest = folder+"/子目录/script.py"
        self.send("library_import", dict(path=str(path),overwrite=False), action="import",
                  payload=dict(version=self.disk.version,path=folder+"/子目录"))
        self.assertEqual(self.change("review",dest)["source"].encode(),path.read_bytes())
        self.assertFalse(marker.exists())
        self.assertEqual(self.approve(dest)["loaded"], ["example.double"])
        self.assertEqual(marker.read_text(),"x")
        board = self.m._board()
        node = board.place("example.double",0,0)
        self.change("move",dest,target="UserNodes/new.py")
        self.assertEqual(marker.read_text(),"x")
        self.assertIsNone(board.graph.last_result(node))
        board.graph.run_all()
        self.assertEqual(marker.read_text(),"xx")
        data = self.m.export_project()
        restored = ProjectManager(node_dir=self.root)
        restored.open_project(data)
        self.assertFalse(restored.view()["nodes"][0]["unavailable"])
        self.assertEqual(restored._board().graph.run_all().executed,())
        self.assertEqual(marker.read_text(),"xx")
        self.assertEqual(restored._board().graph.last_result(node),{"result":6})
        self.assertEqual(path.read_text(encoding="utf8"),source)

    def test_edit_invalidates_trust_and_environment_change_needs_review(self):
        path = self.script()
        self.approve(path)
        n = self.m._board().place("example.double",0,0)
        with patch("scientificflow.node_library.environment_key", return_value="ab"*32):
            isolated = ProjectManager(node_dir=self.root)
            with self.assertRaises(KeyError):
                isolated.functions.get("example.double")
        (self.root/path).write_text(SOURCE.replace("2 * n","3 * n").replace('version="1"','version="2"'))
        updated = self.change("poll")
        self.assertNotIn("ids", next(r for r in updated["files"]["entries"] if r["path"]==path))
        with self.assertRaises(KeyError):
            self.m.functions.get("example.double")
        self.approve(path)
        self.assertEqual(self.m.functions.get("example.double").version,"2")
        self.assertEqual(self.m._board().graph.definition(n).version,"1")
        self.m._board().graph.run_all()
        self.assertEqual(self.m._board().graph.last_result(n),{"result":6})

    def test_duplicate_and_archived_files_do_not_modify_instances(self):
        path = self.script()
        self.approve(path)
        node = self.m._board().place("example.double",0,0)
        shutil.copyfile(self.root/path,self.root/"Libraries/duplicate.py")
        self.change("poll")
        self.assertEqual(sum("error" in e for e in self.disk.entries),2)
        self.change("archive","Libraries/duplicate.py")
        self.assertEqual(self.m.functions.get("example.double").version,"1")
        self.change("archive",path)
        self.assertEqual(len(list((self.local/"ArchivedNodes").rglob("*.py"))),2)
        with self.assertRaises(KeyError):
            self.m.functions.get("example.double")
        self.m._board().graph.run_all()
        self.assertEqual(self.m._board().graph.last_result(node),{"result":6})

    def test_no_grant_no_execution_and_recheck_source(self):
        path = self.script()
        digest = self.change("review", path)["digest"]
        with self.assertRaises(ValueError):
            self.change("approve",path,digest=digest)
        (self.root/path).write_text('raise ValueError("never execute")')
        self.change("refresh")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.approve(path,digest)
        self.assertFalse(self.disk.cache.exists())

    def test_no_overwrite_escape_or_unmanaged_folder_moves(self):
        for name in ("Builtin/Math","UserNodes/../escape","/absolute","UserNodes//x","C:/x",
                     "Libraries/A\\..\\b","UserNodes/CON","UserNodes/x:y","Libraries/bad."):
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.change("mkdir",name)
        self.change("mkdir","UserNodes/A")
        self.change("mkdir","UserNodes/B")
        with self.assertRaises(FileExistsError):
            self.change("move","UserNodes/A",target="UserNodes/B")
        (self.root/"UserNodes/A/keep.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError,"unmanaged"):
            self.change("archive","UserNodes/A")
        self.assertEqual((self.root/"UserNodes/A/keep.txt").read_text(),"keep")
        self.assertFalse((self.local/"escape").exists())

    def test_external_folder_change_prevents_stale_action(self):
        (self.root/"UserNodes/Added").mkdir()
        with self.assertRaisesRegex(ValueError,"Library changed"):
            self.change("mkdir","UserNodes/Other")
        self.assertFalse((self.root/"UserNodes/Other").exists())
        self.assertIsNone(self.change("poll"))

    def test_nested_compound_roundtrip_and_codex_placement(self):
        b = self.m._board()
        a = b.place("scientificflow.function_library.integer_input",0,0)
        c = b.place("scientificflow.function_library.offset",300,0)
        b.connect(a,"result",c,"value")
        b.graph.run_all()
        group = b.group_nodes([a,c],"Transform")
        self.send("link_start",library=True)
        self.tool("manage_library",action="mkdir",path="Libraries/Math")
        path = "Libraries/Math/Pair.sfnode"
        self.tool("manage_library",action="save_compound",node=group,path=path)
        with zipfile.ZipFile(self.root/path) as f:
            nodes = json.loads(f.read("project.json"))["boards"][0]["nodes"]
            self.assertTrue(all(n["last"] is None for n in nodes))
        reply,event = self.tool("manage_library",action="place",path=path,x=20,y=50)
        self.assertTrue(event["changed"])
        self.assertEqual(len(reply["created_nodes"]),2)
        self.assertEqual(len(b.view()["compounds"]),2)
        self.assertIsNone(b.view()["compounds"][1]["results"])
        self.change("move",path,target="UserNodes/Renamed.sfnode")
        self.change("place","UserNodes/Renamed.sfnode",x=100,y=200)
        self.assertEqual(len(b.view()["compounds"]),3)

    def tool(self,name,**args):
        if name=="manage_library":
            args.setdefault("version",self.disk.version)
        return self.ui.link.call(name,dict(args,revision=self.ui.link.revision))

    def test_basic_board_sharing_does_not_grant_file_management(self):
        self.send("link_start")
        for name,kwargs in [("list_library",{}),("manage_library",dict(action="mkdir",path="UserNodes/F")),
                             ("propose_python",dict(path="UserNodes/x.py",source=SOURCE))]:
            with self.assertRaisesRegex(ValueError,"Manage node library"):
                self.tool(name,**kwargs)
        self.assertFalse((self.root/"UserNodes/F").exists())

    def test_codex_management_and_new_python_target_require_desktop_review(self):
        self.send("link_start",library=True)
        first,_=self.tool("list_library")
        reply,event=self.tool("manage_library",action="mkdir",path="UserNodes/Tools")
        self.assertNotEqual(first["version"],reply["version"])
        self.assertIn("files",event)
        with self.assertRaises(ValueError):
            self.tool("manage_library",action="archive",path="UserNodes/Tools",version=first["version"])
        path = "UserNodes/Tools/Double.py"
        _,event=self.tool("propose_python",path=path,source=SOURCE)
        self.assertFalse((self.root/path).exists())
        token=event["proposal"]["token"]
        with self.assertRaises(ValueError):
            self.send("link_install",token=token)
        with self.assertRaises(ValueError):
            self.send("link_install",dict(trusted=True),token="wrong")
        result=self.send("link_install",dict(trusted=True),token=token)
        self.assertEqual(result["loaded"],["example.double"])
        self.assertEqual((self.root/path).read_bytes(),SOURCE.encode())
        with self.assertRaises(FileExistsError):
            self.tool("propose_python",path=path,source=SOURCE)
        rows,_=self.tool("list_library")
        self.assertNotIn("def double",str(rows))
        self.assertNotIn(str(self.local),str(rows))
        self.tool("manage_library",action="move",path=path,target="Libraries/d.py")
        self.tool("manage_library",action="archive",path="UserNodes/Tools")
        self.assertEqual(self.m.functions.get("example.double").name,"Double")

    def test_step_locks_library_writes_and_auto_refresh(self):
        b = self.m._board()
        b.place("scientificflow.function_library.integer_input",0,0)
        b.place("scientificflow.function_library.integer_input",0,0)
        self.send("link_start",library=True)
        b.step([])
        with self.assertRaises(GraphBusyError):
            self.change("mkdir","UserNodes/Blocked")
        with self.assertRaises(GraphBusyError):
            self.tool("manage_library",action="mkdir",path="UserNodes/Blocked")
        with self.assertRaises(GraphBusyError):
            self.change("refresh")
        self.assertFalse((self.root/"UserNodes/Blocked").exists())
    def test_unrelated_cache_record_is_never_used_for_modified_source(self):
        path = self.script()
        self.approve(path)
        source = (self.root/path).read_bytes()
        edited = source.replace(b"2 * n", b"3 * n")
        shutil.copyfile(self.disk.contract(source), self.disk.contract(edited))
        (self.root/path).write_bytes(edited)
        self.change("refresh")
        row = next(e for e in self.disk.entries if e["path"]==path)
        self.assertIn("damaged", row["error"])
        self.assertNotIn("ids",row)

    def test_unknown_and_invalid_compound_are_not_imported(self):
        (self.root/"UserNodes/unknown.pkl").write_bytes(b"no")
        (self.root/"UserNodes/invalid.sfnode").write_bytes(b"invalid")
        self.change("poll")
        self.assertNotIn("unknown.pkl",str(self.disk.entries))
        before=self.m.view()
        with self.assertRaises(ValueError):
            self.change("place","UserNodes/invalid.sfnode",x=0,y=0)
        self.assertEqual(self.m.view(),before)

