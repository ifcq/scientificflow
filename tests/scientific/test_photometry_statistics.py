"""Animal-level PETH, numerical metrics and independent object workflow."""
import unittest
from pathlib import Path

import numpy as np

from scientificflow.object_system import Group, TypeRegistry
from scientificflow.peth import MeanSEM, PeriEventTrials, mean_sem_payload
from scientificflow.photometry_events import individual_peth
from scientificflow.photometry_statistics import group_mean_sem, peth_window_metrics, animal_window_metrics
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object


def animal(subject, curve, count=2, time=(-1., 0., 1., 2., 3.), rate=1., **labels):
    curve = np.asarray(curve, dtype=np.float64)
    events = np.arange(count, dtype=np.float64)*10
    defaults = dict(unit="z-score", name="Z-score", channel="470nm", event_name="Reward")
    defaults.update(labels)
    return individual_peth(PeriEventTrials(time, np.tile(curve, (count, 1)), events, events,
                                          rate, subject_id=subject, **defaults))


def group(*values, **options):
    return group_mean_sem(Group("mean_sem", values), **options)


class PhotometryStatisticsTests(unittest.TestCase):
    def test_equal_animals_and_pointwise_sample_sem(self):
        a = animal("A", [np.nan, 2, 0, np.nan, 5], 2)
        b = animal("B", [1, 4, 4, np.nan, 7], 4)
        c = animal("C", [np.nan, 6, 8, np.nan, np.nan], 12)
        value = group(a, b, c)
        self.assertEqual(value.level, "group")
        self.assertEqual(value.subject_ids, ("A", "B", "C"))
        self.assertIsNone(value.trial_count)
        np.testing.assert_allclose(value.mean, [1, 4, 4, np.nan, 6])
        np.testing.assert_allclose(value.sem, [np.nan, 2/np.sqrt(3), 4/np.sqrt(3), np.nan, 1])
        np.testing.assert_array_equal(value.n, [1, 3, 3, 0, 2])
        np.testing.assert_array_equal(value.individual_data, np.stack([a.mean, b.mean, c.mean]))
        self.assertEqual(mean_sem_payload(value)["subject_count"], 3)
        self.assertFalse(value.individual_data.flags.writeable)
        self.assertFalse(value.detached().individual_data.flags.writeable)

    def test_one_animal_and_confirmation(self):
        first = animal("A", [1, 2, 3, 4, 5])
        unknown = animal("", [1, 2, 3, 4, 5])
        np.testing.assert_array_equal(group(first).sem, [np.nan]*5)
        with self.assertRaisesRegex(ValueError, "Missing animal IDs"):
            group(first, unknown)
        self.assertEqual(group(first, unknown, confirm_independent=True).subject_ids, ("A", ""))
        with self.assertRaisesRegex(ValueError, "Duplicate animal IDs"):
            group(first, animal(" A ", [1, 2, 3, 4, 5]), confirm_independent=True)
        for values in ((), (group(first),)):
            with self.assertRaisesRegex(ValueError, "individual MeanSEM"):
                group(*values)

    def test_incompatible_inputs(self):
        first = animal("A", [1, 2, 3, 4, 5])
        for options in (dict(unit="%"), dict(name="Modified Z-score"), dict(channel="405nm"),
                        dict(event_name="Cue"), dict(baseline_corrected=True),
                        dict(time=(-2., -1., 0., 1., 2.)),
                        dict(time=(-.5, 0., .5, 1., 1.5), rate=2.)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                group(first, animal("B", [1, 2, 3, 4, 5], **options))

    def test_metrics_seconds_interpolation_and_peak_modes(self):
        value = animal("A", [0, -4, 2, 2, 0])
        self.assertEqual(peth_window_metrics(value, 0., 3.), (2., 2., 1.))
        self.assertEqual(peth_window_metrics(value, 0., 3., "min"), (2., -4., 0.))
        self.assertEqual(peth_window_metrics(value, 0., 3., "absolute"), (2., -4., 0.))
        self.assertEqual(peth_window_metrics(value, .5, 2.5), (3., 2., 1.))
        short = animal("B", [0, -4, 2, 2, 0], time=(-.5, 0., .5, 1., 1.5), rate=2.)
        self.assertEqual(peth_window_metrics(short, 0., 1.5), (1., 2., .5))
        self.assertEqual(peth_window_metrics(value, 1.25, 1.75), (1., 2., 1.25))
        for start, end, mode in ((-2., 1., "max"), (0., 0., "max"), (0., 4., "max"), (0., 1., "invalid")):
            with self.assertRaises(ValueError):
                peth_window_metrics(value, start, end, mode)

    def test_animal_metrics_keep_missing_and_independent_peak(self):
        a = animal("A", [0, 0, 4, 0, 0], 2)
        b = animal("B", [0, 0, 0, 8, 0], 10)
        c = animal("C", [0, 0, np.nan, 2, 0], 3)
        value = group(a, b, c)
        subjects, areas, peaks, times, table = animal_window_metrics(value)
        self.assertEqual(subjects.members, ("A", "B", "C"))
        np.testing.assert_array_equal(areas.members, [4., 8., np.nan])
        np.testing.assert_array_equal(peaks.members, [4., 8., np.nan])
        np.testing.assert_array_equal(times.members, [1., 2., np.nan])
        self.assertEqual(table.data["statistics"], [
            dict(mean=6., sem=2., n=2), dict(mean=6., sem=2., n=2),
            dict(mean=1.5, sem=.5, n=2)])
        self.assertEqual(peth_window_metrics(value)[1], 10/3)
        with self.assertRaisesRegex(ValueError, "missing"):
            peth_window_metrics(c)
        self.assertEqual(animal_window_metrics(c)[4].data["statistics"][0], dict(mean=None, sem=None, n=0))

    def test_group_codec_and_fingerprint(self):
        a = animal("A", [1, 2, 3, 4, 5])
        b = animal("B", [2, 3, 4, 5, 6])
        value = group(a, b)
        spec = TypeRegistry().register_peth()[1]
        restored_spec, restored = loads_object(dumps_object(spec, value))
        self.assertEqual(restored_spec.id, "mean_sem")
        self.assertEqual(spec.fingerprint(value), spec.fingerprint(restored))
        np.testing.assert_array_equal(restored.individual_data, value.individual_data)
        self.assertEqual(restored.subject_ids, ("A", "B"))
        self.assertNotEqual(spec.fingerprint(value), spec.fingerprint(group(b, a)))
        with self.assertRaisesRegex(ValueError, "effective n"):
            MeanSEM.from_group(value.time, value.mean, value.sem, value.n, 1., ("A", "B"),
                               np.full_like(value.individual_data, np.nan))

    def test_large_group_matrix_and_bounded_preview(self):
        time = np.arange(-200000, 200000, dtype=np.float64)/100
        values = [animal(str(i), np.full(time.size, i), 1, time=time, rate=100.)
                  for i in (1, 2, 3)]
        value = group(*values)
        self.assertGreater(value.individual_data.nbytes, 8*1024*1024)
        self.assertEqual(len(mean_sem_payload(value)["points"]), 256)
        spec = TypeRegistry().register_peth()[1]
        _, restored = loads_object(dumps_object(spec, value))
        self.assertEqual(spec.fingerprint(restored), spec.fingerprint(value))
        self.assertEqual(restored.mean[0], 2.)
        self.assertAlmostEqual(restored.sem[-1], 1/np.sqrt(3))

    def test_independent_object_graph_and_zero_execution_restore(self):
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph
        spec = TypeRegistry().register_peth()[1]
        values = [animal("A", [0, 0, 4, 0, 0], 2), animal("B", [0, 0, 0, 8, 0], 10)]
        sources = [board.import_object(dumps_object(spec, v), 0, i*300)["created"]
                   for i, v in enumerate(values)]
        collection = board.place_group("create", "mean_sem", 2, 350, 0)
        for i, source in enumerate(sources, 1):
            board.connect(source, "result", collection, f"item_{i}")
        prefix = "scientificflow.photometry."
        aggregate = board.place(prefix+"group_mean_sem", 700, 0)
        board.connect(collection, "result", aggregate, "individuals")
        metrics = board.place(prefix+"peth_window_metrics", 1050, 0)
        animals = board.place(prefix+"animal_window_metrics", 1050, 350)
        for target in (metrics, animals):
            board.connect(aggregate, "result", target, "summary")
        self.assertEqual({d.id for d in manager.functions.definitions if d.category == "Photometry/Statistics"},
                         {prefix+kind for kind in ("group_mean_sem", "peth_window_metrics", "animal_window_metrics")})
        self.assertIsNone(graph.last_result(aggregate))
        report = graph.run_all()
        self.assertEqual(report.outcome, "completed", report.error)
        self.assertEqual(set(report.executed), {collection, aggregate, metrics, animals})
        self.assertAlmostEqual(graph.last_result(metrics)["auc"], 6.)
        self.assertEqual(graph.last_result(animals)["peak_values"].members, (4., 8.))
        manager.open_project(manager.export_project())
        graph = manager._board().graph
        self.assertEqual(graph.run_all().executed, ())
        self.assertEqual(graph.last_result(animals)["peak_values"].members, (4., 8.))
        graph.set_parameter(metrics, "end_s", 20.)
        self.assertEqual(graph.run_node(metrics).outcome, "failed")
        self.assertEqual(graph.last_result(metrics)["auc"], 6.)

    def test_previous_peth_project_reopens_without_execution(self):
        manager = ProjectManager()
        manager.open_file(Path("examples/photometry/Photometry-PETH.sfproject"))
        for board in manager.catalog()["boards"]:
            self.assertEqual(manager._board(board["id"]).graph.run_all().executed, ())
