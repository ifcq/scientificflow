"""Regression coverage beyond both former byte caps, using real local files."""
import mmap
import struct
from pathlib import Path
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

from scientificflow.array_storage import DISK_THRESHOLD
from scientificflow.desktop import dispatch
from scientificflow.object_system import TypeRegistry
from scientificflow.project_manager import ProjectFormatError, ProjectManager
from scientificflow.result_objects import read_object, write_object
from scientificflow.wave import Wave

MIB = 1024 * 1024


class LargeDataTests(unittest.TestCase):
    def test_large_object_worker_project_and_snapshot(self):
        # 80 MiB on each of the two output ports in the saved project.
        count = 80 * MIB // 4
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            obj, saved, exported, snapshot = (root / name for name in
                ("source.sfobj", "large.sfproject", "result.sfobj", "selection.sfsnapshot"))
            spec = TypeRegistry().register_numpy()
            value = np.full(count, 7, dtype=np.int32)
            with obj.open("wb") as file:
                write_object(file, spec, value)
            del value
            self.assertGreater(obj.stat().st_size, 64*MIB)
            manager = ProjectManager()
            board = manager._board()

            def native(op, args, path, overwrite=False):
                return dispatch(manager, dict(id=1, op=op, args=args,
                    scope=dict(board="board-1", project=manager.catalog()["id"])),
                    dict(path=str(path), overwrite=overwrite))

            source = native("import", dict(x=0, y=0), obj)["created"]
            script = root / "large_node.py"
            script.write_text(
                "import numpy as np\n"
                "from scientificflow.function_library import node\n"
                "@node(id='large.transform', outputs=('changed', 'total'))\n"
                "def transform(values: np.ndarray, fail: bool=False) -> tuple[np.ndarray, int]:\n"
                "    values.setflags(write=True)\n"
                "    values[0] += 5\n"
                "    if fail: raise ValueError('intentional failure')\n"
                "    return values, int(values.sum())\n", encoding="utf8")
            manager.load_python(script, board.id, manager.catalog()["id"])
            target = board.place("large.transform", 350, 0)
            board.connect(source, "result", target, "values")
            graph = board.graph
            self.assertEqual(graph.run_all().outcome, "completed")
            original = graph.last_result(source)["result"]
            result = graph.last_result(target)
            self.assertEqual(result["total"], count * 7 + 5)
            self.assertEqual(result["changed"][0], 12)
            self.assertEqual(original[0], 7)
            self.assertIsInstance(result["changed"].base, mmap.mmap)
            result["changed"].setflags(write=True)
            result["changed"][0] = -55
            self.assertEqual(graph.last_result(target)["changed"][0], 12)

            graph.set_parameter(target, "fail", True)
            self.assertEqual(graph.run_node(target).outcome, "failed")
            self.assertEqual(graph.last_result(target)["changed"][0], 12)
            graph.set_parameter(target, "fail", False)
            self.assertEqual(graph.run_node(target).outcome, "completed")
            key = graph.preview_result(target, "changed")["result_key"]
            tracemalloc.start()
            try:
                native("export", dict(node=target, port="changed", key=key), exported)
                native("save", {}, saved)
                self.assertGreater(saved.stat().st_size, 128*MIB)
                native("open", {}, saved)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertLess(peak, 40*MIB, f"Python allocation peak = {peak/MIB:.1f} MiB")
            new_graph = manager._board().graph
            self.assertEqual(new_graph.last_result(target)["total"], count * 7 + 5)
            self.assertEqual(new_graph.last_result(source)["result"][0], 7)
            self.assertEqual(new_graph.run_all().executed, ())
            self.assertEqual(exported.stat().st_size, obj.stat().st_size)
            # Existing mappings must remain usable when replacing the project.
            native("save", {}, saved, overwrite=True)
            self.assertEqual(original[-1], 7)
            native("save_snapshot", dict(nodes=[target], include_inputs=True), snapshot)
            self.assertGreater(snapshot.stat().st_size, 128*MIB)
            imported = native("import_flow", dict(x=0, y=500, include_inputs=True), snapshot)
            self.assertEqual(len(imported["created_nodes"]), 2)

            # A damaged file must never replace the currently open project.
            epoch = manager.catalog()["id"]
            with zipfile.ZipFile(saved) as archive:
                member = next(i for i in archive.infolist() if i.file_size > 64*MIB)
            with saved.open("r+b") as file:
                file.seek(member.header_offset)
                name_size, extra_size = struct.unpack_from("<HH", file.read(30), 26)
                offset = member.header_offset + 30 + name_size + extra_size + member.file_size - 1
                file.seek(offset)
                byte = file.read(1)
                file.seek(offset)
                file.write(bytes([byte[0] ^ 1]))
            with self.assertRaises(ProjectFormatError):
                native("open", {}, saved)
            self.assertEqual(manager.catalog()["id"], epoch)
            self.assertEqual(new_graph.last_result(target)["changed"][0], 12)
            print(f"large project: {160} MiB payload, save/export/open allocation peak {peak/MIB:.1f} MiB")

    def test_large_wave_layout_and_copy_on_write(self):
        types = TypeRegistry()
        spec = types.register_wave()
        count = 5 * MIB
        wave = Wave.uniform(np.ones(count, dtype=np.float64), 100.0)
        with tempfile.TemporaryFile() as file:
            write_object(file, spec, wave)
            self.assertGreater(file.tell(), 64*MIB)
            file.seek(0)
            restored_spec, restored = read_object(file, stored=True)
        self.assertEqual(spec.fingerprint(wave), restored_spec.fingerprint(restored))
        detached = spec.snapshot(restored)
        detached.signal.setflags(write=True)
        detached.signal[-1] = 0.
        self.assertEqual(restored.signal[-1], 1.)
        self.assertIsInstance(restored.time.base, mmap.mmap)
        self.assertEqual(restored.time[-1], (count-1)/100.)

    def test_strided_array_and_zip64_roundtrip(self):
        spec = TypeRegistry().register_numpy()
        raw = np.arange(10*MIB, dtype=">i4").reshape(2048, -1)
        value = raw[::-2, ::2]
        self.assertGreaterEqual(value.nbytes, DISK_THRESHOLD)
        # Lower the ZIP64 crossover to exercise the actual ZIP64 records
        # without allocating a multi-gigabyte CI fixture.
        with patch.object(zipfile, "ZIP64_LIMIT", MIB):
            with tempfile.TemporaryFile() as file:
                write_object(file, spec, value)
                file.seek(0)
                with zipfile.ZipFile(file) as archive:
                    self.assertGreater(archive.getinfo("arrays/0.npy").file_size, zipfile.ZIP64_LIMIT)
                file.seek(0)
                _, result = read_object(file)
                file.seek(0)
                manager = ProjectManager()
                source = manager.import_object(file, 0, 0)["created"]
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "zip64.sfproject"
                manager.save_file(path)
                with zipfile.ZipFile(path) as archive:
                    self.assertGreater(archive.getinfo("objects/0.sfobj").file_size, zipfile.ZIP64_LIMIT)
                manager.open_file(path)
                self.assertEqual(spec.fingerprint(manager._board().graph.last_result(source)["result"]),
                                 spec.fingerprint(value))
        self.assertEqual(spec.fingerprint(result), spec.fingerprint(value))
        self.assertEqual(result.dtype, value.dtype)
        np.testing.assert_array_equal(result, value)
