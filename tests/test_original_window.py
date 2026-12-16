from qt_fixture import WindowCase
from unittest.mock import patch


class OriginalUI(WindowCase):
    def test_real_forms_and_controls(self):
        w=self.window
        self.assertTrue(w.dmw.isVisible())
        self.assertIs(w.dmw.samp_combo,w.detector_rows.ports[0])
        self.assertTrue(w.dmw.dum_checkbox.isVisible())
        self.boot()
        self.assertTrue(w.isVisible())
        self.assertFalse(w.dmw.isVisible())
        self.assertIs(w.centralWidget(),w.centralwidget)
        self.assertTrue(w.data_graph_result.isAncestorOf(w.graph_result))
        self.assertEqual(w.table_tabs.objectName(), "table_tabs")
        self.assertEqual(w.master_stop_button.objectName(), "master_stop_button")
        self.assertTrue(w.graph_result.isVisible())
        self.assertTrue(w.table_tabs.isVisible())
        self.assertIs(w.main_drive_axis.currentIndex(),1)
        self.assertTrue(callable(w.connect_devices))
        self.assertIs(w.recipe.window(),w)
        self.assertTrue(w.recipe.isHidden() or not w.recipe.isVisible())
        w.recipe_action.trigger()
        self.assertTrue(w.recipe.isVisible())
        self.assertIs(w.centralWidget(),w.centralwidget)
        self.assertIs(w.recipe.station,w.station)
        self.assertFalse(self.app.styleSheet())

    def test_double_connect_and_cancel(self):
        w=self.window
        w.dmw.dum_checkbox.setChecked(True)
        with patch.object(w.connect_devices_thread,'start') as start:
            w.connect_devices()
            self.assertTrue(w.connecting_devices)
            w.connect_devices()
            start.assert_called_once()
            w.dmw.cancel_button.click()
            self.assertTrue(w.connect_devices_thread.cancelled.is_set())

    def test_close_stops_original_display_worker(self):
        w=self.boot()
        self.assertTrue(w.close())
        self.assertFalse(w.update_position_displays_thread.isRunning())

    def test_default_dummy_begin_then_recipe(self):
        from drivers.mp_789a_4 import MP_789A_4
        w=self.boot()
        with patch.object(MP_789A_4,'WR_DLY',0):
            w.autosave_data_bool=False
            w.scan.hold_seconds=0
            w.start_set_spinbox.setValue(1)
            w.end_set_spinbox.setValue(3)
            w.step_set_spinbox.setValue(1)
            w.begin_scan_button.click()
            self.wait_for(lambda:not w.scanRunning)
        self.assertFalse(self.errors)
        self.assertEqual(w.global_scan_id,1)
        self.assertEqual(len(w.table_list[0].store.records[(0,0)]["x"]),3)
        w.recipe_action.trigger()
        w.recipe_action.trigger()
        self.assertTrue(w.table_list[0].cellWidget(0,6).isEnabled())

    def test_run_blocks_home_and_pending_axis_moves(self):
        w=self.boot()
        w.update_axes_info(0,False,False,0,False,False,0,True,False,
                           0,False,False,0,False,False,0,False,False)
        self.assertTrue(w.manual_busy())
        w.update_axes_info(0,False,True,0,False,False,0,False,False,
                           0,False,False,0,False,False,0,False,False)
        self.assertTrue(w.manual_busy())

    def test_cannot_close_during_connection(self):
        w=self.window
        from unittest.mock import patch
        w.dmw.dum_checkbox.setChecked(True)
        with patch.object(w.connect_devices_thread, "start"):
            w.connect_devices()
        self.assertTrue(w.connecting_devices)
        self.assertFalse(w.dmw.close())
        self.assertTrue(w.dmw.isVisible())
        self.assertTrue(w.connect_devices_thread.cancelled.is_set())

    def test_first_window_cannot_spontaneously_start(self):
        w=self.window
        self.assertFalse(w.main_gui_booted)
        self.assertFalse(w.station.bench)
        self.assertFalse(w.connect_devices_thread.isRunning())
        self.assertFalse(w.dmw.dum_checkbox.isChecked())

    def test_machine_and_spectral_forms_still_open(self):
        import mmc
        w=self.boot()
        with patch.object(mmc.QDialog,'exec',return_value=0) as shown:
            w.show_window_machine_config()
            self.assertIsNotNone(w.machine_conf_win)
            w.show_window_spectral_ops()
            self.assertIsNotNone(w.spectral_ops_win)
            self.assertEqual(shown.call_count,2)
        self.assertFalse(self.errors)

    def test_offline_window_and_scan_exports_are_marked(self):
        from datetime import datetime
        from unittest.mock import Mock
        w=self.boot()
        self.assertIn("SIM",w.windowTitle())
        t=Mock()
        t.save_data_auto.return_value=({'x':[1,2],'y':[3,4]},
            {'scan_id':0,'tstamp':datetime.now(),'steps_per_value':12.5,'mm_per_nm':0})
        w.save_data_auto(t,0,0,directory=self.root)
        csv,=self.root.glob('*.csv')
        self.assertIn('SIM',csv.read_text())

    def test_one_scan_timer_callback_even_with_multiple_detectors(self):
        w=self.boot()
        w.update_scan_timer_stage1()
        w.update_scan_timer_stage1()
        self.assertEqual(w.scan_remaining_timer.receivers(w.scan_remaining_timer.timeout),1)
        w.scan_remaining_timer.stop()

    def test_closing_device_manager_exits_event_loop(self):
        w=self.window
        with patch.object(self.app,'quit') as quit_app:
            w.dmw.reject()
            quit_app.assert_called_once()
        self.assertFalse(w.device_timer.isActive())
