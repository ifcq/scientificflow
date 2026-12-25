import unittest

import numpy as np

from scientificflow.object_system import TypeRegistry
from scientificflow.peth import PeriEventTrials
from scientificflow.photometry_events import individual_peth
from scientificflow.photometry_normalization import (median_baseline, percentile_baseline,
    rolling_mad_zscore, rolling_zscore, trial_zscore)
from scientificflow.photometry_processing import delta_f_over_f
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object
from scientificflow.wave import Wave


def wave(values, rate=1., start=10., mask=None):
    return Wave.uniform(values, rate, start, unit="mV", subject_id="M01", channel="470",
                        valid_mask=mask)


class NormalizationTests(unittest.TestCase):
    def test_rolling_z_and_mad_exact(self):
        source = wave([1., 2., 3.])
        z, mean, sd = rolling_zscore(source, 3.)
        np.testing.assert_array_equal(z.signal, [np.nan, 0., np.nan])
        np.testing.assert_array_equal(mean.signal, [np.nan, 2., np.nan])
        self.assertAlmostEqual(sd.signal[1], np.sqrt(2/3))
        self.assertEqual(z.unit, "z-score")
        self.assertEqual(mean.unit, "mV")
        original = wave([1., 2., 4., 3., 100.])
        z, median, mad = rolling_mad_zscore(original, 4.)  # tie rounds to 5
        np.testing.assert_array_equal(median.signal, [np.nan, np.nan, 3, np.nan, np.nan])
        self.assertAlmostEqual(z.signal[2], .6745)
        self.assertEqual(mad.signal[2], 1.)
        np.testing.assert_array_equal(z.time, original.time)
        np.testing.assert_array_equal(original.signal, [1., 2., 4., 3., 100.])
        for func in (rolling_zscore, rolling_mad_zscore):
            z, center, spread = func(wave([7.]*5), 3.)
            np.testing.assert_array_equal(z.valid_mask, [False]*5)
            np.testing.assert_array_equal(center.signal, [np.nan, 7., 7., 7., np.nan])
            np.testing.assert_array_equal(spread.signal, [np.nan, 0., 0., 0., np.nan])

    def test_rank_filter_against_numpy_linear_quantile(self):
        rng = np.random.default_rng(42)
        values = rng.integers(-10, 10, 301).astype(float)
        source = wave(values, 10.)
        for width in (1, 3, 9, 51, 301):
            windows = np.lib.stride_tricks.sliding_window_view(values, width)
            half = width//2
            for p in (0., 3.7, 10., 50., 92.3, 100.):
                b = percentile_baseline(source, width/10., p)
                np.testing.assert_allclose(b.signal[half:half+len(windows)],
                                           np.percentile(windows,p,axis=1,method="linear"), atol=1e-12)
                if half:
                    self.assertTrue(np.isnan(b.signal[:half]).all())
                    self.assertTrue(np.isnan(b.signal[-half:]).all())
            np.testing.assert_array_equal(median_baseline(source,width/10.).signal,
                                          percentile_baseline(source,width/10.,50.).signal)
        b = percentile_baseline(wave(np.arange(11)),11.,10.)
        self.assertEqual(b.signal[5], 1.)
        self.assertEqual(median_baseline(wave([1,1,99,1,1]), 5.).signal[2], 1.)

    def test_bounded_windows_against_independent_reference(self):
        rng = np.random.default_rng(123)
        values = 1e9 + rng.normal(0,.2,12000)
        source = wave(values,10.)
        width = 301   # crosses the internal 1M-equivalent window block boundary
        half = width//2
        ordinary = rolling_zscore(source,width/10.)
        robust = rolling_mad_zscore(source,width/10.)
        for i in (half,half+4000,half+8000,len(values)-half-1):
            section = values[i-half:i+half+1]
            local = section-section[0]
            self.assertAlmostEqual(ordinary[0].signal[i],(local[half]-local.mean())/local.std(),places=12)
            m = np.median(section)
            d = np.median(abs(section-m))
            self.assertAlmostEqual(robust[0].signal[i],.6745*(values[i]-m)/d,places=12)
        for f in (rolling_zscore,rolling_mad_zscore,median_baseline,percentile_baseline):
            with self.assertRaisesRegex(ValueError,"complete Wave"):
                f(wave([1,2,3,4,5],mask=[True,True,False,True,True]),3.)
            for window in (-1.,0.,6.):
                with self.assertRaises(ValueError):
                    f(wave([1,2,3,4,5]),window)
        with self.assertRaises(ValueError):
            percentile_baseline(wave([1,2,3]),3.,101.)

    def test_trial_reference_scaling_and_missing_rows(self):
        time = np.arange(-3,4,dtype=float)
        matrix = np.array([[1,2,3,4,5,6,7],
                           [12,14,16,18,20,22,24],
                           [3,3,3,5,6,7,8],
                           [1,2,np.nan,4,5,6,7],
                           [1,2,3,4,5,6,np.nan]],dtype=float)
        trials = PeriEventTrials(time,matrix,[10,20,30,40,50],[10,20,30,40,50],1.,
                                 unit="mV",name="Sensor",subject_id="M01")
        result, means, sd, indices = trial_zscore(trials,-3.,-1.)
        np.testing.assert_array_equal(indices,[0,1])
        np.testing.assert_array_equal(means,[2.,14.,np.nan,np.nan,np.nan])
        np.testing.assert_allclose(sd,[np.sqrt(2/3),2*np.sqrt(2/3),np.nan,np.nan,np.nan])
        np.testing.assert_allclose(result.trials[:, :3].mean(axis=1),0.)
        np.testing.assert_allclose(result.trials[:, :3].std(axis=1),1.)
        np.testing.assert_allclose(result.trials[0],result.trials[1])
        np.testing.assert_array_equal(result.events,[10.,20.])
        self.assertEqual(result.unit,"z-score")
        self.assertTrue(result.baseline_corrected)
        np.testing.assert_array_equal(trials.trials,matrix)
        with self.assertRaises(ValueError):
            trial_zscore(result,-3.,-1.)
        with self.assertRaises(ValueError):
            trial_zscore(trials,-2.,-1.)
        empty = PeriEventTrials(time,np.ones((1,7)),[10],[10],1.)
        self.assertEqual(trial_zscore(empty,-3.,-1.)[0].trials.shape,(0,7))

    def test_robust_dff_mask_and_floor(self):
        signal = wave([110.,110.,110.,110.,110.])
        baseline = wave([100.,100.,100.,100.,100.],mask=[False,True,True,True,False])
        result = delta_f_over_f(signal,baseline)
        np.testing.assert_array_equal(result.signal,[np.nan,10.,10.,10.,np.nan])
        np.testing.assert_array_equal(result.valid_mask,baseline.valid_mask)
        masked_signal = wave([110.,110.,110.,110.,110.],mask=[True,False,True,True,True])
        result = delta_f_over_f(masked_signal,baseline)
        np.testing.assert_array_equal(result.valid_mask,[False,False,True,True,False])
        with self.assertRaises(ValueError):
            delta_f_over_f(signal,baseline,min_baseline=100.)
        with self.assertRaises(ValueError):
            delta_f_over_f(signal,wave([1,1,0,1,1],mask=[False,True,True,True,False]))
        absent = wave([100.]*5,mask=[False]*5)
        self.assertFalse(delta_f_over_f(signal,absent).valid_mask.any())

    def test_registered_graph_save_restore_and_old_results(self):
        manager = ProjectManager()
        board = manager._board()
        spec = TypeRegistry().register_wave()
        source = wave(100+np.sin(np.arange(301)/10.)+.1*np.arange(301),rate=10.)
        original = board.import_object(dumps_object(spec,source),0,0)["created"]
        prefix = "scientificflow.photometry."
        nodes = {}
        for name in ("rolling_zscore","rolling_mad_zscore","median_baseline","percentile_baseline"):
            node = board.place(prefix+name,300,len(nodes)*200)
            board.connect(original,"result",node,"wave")
            board.graph.set_parameter(node,"window_s",3.)
            nodes[name] = node
        dff = board.place(prefix+"delta_f_over_f",650,0)
        board.connect(original,"result",dff,"signal")
        board.connect(nodes["percentile_baseline"],"result",dff,"baseline")
        tspec = TypeRegistry().register_peth()[0]
        relative = np.arange(-3,4,dtype=float)
        matrix = np.array([np.arange(7),10+2*np.arange(7)],dtype=float)
        trials = PeriEventTrials(relative,matrix,[10,20],[10,20],1.,unit="mV")
        source_trial = board.import_object(dumps_object(tspec,trials),0,900)["created"]
        z = board.place(prefix+"trial_zscore",300,900)
        board.connect(source_trial,"result",z,"trials")
        board.graph.set_parameter(z,"start_s",-3.)
        board.graph.set_parameter(z,"end_s",-1.)
        peth = board.place(prefix+"individual_peth",650,900)
        board.connect(z,"trials",peth,"trials")
        result = board.graph.run_all()
        self.assertEqual(result.outcome,"completed",result.error)
        curve = board.graph.last_result(peth)["result"]
        np.testing.assert_array_equal(curve.mean,individual_peth(trial_zscore(trials,-3.,-1.)[0]).mean)
        original_z = board.graph.last_result(nodes["rolling_zscore"])["zscore"]
        original_dff = board.graph.last_result(dff)["result"]
        restored = loads_object(board.graph.export_result(dff,"result"))[1]
        np.testing.assert_array_equal(restored.signal,original_dff.signal)
        manager.open_project(manager.export_project())
        graph = manager._board().graph
        self.assertEqual(graph.run_all().executed,())
        graph.set_parameter(nodes["rolling_zscore"],"window_s",100.)
        self.assertEqual(graph.run_node(nodes["rolling_zscore"]).outcome,"failed")
        np.testing.assert_array_equal(graph.last_result(nodes["rolling_zscore"])["zscore"].signal,original_z.signal)
