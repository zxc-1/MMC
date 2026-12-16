"""Exercise the real station adapter with synthetic serial replies."""
from pathlib import Path
from unittest import TestCase
from threading import Event

from measurement.method import load, plan, template
from measurement.station import Station
from measurement.manual_control import positions, execute
from measurement.station_devices import validated_steps
from drivers.station_bench import Bench
from test_instruments import synthetic_profile, SerialStub


class StationMotion(TestCase):
    def setUp(self):
        self.profile = synthetic_profile()
        self.profile['parallel_axes'] = True
        self.log = []
        self.ports = {name: SerialStub(name, self.log) for name in self.profile['ports']}
        self.station = Station(lambda p, e: Bench(p, e, serial_factory=lambda port, **kw:
            next(self.ports[k] for k, v in p['ports'].items() if v == port)))
        self.addCleanup(self.station.disconnect)

    def open(self):
        self.station.connect(self.profile)
        self.log.clear()
        return self.station.bench

    def test_default_origin_and_prior_reference(self):
        origin = dict(wave=0, sample=0, detector=180)
        self.assertEqual(self.station.sim_position, origin)
        self.assertEqual(load(Path('measurement/example-machine.json'))['initial'], origin)
        read, = execute(None, [dict(op="READ")], {}, Event())
        self.assertEqual(read['positions'], origin)
        self.assertEqual(positions(self.open())['wave'], 129)

    def test_batch_overlaps_motion_waits_for_every_axis_before_read(self):
        bench = self.open()
        recipe = dict(template(), bands=[[130,131,1,"A"]])
        list(bench.scan(plan(recipe)[0], recipe))
        sent = [i for i, (_, c) in enumerate(self.log) if c.startswith((b"+",b"-"))]
        self.assertEqual(len(sent), 4)
        self.assertFalse(any(c == b"^" for _,c in self.log[sent[0]:sent[2]]))
        checks = self.log[sent[2]:self.log.index(("meter", b"READ?"))]
        self.assertGreaterEqual(checks.count(("rotation", b"^")), 4)
        self.assertGreaterEqual(checks.count(("main", b"^")), 2)

    def test_cancel_after_last_launch_addresses_all_axes_and_invalidates(self):
        bench = self.open()
        self.ports["main"].hook = lambda x: self.station.cancel.set() if x.startswith(b"-") else None
        with self.assertRaises(InterruptedError), bench.operation():
            bench.position(dict(wave=0,sample=7,detector=30))
        selected = None
        halted = set()
        for name, cmd in self.log:
            if name=="rotation" and cmd.startswith(b"A"):
                selected = cmd
            if cmd==b"@":
                halted.add(selected if name=="rotation" else name)
        self.assertEqual(halted, {"main", b"A16", b"A24"})
        self.assertFalse(bench.ready)
        self.assertFalse(bench.pos)

    def test_batch_rejects_invalid_flag_and_preflights_last_axis(self):
        with self.assertRaises(ValueError):
            validated_steps(dict(self.profile, parallel_axes="false"))
        bench = self.open()
        with self.assertRaises(ValueError), bench.operation():
            bench.position(dict(wave=301,sample=7,detector=30))
        self.assertFalse(self.log)

    def test_exit_position_uses_physical_target_and_never_reads_meter(self):
        bench = self.open()
        self.assertTrue(self.station.needs_park())
        self.station.park()
        self.assertEqual(positions(bench),dict(wave=0, sample=0, detector=180))
        self.assertFalse(self.station.needs_park())
        self.assertFalse(any(n=="meter" for n,_ in self.log))
        self.assertIsNone(self.station.owner)

    def test_unsafe_return_not_issued(self):
        self.profile["axes"]["wave"]["minimum"] = 120
        self.open()
        with self.assertRaisesRegex(ValueError, "越界"):
            self.station.park()
        self.assertFalse(self.log)
        self.assertTrue(self.station.bench.ready)
        self.assertIsNone(self.station.owner)

    def test_cancel_during_rotation_stops_both_even_if_one_select_ack_is_lost(self):
        bench = self.open()
        rotation = self.ports["rotation"]
        def missed_ack(cmd):
            if cmd==b"+700":
                self.station.cancel.set()
                rotation.responses[b"A16"] = [b"", b"", b"A16\r\n#\r\n", b"A16\r\n#\r\n", b"A16\r\n#\r\n"]
        rotation.hook = missed_ack
        with self.assertRaisesRegex(RuntimeError,"停止未确认"), bench.operation():
            bench.position(dict(wave=0,sample=7,detector=30))
        selected = None
        halted = set()
        for name, cmd in self.log:
            if name=="rotation" and cmd.startswith(b"A"):
                selected = cmd
            if cmd==b"@":
                halted.add(selected)
        self.assertEqual(halted, {b"A16", b"A24"})
        self.assertFalse(bench.ready)
        self.assertFalse(bench.pos)

    def test_unverified_record_refused_even_on_direct_device_path(self):
        from measurement.record_recipe import read_recipe
        from test_record_recipe import SOURCE
        self.profile["positions"] = [dict(angle=24, Z=[0,180], F=[24,48], B=[24,66])]
        bench = self.open()
        r = read_recipe(SOURCE)
        with self.assertRaisesRegex(ValueError, "步长"):
            next(bench.scan(plan(r)[0],r))
        self.assertFalse(self.log)
