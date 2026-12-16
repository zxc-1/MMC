"""Synthetic devices only. No COM ports or lab files are used."""
import importlib.util
import json
from pathlib import Path
from threading import Event
from unittest import TestCase

from measurement.method import plan, template


def synthetic_profile():
    axes = {}
    for key, index in (("wave", None), ("sample", 2), ("detector", 3)):
        axes[key] = dict(axis=index, minimum=-10, maximum=300, offset=0,
                         steps=100, velocity=500, backlash=0, max_move=200, timeout=2)
    axes["detector"]["offset"] = -180
    return dict(machine="SYNTH", calibration_id="FAKE", verified_by="Fixture",
                valid_until="2099-04-01", enabled=True, position_source="verified_open_loop",
                checks=dict(ports=True, initial_reference=True, wavelength=True, axis_direction=True,
                            paths=True, return_motion=True, stop=True, timing=True, meter=True),
                initial=dict(wave=129, sample=0, detector=180),
                ports=dict(main="COM97", rotation="COM98", meter="COM99"),
                meter_serial="FAKE1", sign=1, axes=axes, order=["detector", "sample", "wave"],
                positions=[dict(angle=15, Z=[2,179], F=[3,175], B=[4,174])])


class SerialStub:
    def __init__(self, name, log):
        self.log = log
        self.name = name
        self.responses = {
            b" ": b" v2.55\r\n#\r\n", b"^": b"^ 0\r\n#\r\n",
            b"]": b"] 0\r\n#\r\n",
            b"*IDN?": b"KEITHLEY INSTRUMENTS INC.,MODEL 6485,FAKE1,F1\r\n",
            b"READ?": b"+2.100E-12A,+001.4,+000\r\n",
            b"AVER?": b"1\n", b"AVER:COUN?": b"3\n", b"AVER:TCON?": b"REP\n",
            b"SYST:ZCH?": b"0\n", b"SYST:ERR?": b'0,"No error"\n',
        }
        self.closed = False
        self.hook = None

    def write(self, data):
        self.last = data.rstrip(b"\r\n")
        self.log.append((self.name, self.last))
        if self.hook:
            self.hook(self.last)
        return len(data)

    def read(self, size=128):
        response = self.responses.get(self.last, self.last+b"\r\n#\r\n")
        return response.pop(0) if isinstance(response,list) else response

    def close(self):
        self.closed = True


