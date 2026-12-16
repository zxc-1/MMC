"""Exercise the public workbench paths in the original MMC window."""
import sys
from datetime import datetime
from unittest.mock import patch

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QFileDialog, QInputDialog, QMenu
from qt_fixture import WindowCase
from test_measurement_quality import trial


class HistoryFromManual(WindowCase):
    def open_history(self, action):
        w = self.boot()
        self.assertTrue(w.recipe.manual.isChecked())
        run = trial(self.root)
        if action != "retest":
            run.retest(1, "复测")
            if action == "resume":
                run.pause()
            else:
                run.confirm()
                while run.state == "scanning":
                    run.tick(50)
        ws = w.workspace
        self.wait_for(lambda: ws.nav[2].isEnabled() and not w.manual_busy())
        ws.nav[2].click()
        history = ws.extra[2]
        if action == "retest":
            history.tabs.setCurrentIndex(1)
            history.raw.selectRow(1)
        elif action == "change":
            history.tabs.setCurrentIndex(2)
            history.attempts.selectRow(6)
        button = getattr(history, action)
        self.wait_for(lambda: button.isVisible() and button.isEnabled() and not w.manual_busy())
        uncaught = []
        with patch.object(sys, "excepthook", lambda kind, exc, tb: uncaught.append(exc)), \
                patch.object(QInputDialog, "getText", return_value=("复核", True)), \
                patch.object(QInputDialog, "getItem", side_effect=lambda *args: (args[3][0], True)):
            button.click()
            self.app.processEvents()
        self.assertEqual(uncaught, [])
        self.assertEqual(self.errors, [])
        r = w.recipe
        self.assertEqual(ws.active, 0)
        self.assertIs(w.table_tabs.currentWidget(), r.plan_view)
        self.assertTrue(r.steps.isVisible())
        self.assertEqual(r.steps.rowCount(), 6)
        self.assertEqual(r.steps.currentRow(), 1)
        self.assertEqual(len(r.session.run["attempts"]), len(run.run["attempts"]))
        return r

    def test_resume_waits_on_the_selected_step(self):
        r = self.open_history("resume")
        self.assertEqual(r.session.state, "fault")
        self.assertTrue(r.check_switch.isVisible())
        self.assertFalse(r.switch_dialog.isVisible())

    def test_retest_waits_for_confirmation(self):
        r = self.open_history("retest")
        self.assertEqual(r.session.state, "confirm")
        self.assertTrue(r.switch_dialog.isVisible())

    def test_change_restores_plan_and_previous_measurement(self):
        r = self.open_history("change")
        self.assertEqual(r.session.state, "review")
        self.assertEqual(r.session.run["selected"][1]["id"], r.session.run["attempts"][1]["id"])


