"""Exercise manual Kinesis selection and lifecycle without USB or the CLR."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import middleware
from utilities import ports_finder


class Kinesis(TestCase):
    def test_enumeration_preserves_serial_and_does_not_connect(self):
        with patch.object(ports_finder, 'find_com_ports', return_value=['COM4']), \
             patch.object(ports_finder, 'find_apt_ports', return_value=['26000002 KST101']) as apt:
            self.assertEqual(middleware.find_all_ports(False), ['COM4', '26000002 KST101'])
            apt.assert_called_once()
            apt.side_effect = RuntimeError("Kinesis unavailable")
            self.assertEqual(middleware.find_all_ports(False), ['COM4'])
            self.assertIn("Kinesis", ports_finder.apt_error)

    def test_serial_listing_does_not_open_other_ports(self):
        with patch('serial.Serial') as serial, patch('serial.tools.list_ports.comports',
                return_value=[('COM4', 'serial', 'id')]):
            self.assertEqual(ports_finder.find_serial_ports(), ['COM4'])
            serial.assert_not_called()

    def test_dummy_needs_no_kinesis(self):
        with patch.dict('sys.modules', {'clr': None, 'drivers.thorlabs_net': None}):
            axis, = middleware.new_motion_controller(True, 'TL KST101/201', 'VIRTUAL_1')
            self.assertEqual(axis._motor_ctrl.get_stage(), 'ZFS25B')
            axis.set_steps_per_value(100)
            axis.move_to(2, True)
            axis.stop()
            self.assertEqual(axis.get_position(), 2)
            axis._motor_ctrl.close()

    def bridge(self):
        from drivers import tl_kst101
        self.enterContext(patch.object(tl_kst101, 'sleep'))
        device = Mock(DeviceID="26000002")
        device.LoadMotorConfiguration.return_value = SimpleNamespace(DeviceSettingsName="ZFS25B")
        device.GetDeviceInfo.return_value = SimpleNamespace(SerialNumberText="26000002",
            Name="KST101", DeviceType=26, FirmwareVersion="1", Description="K-Cube")
        api = Mock()
        api.DeviceManagerCLI.GetDeviceList.return_value = ["26000001", "26000002"]
        api.KCubeStepper.CreateKCubeStepper.return_value = device
        self.enterContext(patch.object(tl_kst101, '_kinesis', return_value=api))
        return api, device

    def connect(self, port="26000002"):
        return middleware.new_motion_controller(False, "TL KST101/201", port)[0]

    def test_only_selected_serial_is_opened_once_and_stop_never_homes(self):
        api, device = self.bridge()
        from drivers.tl_kst101 import ThorlabsKST101
        self.assertIn("26000002", ThorlabsKST101.list_devices())
        create = api.KCubeStepper.CreateKCubeStepper
        create.assert_not_called()
        for port in (None, 'COM4', '26000003'):
            with self.assertRaises((ValueError, RuntimeError)):
                self.connect(port)
        create.assert_not_called()
        axis = self.connect()
        driver = axis._motor_ctrl
        self.addCleanup(driver.close)
        self.assertEqual(driver.get_stage(), 'ZFS25B')
        with self.assertRaises(RuntimeError):
            self.connect()
        create.assert_called_once_with("26000002")
        device.Connect.assert_called_once_with("26000002")
        device.MoveTo_DeviceUnit.assert_not_called()
        axis.stop()
        device.Stop.assert_called_once()
        device.Home.assert_not_called()
        driver.close()
        driver.close()
        device.StopPolling.assert_called_once()
        device.Disconnect.assert_called_once()

    def test_config_or_identity_mismatch_fails_before_motion_and_releases_device(self):
        api, device = self.bridge()
        config = device.LoadMotorConfiguration.return_value
        for stage, serial in [('ZST25', '26000002'), ('ZFS25B', '26000001')]:
            config.DeviceSettingsName = stage
            device.GetDeviceInfo.return_value.SerialNumberText = serial
            with self.assertRaises(RuntimeError):
                self.connect()
            device.Disconnect.assert_called_once()
            device.Home.assert_not_called()
            device.MoveTo_DeviceUnit.assert_not_called()
            device.reset_mock()
        device.GetDeviceInfo.return_value.SerialNumberText = '26000002'
        device.LoadMotorConfiguration.side_effect = RuntimeError('stage missing')
        with self.assertRaisesRegex(RuntimeError, 'stage missing'):
            self.connect()
        device.Disconnect.assert_called_once()

    def test_move_error_reaches_scan_and_releases_busy_flag(self):
        api, device = self.bridge()
        axis = self.connect()
        self.addCleanup(axis._motor_ctrl.close)
        axis.set_steps_per_value(100)
        device.MoveTo_DeviceUnit.side_effect = RuntimeError('position refused')
        with self.assertRaisesRegex(RuntimeError, 'position refused'):
            axis.move_to(1, True)
        self.assertFalse(axis._moving)

    def test_failed_stop_is_reported(self):
        api, device = self.bridge()
        axis = self.connect()
        self.addCleanup(axis._motor_ctrl.close)
        device.Stop.return_value = False
        from measurement.operations import stop_axes
        with self.assertRaises(RuntimeError):
            stop_axes([("KST", axis)])
        device.Home.assert_not_called()

    def test_manual_move_error_reaches_the_next_poll(self):
        api, device = self.bridge()
        axis = self.connect()
        self.addCleanup(axis._motor_ctrl.close)
        axis.set_steps_per_value(100)
        device.MoveTo_DeviceUnit.side_effect = RuntimeError('move interrupted')
        axis.move_to(1, False)
        axis._worker.join(2)
        self.assertFalse(axis._worker.is_alive())
        from measurement.positions import poll
        self.assertIn('move interrupted', str(poll([axis]).errors))

    def test_controller_enable_requires_valid_stage_and_selected_serial(self):
        api, device = self.bridge()
        device.LoadMotorConfiguration.return_value.DeviceSettingsName = 'ZST25'
        with self.assertRaises(RuntimeError):
            self.connect()
        device.EnableDevice.assert_not_called()
        device.LoadMotorConfiguration.return_value.DeviceSettingsName = 'ZFS25B'
        driver = self.connect()._motor_ctrl
        self.addCleanup(driver.close)
        device.EnableDevice.assert_called_once()
        device.Home.assert_not_called()
        device.MoveTo_DeviceUnit.assert_not_called()
