import unittest

import numpy as np
from scipy.optimize import curve_fit

from scientificflow.object_system import TypeRegistry
from scientificflow.photometry_processing import fit_reference, delta_f_over_f
from scientificflow.photometry_robust import (fit_reference_tukey, fit_reference_huber,
    fit_double_bleaching, delta_f)
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object
from scientificflow.wave import Wave


def wave(values, start=0., valid_mask=None):
    return Wave.uniform(values, 10., start, unit="mV", subject_id="M1",
                        valid_mask=valid_mask)


def independent_irls(x, y, tuning, tukey):
    """Independent weighted design-matrix solution, no production helpers."""
    design = np.column_stack((np.ones(x.size), x))
    beta = np.linalg.lstsq(design, y, rcond=None)[0]
    for _ in range(500):
        residual = y - design @ beta
        scale = 1.4826*np.median(abs(residual-np.median(residual)))
        u = abs(residual)/(tuning*scale)
        weights = np.where(u < 1, (1-u*u)**2, 0.) if tukey else 1/np.maximum(1, u)
        new = np.linalg.lstsq(design*np.sqrt(weights[:, None]), y*np.sqrt(weights), rcond=None)[0]
        if np.linalg.norm(new-beta) < 1e-12:
            return new
        beta = new
    raise AssertionError("reference iteration did not converge")


