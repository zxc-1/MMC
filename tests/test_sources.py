import tempfile
import threading
import unittest
import time
from pathlib import Path
from measurement.method import Library,template
from measurement.runner import Session


class Fake:
    def __init__(self, profile, cancel):
        self.cancel = cancel
        self.calls = []
        self.profile=profile
        self._reference=profile.copy()
        self.ready=False
        self.wave_shift=0
    def confirm_reference(self):
        self.calls.append('ref')
    def open(self):
        self.calls.append('open')
        self.ready=True
        from measurement.station_devices import validated_steps
        self.pos=validated_steps(self.profile)
    def scan(self,row,recipe):
        self.calls.append('scan')
        for i in range(91):
            if self.cancel.is_set():
                return
            yield 130+i, float(i)
    def close(self):
        self.calls.append('close')


class TestSource(unittest.TestCase):
    def session(self, kind):
        tmp= tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        l=Library(Path(tmp.name))
        d=l.new()
        l.pick(d,l.draft(dict(template(),name='工作方法')), True)
        r=l.start(dict(d, sample='测试片',size='2 inch',operator='Q',
                       machine='01',mode='LIVE',source=kind,profile={}))
        return Session(l,r)

    def test_binding(self):
        s=self.session('file')
        self.assertTrue(hasattr(s,'bind'), '缺少文件采集')
        s.begin()
        s.confirm()
        self.assertEqual(s.state,'file')
        fn=s.folder.parent/'20261214113002_det-0_8.csv'
        fn.write_text('# Header\n130,2')
        with self.assertRaises(ValueError):
            s.bind(fn)
        fn.write_text('# Header\n'+'\n'.join(f'{130+i},2' for i in range(91)))
        s.bind(fn)
        self.assertEqual(s.run['selected'][0]['original'],fn.name)
        s.confirm()
        with self.assertRaisesRegex(ValueError,'已使用'):
            s.bind(fn)
        s.stop()

    def use_station(self,s,factory):
        from test_instruments import synthetic_profile
        from measurement.station import Station
        profile=synthetic_profile()
        profile['axes']['wave'].update(maximum=360,max_move=360)
        s.run['profile']=profile
        s.run['machine']=profile['machine']
        station=Station(factory)
        station.connect(profile)
        from unittest.mock import patch
        with patch("measurement.wavelength.measure",return_value={"correction":0}):
            station.calibrate(s.lib.root)
        s.use_station(station)

    def test_serial(self):
        s=self.session('serial')
        self.use_station(s,Fake)
        s.begin()
        s.confirm()
        for i in range(100):
            time.sleep(.001)
            s.tick(50)
            if s.state!='scanning':break
        self.assertEqual(s.state,'confirm')
        self.assertEqual(s.run['cursor'],1)
        self.assertEqual(s.device.calls, ['ref','open','scan'])
        device=s.device
        s.stop()
        self.assertEqual(device.calls[-1],'close')
        self.assertIsNone(s.device)

    def test_cancel(self):
        class Blocked(Fake):
            def scan(self,row,recipe):
                self.cancel.wait(2)
                yield 130, 20
        s=self.session('serial')
        self.assertTrue(hasattr(s,'use_station'), '缺少串口接入')
        self.use_station(s,Blocked)
        s.begin()
        s.confirm()
        s.stop()
        for i in range(100):
            time.sleep(.001)
            s.tick(50)
            if s.state=='locked':break
        self.assertEqual(s.state,'locked')
        self.assertIsNone(s.run['selected'][0])
        with self.assertRaises(ValueError):s.resume()

    def test_full_file_roundtrip(self):
        from measurement import reporting
        s=self.session('file')
        s.begin()
        for i,row in enumerate(s.run['plan']):
            s.confirm()
            f=s.folder.parent/f"20261214153519_det-0_{i}.csv"
            y={"F":49, "Z":99,"B":-1}[row['role']]
            data=''.join(f"{row['start']+j+0.0002:e}, {y:e}\n" for j in range(row['count']))
            f.write_text(f"# Scan {i}\n# Position (nm),Mean Current(A)\n"+data)
            s.bind(f)
            chosen=s.run['selected'][i]
            self.assertEqual((s.folder/chosen['source_file']).read_bytes(),f.read_bytes())
            self.assertAlmostEqual(chosen['max_nm_error'],.0002)
        self.assertEqual(s.state,'review')
        vals=reporting.results(s.run,s.series())
        self.assertTrue(all(v[-1]==50 for v in vals))
        self.assertTrue(reporting.export_run(s.folder,s.run,s.series()).exists())

    def test_serial_no_restart_during_recovery(self):
        s=self.session('serial')
        s.run['state']='scanning'
        s.recover()
        self.assertEqual(s.state,"locked")
        with self.assertRaises(ValueError):
            s.resume()
