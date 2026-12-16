"""Regression cases for task ownership, coordinate metadata and partial scans."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from measurement.acquisition import Acquisition, Equipment, Events, Settings, ScanAxis, SampleScanType
from measurement.station import Station
from measurement.tasks import StationTasks
from measurement.manual_log import read_scan
from measurement.reference import Reference
from offline_axis import Axis
from qt_fixture import WindowCase
import test_profile_window
from test_wavelength import calibrate_fixture


def window(test, cls=WindowCase):
    case = cls()
    test.addCleanup(case.doCleanups)
    case.setUp()
    w = case.connect() if cls is test_profile_window.ProfileWindow else case.boot()
    case.wait_for(lambda: not w.manual_busy())
    return case, w


def scan(case, w, limits, values):
    from drivers.mp_789a_4 import MP_789A_4
    for spin, value in zip(w.workspace.manual.ranges[0], limits):
        spin.setValue(value)
    w.scan.hold_seconds = 0
    with patch.object(MP_789A_4, "WR_DLY", 0), patch.object(w.detectors[0], "detect", side_effect=values):
        w.begin_scan_button.click()
        case.wait_for(lambda: not w.manual_busy() and not w.scanRunning, 10)


class ManualIntegrity(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_stop_after_station_release(self):
        t, w = window(self, test_profile_window.ProfileWindow)
        station = w.station
        dest = t.root / "test-output"
        dest.mkdir()
        w.data_save_directory = str(dest)
        w.autosave_data_bool = True
        self.assertEqual(calibrate_fixture(station, t.root, 161)["correction"], .2)
        w.scan_queue = ["READ"]
        w.begin_queue()
        worker = w.station_controls.jobs.thread
        worker.join(1.5)  # Order the stop before the next GUI poll.
        self.assertFalse(worker.is_alive())
        self.assertIsNone(station.owner)
        w.master_stop_button.click()
        t.wait_for(lambda: not w.manual_busy())
        self.assertFalse(station.cancel.is_set())
        self.assertTrue(w.begin_scan_button.isEnabled())
        for spin, value in zip((w.start_set_spinbox, w.end_set_spinbox, w.step_set_spinbox), (130, 131, 1)):
            spin.setValue(value)
        w.begin_scan_button.click()
        t.wait_for(lambda: not w.manual_busy())
        self.assertFalse(station.locked)
        txt = next(dest.glob("*_det-*.csv")).read_text(encoding="utf-8")
        self.assertEqual(station.bench.wave_shift, .2)
        self.assertIn(station.calibration["id"], txt)

    def test_interrupted_reference_is_not_exportable(self):
        t, w = window(self)
        w.ref0_data = dict(x=[0, 1, 2], y=[10, 10, 10])
        w.fir_order_ref_op.setCurrentIndex(0)
        w.ref_enact.click()
        scan(t, w, (1, 1, 3), [5, OSError("test read failure")])
        self.assertIn("test read failure", str(t.errors))
        store = w.table_result.store
        self.assertFalse(store.ready((0, 0)))
        w.ref_reset.click()
        scan(t, w, (6, 8, 1), [42, 42, 42])
        self.assertNotIn((0, 0), store.records)

    def test_fixed_position_matches_reference(self):
        t, w = window(self)
        scan(t, w, (1, 1, 3), [10] * 3)
        w.table_tabs.setCurrentIndex(1)
        w.table_list[0].selectRow(0)
        t.app.processEvents()
        w.fir_order_ref_set.click()
        w.fir_order_ref_op.setCurrentIndex(1)
        w.ref_enact.click()
        self.assertTrue(w.reference_active)
        scan(t, w, (200, 200, 3), [5] * 3)
        result = w.table_result.store
        self.assertFalse(result.ready((1, 0)), f"cross-position result={result.records.get((1, 0))}")

    def test_late_cancel_cannot_stop_new_owner_of_same_kind(self):
        station = Station()
        jobs = StationTasks(station, self.root)
        jobs.manual([dict(op="READ")], {})
        jobs.thread.join(2)
        self.assertIsNone(station.owner)
        station.claim("manual")
        jobs.cancel()
        self.assertFalse(station.cancel.is_set())
        station.release("manual")
        self.assertTrue(jobs.poll(lambda event: None))

    def test_all_targets_checked_before_any_move(self):
        from utilities import log
        self.enterContext(patch.object(log, "LOG_LEVEL_TERMINAL", 99))
        from middleware import MotionController
        from drivers.mp_789a_4 import MP_789A_4
        with patch.object(MP_789A_4, "WR_DLY", 0):
            axis = MotionController(True, MotionController.SupportedDevices[1])
            axis.set_limits(10, 1)
            axis.set_steps_per_value(100)
            for command in ("RUN MDA 8 12 1", "RUN MDA 1 2 1", "MOVE MDA 11", "RUN T2T 5 6 1"):
                with self.subTest(command=command):
                    sample = Axis()
                    job = Acquisition(Equipment(axis, sample, None, axis, (Axis(),)),
                                      Settings(0, hold=0, simulated=True), Events())
                    with patch.object(axis, "move_to", wraps=axis.move_to) as motion:
                        with self.assertRaisesRegex(Exception, "limit|越界|行程"):
                            if "T2T" in command:
                                job.execute(ScanAxis.SAMPLE, SampleScanType.THETA2THETA, (5, 6, 1))
                            else:
                                job.queue(["MOVE MDA 5", command])
                        self.assertEqual(motion.call_count, 0)
                        self.assertFalse(sample.moves)

    def test_raw_position_uses_own_offset_once(self):
        axis = Axis()
        axis.get_offset = lambda: 2
        job = Acquisition(Equipment(Axis(), axis, None, None, (Axis(),)),
                          Settings(0, offset=5, hold=0, directory=self.root, simulated=True), Events())
        job.queue(["RUN SRA 10 11 1"])
        text = next(self.root.glob("*_data.csv")).read_text(encoding="utf-8")
        rows = [line.split(",") for line in text.splitlines() if not line.startswith("#")]
        self.assertEqual([(float(a), float(b)) for a,b,_ in rows], [(10, 12), (11, 13)])

    def test_two_axis_archive_preserves_angles_and_index(self):
        t, w = window(self, test_profile_window.ProfileWindow)
        w.scan_queue = ["RUN T2T 10 11 1", "RUN T2T 12 12 2"]
        w.begin_queue()
        t.wait_for(lambda: not w.manual_busy())
        self.assertFalse(t.errors)
        path = next(t.root.rglob("manual.json"))
        for index, angles in enumerate(([(10,20),(11,22)], [(12,24)]*2)):
            record, points = read_scan(path,index)
            data = (path.parent/record["path"]).read_text(encoding="utf-8")
            rows = [line.split(",") for line in data.splitlines() if not line.startswith("#")]
            self.assertEqual([(float(a), float(b)) for a, b, *_ in rows], angles)
            self.assertEqual([x for x, _ in points], [0, 1] if index else [10, 11])

    def test_dual_reference_requires_matching_axes_and_position(self):
        a = dict(x=[0,1], y=[1,1], axis="sample", fixed_position=10)
        for b in (dict(a, axis="detector"), dict(a, fixed_position=11)):
            with self.assertRaises(ValueError):
                Reference.dual(a,b,0,1)

    def test_reset_or_short_scan_cannot_publish_partial_reference(self):
        t, w = window(self)
        for n in (0, 1):
            w.ref0_data = dict(x=[0, 1, 2], y=[10, 10, 10])
            w.ref_enact.click()
            w.scan_data_begin(0, 0, n, dict(scan_id=n, axis="wave"))
            w.scan_data_update(0, n, 0, 0, 7)
            if not n:
                w.ref_reset.click()
                w.scan_data_update(0, n, 0, 1, 9)
            w.scan_data_complete(0, n, "main")
            self.assertTrue(w.table_list[0].store.ready((n, 0)))
            self.assertNotIn((n, 0), w.table_result.store.records)

    def test_two_axis_archive_uses_reported_positions(self):
        from measurement.manual_log import ScanLog
        from measurement.manual_control import execute
        from threading import Event
        rows = [dict(op="RUN", axis="theta2theta", start=1, stop=2, step=1)]
        with ScanLog(self.root, None, {}, rows) as log:
            for event in execute(None, rows, {}, Event()):
                if event["kind"] == "point":
                    event["positions"].update(sample=1.02, detector=2.07)
                log.accept(event)
        self.assertIn("1.02,2.07,", log.dest.read_text())
        self.assertEqual([x for x,_ in read_scan(log.path,0)[1]], [1,2])

    def test_history_export_identifies_coordinates(self):
        from measurement.manual_log import ScanLog
        from measurement.manual_control import execute
        from threading import Event
        from utilities_qt.result_ui import ScanDialog
        t, w = window(self)
        for axis, stop, unit in [("wave", 2, "nm"), ("sample", 2, "deg"), ("wave", 1, "index")]:
            rows = [dict(op="RUN", axis=axis, start=1, stop=stop, step=1)]
            with ScanLog(self.root, None, {}, rows) as log:
                for event in execute(None, rows, {}, Event()):
                    log.accept(event)
            dialog = ScanDialog(w.recipe, log.path)
            self.addCleanup(dialog.deleteLater)
            dest = self.root / (unit + ".csv")
            with patch("PyQt5.QtWidgets.QFileDialog.getSaveFileName", return_value=(str(dest), "")):
                dialog.export()
            self.assertIn(f"# {axis} ({unit}),", dest.read_text(encoding="utf-8"))

    def test_untraceable_shift_cannot_be_used_for_another_manual_scan(self):
        t, w = window(self, test_profile_window.ProfileWindow)
        station = w.station
        calibrate_fixture(station, t.root, 161)
        station._calibration = None
        try:
            with self.assertRaisesRegex(ValueError, "校准"):
                station.claim("manual")
        finally:
            if station.owner:
                station.release("manual")
