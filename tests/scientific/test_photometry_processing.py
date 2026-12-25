"""Independent numerical, reference-formula and graph tests for Session 17."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy import signal as scipy_signal

from scientificflow.object_system import FileObject, TypeRegistry
from scientificflow.photometry import csv_to_regular_wave, csv_to_wave
from scientificflow.photometry_processing import (
    baseline_zscore, delta_f_over_f, downsample, fit_bleaching, fit_reference,
    lowpass, modified_zscore, moving_average, trim_start, zscore,
)
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object
from scientificflow.wave import Wave


def wave(values, fs=10., start=0., **labels):
    return Wave.uniform(np.asarray(values, dtype=np.float64), fs, start, **labels)


class PhotometryProcessingTests(unittest.TestCase):
    def test_hand_calculated_reference_dff_and_zscore(self):
        reference = wave([1, 2, 3, 4], unit="mV", subject_id="M01", channel="405nm")
        signal = wave([13, 13, 15, 19], unit="mV", subject_id="M01", channel="470nm")
        fitted, slope, intercept = fit_reference(signal, reference)
        self.assertAlmostEqual(slope, 2., places=12)
        self.assertAlmostEqual(intercept, 10., places=12)
        np.testing.assert_allclose(fitted.signal, [12, 14, 16, 18], atol=1e-12)
        dff = delta_f_over_f(signal, fitted)
        np.testing.assert_allclose(dff.signal, [100/12, -100/14, -100/16, 100/18], atol=1e-12)
        standardized = zscore(dff)
        np.testing.assert_allclose(standardized.signal,
            [1.1901009408865546, -1.0534730383074336, -0.9240360779693189, 0.7874081753901977],
            atol=1e-12)
        self.assertEqual(dff.unit, "%")
        self.assertEqual(standardized.unit, "z-score")
        self.assertEqual(standardized.subject_id, "M01")
        self.assertEqual(standardized.channel, "470nm")
        np.testing.assert_array_equal(standardized.time, signal.time)
        np.testing.assert_array_equal(signal.signal, [13., 13., 15., 19.])
        self.assertFalse(dff.signal.flags.writeable)

    def test_reference_stable_with_offset_and_multiple_blocks(self):
        # Cross the moment accumulation block boundary and retain an intercept.
        x = 1e8 + np.linspace(-20., 20., 270003)
        y = 5.0 + 3.0*x
        fitted, slope, intercept = fit_reference(wave(y), wave(x))
        np.testing.assert_allclose(fitted.signal, y, rtol=0, atol=1e-6)
        self.assertAlmostEqual(slope, 3., places=8)
        self.assertAlmostEqual(intercept, 5., places=2)
        constant_signal, slope, intercept = fit_reference(wave([5, 5, 5]), wave([1, 2, 3]))
        self.assertEqual(slope, 0.)
        self.assertEqual(intercept, 5.)
        np.testing.assert_array_equal(constant_signal.signal, [5, 5, 5])

    def test_baseline_and_mad_formula_with_actual_clock_origin(self):
        source = wave([1, 2, 3, 4, 5], fs=1., start=100.)
        # GuPPy v1.3.0 uses strict open endpoints, so the baseline is [2,3,4].
        baseline = baseline_zscore(source, 100., 104.)
        np.testing.assert_allclose(baseline.signal, (source.signal-3)/np.sqrt(2/3))
        values = wave([1, 2, 3, 9, 100])
        np.testing.assert_allclose(modified_zscore(values).signal,
                                   .6745*(values.signal-3)/2)
        np.testing.assert_allclose(zscore(source).signal, [-2, -1, 0, 1, 2]/np.sqrt(2.))

    def test_warmup_trim_retains_sample_clock(self):
        source = wave(np.arange(101), fs=10., start=42.)
        trimmed = trim_start(source, .95)
        self.assertEqual(trimmed.signal[0], 10.)
        self.assertEqual(trimmed.time[0], 43.)
        self.assertEqual(trimmed.sampling_rate, source.sampling_rate)
        np.testing.assert_array_equal(trim_start(source, 0.).time, source.time)
        with self.assertRaises(ValueError):
            trim_start(source, 11.)

    def test_moving_average_matches_guppy_filter_and_triangular_kernel(self):
        impulse = np.zeros(801)
        impulse[400] = 1.
        source = wave(impulse, fs=100., start=3.5, unit="mV")
        actual = moving_average(source, 5)
        expected = np.zeros_like(impulse)
        expected[396:405] = (5-np.abs(np.arange(-4, 5)))/25
        np.testing.assert_allclose(actual.signal, expected, atol=1e-14)
        np.testing.assert_array_equal(actual.time, source.time)
        rng = np.random.default_rng(17)
        samples = rng.normal(size=1024)
        for size in (2, 5, 20, 100):
            filtered = moving_average(wave(samples), size)
            # Stable GuPPy uses equal FIR weights with forward/backward filtering.
            expected = scipy_signal.filtfilt(np.ones(size)/size, [1.], samples)
            np.testing.assert_allclose(filtered.signal, expected, atol=1e-12)
        np.testing.assert_array_equal(moving_average(source, 0).signal, impulse)

    def test_lowpass_attenuation_and_zero_phase(self):
        fs = 100.
        t = np.arange(4000)/fs
        low = np.sin(2*np.pi*t)
        high = np.sin(2*np.pi*25*t)
        original = wave(low+high, fs, start=11.)
        actual = lowpass(original, cutoff_hz=5., order=4)
        sos = scipy_signal.butter(4, 5., fs=fs, output="sos")
        np.testing.assert_allclose(actual.signal, scipy_signal.sosfiltfilt(sos, original.signal), atol=1e-12)
        # Exclude padded boundary effects and compare the low-frequency phase and amplitude.
        self.assertLess(float(np.sqrt(np.mean((actual.signal[200:-200]-low[200:-200])**2))), .002)
        np.testing.assert_array_equal(actual.time, original.time)

    def test_downsample_preserves_grid_and_removes_alias(self):
        fs = 1000.
        t = np.arange(10013)/fs
        original = wave(np.sin(2*np.pi*5*t)+np.sin(2*np.pi*230*t), fs, start=10.5)
        actual = downsample(original, 10)
        self.assertEqual(actual.sampling_rate, 100.)
        self.assertEqual(actual.signal.size, 1002)
        np.testing.assert_array_equal(actual.time, original.time[::10])
        expected = np.sin(2*np.pi*5*t[::10])
        self.assertLess(float(np.sqrt(np.mean((actual.signal[30:-30]-expected[30:-30])**2))), .005)
        np.testing.assert_allclose(actual.signal,
            scipy_signal.resample_poly(original.signal, 1, 10, window=("kaiser", 5), padtype="line"))
        np.testing.assert_array_equal(downsample(original, 1).signal, original.signal)

    def test_exponential_fit_recovers_parameters_and_optional_smoothing(self):
        t = np.arange(800)/20
        source = wave(9+22*np.exp(-t/7), 20., start=1e9, unit="mV", subject_id="M01")
        for window in (0, 11):
            fitted, offset, amplitude, tau = fit_bleaching(source, savgol_window=window)
            self.assertAlmostEqual(offset, 9., places=4)
            self.assertAlmostEqual(amplitude, 22., places=4)
            self.assertAlmostEqual(tau, 7., places=4)
            np.testing.assert_allclose(fitted.signal, source.signal, atol=5e-6)
            self.assertLess(float(np.max(abs(delta_f_over_f(source, fitted).signal))), .0001)
            np.testing.assert_array_equal(fitted.time, source.time)
        self.assertEqual(fitted.subject_id, "M01")
        shifted = wave(9+22*np.exp(-t/7), 20., start=0., unit="mV")
        _, offset, amplitude, tau = fit_bleaching(shifted, tau_guess_s=12.)
        np.testing.assert_allclose([offset, amplitude, tau], [9, 22, 7], atol=1e-6)

    def test_invalid_inputs_have_clear_errors(self):
        normal = wave([1, 2, 3, 4, 5], fs=10., unit="mV", subject_id="A")
        for other in (wave([1, 2, 3, 4, 5], fs=10., start=.05, unit="mV", subject_id="A"),
                      wave([1, 2, 3, 4, 5], fs=20., unit="mV"),
                      wave([1, 2, 3, 4, 5], unit="V"),
                      wave([1, 2, 3, 4, 5], unit="mV", subject_id="B"),
                      wave([1, 2, 3], unit="mV")):
            with self.subTest(other=other):
                with self.assertRaises(ValueError):
                    fit_reference(normal, other)
                with self.assertRaises(ValueError):
                    delta_f_over_f(normal, other)
        for call in (
            lambda: fit_reference(normal, wave([3]*5, unit="mV")),
            lambda: delta_f_over_f(normal, wave([1, 0, 2, 3, 4], unit="mV")),
            lambda: delta_f_over_f(normal, wave([1, -1, 2, 3, 4], unit="mV")),
            lambda: delta_f_over_f(normal, wave([1, 1e-18, 2, 3, 4], unit="mV")),
            lambda: delta_f_over_f(normal, normal, min_baseline=1.0),
            lambda: zscore(wave([1]*5)), lambda: zscore(wave([.1]*100)),
            lambda: fit_reference(wave(np.arange(100)), wave([.1]*100)),
            lambda: baseline_zscore(wave([.1]*100,fs=1.),0.,99.),
            lambda: modified_zscore(wave([1, 1, 1, 2, 3])),
            lambda: baseline_zscore(normal, -.1, .3), lambda: baseline_zscore(normal, 0., .1),
            lambda: moving_average(normal, 1), lambda: moving_average(normal, 2),
            lambda: lowpass(normal, 5.), lambda: lowpass(normal, 1.),
            lambda: downsample(normal, 0), lambda: downsample(normal, 5),
            lambda: fit_bleaching(wave([1, 2, 3])),
            lambda: fit_bleaching(wave([2]*10)),
            lambda: fit_bleaching(wave(np.linspace(1., 10., 100))),
            lambda: fit_bleaching(normal, savgol_window=4),
            lambda: fit_bleaching(normal, tau_guess_s=-1.)):
            with self.subTest(call=call):
                with self.assertRaises(ValueError):
                    call()

    def test_explicit_regular_grid_policy_preserves_samples(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"data.csv"
            file = FileObject(str(path))
            path.write_text("timestamps,data,sampling_rate\n1,1,10\n1.10002,2,\n1.2,3,\n")
            with self.assertRaises(ValueError):
                csv_to_wave(file, sampling_rate_column="sampling_rate")
            regular, error = csv_to_regular_wave(file, sampling_rate_column="sampling_rate",
                                                 max_error_samples=.001)
            np.testing.assert_array_equal(regular.signal, [1, 2, 3])
            np.testing.assert_allclose(regular.time, [1, 1.1, 1.2])
            self.assertAlmostEqual(error, .0002)
            with self.assertRaisesRegex(ValueError, "grid tolerance"):
                csv_to_regular_wave(file, sampling_rate_column="sampling_rate", max_error_samples=.0001)
            for last in ("1.1", "1.3"):
                path.write_text(f"timestamps,data\n1,1\n1.1,2\n{last},3\n")
                with self.assertRaises(ValueError):
                    csv_to_regular_wave(file, sampling_rate=10.)

    def test_full_processing_graph_restore_and_failure_keep_previous(self):
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph
        spec = TypeRegistry().register_wave()
        t = np.arange(1001)/20
        ref = 25+10*np.exp(-t/10)
        s = 12+1.8*ref + 2*np.exp(-((t-15)/1.2)**2)
        data = [wave(s, 20., unit="mV", subject_id="A", channel="470nm"),
                wave(ref, 20., unit="mV", subject_id="A", channel="405nm")]
        s_node, c_node = [board.import_object(dumps_object(spec, w), 0, i*300)["created"]
                          for i,w in enumerate(data)]
        prefix = "scientificflow.photometry."
        ids = set()

        def node(kind, **inputs):
            ids.add(prefix+kind)
            target = board.place(prefix+kind, 0, 0)
            for name, value in inputs.items():
                source, port = value if type(value) is tuple else (value, "result")
                board.connect(source, port, target, name)
            return target

        s_trim = node("trim_start", wave=s_node)
        c_trim = node("trim_start", wave=c_node)
        smoothed = node("moving_average", wave=s_trim)
        graph.set_parameter(smoothed, "window_samples", 5)
        filtered = node("lowpass", wave=smoothed)
        decimated = node("downsample", wave=filtered)
        fitted = node("fit_reference", signal=smoothed, reference=c_trim)
        bleach = node("fit_bleaching", wave=c_node)
        dff = node("delta_f_over_f", signal=smoothed, baseline=(fitted, "fitted"))
        z = node("zscore", wave=dff)
        baseline = node("baseline_zscore", wave=dff)
        graph.set_parameter(baseline, "start_s", 1.)
        graph.set_parameter(baseline, "end_s", 3.)
        modified = node("modified_zscore", wave=dff)
        from scientificflow.function_library import library
        self.assertEqual(ids, {d.id for d in library.definitions if d.category == "Photometry/Processing"})
        self.assertIsNone(graph.last_result(dff))
        result = graph.run_all()
        self.assertEqual(result.outcome, "completed", result.error)
        self.assertEqual(graph.last_result(decimated)["result"].sampling_rate, 10.)
        self.assertAlmostEqual(graph.last_result(bleach)["tau_s"], 10., places=4)
        self.assertAlmostEqual(float(graph.last_result(z)["result"].signal.mean()), 0., places=12)
        self.assertEqual(graph.last_result(modified)["result"].unit, "z-score")
        _, standalone = loads_object(graph.export_result(dff, "result"))
        expected = graph.last_result(dff)["result"].signal.copy()
        np.testing.assert_array_equal(standalone.signal, expected)
        manager.open_project(manager.export_project())
        graph = manager._board().graph
        self.assertEqual(graph.run_all().executed, ())
        graph.set_parameter(dff, "min_baseline", 1e6)
        self.assertEqual(graph.run_node(dff).outcome, "failed")
        np.testing.assert_array_equal(graph.last_result(dff)["result"].signal, expected)
        # Invalid new fit retains every old successful coefficient and Wave output.
        previous = graph.last_result(fitted)
        input_grid = graph.last_result(c_trim)["result"]
        constant = Wave(np.ones(input_grid.signal.size), input_grid.time, input_grid.sampling_rate,
                        unit="mV", subject_id="A")
        bad = manager._board().import_object(dumps_object(spec, constant), 10, 10)["created"]
        manager._board().disconnect(fitted, "reference")
        manager._board().connect(bad, "result", fitted, "reference")
        self.assertEqual(graph.run_node(fitted).outcome, "failed")
        current = graph.last_result(fitted)
        self.assertEqual(current["slope"], previous["slope"])
        self.assertEqual(current["intercept"], previous["intercept"])
        np.testing.assert_array_equal(current["fitted"].signal, previous["fitted"].signal)
