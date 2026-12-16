"""Use temporary runs and a fake serial bench to exercise retest transitions."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from measurement.method import load, save
from measurement.operations import Operations
from measurement.records import open_record
from measurement.run_task import RunTask
from measurement.workflow import Workflow, progress
from test_measurement_quality import trial
import test_background
import test_sources


class Retest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.s = trial(Path(temp.name))
        self.path = self.s.folder/"run.json"
        self.original = deepcopy(self.s.run["selected"])

    def test_cancel_and_retry_after_one_point(self):
        s = self.s
        s.retest(0, "review")
        self.assertEqual(load(self.path)["selected"], self.original)
        s.confirm()
        s.tick(1)
        self.assertEqual(progress(s), (11, 12, 1))
        s.stop()
        self.assertEqual(s.state, "review")
        self.assertEqual(load(self.path)["selected"], self.original)
        self.assertEqual(s.run["attempts"][-1]["state"], "interrupted")
        self.assertEqual(len(s.series()), 6)
        s.retest(0, "retry")
        s.confirm()
        s.tick(50)
        self.assertEqual(s.state, "review")
        self.assertNotEqual(s.run["selected"][0], self.original[0])
        self.assertEqual(s.run["selected"][1:], self.original[1:])

    def test_pause_reopen_retry_and_finish(self):
        s = self.s
        s.retest(3, "repeat")
        s.pause()
        reopened = open_record(s.lib, self.path)
        reopened.recover()
        self.assertEqual(reopened.run["selected"], self.original)
        self.assertEqual(reopened.run["events"][-1]["resume_step"], 4)
        reopened.resume()
        self.assertEqual(reopened.state, "confirm")
        reopened.confirm()
        reopened.tick(50)
        self.assertNotEqual(load(self.path)["selected"][3], self.original[3])
        self.assertNotIn("retest_index", reopened.run)

    def test_commit_failures_keep_old_selection_and_allow_cancellation(self):
        for state in ("saved", "review"):
            with self.subTest(state=state):
                s = self.s
                s.retest(1, "repeat")
                s.confirm()
                def fail(path, record):
                    if record["state"] == state:
                        raise OSError("full")
                    save(path, record)
                with patch("measurement.runner.save", side_effect=fail), self.assertRaises(OSError):
                    s.tick(50)
                self.assertEqual(load(self.path)["selected"], self.original)
                self.assertEqual(s.state, "fault")
                s.stop()
                self.assertEqual(s.state, "review")
                self.assertEqual(len(s.series()), 6)

    def test_failed_start_or_cancel_can_be_retried_from_the_last_durable_state(self):
        s = self.s
        for action in (lambda: s.retest(1, "again"), s.stop):
            with patch("measurement.runner.save", side_effect=OSError("full")), self.assertRaises(OSError):
                action()
            self.assertEqual(s.run, load(self.path))
            self.assertEqual(s.run["selected"], self.original)
            action()
        self.assertEqual(s.state, "review")

    def test_stop_after_background_retest_commit_keeps_review_available(self):
        job = RunTask(self.s)
        job.retest(1, "repeat")
        job.confirm()
        job.worker.join(3)
        job.stop()
        job.worker.join(3)
        job.poll()
        self.assertEqual(job.state, "review")
        self.assertEqual(len(job.series()), 6)
        self.assertFalse(job.cancel.is_set())


class Sources(TestCase):
    def test_binding_simulation_or_non_wavelength_does_not_start_attempt(self):
        for label in ("# SIM · offline simulation", "# MMC SIM · example", "# sample (deg),Signal",
                      "# Position (mm),Signal", "# wave (index),Signal"):
            with self.subTest(header=label):
                fixture = test_sources.TestSource()
                self.addCleanup(fixture.doCleanups)
                s = fixture.session("file")
                s.begin()
                s.confirm()
                path = s.folder.parent/"20261214113002_det-0_8.csv"
                path.write_text(label+"\n"+"\n".join(f"{130+i},2" for i in range(91)))
                with self.assertRaisesRegex(ValueError, "模拟|波长"):
                    s.bind(path)
                self.assertEqual((s.state, s.run["attempts"]), ("file", []))

    def serial(self):
        fixture = test_background.Background()
        self.addCleanup(fixture.doCleanups)
        s = fixture.start(serial=True)
        while s.state in ("confirm", "scanning"):
            if s.state == "confirm":
                s.confirm()
            fixture.step(s)
        return fixture, s

    def test_serial_retest_needs_connected_matching_calibration_before_writing(self):
        fixture, s = self.serial()
        path = s.folder/"run.json"
        before = path.read_bytes()
        station = s.station
        s.disconnect()
        with self.assertRaisesRegex(ValueError, "设备|机台"):
            s.retest(1, "offline")
        flow = Workflow(s.lib, station, Operations(), simulated=False)
        flow.reopen(path)
        self.addCleanup(flow.reset)
        cal = station.calibration
        station._calibration = None
        self.assertFalse(flow.can_retest(flow.session))
        with self.assertRaisesRegex(ValueError, "校准"):
            flow.retest(1, "missing")
        station._calibration = dict(cal, correction=cal["correction"]+.5)
        station.bench.wave_shift = station._calibration["correction"]
        with self.assertRaisesRegex(ValueError, "校准"):
            flow.retest(1, "changed")
        self.assertEqual(path.read_bytes(), before)
        station._calibration = cal
        station.bench.wave_shift = cal["correction"]
        self.assertTrue(flow.can_retest(flow.session))
        flow.retest(1, "repeat")
        flow.proceed(check=lambda run: True)
        fixture.step(flow.session)
        self.assertEqual(flow.session.state, "review")
        self.assertEqual(len(flow.session.series()), 6)
        flow.retest(2, "again")
        station._calibration = None
        with self.assertRaisesRegex(ValueError, "校准"):
            flow.proceed(check=lambda run: True)
        self.assertEqual(flow.session.state, "confirm")
        flow.session.stop()
        self.assertEqual(flow.session.state, "review")

    def test_stop_after_a_completed_serial_retest_does_not_invalidate_calibration(self):
        _, s = self.serial()
        station = s.station
        calibration = station.calibration
        job = RunTask(s)
        job.retest(1, "repeat")
        job.confirm()
        job.worker.join(4)
        self.assertFalse(job.worker.is_alive())
        job.stop()
        job.worker.join(4)
        job.poll()
        self.assertEqual(job.state, "review")
        self.assertFalse(station.locked)
        self.assertEqual(station.calibration, calibration)
        self.assertTrue(station.bench.ready)
        self.assertEqual(len(job.series()), 6)