class ManualWorkspace(WindowCase):
    def test_autosave_writes_into_picked_directory_and_cancel_retains_it(self):
        from drivers.mp_789a_4 import MP_789A_4
        w = self.boot()
        ws = w.workspace
        folder = self.root / "中文 空格"
        folder.mkdir()
        self.wait_for(lambda: ws.directory.isEnabled() and not w.manual_busy())
        with patch.object(QFileDialog, "getExistingDirectory", side_effect=[str(folder), ""]):
            ws.directory.click()
            w.autosave_dir_prompt.trigger()
        ws.auto.setChecked(True)
        for spin, value in zip(ws.manual.ranges[0], (1, 3, 1)):
            spin.setValue(value)
        w.scan.hold_seconds = 0
        with patch.object(MP_789A_4, "WR_DLY", 0):
            w.begin_scan_button.click()
            self.wait_for(lambda: not w.manual_busy() and not w.scanRunning, 10)
        self.assertEqual(self.errors, [])
        self.assertEqual(w.global_scan_id, 1)
        csvs = list(folder.glob("*_det-0_0.csv"))
        self.assertEqual(len(csvs), 1, list(self.root.rglob("*.csv")))
        self.assertEqual(len([s for s in csvs[0].read_text().splitlines() if not s.startswith("#")]), 3)
        self.assertEqual(w.data_save_directory, str(folder))
        self.wait_for(lambda: ws.path.text() == str(folder))

    def test_view_menu_hides_only_its_manual_controls(self):
        w = self.boot()
        ws = w.workspace
        for index, action in enumerate((w.actionShow_Main_Drive, w.actionShow_Sample_Movement,
                                        w.actionShow_Sample_Movement, w.actionShow_Sample_Movement,
                                        w.actionShow_Detector_Rotation, w.actionShow_Sample_Movement)):
            with self.subTest(axis=index):
                ws.axis.setCurrentIndex(index)
                self.assertTrue(action.isChecked())
                target = ws.move_stack.currentWidget()
                self.assertTrue(target.isVisible())
                action.trigger()
                self.assertFalse(target.isVisible())
                self.assertFalse(ws.scan_stack.isVisible())
                self.assertFalse(any(b.isVisible() for b in ws.manual.starts))
                self.assertTrue(w.master_stop_button.isVisible())
                self.assertTrue(ws.axis.isVisible())
                action.trigger()
                self.assertTrue(target.isVisible())
                self.assertEqual(ws.scan_stack.isVisible(), index != 5)
                self.assertEqual(sum(b.isVisible() for b in ws.manual.starts), int(index != 5))

    def test_hidden_axis_survives_mode_changes_without_hiding_other_axes(self):
        w = self.boot()
        ws = w.workspace
        w.pos_set_spinbox.setValue(153)
        w.actionShow_Main_Drive.trigger()
        ws.axis.setCurrentIndex(4)
        self.assertTrue(ws.move_stack.isVisible())
        w.recipe.run_mode.click()
        w.recipe.manual.click()
        ws.axis.setCurrentIndex(0)
        self.assertFalse(ws.move_stack.isVisible())
        w.actionShow_Main_Drive.trigger()
        self.assertTrue(ws.move_stack.isVisible())
        self.assertEqual(w.pos_set_spinbox.value(), 153)

    def test_new_simulation_starts_and_homes_at_zero(self):
        from drivers.mp_789a_4 import MP_789A_4
        w = self.boot()
        axis = w.motion_controllers.main_drive_axis
        self.assertEqual(axis.get_position(), 0)
        with patch.object(MP_789A_4, "WR_DLY", 0):
            w.pos_set_spinbox.setValue(2)
            w.move_pos_button.click()
            self.wait_for(lambda: not w.manual_busy() and w.currpos_nm.text() == "2.0000", 10)
            w.home_button.click()
            self.wait_for(lambda: not w.manual_busy() and w.currpos_nm.text() == "0.0000", 10)
        self.assertEqual(axis.get_position(), 0)
        self.assertEqual(self.errors, [])

    def test_default_simulation_remains_at_zero_after_reloading_the_created_ini(self):
        self.window.load_config(str(self.root), False)
        w = self.boot()
        self.assertEqual(w.zero_ofst, 0)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 0)

    def test_saving_other_simulation_settings_preserves_physical_offset(self):
        from utilities.config import load_config
        w = self.boot()
        path = self.root / "config.ini"
        w.save_config(str(path))
        self.assertEqual(load_config(str(path), True)["zeroOffset"], 1)
        w.load_config(str(self.root), False)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 0)
        self.assertEqual(w.zero_ofst, 0)

    def test_simulator_adjustment_round_trips_separately_from_physical_offset(self):
        from utilities.config import load_config
        w = self.boot()
        path = self.root / "config.ini"
        w.zero_ofst = 2.5
        w.save_config(str(path))
        self.assertEqual(load_config(str(path), True)["zeroOffset"], 1)
        w.load_config(str(self.root), False)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 2.5)

    def test_explicit_offset_survives_simulation_startup(self):
        from utilities.config import save_config
        path = self.root / "calibration.ini"
        save_config(str(path), zero_ofst=1.25)
        self.window.load_config(str(path), True)
        w = self.boot()
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 1.25)
        w.zero_ofst = 3.5
        w.save_config(str(path))
        from utilities.config import load_config
        self.assertEqual(load_config(str(path), True)["zeroOffset"], 1.25)
        w.load_config(str(path), True)
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 3.5)


