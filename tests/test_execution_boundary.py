"""Integration contracts across the application and the original MMC interface."""
import ast
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


class BoundaryTests(unittest.TestCase):
    def test_queue_is_checked_before_any_motion(self):
        from measurement.acquisition import parse_queue
        with self.assertRaisesRegex(ValueError, "3"):
            parse_queue(["MOVE MDA 5", "# comment", "RUN MDA 1 3 0"])

    def test_one_owner_even_during_confirmation(self):
        from measurement.operations import Operations
        ops = Operations()
        with ops.claim("recipe"):
            with self.assertRaises(RuntimeError):
                with ops.claim("queue"):
                    self.fail("Second owner")
        with ops.claim("manual"):
            self.assertTrue(ops.busy)
        self.assertFalse(ops.busy)

    def test_no_window_access_in_workers(self):
        for path in ["scan.py", "update_position_displays.py", "connect_devices.py"]:
            tree = ast.parse(Path("utilities_qt", path).read_text(encoding="utf-8-sig"))
            for cls in (node for node in tree.body if isinstance(node, ast.ClassDef)):
                if any(ast.unparse(base).endswith("QThread") for base in cls.bases):
                    for node in ast.walk(cls):
                        if isinstance(node, ast.Attribute):
                            self.assertNotIn(node.attr, ["other", "host", "window", "scanRunning"], path)

    def test_original_designer_controls_have_one_name(self):
        files = [Path("mmc.py"), *Path("utilities_qt").glob("*.py")]
        offenders = [f.name for f in files if any(key in f.read_text(encoding="utf-8-sig")
                    for key in ("UIE_mgw_", "UIE_dmw_", "UIE_mcw_", "UIEL_"))]
        self.assertEqual(offenders, [])

    def test_core_loads_without_site_packages(self):
        result = subprocess.run([sys.executable, "-B", "-S", "-c",
            "from measurement import acquisition, operations, positions, workflow"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_poll_fault_does_not_report_idle_or_hide_other_axes(self):
        from measurement.positions import poll
        good = SimpleNamespace(is_moving=lambda: True, is_homing=lambda: False, get_position=lambda: 42.0)
        def fault():
            raise OSError("offline")
        bad = SimpleNamespace(is_moving=fault)
        state = poll((bad, None, good, None, None, None))
        self.assertFalse(state.idle)
        self.assertIn("offline", state.errors[0])
        self.assertEqual(state.axes[2].position, 42)

    def test_invalid_tail_is_rejected_before_first_move(self):
        from measurement.acquisition import Acquisition, Equipment, Settings, Events
        from unittest.mock import Mock
        motor = Mock()
        job = Acquisition(Equipment(motor, None, None, None, (Mock(),)), Settings(17), Events(commit=Mock()))
        with self.assertRaisesRegex(ValueError, "2"):
            job.queue(("MOVE MDA 12", "RUN MDA 0 4 0"))
        motor.move_to.assert_not_called()

    def test_headless_committed_ids_and_snapshot(self):
        from measurement.acquisition import Acquisition, Equipment, Settings, Events
        from dataclasses import FrozenInstanceError
        from offline_axis import Axis
        motor, detector, ids, points = Axis(), Axis(), [], []
        def accept(which, number, kind, folder):
            ids.append((number, kind, folder))
            self.assertEqual(job.number, number + 1)
        options = Settings(17, sign=-1, hold=0)
        with self.assertRaises(FrozenInstanceError):
            options.sign = 1
        events = Events(commit=accept, point=lambda *args: points.append(args[-2:]))
        job = Acquisition(Equipment(motor, None, None, None, (detector,)), options, events)
        job.queue(["RUN MDA 3 4 1", "RUN MDA 6 5 1"])
        self.assertEqual(ids, [(17, "main", None), (18, "main", None)])
        self.assertEqual(points, [(3, -1), (4, -1), (6, -1), (5, -1)])

    def test_complete_run_headless_and_release(self):
        from measurement.workflow import Workflow
        from measurement.operations import Operations
        from measurement.method import Library
        from measurement.station import Station
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            library, ops = Library(Path(root)), Operations()
            flow = Workflow(library, Station(), ops, simulated=True)
            fields = dict(sample="test", size="50 mm", batch="", operator="QA", machine="SIM")
            self.assertTrue(flow.launch(0, fields, live=False, check=None))
            run = flow.session
            self.assertEqual(ops.owner, "recipe")
            with self.assertRaises(RuntimeError):
                ops.claim("manual")
            checks = backgrounds = 0
            for _ in range(60):
                if run.state == "review":
                    break
                if run.state == "confirm":
                    checks += 1
                    flow.proceed()
                else:
                    self.assertTrue(run.automatic_background)
                    backgrounds += 1
                while run.state == "scanning":
                    previous = run.run["cursor"]
                    flow.tick()
                    if previous != run.run["cursor"]:
                        break
            self.assertEqual((checks, backgrounds), (12, 6))
            self.assertEqual(sum(map(len, run.series())), 1338)
            flow.archive()
            self.assertFalse(ops.busy)
            self.assertIsNone(flow.session)
            self.assertEqual(run.state, "archived")
            with self.assertRaises(ValueError):
                flow.launch(None, fields, live=False, check=None)
            self.assertFalse(ops.busy)
            flow.reopen(run.folder / "run.json")
            self.assertEqual(flow.session.state, "archived")
            flow.reset()
            self.assertFalse(ops.busy)

    def test_declined_start_releases_owner_without_creating_run(self):
        from measurement.workflow import Workflow
        from measurement.operations import Operations
        from measurement.method import Library, template
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        with TemporaryDirectory() as root:
            library, ops = Library(Path(root)), Operations()
            index = library.draft(template())
            station = Mock(profile={"machine": "lab"}, locked=False)
            flow = Workflow(library, station, ops, simulated=False)
            def decline(draft):
                self.assertEqual(ops.owner, "recipe")
                self.assertFalse((library.root / draft["id"]).exists())
                return False
            fields = dict(sample="test", size="50 mm", batch="", operator="QA", machine="lab")
            self.assertFalse(flow.launch(index, fields, live=True, check=decline))
            self.assertFalse(ops.busy)
            self.assertIsNone(flow.session)
            station.claim.assert_not_called()

    def test_application_does_not_import_physical_drivers(self):
        for module in Path("measurement").glob("*.py"):
            for node in ast.walk(ast.parse(module.read_text())):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [node.module] if isinstance(node, ast.ImportFrom) else [n.name for n in node.names]
                    for name in names:
                        self.assertNotIn(name.split(".")[0], ("serial", "middleware", "drivers"), module)

    def test_driver_factory_is_injected_and_disconnected(self):
        from measurement.connection import DeviceConnection
        from unittest.mock import Mock
        driver = Mock()
        driver.new_motion_controller.return_value = [Mock()]
        connection = DeviceConnection(True, [("KI", "offline")], [("MP", "offline")], None, None,
                                      drivers=driver)
        connection.open(Mock(), Mock(), Mock())
        driver.Detector.assert_called_once_with(True, "KI", "offline")
        connection.close()
        driver.Detector.return_value.pa.close.assert_called_once()
        driver.new_motion_controller.return_value[0]._motor_ctrl.close.assert_called_once()

    def test_reference_pairs_only_the_two_selected_detectors(self):
        from measurement.reference import Reference
        sample = {"x": [100, 101], "y": [4, 2]}
        baseline = {"x": [100, 101], "y": [2, 4]}
        reference = Reference.dual(sample, baseline, 1, 0)
        sample["y"][0] = 0
        stream = reference.scan()
        self.assertIsNone(stream.point(0, 100, 3))
        self.assertEqual(stream.point(1, 100, 12), (1, 100, 2))
        self.assertIsNone(stream.point(2, 100, 20))
        self.assertIsNone(stream.point(1, 101, 8))
        self.assertEqual(stream.point(0, 101, 4), (1, 101, 4))

    def test_reference_rejects_invalid_data_instead_of_infinite_results(self):
        from measurement.reference import Reference
        good = {"x": [2], "y": [5]}
        for bad in ({"x":[2], "y":[0]}, {"x":[2], "y":[]}, {"x":[3], "y":[1]}):
            with self.assertRaises(ValueError):
                Reference.dual(good, bad, 0, 1)
        for op, result in enumerate([50, 2, 15, 5]):
            stream = Reference.simple(good, op).scan()
            self.assertEqual(stream.point(2, 2, 10), (2, 2, result))
            with self.assertRaises(ValueError):
                stream.point(2, 3, 1)
        with self.assertRaises(ValueError):
            Reference.simple({"x":[1], "y":[0]}, 1)

    def test_queue_checks_all_axes_and_preserves_save_folder(self):
        from measurement.acquisition import Acquisition, Equipment, Settings, Events
        from offline_axis import Axis
        from unittest.mock import Mock
        motor = Axis()
        job = Acquisition(Equipment(motor, None, None, None, (Axis(),)), Settings(9, hold=0), Events(commit=Mock()))
        with self.assertRaisesRegex(ValueError, "Line 3"):
            job.queue(["MOVE MDA 1", "WAIT 0", "RUN DRA 20 30 1"])
        self.assertFalse(motor.moves)
        with self.assertRaisesRegex(ValueError, "SAVENEXT"):
            job.queue(["MOVE MDA 1", "SAVENEXT 'C:/first'", "SAVENEXT 'C:/second'", "RUN MDA 3 5 1"])
        self.assertFalse(motor.moves)
