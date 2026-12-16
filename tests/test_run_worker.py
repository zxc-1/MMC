"""No Qt or serial hardware. Use the same background mode as the desktop."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, get_ident
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

from measurement.method import Library, load, save
from measurement.operations import Operations
from measurement.station import Station
from measurement.workflow import Workflow


class StandaloneRun(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.flow = Workflow(Library(Path(root.name)), Station(), Operations(), simulated=True)
        self.assertTrue(hasattr(self.flow, 'background'), "desktop needs independent execution")
        self.flow.background = True
        fields = dict(sample="X", batch="", machine="SIM", size="1", operator="test")
        self.flow.launch(0, fields, live=False, check=None)
        self.s = self.flow.session
        self.addCleanup(self.shutdown)

    def shutdown(self):
        if self.s.state in ('scanning', 'stopping'):
            self.s.stop()
            self.s.worker.join(4)
            self.flow.poll()
        self.flow.reset()

    def test_without_polling_files_are_committed_and_confirmation_is_a_barrier(self):
        caller = get_ident()
        writers = []
        def record(path, data):
            writers.append(get_ident())
            save(path, data)
        with patch("measurement.runner.save", side_effect=record):
            self.flow.proceed()
            self.s.worker.join(4)
            self.assertFalse(self.s.worker.is_alive())
        self.assertTrue(writers)
        self.assertNotIn(caller, writers)
        data = load(self.s.folder / "run.json")
        self.assertEqual((data["state"], data["cursor"]), ("confirm", 1))
        self.assertTrue((self.s.folder / data["selected"][0]["path"]).is_file())
        self.assertEqual(len(data["attempts"]), 1)
        self.assertTrue(self.flow.poll())
        self.flow.proceed()
        self.s.worker.join(4)
        self.flow.poll()
        self.assertEqual(self.s.state, "confirm")
        self.assertEqual(self.s.run["cursor"], 3)
        self.assertTrue(self.s.run["selected"][2])
        self.assertEqual(self.s.run["plan"][2]["role"], "B")

    def test_slow_flush_does_not_block_poll_or_stop_and_cannot_resume(self):
        entered, release = Event(), Event()
        def flush(fd):
            entered.set()
            release.wait(4)
        with patch("measurement.runner.os.fsync", side_effect=flush):
            self.flow.proceed()
            try:
                self.assertTrue(entered.wait(3))
                start = monotonic()
                self.flow.poll()
                self.s.stop()
                self.assertLess(monotonic()-start, .25)
                self.assertTrue(self.flow.operations.busy)
                self.assertEqual(self.s.state, "stopping")
            finally:
                release.set()
                self.s.worker.join(4)
        self.flow.poll()
        self.assertEqual(self.s.state, "stopped")
        self.assertIsNone(self.s.run["selected"][0])
        self.assertEqual(self.s.run["attempts"][0]["state"], "interrupted")
        self.assertEqual(self.s.run["cursor"], 0)

    def test_pause_at_scan_boundary_needs_no_ui_polling(self):
        self.flow.proceed()
        self.s.pause()
        self.s.worker.join(4)
        self.flow.poll()
        self.assertEqual(self.s.state, "paused")
        self.assertEqual(self.s.run["cursor"], 1)

    def test_stop_after_worker_completion_before_poll_does_not_reopen_switch(self):
        self.flow.proceed()
        self.s.worker.join(4)
        self.assertFalse(self.s.worker.is_alive())
        self.s.stop()
        self.s.worker.join(4)
        self.flow.poll()
        self.assertEqual(self.s.state, "stopped")
        self.assertEqual(len(self.s.run["attempts"]), 1)
        self.assertTrue(self.s.run["selected"][0])
        self.assertEqual(load(self.s.folder / "run.json")["state"], "stopped")

    def test_delayed_poll_does_not_hide_the_first_background_transition(self):
        self.flow.proceed()
        self.s.worker.join(4)
        self.flow.poll()
        self.flow.proceed()
        self.s.worker.join(4)
        self.flow.poll()
        self.assertEqual(self.s.run["cursor"], 3)
        self.assertEqual(self.s.run["plan"][2]["role"], "B")
        self.assertTrue(any("背景光自动" in row["message"] for row in self.s.run["events"]))

    def test_write_failure_reported_once_and_never_advances(self):
        with patch("measurement.runner.os.fsync", side_effect=OSError("disk full")):
            self.flow.proceed()
            self.s.worker.join(4)
        with self.assertRaisesRegex(OSError, "disk full"):
            self.flow.poll()
        self.assertIsNone(self.flow.poll())
        self.assertEqual(self.s.state, "fault")
        self.assertFalse(any(self.s.run["selected"]))
