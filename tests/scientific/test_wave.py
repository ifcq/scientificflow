"""Actual NumPy Wave, data-only object/project roundtrip and branch isolation."""
import io
import json
import unittest
import zipfile
import numpy as np

from scientificflow.function_library import FunctionLibrary, library
from scientificflow.graph_editor import BoardEditor
from scientificflow.object_system import Group, TypeRegistry
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object, preview_value, ObjectFormatError
from scientificflow.wave import Wave


class WaveTests(unittest.TestCase):
    def setUp(self):
        self.types=TypeRegistry()
        self.spec=self.types.register_wave()

    def test_time_rate_length_finite_validation(self):
        invalid = [
            ([1,2],[0],1), ([1,np.nan],[0,1],1), ([1,2],[0,0],1),
            ([1,2],[1,0],1), ([1,2,3],[0,1,2.1],1),
            ([1,2],[0,1],2), ([],[],1), ([[1,2]],[[0,1]],1),
            ([1+1j],[0],1), ([1],[0],0), ([1],[0],float("inf")),
            ([1],[0],True), ([1],[0],"1"),
        ]
        for signal,time,rate in invalid:
            with self.subTest(signal=str(signal),rate=rate),self.assertRaises(ValueError):
                Wave(signal,time,rate)
        wave=Wave.uniform(np.arange(4,dtype=np.int32),2,3,unit="mV")
        np.testing.assert_array_equal(wave.time,[3,3.5,4,4.5])
        self.assertEqual(wave.signal.dtype,np.int32)
        self.assertEqual(wave.time_unit,"s")
        single=Wave.uniform([5],1)
        self.assertEqual(single.signal.size,1)
        cut=wave.sliced(1,3)
        np.testing.assert_array_equal(cut.signal,[1,2])
        np.testing.assert_array_equal(cut.time,[3.5,4])
        self.assertEqual(cut.unit,"mV")
        with self.assertRaises(ValueError):
            wave.sliced(3,3)

    def test_wave_roundtrip_fingerprint_and_bounded_preview(self):
        signal=np.arange(1000,dtype=np.float32)
        wave=Wave.uniform(signal,20,-2,name="synthetic",unit="V",subject_id="A",channel="one")
        signal[0]=999
        self.assertEqual(wave.signal[0],0)
        blob=dumps_object(self.spec,wave)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertEqual(z.namelist(),["object.json","arrays/0.npy","arrays/1.npy"])
            manifest=json.loads(z.read("object.json"))
            self.assertEqual(set(manifest),{"format","version","type","data"})
            self.assertEqual(set(manifest["data"]),{"signal","time","sampling_rate","time_unit","unit","name","subject_id","channel"})
        spec,restored=loads_object(blob)
        self.assertEqual(spec,self.spec)
        self.assertFalse(restored.signal.flags.writeable)
        self.assertFalse(restored.time.flags.writeable)
        self.assertEqual(spec.fingerprint(restored),self.spec.fingerprint(wave))
        points=preview_value(spec,restored)
        self.assertEqual(points["kind"],"wave")
        self.assertEqual(points["samples"],1000)
        self.assertEqual(points["sampling_rate"],20.0)
        self.assertEqual(len(points["points"]),256)
        self.assertEqual(points["points"][0],[-2.0,0.0])
        self.assertTrue(points["truncated"])
        self.assertEqual(restored.subject_id,"A")
        group_spec=self.types.resolve(Group[Wave])
        g=Group("wave",(wave,wave.sliced(1,3)))
        new_spec,new_group=loads_object(dumps_object(group_spec,g))
        self.assertEqual(new_spec.fingerprint(new_group),group_spec.fingerprint(g))
        self.assertEqual(preview_value(new_spec,new_group,(1,))["samples"],2)

    def test_preview_preserves_extrema_in_time_order(self):
        for length in (1, 256, 257, 1024, 10001):
            signal = np.zeros(length)
            if length > 256:
                signal[length//2:length//2+2] = [10, -9]
            wave = Wave.uniform(signal, 100)
            data = preview_value(self.spec, wave)
            t, y = zip(*data["points"])
            self.assertLessEqual(len(y), 256)
            self.assertEqual(data["truncated"], length > 256)
            self.assertEqual((t[0], t[-1]), (wave.time[0], wave.time[-1]))
            self.assertTrue(np.all(np.diff(t) > 0))
            self.assertEqual((min(y), max(y)), (min(signal), max(signal)))
            if length <= 256:
                np.testing.assert_array_equal(y, signal)

    def test_large_time_origin_and_genuine_jitter(self):
        wave = Wave.uniform(np.arange(1024), 100., 1700000000.)
        self.assertEqual(wave.sliced(1, 100).signal.size, 99)
        restored = loads_object(dumps_object(self.spec, wave))[1]
        np.testing.assert_array_equal(wave.time, restored.time)
        for error in (0.00001, 0.01):
            t = wave.time.copy()
            t[100] += error
            with self.assertRaises(ValueError):
                Wave(wave.signal, t, 100.)

    def test_same_shape_new_contents_invalidate_inspector_key(self):
        lib = FunctionLibrary(self.types)
        @lib.node(id="array")
        def array(value: int = 1) -> np.ndarray:
            return np.array([value])
        board = BoardEditor(lib)
        a = board.place("array", 0, 0)
        board.graph.run_node(a)
        first = board.view()["nodes"][0]
        board.graph.run_node(a)
        self.assertEqual(first["result_keys"], board.view()["nodes"][0]["result_keys"])
        board.set_parameter(a, "value", "2")
        board.graph.run_node(a)
        last = board.view()["nodes"][0]
        self.assertEqual(first["results"], last["results"])
        self.assertNotEqual(first["result_keys"], last["result_keys"])

    def test_damaged_wave_manifest_rejected(self):
        wave=Wave.uniform([1,2,3],2)
        data=dumps_object(self.spec,wave)
        for change in ({"time_unit":"ms"},{"sampling_rate":"0000000000000000"},{"time":0}):
            result=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(result,"w") as dst:
                m=json.loads(src.read("object.json"))
                m["data"].update(change)
                dst.writestr("object.json",json.dumps(m))
                for name in src.namelist()[1:]:
                    dst.writestr(name,src.read(name))
            with self.assertRaises(ObjectFormatError):
                loads_object(result.getvalue())

    def test_branch_inputs_detached_even_if_reenabled_write(self):
        lib=FunctionLibrary(self.types)
        calls=[]
        @lib.node(id="make")
        def make() -> Wave:
            calls.append("make")
            return Wave.uniform([1.,2.,3.],1)
        @lib.node(id="mutate")
        def mutate(wave: Wave) -> float:
            calls.append("mutate")
            wave.signal.setflags(write=True)
            wave.signal[0]=99
            return float(wave.signal[0])
        @lib.node(id="read")
        def read(wave: Wave) -> float:
            calls.append("read")
            return float(wave.signal[0])
        b=BoardEditor(lib)
        a=b.place("make",0,0); m=b.place("mutate",1,0); r=b.place("read",2,0)
        b.connect(a,"result",m,"wave"); b.connect(a,"result",r,"wave")
        b.graph.run_all()
        self.assertEqual(b.graph.last_result(m),{"result":99.0})
        self.assertEqual(b.graph.last_result(r),{"result":1.0})
        self.assertEqual(b.graph.last_result(a)["result"].signal[0],1.0)
        self.assertEqual(calls,["make","mutate","read"])
        b.graph.preview_result(a,"result")
        b.copy_result(a,"result",3,0)
        self.assertEqual(calls,["make","mutate","read"])

    def test_real_builtin_array_wave_slice_group_project_restore(self):
        manager=ProjectManager()
        b=manager._board()
        def place(name):
            return b.place(next(d.id for d in library.definitions if d.name==name),0,0)
        l=place("Float list"); a=place("Float array"); w=place("Create Wave"); s=place("Slice Wave")
        b.set_parameter(l,"value","[1.0,2.0,3.0,4.0]")
        b.set_parameter(w,"sampling_rate","4.0")
        b.set_parameter(s,"start","1")
        b.set_parameter(s,"stop","3")
        b.connect(l,"result",a,"values")
        b.connect(a,"result",w,"signal")
        b.connect(w,"result",s,"wave")
        group=b.place_group("create","wave",2,0,0)
        b.connect(w,"result",group,"item_1")
        b.connect(s,"result",group,"item_2")
        self.assertEqual(b.graph.run_node(group).outcome,"completed")
        original=b.graph.last_result(group)["result"]
        self.assertEqual([v.signal.size for v in original.members],[4,2])
        b.set_expanded(w,True)
        manager.open_project(manager.export_project())
        restored=manager._board()
        self.assertTrue(restored.view()["nodes"][2]["expanded"])
        self.assertEqual(restored.graph.run_all().executed,())
        info=restored.graph.preview_result(group,"result",(1,))
        self.assertEqual(info["points"],[[0.25,2.0],[0.5,3.0]])


if __name__=="__main__":
    unittest.main()
