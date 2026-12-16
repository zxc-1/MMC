"""The Designer forms share one set of axis assignments and signal bindings."""
from unittest.mock import patch
from PyQt5.QtWidgets import QDialog
from qt_fixture import WindowCase


class WindowAssembly(WindowCase):
    def test_reopening_configuration_does_not_apply_partial_values(self):
        w = self.boot()
        with patch.object(QDialog, "exec", return_value=0):
            w.show_window_machine_config()
            w.zero_ofst, w.sr_offset, w.dr_offset = 8., 7., 6.
            w.sr_sp, w.dr_sp = 222., 333.
            device = w.motion_controllers.main_drive_axis
            with patch.object(device, "set_offset") as setter:
                w.show_window_machine_config()
                setter.assert_not_called()
        self.assertEqual((w.sr_offset, w.dr_offset, w.sr_sp, w.dr_sp), (7., 6., 222., 333.))
        self.assertEqual(w.machine_conf_win.sr_offset.value(), 7.)

    def test_repeated_machine_dialog_accepts_speed_and_offsets(self):
        w = self.boot()
        with patch.object(QDialog, "exec", return_value=0):
            w.show_window_machine_config()
            w.machine_conf_win.move_speeds[0].setValue(.4)
            w.machine_conf_win.zero_offset_in.setValue(3.)
            w.accept_mcw()
        self.assertEqual(w.move_mults, [.4])
        self.assertEqual(w.motion_controllers.main_drive_axis.get_offset(), 3.)

    def test_save_without_opening_config_keeps_unassigned_calibration(self):
        from utilities.config import load_config
        w = self.boot()
        w.sr_sp = 321.25
        output = str(self.root / "test.ini")
        try:
            w.save_config(output)
        except AttributeError as error:
            self.fail(f"Saving still depends on opening the dialog: {error}")
        snapshot = load_config(output, True)
        self.assertEqual(snapshot["srSp"], 321.25)
        self.assertEqual(snapshot["mainAxisIndex"], w.main_drive_axis.currentIndex())

    def test_loaded_axis_indices_match_actual_assignments(self):
        from utilities.config import save_config
        w = self.window
        save_config(str(self.root / "config.ini"),main_axis_index=7, num_axes=2)
        w.load_config(str(self.root), False)
        self.boot()
        self.assertEqual(w.main_axis_index, w.main_drive_axis.currentIndex())
        self.assertIs(w.motion_controllers.main_drive_axis, w.mtn_ctrls[w.main_axis_index])

    def test_idle_refresh_does_not_enable_unassigned_axes(self):
        w = self.boot()
        w.disable_movement_sensitive_buttons(True)
        w.disable_movement_sensitive_buttons(False)
        self.assertFalse(w.detector_rotate_move_button.isEnabled())
        self.assertFalse(w.sample_rotate_home_button.isEnabled())
        self.assertTrue(w.move_pos_button.isEnabled())

    def test_manual_commands_blocked_while_recipe_waits(self):
        w = self.boot()
        r = w.recipe
        r.run_mode.click()
        r.sample.setText("QA")
        r.sizebox.setText("2 inch")
        r.operator.setText("Test")
        r.pick.setCurrentIndex(1)
        r.start.click()
        self.assertEqual(r.session.state, "confirm")
        axis = w.motion_controllers.main_drive_axis
        with patch.object(axis, "home") as home, patch.object(axis, "move_to") as move:
            w.move_to_position_button_pressed()
            w.home_all()
            move.assert_not_called()
            home.assert_not_called()
        r.switch_dialog.stop.click()

    def test_repeated_startup_does_not_replace_controllers_or_rebind(self):
        w = self.boot()
        display, recipe, scan = w.display, w.recipe, w.scan
        self.assertTrue(hasattr(w, "axis_bindings"))
        w._show_main_gui(True)
        self.assertIs(w.display, display)
        self.assertIs(w.recipe, recipe)
        self.assertIs(w.scan, scan)

    def test_change_from_main_after_config_dialog_uses_actual_selection(self):
        w = self.boot()
        with patch.object(QDialog, "exec", return_value=0):
            w.show_window_machine_config()
        control = w.main_drive_axis
        config = w.machine_conf_win.main_drive_axis_combo
        control.setCurrentIndex(0)
        self.assertEqual(config.currentIndex(), 0)
        self.assertIsNone(w.motion_controllers.main_drive_axis)
        control.setCurrentIndex(1)
        self.assertEqual(config.currentIndex(), 1)
        self.assertIs(w.motion_controllers.main_drive_axis, w.mtn_ctrls[1])
        config.setCurrentIndex(0)
        self.assertEqual(control.currentIndex(), 0)
        self.assertFalse(w.move_pos_button.isEnabled())

    def test_duplicate_keeps_the_previous_valid_axis(self):
        w = self.window
        w.dmw.num_motion_controllers.setValue(2)
        with patch("drivers.mp_792.MP_792.WR_DLY", 0):
            self.boot()
        other = w.sample_rot_axis
        other.setCurrentIndex(2)
        previous = w.motion_controllers.sample_rotation_axis
        other.setCurrentIndex(1)
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(other.currentIndex(), 2)
        self.assertIs(w.motion_controllers.sample_rotation_axis, previous)
        self.assertIs(w.motion_controllers.main_drive_axis, w.mtn_ctrls[1])

    def test_motion_blocks_recipe_until_fresh_idle_poll(self):
        from measurement.positions import Frame, Reading
        w = self.boot()
        worker = w.update_position_displays_thread
        worker.quit()
        self.assertTrue(worker.wait(2000))
        before = worker._generation
        with patch.object(w.motion_controllers.main_drive_axis, "move_to"):
            w.move_to_position_button_pressed()
        self.assertEqual(w.operations.owner, "motion")
        self.assertFalse(w.recipe.workflow.available(False))
        idle = Frame((Reading(10, False, False),) + (None,) * 5, (None,) * 6)
        w.receive_positions(before, idle)
        self.assertTrue(w.manual_busy())
        error = Frame((None,) * 6, ("offline",) + (None,) * 5)
        w.receive_positions(worker._generation, error)
        self.assertTrue(w.manual_busy())
        self.assertEqual(w.currpos_nm.text(), "—")
        w.receive_positions(worker._generation, idle)
        self.assertFalse(w.manual_busy())
        self.assertTrue(w.recipe.workflow.available(False))
        self.assertEqual(w.currpos_nm.text(), "10.0000")

    def test_queued_completion_cannot_save_to_next_job(self):
        w = self.boot()
        w.scan.prepare(queue=["WAIT 1"])
        previous = w.scan.claim
        w.scan.cancel()
        w.scan._finished()
        w.scan.prepare(queue=["WAIT 2"])
        with patch.object(w, "scan_data_complete") as save:
            w.scan._commit(previous, 0, 0, "main", "old")
            save.assert_not_called()
            w.scan._commit(w.scan.claim, 0, 0, "main", "current")
            save.assert_called_once_with(0, 0, "main", "current")
        w.scan.cancel()
        w.scan._finished()

    def test_reference_error_keeps_raw_detector_data(self):
        w = self.boot()
        w.enact_ref()
        self.assertFalse(w.reference_active)
        self.assertTrue(self.errors)
        self.errors.clear()
        w.ref0_data = {"x":[1], "y":[2]}
        w.fir_order_ref_op.setCurrentIndex(1)
        w.enact_ref()
        self.assertTrue(w.reference_active)
        from datetime import datetime
        w.scan_data_begin(0, 0, 0, dict(tstamp=datetime.now(), scan_id=0, x_unit="nm"))
        w.scan_data_update(0, 0, 0, 1, 6)
        w.scan_data_update(0, 0, 0, 2, 8)
        self.assertEqual(list(w.table_list[0].store.records[0, 0]["y"]), [6, 8])
        self.assertIn("参考", w.statusBar().currentMessage())
        self.assertNotIn((0, 0), w.table_result.store.records)

    def test_queue_invalid_tail_does_not_move_or_publish(self):
        w = self.boot()
        w.scan_queue = ["MOVE MDA 2", "RUN MDA 1 3 0"]
        with patch.object(w.motion_controllers.main_drive_axis, "move_to") as move:
            w.begin_queue()
            self.wait_for(lambda: not w.operations.busy)
            move.assert_not_called()
        self.assertEqual(w.global_scan_id, 0)
        self.assertIn("Line 2", str(self.errors))
        self.assertTrue(w.begin_scan_button.isEnabled())

    def test_motion_held_during_position_error_and_shutdown(self):
        w = self.boot()
        from PyQt5.QtGui import QCloseEvent
        w.motion_claim = w.operations.claim("motion")
        event = QCloseEvent()
        with patch.object(w.connect_devices_thread, "disconnect") as disconnect:
            w.closeEvent(event)
            self.assertFalse(event.isAccepted())
            disconnect.assert_not_called()
        self.assertTrue(self.errors)
        w.motion_claim.release()
        w.motion_claim = None

    def test_worker_publishes_before_gui_drains_signals(self):
        w = self.boot()
        w.scan.hold_seconds = 0
        w.autosave_data_bool = False
        w.scan_queue = [f"SAVENEXT {self.root}", "RUN MDA 1 2 1", "RUN MDA 3 4 1"]
        from offline_axis import Axis
        with patch.object(w.motion_controllers, "main_drive_axis", Axis()), patch.object(w, "detectors", [Axis()]):
            w.begin_queue()
            # The first CSV must be durable without a GUI receipt. The next
            # RUN requires a fresh dispatch, so resume Qt only after checking.
            from time import monotonic, sleep
            deadline = monotonic() + 1.5
            while not list(self.root.glob("*_det-0_0.csv")) and monotonic() < deadline:
                sleep(.005)
            self.assertEqual(len(list(self.root.glob("*_det-0_0.csv"))), 1)
            self.assertEqual(w.global_scan_id, 0)
            self.assertTrue(w.scan.worker.isRunning())
            self.wait_for(lambda: not w.operations.busy)
        self.assertFalse(self.errors)
        self.assertEqual(w.global_scan_id, 2)
        self.assertEqual(w.table_list[0].item(0,7).text(), "已保存")
        self.assertEqual(w.table_list[0].item(1,7).text(), "未保存")

    def test_metadata_not_inferred_from_chart_or_checkbox(self):
        w = self.boot()
        table = w.table_list[0]
        table.insertData(0, 5, [1., 2.], [6., 7.], {"x_unit":"nm"})
        table.markInsertFinished(0,5)
        table.selectRow(0)
        table.cellWidget(0,6).setDisabled(True)
        self.assertIsNotNone(table.saveDataCb()[0])
        w.graph_result.axes.clear()
        w.workspace.update_values()
        self.assertEqual(w.workspace.stats[1].text(), "7.000")
        self.assertEqual(w.workspace.stats[4].text(), "2")
