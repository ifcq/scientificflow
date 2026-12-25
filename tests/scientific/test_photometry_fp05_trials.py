import unittest

import numpy as np
from scipy.integrate import trapezoid

from scientificflow.object_system import Group, TypeRegistry
from scientificflow.peth import PeriEventTrials
from scientificflow.photometry_events import individual_peth
from scientificflow.photometry_statistics import group_mean_sem, peth_window_metrics
from scientificflow.photometry_trials import (ResponseRecords, individual_signed_area,
    trial_auc, trial_peak, trial_signed_area)
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object


def trials(matrix, *, time=None, corrected=True, subject="M01", event="Reward", events=None):
    matrix = np.asarray(matrix, dtype=float)
    time = np.arange(-2, matrix.shape[1]-2, dtype=float) if time is None else np.asarray(time,dtype=float)
    events = np.arange(matrix.shape[0], dtype=float)*10+100 if events is None else events
    return PeriEventTrials(time,matrix,events,events,1/(time[1]-time[0]),
                           unit="z-score",name="Sensor",subject_id=subject,
                           event_name=event,baseline_corrected=corrected)


class TrialMetricTests(unittest.TestCase):
    def test_auc_interpolated_and_peak_earliest(self):
        source=trials([[0,0,2,2,2,2],[0,0,-4,4,-4,3]])
        auc,records,_=trial_auc(source,.25,1.75)
        self.assertEqual(auc[0],3.)
        subject,event,columns,units,rows=records
        self.assertEqual((subject,event),("M01","Reward"))
        self.assertEqual(columns,["trial_index","event_time_s","center_time_s","auc","valid"])
        self.assertEqual(units,["","s","s","z-score·s",""])
        np.testing.assert_array_equal(rows[:,:3],[[0,100,100],[1,110,110]])
        peak,at,_,_=trial_peak(source,0.,2.,peak_mode="absolute")
        np.testing.assert_array_equal(peak,[2.,-4.])
        np.testing.assert_array_equal(at,[0.,0.])
        peak,at,_,_=trial_peak(source,0.,2.,peak_mode="max")
        np.testing.assert_array_equal(peak,[2.,4.])
        np.testing.assert_array_equal(at,[0.,1.])
        peak,at,_,_=trial_peak(source,.25,1.75,peak_mode="min")
        np.testing.assert_array_equal(peak,[2.,-2.])
        np.testing.assert_array_equal(at,[.25,.25])
        np.testing.assert_array_equal(source.trials,[[0,0,2,2,2,2],[0,0,-4,4,-4,3]])

    def test_signed_area_exact_crossings(self):
        source=trials([[0,0,-1,1,0,0],[0,0,3,-1,2,0],[0,0,0,0,0,0]])
        pos,neg,_,_=trial_signed_area(source,0.,1.)
        np.testing.assert_allclose(pos,[.25,1.125,0.],atol=1e-15)
        np.testing.assert_allclose(neg,[-.25,-.125,0.],atol=1e-15)
        np.testing.assert_allclose(pos+neg,trial_auc(source,0.,1.)[0])
        # Interpolated non-grid bounds and multiple zero crossings.
        pos,neg,_,_=trial_signed_area(source,.25,2.5)
        for i,row in enumerate(source.trials):
            # Build a dense independent piecewise linear approximation.
            dense=np.linspace(.25,2.5,20001)
            y=np.interp(dense,source.time,row)
            self.assertAlmostEqual(pos[i],trapezoid(np.maximum(y,0),dense),places=7)
            self.assertAlmostEqual(neg[i],trapezoid(np.minimum(y,0),dense),places=7)
        np.testing.assert_allclose(pos+neg,trial_auc(source,.25,2.5)[0],atol=1e-12)

    def test_missing_preserves_keys_and_baseline(self):
        source=trials([[np.nan,2.,10.,12.,14.,16.],[1.,2.,10.,12.,np.nan,16.],
                       [2.,4.,10.,12.,14.,16.]], corrected=False, events=[100.,100.,110.])
        with self.assertRaisesRegex(ValueError,"baseline correction"):
            trial_auc(source,0.,1.5)
        values,records,_=trial_auc(source,0.,1.5,baseline_mode="subtract_mean",
                                   baseline_start_s=-2.,baseline_end_s=0.)
        np.testing.assert_array_equal(values[:2],[np.nan,np.nan])
        self.assertAlmostEqual(values[2],12.75)
        np.testing.assert_array_equal(records[-1][:,0],[0,1,2])
        np.testing.assert_array_equal(records[-1][:,1],[100.,100.,110.])
        np.testing.assert_array_equal(records[-1][:,-1],[0,0,1])
        # Bad samples outside interpolation support are irrelevant.
        direct,_,_=trial_auc(source,0.,1.,baseline_mode="as_is")
        np.testing.assert_array_equal(direct,[11.,11.,11.])
        for fn in (trial_peak,trial_signed_area):
            result=fn(source,0.,1.5,baseline_mode="subtract_mean")
            self.assertTrue(np.isnan(result[0][:2]).all())
            self.assertTrue(np.isnan(result[1][:2]).all())
        corrected=trials([[0,0,1,2,3,4]])
        with self.assertRaisesRegex(ValueError,"already been"):
            trial_auc(corrected,0.,2.,baseline_mode="subtract_mean")
        with self.assertRaises(ValueError):
            trial_peak(corrected,0.,2.,peak_mode="unknown")
        for interval in ((-4,1),(1,1),(1.,4.)):
            with self.assertRaises(ValueError):
                trial_auc(corrected,*interval)

    def test_trial_peak_vs_average_curve_and_individual_area(self):
        source=trials([[0,0,0,4,0,0],[0,0,0,0,4,0]])
        peaks,_,_,_=trial_peak(source,0.,3.)
        summary=individual_peth(source)
        self.assertEqual(peaks.mean(),4.)
        self.assertEqual(peth_window_metrics(summary,0.,3.)[1],2.)
        pos,neg,record,_=individual_signed_area(summary,0.,3.)
        self.assertEqual((pos,neg),(4.,0.))
        self.assertEqual(record[0],"M01")
        other=individual_peth(trials([[0,0,0,2,0,0]],subject="M02"))
        group=group_mean_sem(Group("mean_sem",(summary,other)))
        with self.assertRaisesRegex(ValueError,"individual"):
            individual_signed_area(group,0.,3.)
        opposite=trials([[0,0,1,1,1,1],[0,0,-1,-1,-1,-1]])
        plus,minus,_,_=trial_signed_area(opposite,0.,3.)
        np.testing.assert_array_equal(plus,[3.,0.])
        np.testing.assert_array_equal(minus,[0.,-3.])
        self.assertEqual(individual_signed_area(individual_peth(opposite),0.,3.)[:2],(0.,0.))

    def test_empty_and_independent_records_roundtrip(self):
        empty=trials(np.empty((0,6)))
        values,records,display=trial_auc(empty)
        self.assertEqual(values.shape,(0,))
        self.assertEqual(records[-1].shape,(0,5))
        self.assertEqual(display.data["count"],0)
        positive,negative,empty_curve,_=individual_signed_area(individual_peth(empty))
        self.assertTrue(np.isnan(positive) and np.isnan(negative))
        self.assertEqual(empty_curve[-1][0,-1],0.)
        source=trials([[0,0,1,np.nan,2,3]])
        values,records,_=trial_auc(source)
        self.assertTrue(np.isnan(values[0]))
        registry=TypeRegistry()
        registry.register_numpy()
        spec=registry.resolve(ResponseRecords)
        restored_type,restored=loads_object(dumps_object(spec,records))
        self.assertEqual(restored[:4],records[:4])
        np.testing.assert_array_equal(restored[-1],records[-1])
        self.assertFalse(restored[-1].flags.writeable)
        self.assertEqual(restored_type.fingerprint(restored),spec.fingerprint(records))
        group_type=registry.resolve(Group[ResponseRecords])
        restored_group_type,stored=loads_object(dumps_object(group_type,Group(spec.id,(records,))))
        self.assertEqual(restored_group_type.id,group_type.id)
        np.testing.assert_array_equal(stored.members[0][-1],records[-1])

    def test_registered_graph_restore_and_failure(self):
        manager=ProjectManager(); board=manager._board(); graph=board.graph
        spec=TypeRegistry().register_peth()[0]
        source=trials([[0,0,-1,1,3,4],[0,0,2,-3,1,0],[0,0,1,np.nan,1,1]])
        raw=board.import_object(dumps_object(spec,source),0,0)["created"]
        prefix="scientificflow.photometry."
        targets={}
        for i,kind in enumerate(("trial_auc","trial_peak","trial_signed_area","individual_peth")):
            node=board.place(prefix+kind,350,200*i)
            board.connect(raw,"result",node,"trials");targets[kind]=node
        curve=board.place(prefix+"individual_signed_area",700,500)
        board.connect(targets["individual_peth"],"result",curve,"summary")
        report=graph.run_all()
        self.assertEqual(report.outcome,"completed",report.error)
        auc=targets["trial_auc"]
        old=graph.last_result(auc)
        pos=graph.last_result(targets["trial_signed_area"])
        np.testing.assert_allclose(old["auc"],pos["positive_auc"]+pos["negative_auc"],equal_nan=True)
        _,restored=loads_object(graph.export_result(auc,"records"))
        np.testing.assert_array_equal(restored[-1],old["records"][-1])
        manager.open_project(manager.export_project())
        graph=manager._board().graph
        self.assertEqual(graph.run_all().executed,())
        graph.set_parameter(auc,"end_s",10.)
        self.assertEqual(graph.run_node(auc).outcome,"failed")
        np.testing.assert_array_equal(graph.last_result(auc)["auc"],old["auc"])
        np.testing.assert_array_equal(graph.last_result(auc)["records"][-1],old["records"][-1])
