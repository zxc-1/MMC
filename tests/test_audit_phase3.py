"""Regression tests for Phase 3 Qt stability, UI bugs, theme, and performance fixes."""
from datetime import datetime
from unittest.mock import Mock, patch

from PyQt5.QtWidgets import QMessageBox

from measurement.acquisition import SampleScanType
from qt_fixture import WindowCase
from utilities_qt import settings_actions, theme


class Phase3QtFixes(WindowCase):
    def test_recipe_guard_pauses_timer_during_modal_warning(self):
        w = self.boot()
        active_during_warning = []

        def fake_warning(*args, **kwargs):
            active_during_warning.append(w.recipe.timer.isActive())
            return QMessageBox.Ok

        self.assertTrue(w.recipe.timer.isActive())
        with patch.object(QMessageBox, "warning", side_effect=fake_warning):
            w.recipe.guard(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
        self.assertEqual(active_during_warning, [False])
        self.assertTrue(w.recipe.timer.isActive())

    def test_discard_partial_does_not_keyerror_on_result_tab_and_clears_detector(self):
        w = self.boot()
        w.table_tabs.setCurrentIndex(0)
        w.table_list[0].insertData(0, 0, [130.0], [1.0], {"x_unit": "nm", "tstamp": datetime.now(), "scan_id": 0})
        # Previously emitted det_idx=-1 -> KeyError on tab 0.
        w.table_list[0].discard_partial(0)
        self.assertEqual(w.table_list[0].rowCount(), 0)
        self.assertEqual(w.display.canvas.lines, {})

    def test_empty_state_preview_uses_plain_text_not_html_tags(self):
        w = self.boot()
        w.recipe.run_mode.click()
        w.recipe.pick.setCurrentIndex(1)
        text = w.display.empty_state.text()
        self.assertNotIn("<br>", text)
        self.assertNotIn("<span", text)
        self.assertIn("等待采集", text)

    def test_workspace_preview_tolerates_invalid_recipe_without_raising(self):
        w = self.boot()
        w.recipe.run_mode.click()
        w.recipe.lib.items[0]["recipe"]["bands"] = []
        w.recipe.preview()
        w.workspace.preview()
        self.assertEqual(w.workspace.details[0].text(), "—")

    def test_calculate_steps_per_nm_button_recalculates_even_when_md_sp_saved(self):
        from PyQt5.QtWidgets import QDialog
        w = self.boot()
        with patch.object(QDialog, "exec", return_value=0):
            w.show_window_machine_config()
        w.md_sp = 99999.0
        w.model_index = 0
        w.machine_conf_win.grating_density.setValue(1200)
        settings_actions.apply_machine_conf(w)
        self.assertNotEqual(w.md_sp, 99999.0)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_steps_per_value(), w.md_sp)

    def test_scan_type_combo_order_matches_enum(self):
        w = self.boot()
        self.assertEqual(w.scan_type_combo.itemText(SampleScanType.ROTATION.value), "Rotation")
        self.assertEqual(w.scan_type_combo.itemText(SampleScanType.TRANSLATION.value), "Translation")
        self.assertEqual(w.scan_type_combo.itemText(SampleScanType.THETA2THETA.value), "Rot-Det Theta2Theta")

    def test_step_filter_matches_retest_scanning_label(self):
        w = self.boot()
        w.recipe.run_mode.click()
        w.recipe.sample.setText("S1")
        w.recipe.sizebox.setText("2 inch")
        w.recipe.operator.setText("op")
        w.recipe.pick.setCurrentIndex(1)
        w.recipe.start.click()
        w.recipe.steps.item(0, 7).setText("复测 · 采集中")
        idx = w.workspace.state_filter.findText("采集中")
        w.workspace.state_filter.setCurrentIndex(idx)
        self.assertFalse(w.recipe.steps.isRowHidden(0))
        w.recipe.switch_dialog.stop.click()

    def test_theme_more_menu_and_ranges_units_refresh(self):
        w = self.boot()
        original = theme.is_dark()
        try:
            theme.set_theme(not original)
            self.assertTrue(hasattr(w.display.canvas.toolbar, "more_actions"))
            self.assertEqual(set(w.display.canvas.toolbar.more_actions),
                             {"Back", "Forward", "Subplots", "Customize"})
            expected = theme.palette()["text3"]
            for group in w.workspace.manual.ranges:
                for spin in group:
                    self.assertIn(expected, spin._unit.styleSheet())
        finally:
            theme.set_theme(original)
