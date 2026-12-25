"""Session 16: synthetic CSV import through the actual registered DAG and codec."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from scientificflow.events import EventSeries
from scientificflow.function_library import FunctionLibrary, library
from scientificflow.object_system import FileObject, Group, TypeRegistry
from scientificflow.photometry import csv_to_events, csv_to_wave
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import ObjectFormatError, dumps_object, loads_object, preview_value

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "scientificflow.photometry."


class PhotometryImportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def csv(self, text, filename="data.csv"):
        path = self.folder / filename
        path.write_text(text, encoding="utf-8-sig")
        return FileObject(str(path))

    def test_guppy_style_and_multichannel_csv(self):
        sample = FileObject(str(ROOT / "examples/photometry/recording.csv"))
        signal = csv_to_wave(sample, "signal", sampling_rate_column="sampling_rate",
                             subject_id="M01", channel="470nm", unit="mV")
        control = csv_to_wave(sample, "control", sampling_rate_column="sampling_rate",
                              subject_id="M01", channel="405nm", unit="mV")
        self.assertEqual(signal.sampling_rate, 10.)
        np.testing.assert_allclose(signal.time, np.arange(11)/10)
        np.testing.assert_array_equal(signal.time, control.time)
        self.assertEqual(signal.signal[3], 104.5)
        self.assertEqual(control.signal[-1], 47.)
        self.assertEqual(signal.subject_id, "M01")
        self.assertEqual(control.channel, "405nm")
        self.assertEqual(signal.unit, "mV")
        self.assertFalse(signal.signal.flags.writeable)
        declared = self.csv("timestamps,data,sampling_rate\n0,7,2\n0.5,8,\n1,9,NaN\n")
        wave = csv_to_wave(declared, sampling_rate_column="sampling_rate")
        np.testing.assert_array_equal(wave.signal, [7, 8, 9])
        self.assertEqual(wave.sampling_rate, 2.)

    def test_time_units_inferred_and_explicit_sampling(self):
        file = self.csv("clock,data\n1000,1\n1250,3\n1500,4\n")
        wave = csv_to_wave(file, time_column="clock", time_unit="ms")
        self.assertEqual(wave.sampling_rate, 4.)
        np.testing.assert_array_equal(wave.time, [1., 1.25, 1.5])
        usec = self.csv("timestamps,data\n1000000,1\n1250000,2\n")
        np.testing.assert_array_equal(csv_to_wave(usec, time_unit="us").time, [1., 1.25])
        value = self.csv("data\n5\n8\n9\n")
        generated = csv_to_wave(value, time_column="", sampling_rate=2., start_time_s=10.)
        np.testing.assert_array_equal(generated.time, [10., 10.5, 11.])
        singleton = self.csv("timestamps,data\n5,8\n")
        self.assertEqual(csv_to_wave(singleton, sampling_rate=4.).signal[0], 8.)
        with self.assertRaisesRegex(ValueError, "two timestamps"):
            csv_to_wave(singleton)

    def test_reject_bad_time_and_signal_data(self):
        for text, options in (
                ("timestamps,data\n0,1\n1,2\n2.1,3\n", {}),
                ("timestamps,data\n0,1\n0,2\n", {"sampling_rate": 1.}),
                ("timestamps,data\n1,1\n0,2\n", {}),
                ("timestamps,data\n0,1\n1,NaN\n", {}),
                ("timestamps,data\n0,1\n1,\n", {}),
                ("timestamps,data\n0,1\n1,inf\n", {}),
                ("timestamps,data\n0,1\n1,2\n", {"sampling_rate": 2.}),
                ("timestamps,data\n0,1\n1,2\n", {"time_unit": "min"}),
                ("timestamps,data,data\n0,1,2\n", {}),
                ("timestamps,data\n0,1,2\n", {}),
                ("timestamps,data\n", {}),
                ("data\n1\n", {"time_column": ""}),
                ("timestamps,signal\n0,1\n", {}),
                ("timestamps,data,sampling_rate\n0,1,2\n0.5,2,3\n",
                 {"sampling_rate_column": "sampling_rate"}),
                ("timestamps,data,sampling_rate\n0,1,\n1,2,NaN\n",
                 {"sampling_rate_column": "sampling_rate"}),
                ("timestamps,data,sampling_rate\n0,1,1\n1,2,\n",
                 {"sampling_rate_column": "sampling_rate", "sampling_rate": 2.})):
            with self.subTest(text=text, options=options):
                with self.assertRaises(ValueError):
                    csv_to_wave(self.csv(text), **options)

    def test_event_series_order_empty_metadata_preview_and_codec(self):
        values = csv_to_events(self.csv("timestamps\n100\n100\n200\n"),
                               time_unit="ms", name="reward", subject_id="M01")
        np.testing.assert_allclose(values.time, [0.1, 0.1, 0.2])
        empty = csv_to_events(self.csv("timestamps\n"))
        self.assertEqual(empty.time.size, 0)
        for invalid in (["nan"], ["inf"], [2.0, 1.0], [[0.1]]):
            with self.assertRaises(ValueError):
                EventSeries(invalid)
        original = np.array([1., 2.])
        events = EventSeries(original)
        original[:] = 0
        np.testing.assert_array_equal(events.time, [1., 2.])
        types = TypeRegistry()
        spec = types.register_events()
        restored_spec, restored = loads_object(dumps_object(spec, values))
        self.assertEqual(spec.fingerprint(values), restored_spec.fingerprint(restored))
        self.assertEqual(restored.name, "reward")
        self.assertEqual(restored.subject_id, "M01")
        self.assertEqual(restored.time_unit, "s")
        detached = spec.snapshot(restored)
        detached.time.setflags(write=True)
        detached.time[0] = -1
        self.assertEqual(restored.time[0], 0.1)
        self.assertEqual(preview_value(spec, values)["rows"], [["0.1"], ["0.1"], ["0.2"]])
        group_type = types.resolve(Group[EventSeries])
        group, copied = loads_object(dumps_object(group_type, Group("events", (values, empty))))
        self.assertEqual(group, group_type)
        self.assertEqual(len(copied.members), 2)
        self.assertEqual(copied.members[1].time.size, 0)

    def test_invalid_event_package_rejected(self):
        spec = TypeRegistry().register_events()
        data = dumps_object(spec, EventSeries([1., 2.]))
        output = BytesIO()
        with zipfile.ZipFile(BytesIO(data)) as old, zipfile.ZipFile(output, "w") as new:
            manifest = json.loads(old.read("object.json"))
            manifest["data"]["time_unit"] = "ms"
            new.writestr("object.json", json.dumps(manifest))
            new.writestr("arrays/0.npy", old.read("arrays/0.npy"))
        with self.assertRaises(ObjectFormatError):
            loads_object(output.getvalue())

    def test_registered_nodes_execute_and_restore_without_csv_files(self):
        source = self.csv("timestamps,signal,control\n0,10,5\n0.5,12,6\n1,14,7\n")
        events = self.csv("timestamps\n0.5\n", "event.csv")
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph

        def reference(file, x):
            node = board.place(PREFIX + "file_reference", x, 0)
            graph.set_parameter(node, "path", file.path)
            return node

        file_node = reference(source, 0)
        event_file = reference(events, 300)
        signal = board.place(PREFIX + "csv_to_wave", 200, 50)
        control = board.place(PREFIX + "csv_to_wave", 200, 100)
        event_node = board.place(PREFIX + "csv_to_events", 600, 0)
        for node, column in ((signal, "signal"), (control, "control")):
            graph.set_parameter(node, "signal_column", column)
            board.connect(file_node, "result", node, "file")
        board.connect(event_file, "result", event_node, "file")
        self.assertIsNone(graph.last_result(signal))
        self.assertEqual(graph.run_all().outcome, "completed")
        self.assertEqual(graph.last_result(signal)["result"].signal[-1], 14)
        self.assertEqual(graph.last_result(control)["result"].signal[-1], 7)
        self.assertEqual(graph.last_result(event_node)["result"].time[0], 0.5)
        independent = graph.export_result(event_node, "result")
        path = self.folder / "recording.sfproject"
        manager.save_file(path)
        Path(source.path).unlink()
        Path(events.path).unlink()
        manager.open_file(path)
        reopened = manager._board().graph
        self.assertEqual(reopened.run_all().executed, ())
        np.testing.assert_array_equal(reopened.last_result(signal)["result"].signal, [10, 12, 14])
        self.assertEqual(reopened.run_node(signal).outcome, "failed")
        np.testing.assert_array_equal(reopened.last_result(signal)["result"].signal, [10, 12, 14])
        _, event = loads_object(independent)
        np.testing.assert_array_equal(event.time, [0.5])
        missing = ProjectManager(FunctionLibrary())
        missing.open_file(path)
        np.testing.assert_array_equal(missing._board().graph.last_result(event_node)["result"].time, [0.5])
        self.assertIn(PREFIX+"csv_to_wave", [definition.id for definition in library.definitions])

    def test_event_series_external_python_process(self):
        file = self.csv("timestamps\n0.5\n1.5\n")
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph
        source = board.place(PREFIX+"file_reference", 0, 0)
        graph.set_parameter(source, "path", file.path)
        events = board.place(PREFIX+"csv_to_events", 300, 0)
        graph.set_parameter(events, "subject_id", "M01")
        board.connect(source, "result", events, "file")
        script = self.folder / "shift.py"
        script.write_text(
            "from scientificflow.events import EventSeries\n"
            "from scientificflow.function_library import node\n"
            "@node(id='test.shift_events')\n"
            "def shift(events: EventSeries) -> EventSeries:\n"
            "    return EventSeries(events.time + 1, name=events.name, subject_id=events.subject_id)\n",
            encoding="utf8")
        manager.load_python(script, board.id, manager.catalog()["id"])
        shifted = board.place("test.shift_events", 600, 0)
        board.connect(events, "result", shifted, "events")
        self.assertEqual(graph.run_all().outcome, "completed")
        np.testing.assert_array_equal(graph.last_result(events)["result"].time, [0.5, 1.5])
        result = graph.last_result(shifted)["result"]
        np.testing.assert_array_equal(result.time, [1.5, 2.5])
        self.assertEqual(result.subject_id, "M01")
        manager.open_project(manager.export_project())
        self.assertEqual(manager._board().graph.run_all().executed, ())
