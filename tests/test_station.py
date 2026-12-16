import subprocess
import sys
from pathlib import Path
import unittest


class Boundaries(unittest.TestCase):
    def test_only_station_connects_instrument(self):
        from measurement.runner import Session
        self.assertFalse(hasattr(Session,'attach'))

    def test_driver_modules_cannot_start_their_own_devices(self):
        import re
        root=Path(__file__).resolve().parents[1]
        for p in (root/'drivers').glob("*.py"):
            self.assertIsNone(re.search(r"(?m)^if __name__ *==",p.read_text(encoding='utf-8-sig')),p.name)

    def test_headless_core(self):
        code = """import sys
sys.modules["PyQt5"] = sys.modules["serial"] = None
from measurement.method import grid, plan, template
from measurement.runner import Session
from measurement.reporting import results
assert len(grid(plan(template())[0])) == 91
"""
        subprocess.run([sys.executable,'-B','-S','-c',code], check=True, cwd=Path(__file__).resolve().parents[1])


class SharedStation(unittest.TestCase):
    def setUp(self):
        from measurement.station import Station
        from test_instruments import SerialStub, synthetic_profile
        from drivers.station_bench import Bench
        self.profile = synthetic_profile()
        self.opened = []
        def port(name, **kwargs):
            self.opened.append(name)
            name = next(k for k,v in self.profile['ports'].items() if v == name)
            return SerialStub(name, [])
        self.station = Station(lambda p,c: Bench(p,c,serial_factory=port))
        self.station.connect(self.profile)
        self.addCleanup(self.station.disconnect)

    def test_cancel_during_queued_connect_never_opens(self):
        from measurement.tasks import StationTasks
        from unittest.mock import patch
        self.station.disconnect()
        self.opened.clear()
        tasks=StationTasks(self.station,None)
        with patch('measurement.tasks.Thread.start'):
            tasks.connect(self.profile)
            self.station.cancel.set()
            tasks.thread.run()
        self.assertEqual(self.opened,[])
        self.assertIsNone(self.station.bench)
        self.assertIsNone(self.station.owner)

    def test_restart_after_lost_device_owner(self):
        from measurement.station import Station
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            other=Station(self.station.factory,root=Path(tmp))
            other.connect(self.profile)
            other.claim('manual')
            try:
                new=Station(root=Path(tmp))
                self.assertTrue(new.locked)
                self.assertIsNone(new.bench)
                with self.assertRaises(ValueError):
                    new.claim('run')
            finally:
                other.release('manual')
                other.disconnect()
            self.assertFalse(Station(root=Path(tmp)).locked)

    def test_one_bench_and_cancel(self):
        from measurement.runner import Session
        from measurement.method import Library, template
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        lib=Library(tmp.name)
        d=lib.new()
        lib.pick(d,lib.draft(dict(template(),bands=[[130,131,1,'A']])),True)
        s=Session(lib,lib.start(dict(d,sample='1',size='1',mode='LIVE',operator='Q',
            source='serial',profile=self.profile,machine='SYNTH')))
        st=self.station
        from test_wavelength import calibrate_fixture
        calibrate_fixture(st, lib.root)
        original=st.bench
        original.pos['wave']=13000
        st.claim('manual')
        with self.assertRaises(ValueError):
            s.use_station(st)
        st.release('manual')
        s.use_station(st)
        self.assertIs(s.device,original)
        self.assertIs(s.cancel,st.cancel)
        self.assertEqual(s.device.pos['wave'],13000)
        with self.assertRaises(ValueError):
            st.claim('manual')
        with self.assertRaises(ValueError):
            st.disconnect()
        s.begin()
        s.confirm()
        s.worker.join(5)
        s.tick(100)
        self.assertEqual(s.state,'confirm')
        s.disconnect()
        self.assertEqual(len(self.opened),3)
        self.assertIs(st.bench,original)
        self.assertEqual(st.bench.pos['wave'],13100)
        self.assertIsNone(st.owner)

    def test_uncertain_position_excludes_reuse(self):
        st=self.station
        st.claim('run')
        st.cancel.set()
        with self.assertRaises(ValueError):
            st.claim('manual')
        self.assertTrue(st.cancel.is_set())
        st.release('run')
        self.assertIsNone(st.bench)
        self.assertTrue(st.locked)
        with self.assertRaises(ValueError):
            st.connect(self.profile)
        st.acknowledge_stop()
        self.assertFalse(st.locked)
        self.assertIsNone(st.bench)

    def test_profile_change_requires_reconnection(self):
        with self.assertRaises(ValueError):
            self.station.preflight(dict(self.profile,machine='NEW'),{},[])
        self.assertIsNone(self.station.owner)


