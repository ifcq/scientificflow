import tempfile
import unittest
from pathlib import Path

import numpy as np

from scientificflow.events import EventSeries
from scientificflow.object_system import FileObject, TypeRegistry
from scientificflow.photometry import csv_to_masked_wave, csv_to_wave
from scientificflow.photometry_events import align_events, extract_ttl
from scientificflow.photometry_processing import lowpass, zscore, trim_start
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object, preview_value
from scientificflow.wave import Wave


class MissingWaveTests(unittest.TestCase):
    def test_mask_validation_copy_and_legacy_encoding(self):
        spec = TypeRegistry().register_wave()
        legacy = Wave.uniform([1., 2., 3.], 1)
        complete = Wave.uniform([1., 2., 3.], 1, valid_mask=[True, True, True])
        self.assertEqual(dumps_object(spec, legacy), dumps_object(spec, complete))
        self.assertEqual(spec.fingerprint(legacy), spec.fingerprint(complete))
        mask = np.array([True, False, True])
        wave = Wave.uniform([1., np.inf, 3.], 1, valid_mask=mask)
        mask[:] = True
        np.testing.assert_array_equal(wave.signal, [1., np.nan, 3.])
        np.testing.assert_array_equal(wave.valid_mask, [True, False, True])
        _, restored = loads_object(dumps_object(spec, wave))
        self.assertEqual(spec.fingerprint(wave), spec.fingerprint(restored))
        self.assertFalse(restored.valid_mask.flags.writeable)
        copied = restored.detached()
        copied.valid_mask.setflags(write=True)
        copied.valid_mask[1] = True
        self.assertFalse(restored.valid_mask[1])
        self.assertIsNone(wave.sliced(2).valid_mask)
        self.assertFalse(wave.sliced(1, 2).valid_mask[0])
        np.testing.assert_array_equal(trim_start(wave, 1).valid_mask, [False, True])
        for invalid in ([True, True, True], [1, 0, 1], [True]):
            with self.assertRaises(ValueError):
                Wave.uniform([1., np.nan, 3.], 1, valid_mask=invalid)
        all_missing = Wave.uniform([np.nan, np.inf], 1, valid_mask=[False, False])
        _, restored_all = loads_object(dumps_object(spec, all_missing))
        np.testing.assert_array_equal(restored_all.valid_mask, [False, False])
        self.assertEqual(preview_value(spec, restored_all)["points"], [])
        with self.assertRaisesRegex(ValueError, "precision"):
            Wave.uniform(np.array([2**53+1, 2], dtype=np.int64), 1, valid_mask=[True, False])

    def test_preview_breaks_and_rejection(self):
        spec = TypeRegistry().register_wave()
        for count in (3, 1000):
            mask = np.ones(count, dtype=bool)
            mask[count//2] = False
            wave = Wave.uniform(np.arange(count, dtype=float), 1, valid_mask=mask)
            preview = preview_value(spec, wave)
            self.assertEqual(preview["invalid_samples"], 1)
            self.assertEqual(len(preview["breaks"]), 1)
            self.assertLessEqual(len(preview["points"]), 256)
            cut = preview["breaks"][0]
            self.assertLess(preview["points"][cut-1][0], count//2)
            self.assertGreater(preview["points"][cut][0], count//2)
            for function in (lowpass, zscore, extract_ttl):
                with self.assertRaisesRegex(ValueError, "complete Wave"):
                    function(wave)

    def test_masked_alignment(self):
        wave = Wave.uniform(np.arange(7, dtype=float), 1,
                            valid_mask=[True, True, False, True, True, True, True])
        events = EventSeries([2., 3., 5.], name="event", subject_id="")
        trials, excluded = align_events(wave, events, 1, 1, boundary_policy="pad")
        np.testing.assert_array_equal(excluded.time, [2.])
        np.testing.assert_array_equal(trials.trials, [[np.nan, 3., 4.], [4., 5., 6.]])
        trials, excluded = align_events(wave, events, 1, 1, boundary_policy="drop")
        np.testing.assert_array_equal(excluded.time, [2., 3.])
        self.assertEqual(trials.trials.shape, (1, 3))

    def test_import_and_project_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"missing.csv"
            path.write_text("timestamps,data\n0,1\n1,\n2,Inf\n3,4\n", encoding="utf8")
            with self.assertRaises(ValueError):
                csv_to_wave(FileObject(str(path)))
            wave = csv_to_masked_wave(FileObject(str(path)))
            np.testing.assert_array_equal(wave.valid_mask, [True, False, False, True])
            manager = ProjectManager()
            board = manager._board()
            ref = board.place("scientificflow.photometry.file_reference", 0, 0)
            node = board.place("scientificflow.photometry.csv_to_masked_wave", 200, 0)
            board.graph.set_parameter(ref, "path", str(path))
            board.connect(ref, "result", node, "file")
            self.assertEqual(board.graph.run_all().outcome, "completed")
            manager.open_project(manager.export_project())
            path.unlink()
            reopened = manager._board().graph
            self.assertEqual(reopened.run_all().executed, ())
            np.testing.assert_array_equal(reopened.last_result(node)["result"].valid_mask, wave.valid_mask)
