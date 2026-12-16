from threading import get_ident
from unittest.mock import patch
from qt_fixture import WindowCase


class RecipeDesktop(WindowCase):
    def test_display_timer_is_not_an_execution_clock(self):
        w = self.boot()
        r = w.recipe
        r.timer.stop()
        r.run_mode.click()
        r.sample.setText("SIM")
        r.sizebox.setText("2 inch")
        r.operator.setText("QA")
        r.pick.setCurrentIndex(1)
        r.start.click()
        from measurement.method import load, save
        writes = []
        def persist(path, data):
            writes.append(get_ident())
            save(path, data)
        with patch("measurement.runner.save", side_effect=persist):
            r.confirm.click()
            current = r.session
            try:
                self.assertIsNotNone(current.worker)
                current.worker.join(4)
                self.assertEqual(load(current.folder / "run.json")["cursor"], 1)
                self.assertTrue(writes)
                self.assertNotIn(get_ident(), writes)
                r.on_timer()
                self.assertEqual(current.state, "confirm")
                self.assertTrue(r.switch_dialog.isVisible())
            finally:
                if current.state not in ("stopped", "locked"):
                    current.stop()

    def test_repeats_stay_in_the_same_worker_and_keep_consecutive_ids(self):
        from offline_axis import Axis
        w = self.boot()
        w.scan.hold_seconds = 0
        w.scan_repeats.setValue(2)
        w.end_set_spinbox.setValue(2)
        w.step_set_spinbox.setValue(1)
        with patch.object(w.motion_controllers, "main_drive_axis", Axis()), patch.object(w, "detectors", [Axis()]):
            w.begin_scan_button.click()
            worker = w.scan.worker
            self.wait_for(lambda: w.global_scan_id == 3 and not w.operations.busy)
            self.assertIs(w.scan.worker, worker)
            self.assertEqual(w.scan_repeats.value(), 0)
            self.assertEqual(set(w.table_list[0].store.records), {(0, 0), (1, 0), (2, 0)})

    def test_configuration_failure_returns_device_manager_to_idle(self):
        w = self.window
        w.dmw.dum_checkbox.setChecked(True)
        with patch.object(w.connect_devices_thread, "configure", side_effect=RuntimeError("backend unavailable")):
            w.connect_devices()
        self.assertIn("backend unavailable", str(self.errors))
        self.assertFalse(w.connecting_devices)
        self.assertTrue(w.dmw.acc_button.isEnabled())
        self.assertIsNone(w.station.owner)
