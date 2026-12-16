"""The device selector exposes native discovery errors and remains usable."""
from unittest.mock import patch

from qt_fixture import WindowCase
from utilities import ports_finder


class DiscoveryUI(WindowCase):
    def test_initial_native_failure_is_not_hidden_by_window_styling(self):
        import mmc
        with patch('middleware.find_all_ports',return_value=[]), \
             patch.object(ports_finder,'apt_error','Kinesis · KST 0xC0000005'):
            other=mmc.MMC_Main(self.app,recipe_root=self.root/'initial')
        try:
            self.assertIn('0xC0000005',other.dmw.label_2.text())
            self.assertFalse(other.device_timer.isActive())
        finally:
            other.device_timer.stop()
            other.dmw.hide()
            other.hide()
            other.deleteLater()
            self.app.processEvents()

    def test_com_failure_clears_old_ports_stops_retry_and_keeps_window(self):
        w=self.window
        with patch('middleware.find_all_ports',return_value=['COM4 Serial']), \
             patch.object(ports_finder,'apt_error',''):
            w.devman_list_devices()
        w.dmw.samp_combo.setCurrentIndex(1)
        with patch('middleware.find_all_ports',side_effect=OSError('COM 0xC0000005')):
            w.devman_list_devices()
        self.assertTrue(w.dmw.isVisible())
        self.assertFalse(w.device_timer.isActive())
        self.assertEqual(w.dev_list,[])
        self.assertEqual(w.detector_rows.choices(),[])
        self.assertIn('0xC0000005',w.dmw.label_2.text())

    def test_kinesis_failure_is_visible_and_does_not_remove_serial_ports(self):
        w=self.window
        with patch('middleware.find_all_ports',return_value=['COM4 Serial']), \
             patch.object(ports_finder,'apt_error','Kinesis · KST 0xC0000005'):
            w.devman_list_devices()
        self.assertEqual(w.dev_list,['COM4 Serial'])
        self.assertIn('0xC0000005',w.dmw.label_2.text())
        self.assertFalse(w.device_timer.isActive())
        with patch('middleware.find_all_ports',return_value=['COM5 Serial']), \
             patch.object(ports_finder,'apt_error',''):
            w.discovery_retry.click()
        self.assertTrue(w.device_timer.isActive())
        self.assertNotIn('0xC0000005',w.dmw.label_2.text())
        self.assertEqual(w.dev_list,['COM5 Serial'])

    def test_simulation_remains_available_after_native_query_failure(self):
        w=self.window
        with patch('middleware.find_all_ports',side_effect=OSError('COM 0xC0000005')):
            w.devman_list_devices()
        w.dmw.dum_checkbox.setChecked(True)
        self.assertEqual(len(w.dev_list),32)
        self.assertNotIn('0xC0000005',w.dmw.label_2.text())
        self.boot()

    def test_connection_cleanup_does_not_restart_failed_native_queries(self):
        w=self.window
        with patch('middleware.find_all_ports',return_value=['COM4 Serial']), \
             patch.object(ports_finder,'apt_error','Kinesis · KST 0xC0000005'):
            w.devman_list_devices()
            w._connect_devices_failure_cleanup()
        self.assertFalse(w.device_timer.isActive())
