"""Physical step counts and synthetic current, through the production station adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from drivers.station_bench import Bench
from measurement.manual_control import positions
from measurement.method import Library, plan, template
from measurement.operations import Operations
from measurement.station import Station
from measurement.workflow import Workflow
from test_instruments import synthetic_profile, SerialStub


def calibrate_fixture(station, root, center=160.8):
    bench = station.bench
    def current(settings):
        raw = bench.pos["wave"]/100 - bench.profile["axes"]["wave"]["offset"]
        return 30 - (raw-center)**2
    with patch.object(bench, "_wait", lambda _: bench._cancelled()), patch.object(bench, "read_current", current):
        return station.calibrate(root)


class Calibration(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.p = synthetic_profile()
        self.p["axes"]["wave"]["offset"] = 2
        self.p["positions"][0]["Z"] = [0,180]
        self.log = []
        def factory(p,c):
            return Bench(p,c,serial_factory=lambda port, **kw: SerialStub(
                next(k for k,v in p["ports"].items() if v==port), self.log))
        self.s = Station(factory)
        self.addCleanup(self.s.disconnect)
        self.s.connect(self.p)
        self.bench = self.s.bench
        self.recipe = dict(template(),bands=[[130,131,1,"滤光片 1"]])
        self.lib = Library(self.root)
        self.index = self.lib.draft(self.recipe)
        self.flow = Workflow(self.lib,self.s,Operations(),simulated=False)

    def test_live_requires_calibration_and_binds_verified_snapshot(self):
        self.assertFalse(self.flow.available(True))
        with self.assertRaisesRegex(ValueError, "校准"):
            self.s.preflight(self.p,self.recipe,plan(self.recipe))
        record = calibrate_fixture(self.s,self.root)
        self.assertEqual(record["correction"],0)
        self.assertEqual(len(record["sweeps"]),1)
        self.assertEqual(len(record["sweeps"][0]),21)
        self.assertTrue(self.flow.available(True))
        fields = dict(machine="SYNTH",sample="S",size="1",operator="QA",batch="")
        self.flow.launch(self.index,fields,live=True,check=lambda r:True)
        self.assertEqual(self.flow.session.run["wavelength_calibration"],record)
        self.flow.reset()
        self.s.disconnect()
        self.s.connect(self.p)
        self.assertFalse(self.flow.available(True))

    def test_positive_offset_applied_once_across_rescan_recipe_and_park(self):
        result = calibrate_fixture(self.s,self.root,161)
        self.assertEqual(result["peaks"],[161,160.8])
        self.assertEqual(result["correction"],.2)
        self.assertEqual(self.bench.pos["wave"],16420)
        self.assertAlmostEqual(positions(self.bench)["wave"],162)
        self.assertEqual(self.bench.profile,self.p)
        self.assertEqual(self.s.profile,self.p)
        again = calibrate_fixture(self.s,self.root,161)
        self.assertEqual(again["peaks"],[160.8])
        self.assertEqual(again["correction"],.2)
        list(self.bench.scan(plan(self.recipe)[0],self.recipe))
        self.assertEqual(self.bench.pos["wave"],13320)
        self.s.park()
        self.assertEqual(self.bench.pos["wave"],200)
        self.assertFalse(self.s.needs_park())

    def test_negative_offset_sweep_and_mechanical_limits(self):
        r = calibrate_fixture(self.s,self.root,160.4)
        self.assertEqual(r["peaks"],[160.4,160.8])
        self.assertEqual(r["correction"],-.4)
        self.assertEqual(self.bench.pos["wave"],16360)
        self.assertTrue(list((self.root/"calibrations").glob("*.json")))

    def test_flat_or_ambiguous_or_edge_peak_never_passes(self):
        from measurement.wavelength import GRID, peak
        for series in [[1]*21,[0]*20+[1],[0]*6+[1,0,1]+[0]*12,
                       [1,2,3], [1]*10+[float("nan")]+[1]*10]:
            with self.subTest(series=series), self.assertRaises(ValueError):
                peak(list(zip(GRID,series)))

    def test_second_failure_does_not_loop_or_enable_run(self):
        values = iter(30-(i-15)**2 for _ in range(2) for i in range(21))
        with patch.object(self.bench,"_wait",lambda _:None), patch.object(
                self.bench,"read_current",side_effect=lambda settings: next(values)) as read:
            with self.assertRaisesRegex(ValueError,"复测"):
                self.s.calibrate(self.root)
        self.assertEqual(read.call_count,42)
        self.assertIsNone(self.s.calibration)
        self.assertEqual(self.bench.wave_shift,0)
        self.assertFalse(self.flow.available(True))
        self.assertIsNone(self.s.owner)

    def test_cancel_during_measurement_cannot_publish_success(self):
        with patch.object(self.bench,"_wait",lambda _:None), patch.object(
                self.bench,"read_current",side_effect=lambda _:self.s.cancel.set() or 1):
            with self.assertRaises(InterruptedError):
                self.s.calibrate(self.root)
        self.assertTrue(self.s.locked)
        self.assertIsNone(self.s.calibration)
        self.assertIsNone(self.s.owner)

    def test_full_shifted_path_checked_before_any_movement(self):
        calibrate_fixture(self.s,self.root,161)
        self.log.clear()
        r = dict(template(),bands=[[299,300,1,"滤光片 2"]])
        with self.assertRaisesRegex(ValueError, "越界"):
            self.s.preflight(self.p,r,plan(r))
        self.assertFalse(self.log)

    def test_late_cancel_invalidates_completed_calibration(self):
        calibrate_fixture(self.s,self.root)
        self.s.cancel.set()
        self.assertFalse(self.flow.available(True))

    def test_failed_recalibration_clears_manual_shift(self):
        calibrate_fixture(self.s, self.root, 161)
        with patch.object(self.bench, "_wait", lambda _: None), patch.object(
                self.bench, "read_current", return_value=1):
            with self.assertRaises(ValueError):
                self.s.calibrate(self.root)
        self.assertFalse(self.flow.available(True))
        self.assertEqual(self.bench.wave_shift, 0)
        with self.bench.operation():
            self.bench.position({"wave": 130})
        self.assertEqual(positions(self.bench, mechanical=True)["wave"], 130)

    def test_same_shift_resume_keeps_both_calibration_ids(self):
        first = calibrate_fixture(self.s, self.root, 161)
        fields = dict(machine="SYNTH", sample="S", size="1", operator="QA", batch="")
        self.flow.launch(self.index, fields, live=True, check=lambda r: True)
        session = self.flow.session
        try:
            session.disconnect()
            session.run.update(state="paused", attempts=[dict(id="aa", state="interrupted")])
            second = calibrate_fixture(self.s, self.root, 161)
            session.use_station(self.s)
            self.assertEqual(session.run["wavelength_calibration"]["id"], first["id"])
            self.assertEqual(session.run["attempts"][0]["calibration_id"], first["id"])
            self.assertIn(second["id"], session.run["calibrations"])
        finally:
            session.disconnect()

    def test_calibration_failure_stored_for_device_diagnostics(self):
        from measurement.tasks import StationTasks
        from measurement.method import load
        jobs = StationTasks(self.s, self.root)
        with patch.object(self.bench, "_wait", lambda _: None), patch.object(
                self.bench, "read_current", return_value=1):
            jobs.calibrate(simulated=False, operator="QA")
            jobs.thread.join(3)
            self.assertTrue(jobs.poll(lambda _: None))
        self.assertIsInstance(jobs.error, ValueError)
        records = list((self.root/"diagnostics").glob("*.json"))
        self.assertEqual(len(records), 1)
        event = load(records[0])
        self.assertEqual(event["operation"], "calibrate")
        self.assertEqual(event["machine"], "SYNTH")
        self.assertIn("峰", event["reason"])
        self.assertIn("time", event)

    def test_status_reports_verified_correction_and_lock(self):
        from measurement import station
        self.assertTrue(hasattr(station, 'station_status'))
        self.assertIn("未校准", station.station_status(self.s, False))
        calibrate_fixture(self.s, self.root, 161)
        status = station.station_status(self.s, False)
        for word in ("已连接", "三轴", "已校准", "+0.2 nm"):
            self.assertIn(word, status)
        self.s.cancel.set()
        self.assertNotIn("已校准", station.station_status(self.s, False))

    def test_probe_failure_is_recorded_even_outside_task_queue(self):
        from measurement.method import load
        station = Station(self.s.factory, root=self.root)
        with patch.object(Bench, "probe", side_effect=OSError("port unavailable")):
            station.claim('connect')
            with self.assertRaisesRegex(OSError, 'port unavailable'):
                station.open_claimed(self.p, verify=lambda: True)
        records = list((self.root/"diagnostics").glob("*.json"))
        self.assertEqual(len(records), 1)
        event = load(records[0])
        self.assertEqual(event["operation"], "connect")
        self.assertEqual(event["machine"], self.p["machine"])
        self.assertEqual(event["reason"], "port unavailable")
