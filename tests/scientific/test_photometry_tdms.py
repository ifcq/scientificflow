"""Read real TDMS containers and exercise the registered Wave import nodes."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from nptdms import ChannelObject, TdmsWriter

from scientificflow.node_library import NodeLibrary
from scientificflow.object_system import FileObject
from scientificflow.photometry import qianaoxingke_single_to_wave, qianaoxingke_triple_to_wave
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import loads_object

PREFIX = "scientificflow.photometry."
CHANNELS = ("Cal470", "Cal405", "Cal580")


class QianaoxingkeTdmsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def write_tdms(self, filename, values):
        path = self.folder / filename
        with TdmsWriter(path) as writer:
            writer.write_segment([
                ChannelObject("未命名", "未命名", np.array(values) + 100),
                ChannelObject("未命名", "未命名 1", np.array(values),
                              properties={"wf_increment": 1.0}),
            ])
        return FileObject(str(path))

    def triplet(self):
        return {channel: self.write_tdms(f"记录-_ {channel}.tdms", [i, i + 1, i + 2])
                for i, channel in enumerate(CHANNELS)}

    def test_single_default_and_editable_rate_and_channel(self):
        file = self.write_tdms("单色记录.tdms", [1., 2., 3.])
        wave = qianaoxingke_single_to_wave(file)
        np.testing.assert_array_equal(wave.signal, [1., 2., 3.])
        np.testing.assert_array_equal(wave.time, [0., 0.02, 0.04])
        self.assertEqual(wave.sampling_rate, 50.)
        self.assertEqual(wave.channel, "未命名 1")
        changed = qianaoxingke_single_to_wave(file, 25., "未命名")
        np.testing.assert_array_equal(changed.signal, [101., 102., 103.])
        np.testing.assert_array_equal(changed.time, [0., 0.04, 0.08])
        with self.assertRaisesRegex(ValueError, "sampling_rate"):
            qianaoxingke_single_to_wave(file, 0.)
        with self.assertRaisesRegex(ValueError, "missing"):
            qianaoxingke_single_to_wave(file, signal_channel="missing")

    def test_triple_loads_same_named_outputs_from_every_sibling(self):
        files = self.triplet()
        self.write_tdms("另一记录-_ Cal405.tdms", [99.])
        for file in files.values():
            with self.subTest(file=file.path):
                for i, (name, wave) in enumerate(zip(CHANNELS, qianaoxingke_triple_to_wave(file), strict=True)):
                    self.assertEqual((wave.name, wave.channel, wave.sampling_rate), (name, name, 40.))
                    np.testing.assert_array_equal(wave.signal, [i, i + 1, i + 2])
                    np.testing.assert_array_equal(wave.time, [0., 0.025, 0.05])
        alternate = qianaoxingke_triple_to_wave(files["Cal580"], "未命名")
        np.testing.assert_array_equal(alternate[0].signal, [100, 101, 102])
        with self.assertRaisesRegex(ValueError, "Select a Cal470"):
            qianaoxingke_triple_to_wave(self.write_tdms("事件.tdms", [1.]))

    def test_registered_catalog_and_atomic_results_after_missing_file(self):
        files = self.triplet()
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph
        source = board.place(PREFIX + "file_reference", 0, 0)
        graph.set_parameter(source, "path", files["Cal405"].path)
        single = board.place(PREFIX + "qianaoxingke_single_to_wave", 200, 0)
        triple = board.place(PREFIX + "qianaoxingke_triple_to_wave", 200, 300)
        nodes = NodeLibrary(self.folder / "Nodes", manager.functions)
        for node in (single, triple):
            board.connect(source, "result", node, "file")
            definition = graph.definition(node)
            self.assertEqual(definition.category, "Photometry/Import")
            self.assertEqual(nodes.builtin[definition.id], "Builtin/Photometry")
            self.assertIsNone(graph.last_result(node))
        self.assertEqual([p.name for p in graph.definition(triple).parameters], ["file", "signal_channel"])
        self.assertEqual([p.id for p in graph.definition(triple).outputs], list(CHANNELS))
        report = graph.run_all()
        self.assertEqual(report.outcome, "completed", report.error)
        self.assertEqual(graph.last_result(single)["result"].sampling_rate, 50.)
        for name in CHANNELS:
            _, wave = loads_object(graph.export_result(triple, name))
            self.assertEqual((wave.name, wave.sampling_rate), (name, 40.))
        graph.set_parameter(single, "sampling_rate", 25.)
        self.assertEqual(graph.last_result(single)["result"].sampling_rate, 50.)
        self.assertEqual(graph.run_node(single).outcome, "completed")
        self.assertEqual(graph.last_result(single)["result"].sampling_rate, 25.)

        project = self.folder / "recording.sfproject"
        manager.save_file(project)
        Path(files["Cal580"].path).unlink()
        manager.open_file(project)
        graph = manager._board().graph
        self.assertEqual(graph.run_all().executed, ())
        report = graph.run_node(triple)
        self.assertEqual(report.outcome, "failed")
        self.assertIn("Cal580.tdms", str(report.error))
        for i, name in enumerate(CHANNELS):
            np.testing.assert_array_equal(graph.last_result(triple)[name].signal, [i, i + 1, i + 2])