class SpectralMenu(WindowCase):
    def edit(self, w, operation, reference_first, accept=True):
        action = next(a for m in w.findChildren(QMenu) for a in m.actions() if a.text() == "光谱运算")
        seen = []
        def respond():
            dialog = self.app.activeModalWidget()
            if dialog is not None:
                seen.append(dialog)
                w.spectral_operation.setCurrentIndex(operation)
                (w.reference_first if reference_first else w.measure_first).click()
                if accept:
                    w.spectral_accept.click()
                else:
                    dialog.reject()
        timer = QTimer(w)
        timer.setSingleShot(True)
        timer.timeout.connect(respond)
        timer.start(50)
        action.trigger()
        timer.stop()
        self.assertEqual(seen, [w.spectral_ops_win])

    def test_reverse_division_applies_to_new_points_and_cancel_keeps_settings(self):
        w = self.boot()
        self.edit(w, 1, True)
        self.edit(w, 3, False, accept=False)
        self.assertEqual(w.fir_order_ref_op.currentIndex(), 1)
        w.ref0_data = {"x": [1, 2], "y": [8, 4]}
        w.ref_enact.click()
        w.scan_data_begin(0, 0, 0, dict(tstamp=datetime.now(), scan_id=0, x_unit="nm"))
        w.scan_data_update(0, 0, 0, 1, 2)
        self.assertEqual(list(w.table_result.store.records[0, 0]["y"]), [4])
        w.scan_data_update(0, 0, 0, 2, 0)
        self.assertNotIn((0, 0), w.table_result.store.records)
        self.assertEqual(list(w.table_list[0].store.records[0, 0]["y"]), [2, 0])
        self.assertIn("分母", w.statusBar().currentMessage())

    def test_change_subtraction_order_updates_an_active_reference(self):
        w = self.boot()
        w.ref0_data = {"x": [1], "y": [12]}
        w.ref_enact.click()
        for reverse, expected in [(True, 9), (False, -9)]:
            self.edit(w, 3, reverse)
            self.assertEqual(w.reference.scan().point(0, 1, 3), (0, 1, expected))
        self.assertFalse(self.errors)

    def test_workbench_displays_operands_in_the_selected_order(self):
        w = self.boot()
        w.ref_collap.click()
        layout = w.simple_opbox.layout()
        for reverse in (False, True, False):
            self.edit(w, 3, reverse)
            self.assertEqual(layout.indexOf(w.fir_order_ref_op), 1)
            self.assertEqual(layout.indexOf(w.label_30), 2 if reverse else 0)
            self.assertEqual(layout.indexOf(w.fir_order_ref_set), 0 if reverse else 2)

    def test_invalid_new_divisor_keeps_the_active_reference(self):
        w = self.boot()
        w.ref0_data = {"x": [1], "y": [0]}
        w.ref_enact.click()
        original = w.reference
        self.edit(w, 1, False)
        self.assertIn("零分母", str(self.errors))
        self.assertIs(w.reference, original)
        self.assertEqual(w.fir_order_ref_op.currentIndex(), 0)

    def test_reverse_division_uses_the_measurement_as_denominator(self):
        w = self.boot()
        self.edit(w, 1, True)
        w.ref0_data = {"x": [1], "y": [8]}
        w.ref_enact.click()
        self.assertEqual(w.reference.scan().point(0, 1, 2), (0, 1, 4))
        with self.assertRaisesRegex(ValueError, "分母"):
            w.reference.scan().point(0, 1, 0)

    def test_an_active_dual_reference_is_untouched_by_single_channel_settings(self):
        from measurement.reference import Reference
        w = self.boot()
        w.reference = Reference.dual({"x": [1], "y": [4]}, {"x": [1], "y": [2]}, 0, 1)
        original = w.reference
        self.edit(w, 3, True)
        self.assertIs(w.reference, original)
        self.assertEqual(w.fir_order_ref_op.currentIndex(), 3)

    def test_reference_first_division_allows_zero_numerator(self):
        w = self.boot()
        self.edit(w, 1, True)
        w.ref0_data = {"x": [1], "y": [0]}
        w.ref_enact.click()
        self.assertTrue(w.reference_active)
        self.assertEqual(w.reference.operation, 1)
        self.assertEqual(w.reference.scan().point(0, 1, 2), (0, 1, 0))
