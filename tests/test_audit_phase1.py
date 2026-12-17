"""Regression tests for Phase 1 P0 hardware safety and data-integrity fixes."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from drivers.mp_789a_4 import MP_789A_4
from drivers.mp_792 import MP_792, MP_792_DUMMY
from drivers.station_bench import Bench
from measurement.control import DriverPort
from measurement.method import Library, load, template
from measurement.operations import Motion, Operations
from measurement.records import open_record
from measurement.run_task import RunTask
from measurement.runner import Session
from measurement.station import Station
from measurement.watchdog import Heartbeat
import middleware
from test_instruments import SerialStub, synthetic_profile
from test_measurement_quality import trial
import test_background


class Phase1RunSafety(TestCase):
    def test_stop_after_normal_run_completion_before_poll_preserves_review(self):
        with TemporaryDirectory() as tmp:
            lib = Library(Path(tmp))
            draft = lib.new()
            recipe = dict(template(), name="P1", bands=[[130, 131, 1, "A"]],
                          angles=[15.0], settle=0, delay=0)
            lib.pick(draft, lib.draft(recipe), True)
            draft.update(sample="S1", operator="op", size="1")
            s = Session(lib, lib.start(draft))
            s.begin()
            job = RunTask(s)
            while s.state == "confirm":
                job.confirm()
                job.worker.join(4)
                self.assertFalse(job.worker.is_alive())
                if s.state == "review":
                    break
                job.poll()
            self.assertEqual(s.state, "review")
            # Stop arrives before Qt poll() consumes completion.
            job.stop()
            job.worker.join(4)
            job.poll()
            self.assertEqual(job.state, "review")
            self.assertEqual(load(s.folder / "run.json")["state"], "review")
            self.assertFalse(job.cancel.is_set())
            self.assertEqual(len(job.series()), 6)

    def test_serial_retest_stop_locks_station_but_keeps_run_in_review(self):
        fixture = test_background.Background()
        self.addCleanup(fixture.doCleanups)
        s = fixture.start(serial=True)
        while s.state in ("confirm", "scanning"):
            if s.state == "confirm":
                s.confirm()
            fixture.step(s)
        self.assertEqual(s.state, "review")
        original = deepcopy(s.run["selected"])
        station = s.station

        s.retest(0, "check")
        # Pause stream mid-scan by blocking on cancel.
        bench = s.device
        orig_scan = bench.scan

        def slow_scan(row, recipe):
            s.cancel.wait(2)
            yield from ()

        bench.scan = slow_scan
        try:
            s.confirm()
            s.stop()
            s.worker.join(3)
            s.tick(50)
        finally:
            bench.scan = orig_scan

        self.assertTrue(station.locked)
        self.assertEqual(s.state, "review")
        self.assertNotIn("retest_index", s.run)
        self.assertEqual(s.run["selected"], original)
        self.assertEqual(len(s.series()), 6)

    def test_serial_retest_crash_recovery_restores_review(self):
        fixture = test_background.Background()
        self.addCleanup(fixture.doCleanups)
        s = fixture.start(serial=True)
        while s.state in ("confirm", "scanning"):
            if s.state == "confirm":
                s.confirm()
            fixture.step(s)
        original = deepcopy(s.run["selected"])
        s.retest(1, "power-loss")
        s.run["state"] = "scanning"
        s.run["attempts"].append(dict(id="pending-1", index=1, path="pending-1.part", state="pending"))
        from measurement.method import save
        save(s.folder / "run.json", s.run)
        reopened = open_record(s.lib, s.folder / "run.json")
        reopened.recover()
        self.assertEqual(reopened.state, "review")
        self.assertNotIn("retest_index", reopened.run)
        self.assertEqual(reopened.run["selected"], original)
        self.assertEqual(reopened.run["attempts"][-1]["state"], "interrupted")

    def test_extra_serial_point_raises_value_error_not_index_error(self):
        with TemporaryDirectory() as tmp:
            s = trial(Path(tmp))
            s.retest(0, "extra")
            s.confirm()
            s.source = "serial"
            for x in s.grid:
                s.inbox.put((s.active["id"], "point", (x, 1.0)))
            s.inbox.put((s.active["id"], "point", (s.grid[-1] + 1, 1.0)))
            with self.assertRaisesRegex(ValueError, "点数超出计划"):
                s.advance(len(s.grid) + 1)
            s.stop()


class Phase1MotionAndMiddleware(TestCase):
    def test_motion_move_and_home_rollback_on_failure(self):
        ops = Operations()
        motion = Motion(ops, Heartbeat(timeout=5))
        bad_axis = Mock()
        bad_axis.move_to.side_effect = RuntimeError("limit hit")
        with self.assertRaisesRegex(RuntimeError, "limit hit"):
            motion.move(bad_axis, 10)
        self.assertFalse(ops.busy)
        self.assertIsNone(motion.guard)
        self.assertIsNone(motion.claim)

        bad_axis.home.side_effect = RuntimeError("home failed")
        controllers = Mock(main_drive_axis=bad_axis, sample_rotation_axis=None,
                           sample_angle_axis=None, sample_translation_axis=None,
                           detector_rotation_axis=None)
        port = DriverPort(motion, controllers, Mock(), Mock())
        with self.assertRaisesRegex(RuntimeError, "home failed"):
            port.home("mda")
        self.assertFalse(ops.busy)
        self.assertFalse(motion.homing)

    def test_motion_controller_is_dummy_and_integer_backlash(self):
        ctrl = middleware.MotionController.__new__(middleware.MotionController)
        ctrl._is_dummy = False
        self.assertIs(ctrl.is_dummy(), False)
        ctrl._is_dummy = True
        self.assertIs(ctrl.is_dummy(), True)

        motor = Mock()
        ctrl._motor_ctrl = motor
        ctrl._multi_axis = False
        ctrl._max_backlash = 8000
        ctrl._manual_backlash = 1
        ctrl._steps_per_value = 4500.5
        ctrl._offset = 0.0
        ctrl._min_pos = 100.0
        ctrl._max_pos = 500.0
        ctrl._moving = False
        ctrl._homing = False
        ctrl._worker = None
        ctrl._motion_error = None
        ctrl.move_to(101.2, True)
        target, backlash = motor.move_to.call_args.args
        self.assertIs(type(target), int)
        self.assertIs(type(backlash), int)
        self.assertEqual(backlash, round((101.2 - 100.0) * 4500.5))

    def test_detector_rejects_bool_count_and_negative_delay(self):
        det = middleware.Detector.__new__(middleware.Detector)
        det.pa = Mock(detect=Mock(return_value=1.0))
        det.detect_delay = 0.0
        det.per_detection_averages = True
        with self.assertRaises(ValueError):
            det.detect()
        det.per_detection_averages = 1
        det.detect_delay = -0.1
        with self.assertRaises(ValueError):
            det.detect()


class Phase1DriversAndBench(TestCase):
    def test_mp789_bitmask_limit_parsing(self):
        self.assertEqual(MP_789A_4.parse_limit_status(b"] 0\r\n#\r\n"), 0)
        self.assertEqual(MP_789A_4.parse_limit_status(b"] 32\r\n#\r\n"), 32)
        self.assertEqual(MP_789A_4.parse_limit_status(b"] 128\r\n#\r\n"), 128)
        self.assertEqual(MP_789A_4.parse_limit_status(b"] 192\r\n#\r\n"), 192)
        for bad in (b"", b"#\r\n", b"ERR\r\n#\r\n", b"-1"):
            with self.assertRaises(RuntimeError):
                MP_789A_4.parse_limit_status(bad)

    def test_mp789_move_relative_rejects_192_and_post_limit(self):
        dev = MP_789A_4.__new__(MP_789A_4)
        dev._position = 0
        dev._moving = False
        dev._homing = False
        dev._backlash_lock = False
        dev._move_speed_mult = 1
        dev.stop_queued = 0
        dev.s = Mock()
        dev._enact_speed_factor = Mock()
        dev.s.xfer.return_value = b"] 192\r\n#\r\n"
        with patch.object(MP_789A_4, "WR_DLY", 0):
            with self.assertRaisesRegex(RuntimeError, "192"):
                dev.move_relative(100)
        self.assertEqual(dev._position, 0)

        # Simulate hitting upper limit during move: pre=0, move, post=64
        responses = [b"] 0\r\n#\r\n", b"+100\r\n#\r\n", b"] 64\r\n#\r\n"]

        def fake_xfer(cmds, **kw):
            resp = responses.pop(0)
            if cmds == [b"+100"]:
                dev._moving = False
            return resp

        dev.s.xfer.side_effect = fake_xfer
        with patch.object(MP_789A_4, "WR_DLY", 0):
            with self.assertRaisesRegex(RuntimeError, "Upper limit"):
                dev.move_relative(100)
        self.assertEqual(dev._position, 0)

    def test_mp792_dummy_stop_and_no_exit_in_is_moving(self):
        with patch.object(MP_792, "WR_DLY", 0), patch.object(MP_792_DUMMY, "WR_DLY", 0):
            dummy = MP_792_DUMMY("VIRTUAL_1")
            self.assertEqual(dummy.backend(), "MP_792")
            dummy.stop(0)
            dummy.close()

        dev = MP_792.__new__(MP_792)
        dev._is_moving_l = [True, True, False, False]
        dev._is_homing = [False] * 4
        dev._backlash_lock_l = [False] * 4
        with self.assertRaises(RuntimeError):
            dev._is_moving(0)
        self.assertEqual(dev.set_axis_cmd(2), b"A16")

    def test_bench_halt_group_sends_bare_stop_before_axis_switch_and_retains_failed_close(self):
        profile = synthetic_profile()
        profile["parallel_axes"] = True
        log = []
        ports = {name: SerialStub(name, log) for name in profile["ports"]}
        bench = Bench(profile, Event(), serial_factory=lambda port, **kw:
                      next(ports[k] for k, v in profile["ports"].items() if v == port))
        bench.confirm_reference()
        bench.open()
        log.clear()
        bench._halt_group({"sample": 1, "detector": 2})
        rot_cmds = [cmd for name, cmd in log if name == "rotation"]
        self.assertEqual(rot_cmds[0], b"@")

        def fail_close():
            raise OSError("usb hung")

        ports["main"].close = fail_close
        with self.assertRaisesRegex(OSError, "usb hung"):
            bench.close()
        self.assertIn("main", bench.ports)
        ports["main"].close = lambda: None
        bench.close()
        self.assertEqual(bench.ports, {})
