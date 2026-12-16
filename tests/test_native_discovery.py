"""Native port discovery cannot terminate the desktop process."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import serial.tools.list_ports
from utilities import ports_finder


class IsolatedDiscovery(TestCase):
    def test_import_does_not_load_native_serial_backend_in_gui(self):
        result=subprocess.run([sys.executable,'-B','-c',
            'import sys; from utilities import ports_finder; '
            'print("BACKEND_LOADED", "serial.tools.list_ports" in sys.modules)'],
            cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('BACKEND_LOADED False',result.stdout)

    def test_serial_auto_detection_uses_isolated_enumeration(self):
        response=subprocess.CompletedProcess([],0,b'["COM4"]',b'')
        with patch.object(sys,'platform','win32'), \
             patch('subprocess.run',return_value=response) as launch, \
             patch('serial.tools.list_ports.comports',side_effect=AssertionError('SetupAPI in GUI')):
            self.assertEqual(ports_finder.find_serial_ports(),['COM4'])
            self.assertEqual(launch.call_args.args[0][-1],'SERIAL')

    def test_windows_kinesis_is_enumerated_outside_gui(self):
        response=subprocess.CompletedProcess([],0,b'["26000002 Thorlabs KST"]',b'')
        with patch.object(sys,'platform','win32'), \
             patch.object(ports_finder,'find_com_ports',return_value=['COM4']), \
             patch('subprocess.run',return_value=response) as launch, \
             patch('drivers.tl_kst101.ThorlabsKST101.list_devices',
                   side_effect=AssertionError('native bridge loaded in GUI')):
            self.assertEqual(ports_finder.find_all_ports(False,True),['COM4','26000002 Thorlabs KST'])
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-1],'KST')

    def test_native_failure_preserves_serial_ports_and_exposes_exit(self):
        for code in (0xC0000005,-1073741819):
            response=subprocess.CompletedProcess([],code,b'',b'native bridge traceback')
            with patch.object(sys,'platform','win32'), \
                 patch.object(ports_finder,'find_com_ports',return_value=['COM4']), \
                 patch('subprocess.run',return_value=response), \
                 patch('drivers.tl_kst101.ThorlabsKST101.list_devices',return_value=[]):
                self.assertEqual(ports_finder.find_all_ports(False,True),['COM4'])
                self.assertIn('0xC0000005',ports_finder.apt_error)

    def test_windows_com_discovery_is_also_isolated(self):
        response=subprocess.CompletedProcess([],0,b'["COM4 serial device"]',b'')
        with patch.object(sys,'platform','win32'), \
             patch('subprocess.run',return_value=response) as launch, \
             patch('serial.tools.list_ports.comports',side_effect=AssertionError('SetupAPI in GUI')):
            self.assertEqual(ports_finder.find_com_ports(),['COM4 serial device'])
            self.assertEqual(launch.call_args.args[0][-1],'COM')

    def test_failed_com_enumeration_is_not_an_empty_success(self):
        response=subprocess.CompletedProcess([],0xC0000005,b'',b'')
        with patch.object(sys,'platform','win32'), \
             patch('subprocess.run',return_value=response), \
             patch('serial.tools.list_ports.comports',return_value=[]):
            with self.assertRaisesRegex(OSError,'COM.*0xC0000005'):
                ports_finder.find_com_ports()

    def test_worker_protocol_rejects_invalid_data_and_timeout(self):
        with patch.object(sys,'platform','win32'), \
             patch('serial.tools.list_ports.comports',return_value=[]):
            for output in (b'no json',b'{"port":"COM4"}',b'[null]',b'[""]'):
                response=subprocess.CompletedProcess([],0,output,b'')
                with patch('subprocess.run',return_value=response):
                    with self.assertRaisesRegex(OSError,'COM'):
                        ports_finder.find_com_ports()
            with patch('subprocess.run',side_effect=subprocess.TimeoutExpired('probe',8)):
                with self.assertRaisesRegex(OSError,'COM.*超时'):
                    ports_finder.find_com_ports()

    def test_missing_kinesis_reports_original_error(self):
        response=subprocess.CompletedProcess([],1,b'',b'Traceback:\nFileNotFoundError: Thorlabs.MotionControl.DeviceManagerCLI.dll\n')
        with patch.object(sys,'platform','win32'), patch('subprocess.run',return_value=response):
            with self.assertRaisesRegex(OSError,'FileNotFoundError: Thorlabs.MotionControl.DeviceManagerCLI.dll'):
                ports_finder.find_apt_ports()

    def test_frozen_program_uses_early_probe_entry_instead_of_opening_gui(self):
        response=subprocess.CompletedProcess([],0,b'[]',b'')
        with patch.object(sys,'platform','win32'), patch.object(sys,'frozen',True,create=True), \
             patch('subprocess.run',return_value=response) as launch:
            self.assertEqual(ports_finder.find_com_ports(),[])
            self.assertEqual(launch.call_args.args[0],[sys.executable,'--port-probe','COM'])
