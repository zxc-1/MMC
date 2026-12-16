"""Application behavior with no Qt, GUI event loop, numpy or instrument drivers."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from offline_axis import Axis
from measurement.acquisition import Acquisition, Equipment, Events, Settings


class ScanPersistence(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.axis = Axis()
        self.notices = []

    def job(self, directory=None, which=0):
        return Acquisition(Equipment(self.axis, None, None, None, (Axis(), Axis())),
                           Settings(9, which=which, directory=directory, hold=0, simulated=True),
                           Events(commit=lambda *args: self.notices.append(args)))

    def test_no_gui_receipt_or_event_listener_needed(self):
        job = Acquisition(Equipment(self.axis, None, None, None, (Axis(),)),
                          Settings(8, directory=self.root, hold=0), Events())
        job.queue(["RUN MDA 2 1 1", "RUN MDA 4 5 1"])
        self.assertEqual(job.number, 10)
        for n in (8, 9):
            self.assertEqual(len(list(self.root.glob(f"*_det-0_{n}.csv"))), 1)

    def test_one_shot_and_channel_numbers(self):
        folder = self.root / "保存 测量"
        job = self.job(which=2)
        job.queue([f'SAVENEXT "{folder}"', "RUN MDA 5 5 2", "RUN MDA 6 7 1"])
        path, = folder.glob("*.csv")
        self.assertTrue(path.name.endswith("_det-1_9.csv"))
        lines = path.read_text().splitlines()
        self.assertIn("SIM", lines[0])
        self.assertEqual([float(row.split(",")[0]) for row in lines if not row.startswith("#")], [0, 1])
        self.assertEqual([n[1] for n in self.notices], [9,10])
        self.assertEqual(job.number, 11)

    def test_disk_failure_stops_remaining_queue_without_publication(self):
        job = self.job(self.root)
        with patch("os.fsync", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                job.queue(["RUN MDA 1 2 1", "MOVE MDA 99"])
        self.assertEqual(job.number, 9)
        self.assertNotIn(99, self.axis.moves)
        self.assertFalse(self.notices or list(self.root.glob("*.csv")))

    def test_manual_selection_and_views_are_isolated(self):
        from measurement.workspace import WorkspaceState
        first, other = WorkspaceState(), WorkspaceState()
        first.set_table(2)
        self.assertTrue(first.navigate(2, busy=False, run=None))
        self.assertFalse(first.can_plot(2))
        self.assertTrue(first.navigate(0, busy=False, run=None))
        self.assertTrue(first.can_plot(2))
        self.assertFalse(first.navigate(1, busy=True, run=None))
        self.assertFalse(first.navigate(2, busy=False, run='scanning'))
        first.set_recipe(True)
        self.assertFalse(first.can_plot(2))
        self.assertTrue(first.navigate(2, busy=False, run='review'))
        self.assertTrue(first.navigate(0, busy=False, run='review'))
        self.assertTrue(first.recipe)
        self.assertFalse(other.recipe)
        self.assertNotEqual(other.table, first.table)

    def test_profiled_manual_worker_exports_without_poll(self):
        from measurement.station import Station
        from measurement.tasks import StationTasks
        from measurement.manual_control import parse_queue
        root = self.root / "archive"
        root.mkdir()
        csv = self.root / "data"
        tasks = StationTasks(Station(), root)
        tasks.manual(parse_queue("RUN MDA 1 3 1"), dict(avg=1, delay=0, settle=0),
                     output=csv, first_id=7)
        tasks.thread.join(3)
        self.assertFalse(tasks.thread.is_alive())
        self.assertIsNone(tasks.error)
        self.assertEqual(len(list(csv.glob("*_det-0_7.csv"))), 1)

    def test_multi_detector_publish_failure_leaves_no_complete_files(self):
        job = self.job(self.root)
        from measurement import scan_output
        publish = scan_output.publish_new
        def faulty(source, target):
            if "_det-1_" in target.name:
                raise OSError("second channel")
            publish(source, target)
        with patch.object(scan_output, "publish_new", side_effect=faulty):
            with self.assertRaisesRegex(OSError, "second channel"):
                job.queue(["RUN MDA 2 3 1", "MOVE MDA 99"])
        self.assertFalse(self.notices or list(self.root.glob("*.csv")))
        self.assertEqual(job.number, 9)
        self.assertNotIn(99, self.axis.moves)

    def test_chart_owner_must_match_when_leaving(self):
        from measurement.workspace import WorkspaceState
        state = WorkspaceState()
        state.borrow("history")
        self.assertFalse(state.can_plot(0))
        with self.assertRaises(RuntimeError):
            state.borrow("dialog")
        with self.assertRaises(RuntimeError):
            state.release("dialog")
        self.assertFalse(state.can_plot(0))
        state.release("history")
        self.assertTrue(state.can_plot(0))