class Storage(unittest.TestCase):
    def test_manual_stop_partial_and_integrity(self):
        from measurement.manual_log import ScanLog, read_scan
        from tempfile import TemporaryDirectory
        import json
        data=dict(total=2, axis='wave', directory=None,positions=dict(wave=130,sample=0,detector=180))
        with TemporaryDirectory() as tmp:
            with ScanLog(Path(tmp),None,{},[]) as log:
                log.accept(dict(data,kind='begin'))
                log.accept(dict(data,kind='point',x=130,current=1,index=1))
            self.assertEqual(len(list(Path(tmp).rglob('*.part'))),1)
            self.assertFalse(list(Path(tmp).rglob('*.csv')))
            with ScanLog(Path(tmp),None,{},[]) as log:
                log.accept(dict(data,kind='begin'))
                for i in range(2):
                    log.accept(dict(data,kind='point',x=130+i,current=1,index=i+1))
                log.accept(dict(data,kind='end'))
            p,=Path(tmp).rglob('*.csv')
            self.assertEqual(read_scan(p.parent/'manual.json',0)[1],[(130,1),(131,1)])
            p.write_text('bad')
            with self.assertRaises(ValueError):
                read_scan(p.parent/'manual.json',0)

    def test_report_failure_retains_scan_and_retry(self):
        from measurement.records import export_session
        from tempfile import TemporaryDirectory
        from measurement.runner import Session
        from measurement.method import Library,load
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            lib=Library(tmp)
            d=lib.new()
            lib.pick(d,0)
            s=Session(lib,lib.start(dict(d,sample='A',size='2 inch',operator='T',source='sim')))
            s.begin()
            for i in range(18):
                if s.row["role"] == "B":
                    self.assertEqual(s.state, "scanning")
                else:
                    s.confirm()
                s.tick(200)
            s.archive()
            with patch('measurement.native_report.build_xlsx',side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    export_session(s)
            record=load(s.folder/'run.json')
            self.assertFalse(record['reports'])
            self.assertIn('报告待生成',record['events'][-1]['message'])
            self.assertEqual(record['state'],'archived')
            first=export_session(s)
            second=export_session(s)
            self.assertNotEqual(first,second)
            self.assertTrue(first.exists() and second.exists())
            self.assertEqual(len(s.run['reports']),2)
            self.assertEqual(len(list(first.parent.glob('*.csv'))),18)
            self.assertFalse(list(first.parent.glob('*.html')))
            self.assertTrue(s.run['reports'][0]['sha256'])
            self.assertEqual(len(s.run['attempts']),18)

    def test_import_snapshot_rejects_damaged_file_and_keeps_original(self):
        from measurement.records import store_import,load_import
        from tempfile import TemporaryDirectory
        from test_reports import fixture
        from measurement import reporting
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            run,series=fixture()
            folder=reporting.export_run(root/'source',run,series,workbook=True).parent
            logs=list(folder.glob('*.txt'))
            p=store_import(root,logs,folder)
            imported,curves=load_import(p)
            self.assertEqual(reporting.results(imported,curves),reporting.results(run,series))
            before=next(folder.glob('*.csv')).read_bytes()
            copy=next(p.parent.rglob('*.csv'))
            copy.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError,"校验"):
                load_import(p)
            self.assertEqual(next(folder.glob('*.csv')).read_bytes(),before)

    def test_fixed_scans_keep_index_and_axis(self):
        from measurement.manual_log import ScanLog,read_scan
        from measurement.manual_control import execute,parse_queue
        from tempfile import TemporaryDirectory
        from threading import Event
        with TemporaryDirectory() as tmp:
            with ScanLog(Path(tmp),None,{},[]) as log:
                for e in execute(None,parse_queue("RUN MDA 143 143 3"),{},Event()):
                    log.accept(e)
            scan,series=read_scan(log.path,0)
            self.assertTrue(scan['fixed'])
            self.assertEqual(scan['positions']['wave'],143)
            self.assertEqual([x for x,_ in series],[0,1,2])

    def test_manual_reference_math(self):
        from measurement.manual_log import reference
        a=[(130,2),(131,4)]
        b=[(130,4),(131,8)]
        self.assertEqual(reference(a,b,'/'), [(130,.5),(131,.5)])
        self.assertEqual(reference(b,a,'-'),a)
        with self.assertRaises(ValueError):
            reference(a,[(130,0),(131,1)],'/')
        with self.assertRaises(ValueError):
            reference(a,[(129,1),(131,1)],'+')
