"""Boundaries used by both the portable distribution and the source checkout."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Architecture(unittest.TestCase):
    def test_headless_package_does_not_import_desktop(self):
        core = ROOT / "measurement"
        self.assertTrue((core/'runner.py').exists())
        for module in core.glob('*.py'):
            for node in ast.walk(ast.parse(module.read_text(encoding='utf-8'))):
                if isinstance(node,(ast.Import,ast.ImportFrom)):
                    name = node.module if isinstance(node,ast.ImportFrom) else node.names[0].name
                    self.assertNotIn(name.split('.')[0], ('mmc','PyQt5','utilities_qt'), module)

    def test_designer_window_is_the_only_app(self):
        import mmc
        from utilities_qt.recipe_ui import RecipeControls
        from PyQt5.QtWidgets import QGroupBox
        self.assertTrue(issubclass(RecipeControls,QGroupBox))
        source = Path(mmc.__file__).read_text(encoding='utf-8-sig')
        self.assertNotIn("setCentralWidget(",source)
        self.assertNotIn("--classic",source)
        self.assertIn("main_window.ui",source)
        self.assertIn("device_manager.ui",source)
        self.assertFalse((ROOT/'device_ui.py').exists())

    def test_original_controls_use_one_plot_and_scan_handler(self):
        from mmc import MMC_Main, MplCanvas
        from utilities_qt import result_ui, plot
        from utilities_qt.scan_events import ScanEvents
        self.assertIs(result_ui.MplCanvas, MplCanvas)
        self.assertIs(plot.MplCanvas, MplCanvas)
        self.assertIs(MMC_Main.scan_data_complete,ScanEvents.scan_data_complete)

    def test_original_build_specs_include_profile_and_icons(self):
        for name in ("mmc.spec","mmc_onefile.spec"):
            spec=(ROOT/name).read_text()
            self.assertIn('example-machine.json',spec)
            self.assertIn("'res'",spec)

    def test_legacy_comparison_does_not_ship_a_second_interface(self):
        from measurement import reporting
        import inspect
        self.assertTrue(inspect.signature(reporting.export_run).parameters['workbook'].default)
        self.assertFalse((ROOT/'measurement'/'report_assets').exists())
        self.assertFalse(list((ROOT/'measurement').rglob('*.js')))
