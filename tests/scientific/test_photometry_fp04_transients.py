import unittest

import numpy as np
from scipy.signal import peak_prominences

from scientificflow.object_system import TypeRegistry
from scientificflow.photometry_transients import (INDEX,TIME,SIGN,BASE,VALUE,START,STOP,COMPLETE,SPLIT,PROM,
    detect_mad,detect_prominence,detect_sd,transient_frequency,transient_morphology,transient_intervals)
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object,loads_object
from scientificflow.wave import Wave


def wave(values,rate=1.,start=0.,mask=None):
    return Wave.uniform(values,rate,start,unit="z-score",subject_id="M01",valid_mask=mask)


class TransientTests(unittest.TestCase):
    def test_two_pass_mad_independent_and_chunk_boundary(self):
        rng=np.random.default_rng(42)
        data=rng.normal(0,1,100)
        data[[19,21,40,65,81]] += 12
        source=wave(data)
        table,events,excluded,first,second,_=detect_mad(source,20.,2.,3.,min_distance_s=0.)
        expected=[]
        for start in range(0,len(data),20):
            x=data[start:start+20]
            m=np.median(x); d=np.median(abs(x-m))
            t1=m+2*d
            kept=x[x<=t1]
            m2=np.median(kept); d2=np.median(abs(kept-m2))
            t2=m2+3*d2
            np.testing.assert_array_equal(first[start:start+20,0],t1)
            np.testing.assert_array_equal(second[start:start+20,0],t2)
            for i in range(max(1,start),min(len(data)-1,start+20)):
                if data[i]>t2 and data[i]>data[i-1] and data[i]>data[i+1]:
                    expected.append(i)
                    self.assertEqual(table[table[:,INDEX]==i,BASE][0],m2)
        np.testing.assert_array_equal(table[:,INDEX],expected)
        np.testing.assert_array_equal(table[:,TIME],events.time)
        self.assertIn(19,expected)
        self.assertIn(40,expected)
        self.assertFalse(excluded[:,0].any())
        overlap=detect_mad(source,20.,2.,3.,step_s=5.,min_distance_s=0.)[0]
        self.assertEqual(len(np.unique(overlap[:,INDEX])),len(overlap))
        empty,_,bad,_,_,_=detect_mad(wave(np.ones(30)),15.)
        self.assertEqual(empty.shape[0],0)
        self.assertTrue(bad.all())

    def test_prominence_plateau_ties_and_bidirectional(self):
        data=wave([0,3,1,2,0])
        peaks,_,_,_=detect_prominence(data,1.)
        np.testing.assert_array_equal(peaks[:,INDEX],[1,3])
        np.testing.assert_array_equal(peaks[:,PROM],[3,1])
        np.testing.assert_array_equal(peaks[:,SPLIT],[1,1])
        self.assertEqual(peaks[0,STOP],peaks[1,START])
        np.testing.assert_array_equal(detect_prominence(data,2.)[0][:,INDEX],[1])
        np.testing.assert_array_equal(detect_prominence(wave([0,2,2,0]),1.)[0][:,INDEX],[1])
        np.testing.assert_array_equal(detect_prominence(wave([0,3,0,3,0]),1.,min_distance_s=3.)[0][:,INDEX],[1])
        raw=wave([0,3,0,-4,0])
        both,events,mask,_=detect_prominence(raw,1.,direction="both",min_distance_s=10.)
        np.testing.assert_array_equal(both[:,SIGN],[1,-1])
        np.testing.assert_array_equal(events.time,[1.,3.])
        np.testing.assert_array_equal(transient_morphology(raw,both)[0],[3,-4])
        self.assertEqual(transient_frequency(raw,both,mask,"both")[:2],(24.,2))
        neg=detect_prominence(wave([0,-3,0]),1.,direction="negative")[0]
        self.assertEqual(neg[0,VALUE]-neg[0,BASE],-3.)

    def test_sd_threshold_strict_and_inverted(self):
        values=np.array([-1.,1.,-1.,1.,0.,3.,0.,3.1,0.])
        raw=wave(values)
        positive,_,_,threshold,_=detect_sd(raw,0.,3.,3.)
        np.testing.assert_array_equal(positive[:,INDEX],[7])
        np.testing.assert_array_equal(threshold[:,0],3.)
        negative=detect_sd(wave(-values),0.,3.,3.,direction="negative")[0]
        np.testing.assert_array_equal(negative[:,TIME],positive[:,TIME])
        np.testing.assert_array_equal(negative[:,VALUE],-positive[:,VALUE])
        with self.assertRaises(ValueError):
            detect_sd(wave([0,0,0,1,0]),0.,2.)

    def test_known_long_record_detection_precision(self):
        rate = 50.
        time = np.arange(30000)/rate
        rng = np.random.default_rng(42)
        values = .025*np.sin(2*np.pi*time/90)+rng.normal(0,.018,time.size)
        centers = np.arange(20,600,50)*50
        for i, center in enumerate(centers):
            width = (10,25,50)[i%3]
            values += (1 if i%2==0 else -1)*5*np.maximum(0,1-np.abs(np.arange(len(time))-center)/width)
        raw = wave(values,rate=rate)
        for detector, kwargs in (
            (detect_mad, {"second_multiplier":8.}),
            (detect_prominence, {"min_prominence":2.}),
            (detect_sd, {"baseline_start_s":0., "baseline_end_s":8., "k":8.}),
        ):
            peaks = detector(raw,direction="both",**kwargs)[0]
            hits = sum(np.any((abs(peaks[:,INDEX]-center)<=2)
                              & (peaks[:,SIGN]==(1 if i%2==0 else -1))) for i,center in enumerate(centers))
            self.assertGreaterEqual(hits/len(centers),.95)
            self.assertGreaterEqual(hits/max(1,len(peaks)),.95)

    def test_shape_triangle_and_decay_tau(self):
        t=np.arange(21)/10.
        triangle=3.*(1-np.abs(t-1.))
        raw=wave(-triangle,10.)
        peaks=detect_prominence(raw,1.,direction="negative")[0]
        a,p,width,rise,fall,tau,rmse,auc,duration,_=transient_morphology(raw,peaks)
        np.testing.assert_allclose([a[0],p[0],width[0],rise[0],fall[0],auc[0],duration[0]],
                                   [-3.,3.,1.,.8,.8,-3.,2.],atol=1e-12)
        t=np.arange(61)/20.
        exp=np.r_[np.linspace(0.,1.,21),np.exp(-2*t[1:])]
        raw=wave(exp,20.)
        peaks=detect_prominence(raw,.5,boundary_level=float(np.exp(-6)))[0]
        result=transient_morphology(raw,peaks)
        self.assertAlmostEqual(result[5][0],.5,places=6)
        self.assertLess(result[6][0],1e-8)
        self.assertTrue(peaks[0,COMPLETE])
        raw=wave([0,1,3,2,1])
        peaks=detect_prominence(raw,1.)[0]
        result=transient_morphology(raw,peaks)
        self.assertFalse(peaks[0,COMPLETE])
        self.assertEqual(result[0][0],3.)
        self.assertTrue(all(np.isnan(values[0]) for values in result[2:9]))

    def test_frequency_intervals_and_gaps(self):
        values=np.zeros(120)
        values[[10,20,30]]=3
        mask=np.arange(120)<60
        raw=wave(values,mask=mask)
        peaks,_,excluded,_=detect_prominence(raw,1.)
        self.assertEqual(transient_frequency(raw,peaks,excluded),(3.,3,60.))
        np.testing.assert_array_equal(transient_intervals(raw,peaks),[np.nan,10.,10.])
        gap=wave([0,3,0,0,0,4,0],mask=[True,True,True,False,True,True,True])
        peaks,_,excluded,_=detect_prominence(gap,1.)
        np.testing.assert_array_equal(transient_intervals(gap,peaks),[np.nan,np.nan])
        np.testing.assert_array_equal(peaks[:,INDEX],[1,5])
        self.assertEqual(transient_frequency(gap,peaks,excluded),(20.,2,6.))
        flat=wave(np.zeros(20))
        empty,events,excluded,_=detect_prominence(flat,1.)
        self.assertEqual(len(events.time),0)
        self.assertEqual(transient_frequency(flat,empty,excluded),(0.,0,20.))
        spec=TypeRegistry().register_numpy()
        np.testing.assert_array_equal(loads_object(dumps_object(spec,empty))[1],empty)
        with self.assertRaises(ValueError):
            transient_morphology(wave([0,3,0,0,0,4,0],start=2.),peaks)
        with self.assertRaises(ValueError):
            transient_frequency(gap,peaks,np.ones((7,2),dtype=bool))

    def test_registered_graph_and_restore(self):
        prefix="scientificflow.photometry."
        manager=ProjectManager(); board=manager._board(); graph=board.graph
        rng=np.random.default_rng(42)
        values=rng.normal(0,.1,600)
        for center in (60,160,250,400):
            values += 4*np.exp(-((np.arange(600)-center)/4.)**2)
        source=board.import_object(dumps_object(TypeRegistry().register_wave(),wave(values,10.)),0,0)["created"]
        nodes={}
        for j,kind in enumerate(("detect_mad","detect_prominence","detect_sd")):
            node=board.place(prefix+kind,300,j*300); nodes[kind]=node
            board.connect(source,"result",node,"wave")
        graph.set_parameter(nodes["detect_prominence"],"min_prominence",1.)
        mad=nodes["detect_mad"]
        morphology=board.place(prefix+"transient_morphology",700,0)
        frequency=board.place(prefix+"transient_frequency",700,300)
        intervals=board.place(prefix+"transient_intervals",700,600)
        for target in (morphology,frequency,intervals):
            board.connect(source,"result",target,"wave")
            board.connect(mad,"peaks",target,"peaks")
        board.connect(mad,"excluded",frequency,"excluded")
        align=board.place(prefix+"align_events",1000,0)
        board.connect(source,"result",align,"wave")
        board.connect(mad,"events",align,"events")
        graph.set_parameter(align,"before_s",1.)
        graph.set_parameter(align,"after_s",1.)
        report=graph.run_all()
        self.assertEqual(report.outcome,"completed",report.error)
        old=graph.last_result(mad)
        rows=old["peaks"]
        self.assertEqual(graph.last_result(morphology)["amplitude"].size,len(rows))
        np.testing.assert_array_equal(loads_object(graph.export_result(mad,"peaks"))[1],rows)
        manager.open_project(manager.export_project())
        graph=manager._board().graph
        self.assertEqual(graph.run_all().executed,())
        graph.set_parameter(mad,"window_s",0.)
        self.assertEqual(graph.run_node(mad).outcome,"failed")
        np.testing.assert_array_equal(graph.last_result(mad)["peaks"],rows)
        np.testing.assert_array_equal(graph.last_result(mad)["events"].time,old["events"].time)
        np.testing.assert_array_equal(graph.last_result(mad)["excluded"],old["excluded"])
