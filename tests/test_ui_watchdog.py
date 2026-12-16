"""Stop independently of Qt dispatch. Never connect to a physical instrument."""
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from offline_axis import Axis
from qt_fixture import WindowCase


class FrozenWindow(WindowCase):
    def test_frozen_ui_cancels_wait_and_blocks_followup_move(self):
        w = self.boot()
        axis = Axis()
        w.scan_queue = ["WAIT 0.25", "MOVE MDA 9"]
        with patch.object(w.motion_controllers, "main_drive_axis", axis):
            w.begin_queue()
            # Intentionally do not dispatch any Qt events.
            self.assertTrue(w.scan.worker.wait(4500))
        self.assertEqual(axis.moves, [])
        self.assertTrue(w.scan.worker.job.cancelled.is_set())
        self.wait_for(lambda: not w.operations.busy)
        self.assertIn("无响应", str(self.errors))
        self.assertFalse(axis.moves)

    def test_frozen_ui_interrupts_inflight_move_without_waiting_for_gui(self):
        w = self.boot()
        axis = Axis()
        stopped = Event()
        axis.stop = Mock(side_effect=stopped.set)
        def move(target, block):
            axis.moves.append(target)
            stopped.wait(5)
        axis.move_to = move
        w.scan_queue = ["MOVE MDA 4", "MOVE MDA 8"]
        with patch.object(w.motion_controllers, "main_drive_axis", axis):
            w.begin_queue()
            try:
                self.assertTrue(stopped.wait(3.5))
                self.assertTrue(w.scan.worker.wait(1000))
            finally:
                stopped.set()
                w.scan.worker.wait(1500)
        self.wait_for(lambda: not w.operations.busy)
        self.assertEqual(axis.moves, [4])
        axis.stop.assert_called_once()
        self.assertIn("无响应", str(self.errors))

    def test_failed_stop_is_visible_and_interlocks_motion(self):
        w = self.boot()
        axis = Axis()
        attempted = Event()

        def stop():
            attempted.set()
            raise OSError("controller offline")

        axis.stop = stop
        axis.move_to = lambda target, block: attempted.wait(3)
        w.scan_queue = ["MOVE MDA 4"]
        with patch.object(w.motion_controllers, "main_drive_axis", axis):
            w.begin_queue()
            self.assertTrue(w.scan.worker.wait(4000))
        self.wait_for(lambda: not w.operations.busy)
        self.assertIn("停止未确认", str(self.errors))
        self.assertIn("controller offline", str(self.errors))
        w.disable_movement_sensitive_buttons(False)
        self.assertFalse(w.move_pos_button.isEnabled())
        self.assertFalse(w.begin_queue_button.isEnabled())
        self.assertNotIn("就绪", w.status_label.text())

    def test_stop_failure_is_reported_while_the_move_is_still_blocked(self):
        w = self.boot()
        axis = Axis()
        release = Event()
        attempted = Event()

        def stop():
            attempted.set()
            raise OSError("no acknowledgement")

        axis.move_to = lambda target, block: release.wait(8)
        axis.stop = stop
        w.scan_queue = ["MOVE MDA 4"]
        with patch.object(w.motion_controllers, "main_drive_axis", axis):
            w.begin_queue()
            try:
                self.assertTrue(attempted.wait(3.5))
                self.wait_for(lambda: "no acknowledgement" in str(self.errors), seconds=1)
                self.assertTrue(w.operations.busy)
                self.assertFalse(w.begin_queue_button.isEnabled())
            finally:
                release.set()
                self.wait_for(lambda: not w.operations.busy)
        self.assertEqual(len(self.errors), 1)
        self.assertFalse(w.begin_queue_button.isEnabled())

    def test_unconsumed_completion_cannot_launch_an_automatic_repeat(self):
        w = self.boot()
        axis = Axis()
        w.scan.hold_seconds = 0
        w.scan_repeats.setValue(1)
        w.end_set_spinbox.setValue(2)
        w.step_set_spinbox.setValue(1)
        with patch.object(w.motion_controllers, "main_drive_axis", axis), patch.object(w, "detectors", [Axis()]):
            w.begin_scan_button.click()
            worker = w.scan.worker
            # Repeats stay in one worker waiting for a fresh pulse.
            self.assertTrue(worker.job.cancelled.wait(3))
            self.assertTrue(worker.wait(1500))
            self.wait_for(lambda: not w.operations.busy)
            self.app.processEvents()
        self.assertIs(w.scan.worker, worker)
        self.assertEqual(w.global_scan_id, 1)
        self.assertIn("无响应", str(self.errors))

    def test_direct_motion_supervised_until_idle(self):
        w = self.boot()
        stopped = Event()
        axis = w.motion_controllers.main_drive_axis
        with patch.object(axis, "move_to"), patch.object(axis, "stop", side_effect=stopped.set):
            w.move_pos_button.click()
            self.assertTrue(stopped.wait(3.5))
            self.wait_for(lambda: not w.operations.busy)
        self.assertIn("无响应", str(self.errors))

    def test_stale_idle_and_delayed_home_failure_do_not_unlock_motion(self):
        from measurement.positions import Frame, Reading
        w = self.boot()
        poller = w.update_position_displays_thread
        poller.quit()
        self.assertTrue(poller.wait(2000))
        prior = poller._generation
        axis = w.motion_controllers.main_drive_axis
        idle = Frame((Reading(1, False, False),) + (None,) * 5, (None,) * 6)
        stopped = Event()

        def stop():
            stopped.set()
            raise RuntimeError("no reply")

        with patch.object(axis, "home"), patch.object(axis, "stop", side_effect=stop):
            w.home_button.click()
            w.receive_positions(prior, idle)
            try:
                self.assertTrue(stopped.wait(3.5))
                self.wait_for(lambda: "no reply" in str(self.errors))
            finally:
                w.receive_positions(poller._generation, idle)
            self.assertFalse(w.operations.busy)
            self.assertFalse(w.home_button.isEnabled())
            self.assertFalse(w.begin_scan_button.isEnabled())
            self.assertNotIn("就绪", w.status_label.text())

    def test_healthy_queue_and_later_idle_do_not_trip(self):
        w = self.boot()
        axis = Axis()
        axis.stop = Mock()
        with patch.object(w.motion_controllers, "main_drive_axis", axis):
            w.scan_queue = ["WAIT 0.25", "MOVE MDA 9", "MOVE MDA 10"]
            w.begin_queue()
            self.wait_for(lambda: not w.operations.busy)
        self.assertEqual(axis.moves, [9, 10])
        self.assertFalse(self.errors)
        axis.stop.assert_not_called()


