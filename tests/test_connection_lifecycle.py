from types import SimpleNamespace
from unittest.mock import patch

from utilities_qt.start_confirmation import StartConfirmation
from qt_fixture import WindowCase
from test_instruments import synthetic_profile, SerialStub
from drivers.station_bench import Bench


class Resource:
    def __init__(self):
        self.closes = 0

    def close(self):
        self.closes += 1


class Lifecycle(WindowCase):
    def test_failed_cleanup_is_retried_before_opening_another_connection(self):
        w = self.window
        w.dmw.dum_checkbox.setChecked(True)
        device = Resource()
        def close():
            device.closes += 1
            if device.closes == 1:
                raise OSError("port busy")
        device.close = close
        def cancel_open(*args):
            w.connect_devices_thread.cancel()
            return [SimpleNamespace(_motor_ctrl=device)]
        with patch("middleware.new_motion_controller", side_effect=cancel_open):
            w.connect_devices()
            self.wait_for(lambda:not w.connecting_devices)
        self.assertIn("port busy",str(self.errors))
        w.connect_devices()
        self.wait_for(lambda:w.main_gui_booted)
        self.assertEqual(device.closes, 2)

    def test_hotplug_and_resize_retain_only_existing_choices(self):
        w = self.window
        ports = ["COM8 serial", "COM9 serial"]
        with patch("middleware.find_all_ports", side_effect=lambda *_: ports.copy()):
            w.devman_list_devices()
            w.dmw.samp_combo.setCurrentIndex(2)
            w.dmw.mtn_combo.setCurrentIndex(1)
            w.dmw.mtn_model_combo.setCurrentIndex(1)
            w.dmw.mc_add.click()
            self.assertIs(w.controller_rows.ports[0], w.dmw.mtn_combo)
            self.assertEqual(w.controller_rows.models[0].currentIndex(), 1)
            ports.reverse()
            w.devman_list_devices()
            self.assertEqual(w.dmw.samp_combo.currentText(), "COM9 serial")
            self.assertEqual(w.dmw.mtn_combo.currentText(), "COM8 serial")
            ports.pop()
            w.devman_list_devices()
            self.assertEqual(w.dmw.samp_combo.currentText(), "COM9 serial")
            self.assertEqual(w.dmw.mtn_combo.currentIndex(), 0)
            w.dmw.mc_sub.click()
            self.assertEqual(len(w.controller_rows.ports), 1)

    def test_legacy_partial_failure_closes_detector_and_all_axes_once(self):
        w = self.window
        w.dmw.dum_checkbox.setChecked(True)
        w.dmw.num_motion_controllers.setValue(2)
        w.change_device_mode(True)
        shared, meter = Resource(), Resource()
        axes = [SimpleNamespace(_motor_ctrl=shared) for _ in range(2)]
        with patch("middleware.Detector.__init__", lambda obj,*a: setattr(obj, "pa", meter)), \
             patch("middleware.new_motion_controller", side_effect=[axes, OSError("no controller")]):
            w.connect_devices()
            self.wait_for(lambda:not w.connecting_devices)
        self.assertEqual((shared.closes, meter.closes), (1, 1))
        self.assertFalse(w.main_gui_booted)
        self.assertIn("no controller", str(self.errors))

    def test_cancel_during_last_open_rolls_back_without_publishing_devices(self):
        w = self.window
        w.dmw.dum_checkbox.setChecked(True)
        device = Resource()
        def open_last(*args):
            w.connect_devices_thread.cancel()
            return [SimpleNamespace(_motor_ctrl=device)]
        with patch("middleware.new_motion_controller", side_effect=open_last):
            w.connect_devices()
            self.wait_for(lambda:not w.connecting_devices)
        self.assertEqual(device.closes, 1)
        self.assertEqual(w.detectors, [])
        self.assertFalse(w.main_gui_booted)

    def test_manual_profile_checks_before_asking_just_like_auto(self):
        w = self.window
        profile = synthetic_profile()
        opened = []
        def port(name, **kwargs):
            key = next(k for k,v in profile["ports"].items() if v == name)
            opened.append(SerialStub(key, []))
            return opened[-1]
        w.station.factory = lambda p,c: Bench(p, c, port)
        with patch("middleware.find_all_ports", return_value=list(profile["ports"].values())):
            w.devman_list_devices()
            w.profiles.select(profile)
        at_prompt = []
        def decline(*args):
            at_prompt.append(len(opened))
            return StartConfirmation.Rejected
        with patch.object(StartConfirmation, "exec", side_effect=decline):
            w.connect_devices()
            self.wait_for(lambda:not w.connecting_devices)
        self.assertEqual(at_prompt, [3])
        self.assertTrue(all(p.closed for p in opened))
        self.assertIsNone(w.station.owner)
        self.assertFalse(w.main_gui_booted)
        self.assertFalse(w.profiles.startup_file.exists())