class RobustPhotometryTests(unittest.TestCase):
    def test_robust_against_independent_solution_and_ols(self):
        rng = np.random.default_rng(42)
        x = np.linspace(1, 10, 1000)
        y = 3+2*x+rng.normal(0, .05, x.size)
        y[::25] += 10
        signal, reference = wave(y), wave(x)
        _, ols_slope, ols_intercept = fit_reference(signal, reference)
        for fn, tuning, tukey in ((fit_reference_tukey, 4.685, True),
                                   (fit_reference_huber, 1.345, False)):
            fitted, slope, intercept, weights, converged = fn(signal, reference, tolerance=1e-11)
            expected = independent_irls(x, y, tuning, tukey)
            np.testing.assert_allclose([intercept, slope], expected, atol=1e-8)
            np.testing.assert_allclose(fitted.signal, intercept+slope*x, atol=1e-12)
            self.assertTrue(converged)
            self.assertLess(abs(slope-2), abs(ols_slope-2))
            self.assertLess(abs(intercept-3), abs(ols_intercept-3))
            self.assertLess(weights[0], .02)
            residual = y-fitted.signal
            u = abs(residual)/(tuning*1.4826*np.median(abs(residual-np.median(residual))))
            expected_weights = np.where(u<1, (1-u*u)**2, 0.) if tukey else 1/np.maximum(1,u)
            np.testing.assert_allclose(weights, expected_weights, atol=1e-12)
            self.assertGreater(weights[1], .5)
            np.testing.assert_array_equal(signal.signal, y)
            self.assertEqual(fitted.unit, "mV")

    def test_exact_fit_window_and_invalid_inputs(self):
        x = 1e8+np.arange(100, dtype=float)
        y = 2*x+3
        for fn in (fit_reference_tukey, fit_reference_huber):
            fitted, slope, intercept, weights, _ = fn(wave(y, 42), wave(x, 42),
                full_recording=False, start_s=43., end_s=46.)
            np.testing.assert_allclose(fitted.signal, y, atol=1e-6)
            self.assertAlmostEqual(slope, 2., places=9)
            self.assertAlmostEqual(intercept, 3., places=5)
            np.testing.assert_array_equal(weights[:10], 0.)
            np.testing.assert_array_equal(weights[10:41], 1.)
            np.testing.assert_array_equal(weights[41:], 0.)
            for bad in (wave(np.ones(100), 42), wave(x, 43),
                        wave(x, 42, valid_mask=np.arange(100)!=1)):
                with self.assertRaises(ValueError):
                    fn(wave(y, 42), bad)
            with self.assertRaises(ValueError):
                fn(wave(y), wave(x), tuning=0)
        rng = np.random.default_rng(19)
        noisy = 2*x+3+rng.normal(0,.5,x.size)
        noisy[::5] += 10.
        with self.assertRaisesRegex(ValueError, "converge"):
            fit_reference_tukey(wave(noisy), wave(x), max_iterations=1, tolerance=1e-14)

    def test_double_exponential_and_residual(self):
        t = np.arange(3001)/10.
        model = lambda t,c,a,b,f,s: c+a*np.exp(-t/f)+b*np.exp(-t/s)
        y = model(t,5.,2.,1.,5.,60.)
        source = wave(y, 100.)
        baseline, c, a, b, fast, slow, residual = fit_double_bleaching(source)
        np.testing.assert_allclose((c,a,b,fast,slow), (5.,2.,1.,5.,60.), rtol=.01)
        np.testing.assert_allclose(baseline.signal, y, atol=1e-8)
        np.testing.assert_allclose(residual.signal, y-baseline.signal, atol=1e-12)
        np.testing.assert_array_equal(baseline.time, source.time)
        noisy = y+np.random.default_rng(42).normal(0,.01,t.size)
        independent, _ = curve_fit(model,t,noisy,p0=[5,2,1,10,100],bounds=(0,np.inf))
        result = fit_double_bleaching(wave(noisy))
        np.testing.assert_allclose(result[1:6], independent, rtol=1e-5)
        for invalid in (wave(5+3*np.exp(-t/60)), wave(np.ones(t.size)),
                        wave(y, valid_mask=np.arange(t.size)!=10)):
            with self.assertRaises(ValueError):
                fit_double_bleaching(invalid)
        with self.assertRaises(ValueError):
            fit_double_bleaching(source, tau_fast_guess_s=50., tau_slow_guess_s=5.)
        with self.assertRaisesRegex(ValueError, "converge"):
            fit_double_bleaching(source, max_evaluations=1)

    def test_delta_f_and_missing(self):
        signal, baseline = wave([12., 8., -1.]), wave([10., 10., 0.])
        result = delta_f(signal, baseline)
        np.testing.assert_array_equal(result.signal,[2.,-2.,-1.])
        self.assertEqual(result.unit, "mV")
        result = delta_f(wave([12.,8.,9.,3.], valid_mask=[True,False,True,True]),
                         wave([10.,10.,5.,4.], valid_mask=[True,True,False,True]))
        np.testing.assert_array_equal(result.signal,[2.,np.nan,np.nan,-1.])
        np.testing.assert_array_equal(result.valid_mask,[True,False,False,True])
        with self.assertRaises(ValueError):
            delta_f(signal,wave([10.,10.,0.],1.))

    def test_real_registered_graph_atomic_restore(self):
        manager = ProjectManager()
        board = manager._board()
        graph = board.graph
        spec = TypeRegistry().register_wave()
        t = np.arange(3001)/10
        baseline = 5+2*np.exp(-t/5)+np.exp(-t/60)
        ref = 1+np.sin(t)*.2
        sig = 3+2*ref+np.random.default_rng(42).normal(0,.01,t.size)
        sig[::30] += 1.
        sources = [board.import_object(dumps_object(spec,wave(v)),0,i*150)["created"]
                   for i,v in enumerate((sig,ref,baseline))]
        prefix = "scientificflow.photometry."
        tukey = board.place(prefix+"fit_reference_tukey", 200,0)
        huber = board.place(prefix+"fit_reference_huber", 200,150)
        bleach = board.place(prefix+"fit_double_bleaching", 200,300)
        delta = board.place(prefix+"delta_f",400,0)
        ratio = board.place(prefix+"delta_f_over_f",400,150)
        for fit in (tukey,huber):
            board.connect(sources[0],"result",fit,"signal")
            board.connect(sources[1],"result",fit,"reference")
        board.connect(sources[2],"result",bleach,"wave")
        for target in (delta,ratio):
            board.connect(sources[0],"result",target,"signal")
            board.connect(tukey,"fitted",target,"baseline")
        report=graph.run_all()
        self.assertEqual(report.outcome,"completed",report.error)
        expected=graph.last_result(tukey)
        standalone=loads_object(graph.export_result(tukey,"fitted"))[1]
        np.testing.assert_array_equal(standalone.signal,expected["fitted"].signal)
        np.testing.assert_allclose(graph.last_result(ratio)["result"].signal,
            delta_f_over_f(wave(sig), standalone).signal)
        manager.open_project(manager.export_project())
        graph=manager._board().graph
        self.assertEqual(graph.run_all().executed,())
        graph.set_parameter(tukey,"tuning",0.)
        self.assertEqual(graph.run_node(tukey).outcome,"failed")
        current=graph.last_result(tukey)
        for port in ("slope","intercept","converged"):
            self.assertEqual(current[port],expected[port])
        np.testing.assert_array_equal(current["weights"],expected["weights"])
        np.testing.assert_array_equal(current["fitted"].signal,expected["fitted"].signal)
