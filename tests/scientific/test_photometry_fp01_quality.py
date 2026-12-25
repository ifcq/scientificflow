import tempfile
import unittest
from pathlib import Path
import numpy as np

from scientificflow.object_system import Group
from scientificflow.peth import PeriEventTrials
from scientificflow.photometry_quality import (saturation, dropout, motion_candidates, combine_masks,
    repair_short_gaps, signal_noise, reference_r2, residual_diagnostics, bleaching_rate, reject_trials)
from scientificflow.project_manager import ProjectManager
from scientificflow.wave import Wave


class QualityTests(unittest.TestCase):
    def test_saturation_dropout_and_intervals(self):
        wave = Wave.uniform([0.,0.,1.,9.,9.,9.,2.,2.,2.,2.,np.nan,1.],2,
                            valid_mask=[True]*10+[False,True])
        mask, fraction = saturation(wave,0,9,3)
        np.testing.assert_array_equal(np.flatnonzero(mask),[3,4,5])
        self.assertEqual(fraction,.25)
        mask, intervals = dropout(wave,2.,0.)
        np.testing.assert_array_equal(np.flatnonzero(mask),[6,7,8,9,10])
        np.testing.assert_array_equal(intervals,[[3.,5.5]])
        mask, _ = dropout(wave,detect_flat=False)
        np.testing.assert_array_equal(np.flatnonzero(mask),[10])

    def test_motion_and_zero_mad(self):
        rng=np.random.default_rng(42)
        a=rng.normal(0,.01,200)
        b=rng.normal(0,.01,200)
        a[50:]+=5
        b[50:]+=5
        a[120:]+=5
        wave,reference=Wave.uniform(a,10),Wave.uniform(b,10)
        mask,x,y=motion_candidates(wave,reference,6.,.1,0.)
        np.testing.assert_array_equal(np.flatnonzero(mask),[50])
        self.assertGreater(x[120],6)
        self.assertLess(y[120],6)
        with self.assertRaisesRegex(ValueError,"MAD"):
            motion_candidates(Wave.uniform(np.ones(10),10),Wave.uniform(np.ones(10),10))

    def test_masks_and_repair(self):
        wave=Wave.uniform([1.,2.,3.,4.,5.,6.,7.],1)
        one=np.array([False,True,False,False,False,False,False])
        mask,seconds,masked=combine_masks(wave,Group("numpy.ndarray",(one,)),[1.,2.,4.,6.])
        self.assertEqual(seconds,4)
        np.testing.assert_array_equal(np.flatnonzero(mask),[1,4,5])
        result,repaired,remaining=repair_short_gaps(masked,mask,[1.,2.],1.)
        np.testing.assert_array_equal(result.signal,[1.,2.,3.,4.,np.nan,np.nan,7.])
        np.testing.assert_array_equal(np.flatnonzero(repaired),[1])
        np.testing.assert_array_equal(np.flatnonzero(remaining),[4,5])
        np.testing.assert_array_equal(wave.signal,np.arange(1,8))
        with self.assertRaises(ValueError):
            repair_short_gaps(wave,np.zeros(2,dtype=bool))

    def test_numeric_diagnostics(self):
        signal=Wave.uniform([2.,2.,2.,-1.,1.,-1.,1.],1)
        a,b=signal_noise(signal,0.,2.,3.,6.)
        self.assertAlmostEqual(a,2)
        self.assertAlmostEqual(b,6.020599913279624)
        wave=Wave.uniform([1.,2.,3.,4.],1)
        self.assertEqual(reference_r2(wave,wave),(1.,4))
        baseline=Wave.uniform([-1.,4.,1.,6.],1)
        e,bias,rmse,corr=residual_diagnostics(wave,baseline)
        np.testing.assert_array_equal(e.signal,[2.,-2.,2.,-2.])
        self.assertAlmostEqual(bias,0)
        self.assertAlmostEqual(rmse,2)
        self.assertAlmostEqual(corr,-1)
        rate,decay=bleaching_rate(Wave.uniform([100.,80.],1/120),0.,120.,[2.,4.])
        self.assertEqual(rate,10.)
        np.testing.assert_array_equal(decay,[.5,.25])

    def test_trial_rejection(self):
        matrix=np.ones((3,10))
        trials=PeriEventTrials(np.arange(-4,6,dtype=float),matrix,[10.,20.,30.],[10.,20.,30.],1.)
        mask=np.zeros(matrix.shape,dtype=bool)
        mask[0,0]=True
        mask[1,:2]=True
        mask[2,4]=True
        result,indices,reasons=reject_trials(trials,mask)
        self.assertEqual(reasons,["retained","bad fraction","center invalid"])
        np.testing.assert_array_equal(indices,[0])
        self.assertTrue(np.isnan(result.trials[0,0]))
        self.assertEqual(reject_trials(trials,np.ones_like(mask))[0].trials.shape,(0,10))

    def test_registered_dag_save_restore(self):
        prefix="scientificflow.photometry."
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"data.csv"
            path.write_text("timestamps,data\n0,1\n1,\n2,3\n3,4\n",encoding="utf8")
            manager=ProjectManager()
            board=manager._board()
            nodes=[board.place(prefix+name,i*200,0) for i,name in enumerate(
                ("file_reference","csv_to_masked_wave","dropout","repair_short_gaps"))]
            source,importer,detect,repair=nodes
            board.graph.set_parameter(source,"path",str(path))
            board.connect(source,"result",importer,"file")
            board.connect(importer,"result",detect,"wave")
            board.connect(importer,"result",repair,"wave")
            board.connect(detect,"mask",repair,"mask")
            board.graph.set_parameter(detect,"detect_flat",False)
            board.graph.set_parameter(repair,"allowed_intervals",[1.,2.])
            board.graph.set_parameter(repair,"max_gap_s",1.)
            self.assertEqual(board.graph.run_all().outcome,"completed")
            original=board.graph.last_result(repair)["wave"]
            np.testing.assert_array_equal(original.signal,[1.,2.,3.,4.])
            board.graph.set_parameter(repair,"allowed_intervals",[2.,1.])
            self.assertEqual(board.graph.run_node(repair).outcome,"failed")
            np.testing.assert_array_equal(board.graph.last_result(repair)["wave"].signal,original.signal)
            board.graph.set_parameter(repair,"allowed_intervals",[1.,2.])
            self.assertEqual(board.graph.run_node(repair).outcome,"completed")
            manager.open_project(manager.export_project())
            path.unlink()
            self.assertEqual(manager._board().graph.run_all().executed,())
            np.testing.assert_array_equal(manager._board().graph.last_result(repair)["wave"].signal,original.signal)
