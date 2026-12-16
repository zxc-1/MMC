"""Device ownership, stop and completion contracts run without Qt."""
import ast
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from measurement import operations
from measurement.positions import Frame, Reading
from measurement.watchdog import Heartbeat


class DeviceRuntime(TestCase):
    def runtime(self):
        self.assertTrue(hasattr(operations, "Motion"), "运动生命周期仍由主窗控制")
        self.ops = operations.Operations()
        return operations.Motion(self.ops, Heartbeat(timeout=5))

    def test_idle_report_after_command_is_the_release_boundary(self):
        motion = self.runtime()
        axis = Mock()
        motion.move(axis, 19)
        axis.move_to.assert_called_once_with(19, False)
        self.assertEqual(self.ops.owner, "motion")
        with self.assertRaises(RuntimeError):
            self.ops.claim("recipe")
        motion.observe(Frame((None,), ("offline",)))
        self.assertTrue(self.ops.busy)
        motion.observe(Frame((Reading(19, False, False),), (None,)))
        self.assertFalse(self.ops.busy)
        self.assertIsNone(motion.guard)

    def test_group_home_and_stop_fail_closed(self):
        motion = self.runtime()
        a, b = Mock(), Mock()
        motion.home([("a", a), ("b", b)])
        a.home.assert_called_once()
        b.home.assert_called_once()
        a.stop.side_effect = OSError("offline")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            motion.stop()
        b.stop.assert_called_once()
        motion.observe(Frame((Reading(0, False, False),), (None,)))
        self.assertFalse(self.ops.busy)
        with self.assertRaises(RuntimeError):
            self.ops.claim("queue")

    def test_control_dependencies_and_driver_calls_stay_out_of_main_window(self):
        root = Path(__file__).resolve().parents[1]
        tree = ast.parse((root/"mmc.py").read_text(encoding="utf-8-sig"))
        imports = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse({n for n in imports if n and n.startswith("drivers")})
        calls = {n.func.attr for n in ast.walk(tree)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        self.assertFalse(calls.intersection({"claim", "release", "acknowledge_stop", "move_to", "home"}))
        for name in ("axis_actions", "scan_events"):
            tree = ast.parse((root/"utilities_qt"/(name+".py")).read_text())
            self.assertFalse([n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
                              and isinstance(n.func, ast.Attribute) and n.func.attr == "move_to"])

    def test_desktop_timer_does_not_advance_acquisition(self):
        root = Path(__file__).resolve().parents[1]
        for file in (root/"utilities_qt").glob("*.py"):
            tree = ast.parse(file.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertNotIn(ast.unparse(node.func), ("self.workflow.tick", "self.session.tick",
                                                             "self.session.advance", "self.session.finish"))

    def test_legacy_window_slots_do_not_open_files_or_control_calibration(self):
        root = Path(__file__).resolve().parents[1]
        tree = ast.parse((root / "mmc.py").read_text(encoding="utf-8-sig"))
        main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MMC_Main")
        calls = {ast.unparse(n.func).split(".")[-1] for n in ast.walk(main)
                 if isinstance(n, ast.Call) and ast.unparse(n.func) != "webbrowser.open"}
        self.assertFalse(calls.intersection({"open", "get_steps_per_nm", "set_steps_per_value",
                                             "load_config_devman", "save_config_devman"}))

    def test_desktop_adapters_do_not_claim_device_or_advance_runs(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("scan", "station_controls", "scan_events", "axis_actions"):
            tree = ast.parse((root / "utilities_qt" / (name+".py")).read_text())
            calls = {ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
            self.assertFalse({c for c in calls if c.endswith((".claim", ".release", ".cancel.set",
                                                              ".motion_blocked", "QTimer.singleShot"))}, name)