class WatchdogContract(TestCase):
    def test_long_healthy_operation_closes_without_a_late_stop(self):
        from measurement.watchdog import Heartbeat
        now = [0.]
        source = Heartbeat(timeout=2, clock=lambda: now[0])
        cancel, stop = Event(), Mock()
        with source.arm(cancel, stop) as guard:
            for second in range(1, 11):
                now[0] = second
                source.beat()
                self.assertTrue(guard.check())
        now[0] = 50
        source.beat()
        self.assertFalse(cancel.is_set())
        stop.assert_not_called()

    def test_late_pulse_cannot_reset_expiry_or_cancel_future_task(self):
        from measurement.watchdog import Heartbeat, ControlLost
        now = [0.]
        source = Heartbeat(timeout=2, clock=lambda: now[0])
        cancel, next_cancel = Event(), Event()
        first = source.arm(cancel)
        try:
            now[0] = 2.5
            source.beat()
            with self.assertRaises(ControlLost):
                first.check()
            self.assertTrue(cancel.is_set())
        finally:
            first.close()
        second = source.arm(next_cancel)
        try:
            first.close()
            source.beat()
            second.check()
            self.assertFalse(next_cancel.is_set())
        finally:
            second.close()

    def test_explicit_stop_wakes_command_gate_and_suppresses_watchdog(self):
        from measurement.watchdog import Heartbeat
        cancel, stopped = Event(), Mock()
        source = Heartbeat(timeout=.1)
        guard = source.arm(cancel, stopped)
        try:
            cancel.set()
            self.assertFalse(guard.next_command())
        finally:
            guard.close()
        self.assertFalse(guard.expired)
        stopped.assert_not_called()
