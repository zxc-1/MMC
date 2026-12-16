"""Cross-adapter behaviour and architecture checks, without Qt."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from measurement.operations import Runtime
from measurement.positions import Frame, Reading


ROOT = Path(__file__).resolve().parents[1]


class ControlBoundary(TestCase):
    def runtime(self):
        runtime = Runtime(Mock(owner=None))
        self.assertTrue(hasattr(runtime, "control"), "设备指令还在界面层分发")
        return runtime

    def test_one_owner_routes_recipe_and_manual_stop(self):
        runtime = self.runtime()
        port = Mock()
        flow = SimpleNamespace(session=None)
        runtime.control.bind(port, flow)
        runtime.control.stop()
        port.stop.assert_called_once_with()
        flow.session = Mock(state="scanning")
        runtime.control.stop()
        flow.session.stop.assert_called_once_with()
        flow.session.state = "stopping"
        runtime.control.stop()
        flow.session.stop.assert_called_once_with()
        port.stop.assert_called_once_with()

    def test_interlock_rejects_new_commands_and_rebinding_until_released(self):
        runtime = self.runtime()
        port = Mock()
        runtime.control.bind(port, SimpleNamespace(session=None))
        with runtime.operations.claim("queue"):
            with self.assertRaises(RuntimeError):
                runtime.control.bind(Mock(), None)
            with self.assertRaises(RuntimeError):
                runtime.control.move("mda", 4, None)
        port.move.assert_not_called()
        runtime.control.move("mda", 4, None)
        port.move.assert_called_once_with("mda", 4, None)

    def test_motion_state_and_home_completion_are_owned_without_a_window(self):
        runtime = self.runtime()
        runtime.motion.homing = True
        incomplete = Frame((None,), ("offline",))
        event = runtime.observe(incomplete)
        self.assertTrue(runtime.motion.moving)
        self.assertFalse(event.home_finished)
        self.assertEqual(event.errors, ("offline",))
        idle = Frame((Reading(12, False, False),), (None,))
        event = runtime.observe(idle)
        self.assertTrue(event.home_finished)
        self.assertFalse(runtime.motion.moving)
        self.assertFalse(runtime.observe(idle).home_finished)

    def test_both_connection_types_roll_back_before_reuse(self):
        for profile in (None, {"machine": "checked"}):
            runtime = self.runtime()
            link = runtime.link
            device = Mock(profile=profile)
            device.cancelled.is_set.return_value = True
            link.prepare(device)
            self.assertTrue(link.connecting)
            with self.assertRaises(RuntimeError):
                link.prepare(Mock())
            self.assertFalse(link.accept(device))
            device.close.assert_called_once_with()
            self.assertFalse(link.connecting)
            self.assertFalse(runtime.operations.busy)

    def test_late_callback_cannot_publish_or_discard_the_current_devices(self):
        runtime = self.runtime()
        device, late = Mock(profile=None), Mock(profile=None)
        device.cancelled.is_set.return_value = False
        runtime.link.prepare(device)
        self.assertFalse(runtime.link.accept(late))
        self.assertTrue(runtime.link.connecting)
        self.assertTrue(runtime.link.accept(device))
        self.assertFalse(runtime.link.connecting)
        self.assertTrue(runtime.link.connected)
        runtime.link.disconnect()
        self.assertFalse(runtime.link.connected)
        device.close.assert_called_once_with()

    def test_qt_does_not_select_device_paths_or_own_machine_state(self):
        bad = []
        methods = {"stop_master_button_pressed", "start_manual", "begin_queue", "move",
                   "request_home", "receive_positions", "control_pulse"}
        for name in ("mmc.py", "utilities_qt/axis_actions.py", "utilities_qt/scan_events.py",
                     "utilities_qt/device_manager.py"):
            tree = ast.parse((ROOT/name).read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
                    if node.attr in {"moving", "homing_started", "position_errors", "connecting_devices"}:
                        bad.append((name, node.lineno, node.attr))
                if isinstance(node, ast.FunctionDef) and node.name in methods:
                    for expr in ast.walk(node):
                        if isinstance(expr, ast.Attribute) and expr.attr in {
                                "station_controls", "motion_controllers", "cancel", "claim", "session"}:
                            bad.append((name, expr.lineno, expr.attr))
        self.assertEqual(bad, [])

    def test_a_failed_old_request_cannot_release_a_new_connection(self):
        runtime = self.runtime()
        link = runtime.link
        first, second = Mock(profile=None), Mock(profile=None)
        link.prepare(first)
        link.failed()
        link.disconnect()
        link.prepare(second)
        self.assertTrue(hasattr(link, "pending"))
        self.assertFalse(link.failed(first))
        self.assertIs(link.pending, second)
        self.assertTrue(link.connecting)
        self.assertEqual(runtime.operations.owner, "connect")
        self.assertTrue(link.failed(second))
        self.assertFalse(runtime.operations.busy)

    def test_disconnect_invalidates_the_command_port(self):
        runtime = self.runtime()
        link = runtime.link
        device = Mock(profile=None)
        device.cancelled.is_set.return_value = False
        link.prepare(device)
        self.assertTrue(link.accept(device))
        port = Mock()
        runtime.control.bind(port, None)
        link.disconnect()
        with self.assertRaises(RuntimeError):
            runtime.control.move("mda", 10, None)
        port.move.assert_not_called()

    def test_no_direct_stops_or_inline_writes_from_desktop_actions(self):
        for name in ("recipe_ui", "station_controls", "scan_events"):
            path = ROOT / "utilities_qt" / (name + ".py")
            calls = [ast.unparse(n.func) for n in ast.walk(ast.parse(path.read_text()))
                     if isinstance(n, ast.Call)]
            self.assertEqual(set(calls).intersection({
                "self.session.stop", "self.jobs.cancel", "request.write", "export_trace"}), set(), name)

    def test_runtime_controls_shutdown_while_acquiring_or_stopping(self):
        runtime = self.runtime()
        flow = SimpleNamespace(session=Mock(state="scanning"))
        runtime.control.bind(Mock(), flow)
        with runtime.operations.claim("recipe"):
            self.assertFalse(runtime.can_close)
            flow.session.state = "stopping"
            self.assertFalse(runtime.can_close)
            flow.session.state = "confirm"
            self.assertTrue(runtime.can_close)

    def test_a_failed_close_never_leaves_a_usable_controller(self):
        runtime = self.runtime()
        device = Mock(profile=None)
        device.cancelled.is_set.return_value = False
        runtime.link.prepare(device)
        runtime.link.accept(device)
        runtime.control.bind(Mock(), None)
        device.close.side_effect = [OSError("port busy"), None]
        with self.assertRaises(OSError):
            runtime.link.disconnect()
        self.assertFalse(runtime.link.connected)
        self.assertIs(runtime.link.device, device)
        with self.assertRaises(RuntimeError):
            runtime.control.move("mda", 4, None)
        runtime.link.disconnect()
        self.assertIsNone(runtime.link.device)