class TestHardware(TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('measurement.station_devices'),"缺少真实设备适配器")
        from measurement import station_devices as instruments
        from drivers.station_bench import Bench
        from drivers.ki_picoammeter import parse_current
        self.bench_type = Bench
        self.parse_current = parse_current
        self.m = instruments
        self.r = dict(template(), avg=2, bands=[[130,131,1,"A"]])
        self.rows = plan(self.r)
        self.p = synthetic_profile()
        self.log = []
        self.serials = {name: SerialStub(name,self.log) for name in self.p['ports']}
        self.event = Event()
        self.connections = []
        def make(port, **options):
            self.connections.append(port)
            self.assertEqual(9600,options["baudrate"])
            self.assertGreater(options["timeout"],0)
            self.assertGreater(options["write_timeout"],0)
            return self.serials[next(k for k,v in self.p["ports"].items() if v==port)]
        self.make = make

    def open_bench(self):
        self.m.validate_profile(self.p,self.r,self.rows)
        bench = self.bench_type(self.p,self.event,serial_factory=self.make)
        self.addCleanup(bench.close)
        bench.confirm_reference()
        bench.open()
        return bench

    def test_reject_example(self):
        cfg = Path(self.m.__file__).with_name('example-machine.json')
        self.assertTrue(cfg.exists())
        with self.assertRaises(ValueError):
            self.m.validate_profile(json.loads(cfg.read_text(encoding='utf8')),self.r,self.rows)

    def test_unsafe_profiles(self):
        for path, value in [
                ('enabled',False), ('enabled',1), ('ports.main','COM98'),
                ('axes.sample.axis',3), ('valid_until','2000-01-01'), ('checks.stop',False),
                ('initial.wave',None), ('calibration_id',''), ('axes.detector.minimum',177),
                ('axes.wave.steps',0), ('axes.wave.max_move',.1), ('positions', []),
                ('axes.detector.backlash',40000), ('axes.wave.steps',float("inf")),
                ('axes.wave.velocity',0), ('axes.detector.axis',4),
                ('position_source','cache'), ('axes.sample.timeout',0)]:
            p=synthetic_profile()
            keys=path.split('.')
            target=p
            for k in keys[:-1]:
                target=target[k]
            target[keys[-1]]=value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.m.validate_profile(p,self.r,self.rows)

    def test_reference_and_side_effects(self):
        b=self.bench_type(self.p,self.event,serial_factory=self.make)
        self.assertIn("129",self.m.position_summary(self.p))
        self.assertIn("179",self.m.target_summary(self.p,self.rows[0]))
        with self.assertRaises(ValueError):
            b.open()
        self.assertEqual([],self.connections)
        self.assertEqual([],self.log)

    def test_one_scan(self):
        b=self.open_bench()
        self.assertFalse(any(c.startswith((b"V",b"+",b"-",b"*RST",b"M")) for _,c in self.log))
        data=list(b.scan(self.rows[0],self.r))
        self.assertEqual([130,131],[x for x,y in data])
        self.assertAlmostEqual(2.1,data[0][1])
        movements=[x for x in self.log if x[1].startswith((b"+",b"-"))]
        self.assertEqual([("rotation",b"-100"),("rotation",b"+200"),("main",b"+100"),("main",b"+100")],movements)
        self.assertEqual(4,self.log.count(("meter",b"READ?")))
        self.assertNotIn(("meter",b"*RST"),self.log)
        self.assertIn(("rotation",b"A24"),self.log)
        self.assertIn(("rotation",b"A16"),self.log)
        b.close()
        self.assertTrue(all(v.closed for v in self.serials.values()))

    def test_bad_identity(self):
        self.serials["meter"].responses[b"*IDN?"]=b"KEITHLEY INSTRUMENTS INC.,MODEL 6485,OTHER,F1\n"
        with self.assertRaises((ValueError,RuntimeError)):
            self.open_bench()
        self.assertFalse(any(x.startswith((b"*RST",b"+",b"-")) for _,x in self.log))
        self.assertTrue(all(self.serials[k].closed for k in self.serials if self.p["ports"][k] in self.connections))

    def test_averaging_filter_status_preserves_current(self):
        for status in (b"+000", b"+002", b"2"):
            with self.subTest(status=status):
                reading = b"-2.50E-12A,+001.4," + status + b"\r\n"
                self.assertAlmostEqual(self.parse_current(reading), -2.5)

    def test_scan_with_meter_averaging_returns_both_points(self):
        bench = self.open_bench()
        self.serials["meter"].responses[b"READ?"] = b"+2.100E-12A,+001.4,+002\r\n"
        points = list(bench.scan(self.rows[0], self.r))
        self.assertLess(self.log.index(("meter", b"AVER ON")), self.log.index(("meter", b"READ?")))
        self.assertEqual([x for x, _ in points], [130, 131])
        for _, current in points:
            self.assertAlmostEqual(current, 2.1)

    def test_filter_does_not_mask_other_status_bits(self):
        for bit in range(16):
            if bit == 1:
                continue
            for status in (1 << bit, (1 << bit) | 2):
                with self.subTest(status=status), self.assertRaises(ValueError):
                    self.parse_current(f"2e-12A,1,{status}\n".encode("ascii"))

    def test_overflow_still_aborts_an_averaged_point(self):
        bench = self.open_bench()
        self.serials["meter"].responses[b"READ?"] = [b"1E-12A,0,2\n", b"1E-12A,1,3\n"]
        with self.assertRaises(ValueError):
            next(bench.scan(self.rows[0], self.r))
        self.assertEqual(self.log.count(("meter", b"READ?")), 2)

    def test_damaged_meter_samples(self):
        for text in [b"NaNA,+1,+0\n", b"0,+0,+0\n",b"9.91e37A,+1,+0\n",b"1e-12A,+1,1\n",b"ERR"]:
            with self.subTest(text=text),self.assertRaises((ValueError,RuntimeError)):
                self.parse_current(text)
        self.assertAlmostEqual(-999,self.parse_current(b"-9.99E-10A,+1,+0\n"))

    def test_timeout_aborts_before_average(self):
        b=self.open_bench()
        self.serials['meter'].responses[b'READ?']= [b'1E-12A,0,0\n',b'']
        with self.assertRaises(TimeoutError):
            list(b.scan(self.rows[0],self.r))
        self.assertEqual(2,self.log.count(('meter',b'READ?')))
        with self.assertRaises((ValueError,RuntimeError)):
            list(b.scan(self.rows[0],self.r))

    def test_stop_in_motion(self):
        b=self.open_bench()
        self.serials["rotation"].hook=lambda tx:self.event.set() if tx.startswith(b"-") else None
        with self.assertRaises(InterruptedError):
            list(b.scan(self.rows[0],self.r))
        self.assertIn(("rotation",b"@"),self.log)
        self.assertNotIn(("meter",b"READ?"),self.log)
        self.assertNotIn(("main",b"+100"),self.log)

    def test_stop_unconfirmed(self):
        b=self.open_bench()
        port=self.serials["rotation"]
        def cancel(tx):
            if tx.startswith(b"-"):
                port.responses[b"^"]=b""
                self.event.set()
        port.hook=cancel
        with self.assertRaisesRegex(RuntimeError,"停止未确认"):
            list(b.scan(self.rows[0],self.r))
        self.assertNotIn(("meter",b"READ?"),self.log)

    def test_bad_or_busy(self):
        for msg in [b"bad0",b"^ +1\n#\n",b"^ 10\n#\n"]:
            self.serials["main"].responses[b"^"]=msg
            with self.subTest(msg=msg),self.assertRaises((ValueError,RuntimeError)):
                self.open_bench()
        self.assertFalse(any(x.startswith((b"+",b"-")) for _,x in self.log))

    def test_limit(self):
        b=self.open_bench()
        self.serials["rotation"].responses[b"]"]=b"] 128\r\n#\r\n"
        with self.assertRaises((ValueError,RuntimeError)):
            list(b.scan(self.rows[0],self.r))
        self.assertFalse(any(x.startswith((b"+",b"-")) for _,x in self.log))

    def test_reject_duplicate_position(self):
        self.p['axes']['wave'].update(steps=1,offset=-130.5)
        with self.assertRaisesRegex(ValueError,'步进'):
            self.m.validate_profile(self.p,self.r,self.rows)

    def test_refuse_meter_data_above_physical_range(self):
        with self.assertRaisesRegex(ValueError,'过载'):
            self.parse_current(b"1E5A,100,0\n")

    def test_motion_timeout_and_stop(self):
        self.p['axes']['detector']['timeout']=0.01
        b=self.open_bench()
        with self.assertRaises(TimeoutError):
            list(b.scan(self.rows[0],self.r))
        self.assertEqual(self.log.count(('rotation',b'@')),3)
        self.assertNotIn(('meter',b'READ?'),self.log)

    def test_backlash_and_reversed_sign(self):
        self.p['sign']=-1
        self.p['axes']['detector']['backlash']=30
        b=self.open_bench()
        data=list(b.scan(self.rows[0],self.r))
        self.assertAlmostEqual(-2.1,data[0][1])
        self.assertIn(('rotation',b'-130'),self.log)
        self.assertIn(('rotation',b'+30'),self.log)

    def test_meter_instrument_average_not_applied(self):
        self.serials['meter'].responses[b"AVER:COUN?"]=b"10\n"
        b=self.open_bench()
        with self.assertRaises(ValueError):
            list(b.scan(self.rows[0],self.r))
        self.assertFalse(any(x.startswith((b"+",b"-")) for _,x in self.log))

    def test_no_scan_on_wrong_plan(self):
        b=self.open_bench()
        with self.assertRaises(ValueError):
            list(b.scan(dict(self.rows[0],step=2),self.r))
        self.assertFalse(any(x.startswith((b"+",b"-")) for _,x in self.log))

    def test_malformed_position_data(self):
        for value in ["2", True, {}, [True,0], [0,None]]:
            self.p["positions"][0]["Z"]=value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.m.validate_profile(self.p,self.r,self.rows)
