"""Session 18: explicit event, PETH, persistence and numerical regressions."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from scientificflow.events import EventSeries
from scientificflow.object_system import Group, TypeRegistry
from scientificflow.peth import MeanSEM, PeriEventTrials, heatmap_payload, mean_sem_payload
from scientificflow.photometry_events import (
    align_events, baseline_trials, extract_ttl, individual_peth, peth_heatmap,
)
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import ObjectFormatError, dumps_object, loads_object, preview_value
from scientificflow.wave import Wave


def wave(values, fs=1.0, start=0.0, **labels):
    return Wave.uniform(np.asarray(values, dtype=np.float64), fs, start, **labels)


class PhotometryEventTests(unittest.TestCase):
    def test_ttl_edges_hysteresis_and_recording_start(self):
        raw = wave([0, 0, 1, 1, 0, 0, 1, 0], 2., 10., subject_id="M01")
        np.testing.assert_array_equal(extract_ttl(raw).time, [11., 13.])
        falling = extract_ttl(raw, edge="falling", name="end")
        np.testing.assert_array_equal(falling.time, [12., 13.5])
        self.assertEqual(falling.subject_id, "M01")
        self.assertEqual(falling.name, "end")
        high = wave([1, 1, 0, 1], 1., 100.)
        np.testing.assert_array_equal(extract_ttl(high).time, [103.])
        np.testing.assert_array_equal(extract_ttl(high, include_initial_high=True).time, [100., 103.])
        noisy = wave([0., .45, .51, .48, .65, .55, .45, .35, .45, .65], start=100.)
        np.testing.assert_array_equal(extract_ttl(noisy, hysteresis=.2).time, [104.,109.])
        np.testing.assert_array_equal(extract_ttl(noisy, hysteresis=.2,edge="falling").time, [107.])
        # State must cross the internal block boundary without double-counting.
        big = np.zeros(128*1024+3)
        big[128*1024-1:128*1024+2] = 1
        np.testing.assert_array_equal(extract_ttl(wave(big)).time, [128*1024-1])
        self.assertEqual(extract_ttl(wave([0,0,0])).time.size, 0)
        for options in ({"threshold":np.inf},{"hysteresis":-1.},{"edge":"both"}):
            with self.assertRaises(ValueError):
                extract_ttl(raw,**options)

    def test_nearest_sample_ties_and_absolute_time_origin(self):
        signal = wave(np.arange(8), 2.,10.,unit="z-score",subject_id="M01",channel="470nm")
        events = EventSeries([10.,10.75,11.,12.25,13.5,14.],name="reward",subject_id="M01")
        aligned, excluded = align_events(signal,events,.5,.5)
        np.testing.assert_array_equal(aligned.time,[-.5,0,.5])
        np.testing.assert_array_equal(aligned.events,[10.75,11.,12.25])
        np.testing.assert_array_equal(aligned.center_times,[10.5,11.,12.])
        np.testing.assert_array_equal(aligned.trials,[[0.,1.,2.],[1.,2.,3.],[3.,4.,5.]])
        np.testing.assert_array_equal(excluded.time,[10.,13.5,14.])
        self.assertEqual(aligned.subject_id,"M01")
        self.assertEqual(aligned.event_name,"reward")
        self.assertEqual(aligned.channel,"470nm")
        # A half-sample duration rounds upward; event ties choose the earlier sample.
        rounded,_ = align_events(signal,events,.25,.25)
        np.testing.assert_array_equal(rounded.time,aligned.time)
        spaced, rejected = align_events(signal,events,.5,.5,min_interval_s=.5)
        np.testing.assert_array_equal(spaced.events,[10.75,12.25])
        np.testing.assert_array_equal(rejected.time,[10.,11.,13.5,14.])

    def test_spacing_duplicates_and_sample_error(self):
        signal = wave(np.arange(20), 10.)
        events = EventSeries([.1,.2,.2,.3,.4001,.9])
        all_trials,_ = align_events(signal,events,0.,0.)
        self.assertEqual(all_trials.events.size,6)
        chosen, excluded = align_events(signal,events,0.,0.,min_interval_s=.1)
        np.testing.assert_allclose(chosen.events,[.1,.2,.3,.4001,.9])
        np.testing.assert_array_equal(excluded.time,[.2])
        self.assertLessEqual(float(np.max(np.abs(chosen.center_times-chosen.events))),.05)
        for kwargs in ({"before_s":-1},{"after_s":np.nan},{"min_interval_s":-1},{"boundary_policy":"wrap"}):
            with self.assertRaises(ValueError):
                align_events(signal,events,**kwargs)
        with self.assertRaisesRegex(ValueError,"subject IDs"):
            align_events(wave([1,2,3],subject_id="A"),EventSeries([1.],subject_id="B"))

    def test_padded_missing_samples_counts_and_sample_sem(self):
        signal = wave([0,1,2,3,4],start=10.)
        events = EventSeries([10.,12.,14.])
        aligned, excluded = align_events(signal,events,1.,1.,boundary_policy="pad")
        np.testing.assert_array_equal(aligned.trials,[[np.nan,0,1],[1,2,3],[3,4,np.nan]])
        self.assertEqual(excluded.time.size,0)
        peth = individual_peth(aligned)
        np.testing.assert_array_equal(peth.mean,[2.,2.,2.])
        np.testing.assert_array_equal(peth.n,[2,3,2])
        np.testing.assert_allclose(peth.sem,[1.,2/np.sqrt(3),1.])
        self.assertEqual(peth.level,"individual")
        self.assertEqual(peth.trial_count,3)

        # Half-open [-1,0); trial 1 has no baseline and must be excluded.
        corrected, rejected = baseline_trials(aligned,-1.,0.)
        np.testing.assert_array_equal(rejected.time,[10.])
        np.testing.assert_array_equal(corrected.events,[12.,14.])
        np.testing.assert_array_equal(corrected.trials,[[0.,1.,2.],[0.,1.,np.nan]])
        self.assertTrue(corrected.baseline_corrected)
        result = individual_peth(corrected)
        np.testing.assert_array_equal(result.mean,[0.,1.,2.])
        np.testing.assert_array_equal(result.n,[2,2,1])
        np.testing.assert_array_equal(result.sem,[0.,0.,np.nan])
        self.assertTrue(result.baseline_corrected)
        with self.assertRaisesRegex(ValueError,"already baseline"):
            baseline_trials(corrected,-1.,0.)
        for start,end in ((-2,0),(-1,-1),(-.7,-.5),(0,2)):
            with self.assertRaises(ValueError):
                baseline_trials(aligned,start,end)

    def test_empty_and_single_trial_have_undefined_sem(self):
        signal = wave([5,6,7])
        single,_ = align_events(signal,EventSeries([0.]),1.,1.,boundary_policy="pad")
        value = individual_peth(single)
        np.testing.assert_array_equal(value.mean,[np.nan,5,6])
        np.testing.assert_array_equal(value.n,[0,1,1])
        self.assertTrue(np.isnan(value.sem).all())
        empty,_ = align_events(signal,EventSeries([]),1.,1.)
        result = individual_peth(empty)
        self.assertEqual(empty.trials.shape,(0,3))
        self.assertEqual(result.trial_count,0)
        np.testing.assert_array_equal(result.n,[0,0,0])
        self.assertTrue(np.isnan(result.mean).all())
        self.assertTrue(np.isnan(result.sem).all())
        self.assertIsNone(heatmap_payload(empty)["limits"])
        self.assertEqual(mean_sem_payload(result)["points"][0],[-1.,None,None,0])

    def test_baseline_different_trials_and_independent_guppy_formula(self):
        t = np.arange(200)/10.
        signal = wave(3+t*.1+np.sin(t),10.,start=40.)
        events = EventSeries([44.,49.,54.])
        aligned,_ = align_events(signal,events,2.,2.)
        corrected,_ = baseline_trials(aligned,-1.5,-.5)
        offsets = np.arange(-20,21)
        reference = np.stack([signal.signal[center+offsets] for center in (40,90,140)])
        mask = (offsets/10>=-1.5)&(offsets/10<-.5)
        reference -= np.mean(reference[:,mask],axis=1)[:,None]
        np.testing.assert_allclose(corrected.trials,reference,atol=1e-12)
        stats = individual_peth(corrected)
        np.testing.assert_allclose(stats.mean,reference.mean(axis=0),atol=1e-12)
        np.testing.assert_allclose(stats.sem,reference.std(axis=0,ddof=1)/np.sqrt(3),atol=1e-12)
        self.assertFalse(np.array_equal(aligned.trials,corrected.trials))
        self.assertFalse(corrected.trials.flags.writeable)

    def test_standard_codec_and_group_preserve_complete_data(self):
        aligned,_ = align_events(wave([0,1,2,3],unit="%",subject_id="M01"),
                                 EventSeries([0.,2.],name="reward"),1.,1.,boundary_policy="pad")
        stats = individual_peth(aligned)
        types = TypeRegistry()
        spec_trials,spec_mean=types.register_peth()
        for spec,value in ((spec_trials,aligned),(spec_mean,stats)):
            restored_spec, restored = loads_object(dumps_object(spec,value))
            self.assertEqual(restored_spec,spec)
            self.assertEqual(restored_spec.fingerprint(restored),spec.fingerprint(value))
            self.assertEqual(restored.subject_id,"M01")
            self.assertEqual(restored.unit,"%")
            detached = spec.snapshot(restored)
            arr = detached.trials if spec == spec_trials else detached.mean
            arr.setflags(write=True)
            arr.flat[-1] = 123.
            self.assertNotEqual(spec.fingerprint(detached),spec.fingerprint(restored))
        group_spec = types.resolve(Group[MeanSEM])
        _, restored = loads_object(dumps_object(group_spec,Group("mean_sem",(stats,))))
        np.testing.assert_array_equal(restored.members[0].n,stats.n)
        np.testing.assert_array_equal(restored.members[0].sem,stats.sem)
        heat=preview_value(spec_trials,aligned)
        self.assertEqual(heat["renderer"],"photometry.heatmap")
        self.assertIsNone(heat["data"]["matrix"][0][0])
        self.assertEqual(preview_value(spec_mean,stats)["renderer"],"photometry.mean_sem")

    def test_invalid_data_only_objects_are_rejected(self):
        with self.assertRaises(ValueError):
            PeriEventTrials([-1.,0.,1.],[[0.,np.nan,1.]],[3.],[3.],1.)
        with self.assertRaises(ValueError):
            PeriEventTrials([-1.,0.,1.],[[0.,1.,np.inf]],[3.],[3.],1.)
        with self.assertRaises(ValueError):
            MeanSEM([0.],[1.],[0.],[1],1.,1)
        with self.assertRaises(ValueError):
            MeanSEM([0.],[np.nan],[0.],[2],1.,2)
        spec = TypeRegistry().register_peth()[1]
        data = dumps_object(spec,MeanSEM([0.],[1.],[np.nan],[1],1.,1))
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as old,zipfile.ZipFile(output,"w") as new:
            manifest = json.loads(old.read("object.json"))
            manifest["data"]["trial_count"] = 0
            new.writestr("object.json",json.dumps(manifest))
            for filename in old.namelist():
                if filename != "object.json":
                    new.writestr(filename,old.read(filename))
        with self.assertRaises(ObjectFormatError):
            loads_object(output.getvalue())

    def test_large_heatmap_only_transfers_bounded_cells(self):
        rows,cols = 300,4500  # > 8 MiB, enough to use the existing disk mapping.
        time = np.arange(-2250,2250)/100.
        matrix = np.arange(rows*cols,dtype=np.float64).reshape(rows,cols)
        events = np.arange(rows,dtype=np.float64)
        aligned = PeriEventTrials(time,matrix,events,events,100.)
        payload = heatmap_payload(aligned)
        self.assertTrue(payload["sampled"])
        self.assertEqual(payload["shape"],[rows,cols])
        self.assertEqual(len(payload["matrix"]),64)
        self.assertEqual(len(payload["matrix"][0]),128)
        self.assertIn(0.,payload["time"])
        self.assertEqual(payload["matrix"][0][0],0.)
        self.assertEqual(payload["matrix"][-1][-1],float(matrix[-1,-1]))
        display = peth_heatmap(aligned)
        self.assertLess(len(json.dumps(display.data)),512*1024)
        stats = individual_peth(aligned)
        np.testing.assert_allclose(stats.mean,matrix.mean(axis=0))
        np.testing.assert_allclose(stats.sem,matrix.std(axis=0,ddof=1)/np.sqrt(rows))
        preview=mean_sem_payload(stats)["points"]
        self.assertEqual(len(preview),256)
        self.assertIn(0.,[p[0] for p in preview])

    def test_all_event_nodes_graph_and_atomic_restore(self):
        manager=ProjectManager()
        board=manager._board()
        graph=board.graph
        spec=TypeRegistry().register_wave()
        time=np.arange(101)/10.
        ttl=np.zeros(time.size)
        ttl[20:23]=ttl[50:54]=ttl[80:84]=1.
        signal=3+time*.5+np.sin(time)
        sources=[board.import_object(dumps_object(spec,wave(a,10.,subject_id="M01")),0,i*300)["created"]
                 for i,a in enumerate((ttl,signal))]
        prefix="scientificflow.photometry."
        ids=set()
        def add(kind, **inputs):
            identifier=prefix+kind
            ids.add(identifier)
            target=board.place(identifier,100,100)
            for name,(source,port) in inputs.items(): board.connect(source,port,target,name)
            return target
        extracted=add("extract_ttl",wave=(sources[0],"result"))
        aligned=add("align_events",wave=(sources[1],"result"),events=(extracted,"result"))
        graph.set_parameter(aligned,"before_s",1.)
        graph.set_parameter(aligned,"after_s",1.)
        correction=add("baseline_trials",trials=(aligned,"trials"))
        graph.set_parameter(correction,"start_s",-.5)
        peth=add("individual_peth",trials=(correction,"trials"))
        heat=add("peth_heatmap",trials=(correction,"trials"))
        from scientificflow.function_library import library
        self.assertEqual(ids,{d.id for d in library.definitions if d.category=="Photometry/Events"})
        self.assertIsNone(graph.last_result(peth))
        report=graph.run_all()
        self.assertEqual(report.outcome,"completed",report.error)
        value=graph.last_result(peth)["result"]
        self.assertEqual(value.trial_count,3)
        self.assertEqual(graph.last_result(heat)["result"].renderer,"photometry.heatmap")
        _, restored=loads_object(graph.export_result(peth,"result"))
        np.testing.assert_array_equal(restored.mean,value.mean)
        manager.open_project(manager.export_project())
        graph=manager._board().graph
        self.assertEqual(graph.run_all().executed,())
        graph.set_parameter(correction,"start_s",-100.)
        self.assertEqual(graph.run_node(correction).outcome,"failed")
        np.testing.assert_array_equal(graph.last_result(peth)["result"].mean,value.mean)
        self.assertEqual(graph.last_result(correction)["trials"].trials.shape,(3,21))

    def test_standard_mean_sem_passes_through_external_python(self):
        manager=ProjectManager()
        board=manager._board()
        graph=board.graph
        stats=individual_peth(align_events(wave([1.,2.,3.]),EventSeries([1.]),1.,1.)[0])
        spec=TypeRegistry().register_peth()[1]
        source=board.import_object(dumps_object(spec,stats),0,0)["created"]
        with tempfile.TemporaryDirectory() as folder:
            script=Path(folder)/"peth_stats.py"
            script.write_text("from scientificflow.peth import MeanSEM\n"
                              "from scientificflow.function_library import node\n"
                              "@node(id='test.peth.identity')\n"
                              "def identity(peth: MeanSEM) -> MeanSEM:\n"
                              "    return peth\n",encoding="utf8")
            manager.load_python(script,board.id,manager.catalog()["id"])
            target=board.place("test.peth.identity",300,0)
            board.connect(source,"result",target,"peth")
            report=graph.run_all()
            self.assertEqual(report.outcome,"completed",report.error)
            np.testing.assert_array_equal(graph.last_result(target)["result"].sem,[np.nan]*3)
