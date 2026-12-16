"""Original Qt scan execution with offline instrument doubles."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer
from time import monotonic
from types import SimpleNamespace

from offline_axis import Axis
from utilities_qt.scan import Scan
from measurement.operations import Operations


class Number:
    def __init__(self, x):
        self.x = x

    def value(self):
        return self.x

    currentIndex = value

    def setValue(self, x):
        self.x = x

    setCurrentIndex = setValue


class OriginalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.errors, self.commits, self.points = [], [], []
        self.axis = Axis()
        self.det = Axis()
        self.done = 0
        self.ui = u = SimpleNamespace(
            operations=Operations(), global_scan_id=2, mes_sign=1, zero_ofst=0,
            scan_start_delay=0,
            autosave_data_bool=True, data_save_directory=tmp.name + "/",
            detectors=[self.det], motion_controllers=SimpleNamespace(
                main_drive_axis=self.axis, sample_rotation_axis=Axis(),
                sample_translation_axis=Axis(), detector_rotation_axis=Axis()),
            scan_progress=lambda *a: None, scan_status_update=lambda *a: None,
            scan_complete=self.finish, scan_data_begin=lambda *a: None,
            scan_data_update=lambda *a: self.points.append(a),
            scan_data_complete=self.submit, disable_movement_sensitive_buttons=lambda x: None,
            QMessageBoxCritical=lambda *a: self.errors.append(a),
            enabled_detectors=Number(0), scan_type_combo=Number(0),
            start_set_spinbox=Number(1), end_set_spinbox=Number(2), step_set_spinbox=Number(1))
        for suffix in ("_2", "_3"):
            for key in ("start", "end", "step"):
                setattr(u, key + "_set_spinbox" + suffix, Number(11))
        self.scan = u.scan = Scan(u)
        self.scan.hold_seconds = 0

    def execute(self, queue=None, *, cancel=False):
        self.scan.prepare(queue=queue)
        if cancel:
            self.scan.cancel()
        self.scan.worker.run()
        self.scan._finished()

    def submit(self, detector, idx, axis, folder):
        self.commits.append((idx, axis, folder))
        self.ui.global_scan_id += 1

    def finish(self):
        self.done += 1

    def test_strict_grid(self):
        self.assertTrue(hasattr(Scan, "wavelengths"))
        grid = Scan.wavelengths
        self.assertEqual(grid(1, 1.3, .1), [1, 1.1, 1.2, 1.3])
        self.assertEqual(grid(2, 1, -.5), [2, 1.5, 1])
        self.assertEqual(grid(2, 1, .5), [2, 1.5, 1])
        self.assertEqual(grid(5, 5, 2), [5, 5])
        for args in [(1, 2, 0), (1, 2, .3), (1, 2, -.5), (1, 2, 1e-20),
                     (1, 1, .1), (float("nan"), 1, 1)]:
            with self.assertRaises(ValueError):
                grid(*args)

    def test_zero_step(self):
        self.ui.step_set_spinbox.setValue(0)
        self.execute()
        self.assertTrue(not self.scan.isRunning())
        self.assertEqual(self.done, 1)
        self.assertTrue(self.errors)
        self.assertFalse(self.axis.moves or self.commits or list(self.root.iterdir()))

    def test_cancelled_scan_no_complete_data(self):
        self.execute(cancel=True)
        self.assertFalse(self.commits or self.axis.moves)
        self.assertTrue(not self.scan.isRunning())
        self.assertFalse(list(self.root.glob("*.csv")))

    def test_move_error(self):
        def fault(target, block):
            if target == 2:
                raise OSError("motion error")
            self.axis.moves.append(target)
        self.axis.move_to = fault
        self.execute()
        self.assertTrue(self.errors)
        self.assertFalse(self.commits)
        self.assertEqual(len(self.points), 1)
        self.assertFalse(list(self.root.glob("*.csv")))
        self.assertTrue(list(self.root.glob("*.part")))

    def test_bad_read(self):
        self.det.detect = lambda: float("nan")
        self.execute()
        self.assertFalse(self.commits or self.points)
        self.assertTrue(self.errors)
        self.assertTrue(not self.scan.isRunning())

    def test_stop_during_wait(self):
        self.assertTrue(hasattr(self.scan, "cancel"))
        t = Timer(.04, self.scan.cancel)
        start = monotonic()
        t.start()

        self.execute(["WAIT 2", "MOVE MDA 4"])
        t.join()
        self.assertLess(monotonic() - start, 1)
        self.assertFalse(self.axis.moves)
        self.execute(["MOVE MDA 5"])

        self.assertEqual(self.axis.moves, [5])

    def test_stop_during_move(self):
        def move(x, block):
            self.axis.moves.append(x)
            self.scan.cancel()
        self.axis.move_to = move
        self.execute(["MOVE MDA 2", "MOVE MDA 4"])

        self.assertEqual(self.axis.moves, [2])

    def test_queue_angle_and_savenext(self):
        self.ui.autosave_data_bool = False
        folder = str(self.root / "two words")
        self.execute(["SAVENEXT " + folder, "RUN STA 2 4 1", "RUN DRA 5 7 1"])

        self.assertFalse(self.errors)
        self.assertEqual(self.commits, [(2, "sample", folder), (3, "detector", None)])
        self.assertEqual(self.ui.start_set_spinbox_2.value(), 2)
        self.assertEqual(self.ui.start_set_spinbox_3.value(), 5)
        self.assertEqual(self.ui.start_set_spinbox.value(), 1)
        self.assertFalse(self.axis.moves)
        self.assertEqual(self.done, 1)
        self.assertTrue(not self.scan.isRunning() and self.scan.success)

    def test_failed_write_stops_before_subsequent_move(self):
        from unittest.mock import patch
        for failure in (OSError("disk full"), TimeoutError("disk timeout")):
            with patch("os.fsync", side_effect=failure):
                self.execute(["RUN MDA 1 2 1", "MOVE MDA 7"])
            self.assertFalse(self.scan.success)
            self.assertNotIn(7, self.axis.moves)
            self.assertEqual(self.done, len(self.errors))
            self.assertFalse(list(self.root.glob("*.csv")))
            self.assertEqual(self.commits, [])
            self.assertEqual(self.ui.global_scan_id, 2)
