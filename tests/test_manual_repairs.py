"""Offline compatibility checks using only scripted serial replies and fake axes."""
import math
from unittest import TestCase
from unittest.mock import Mock, patch

import middleware
from drivers import sr_810, sr_860
from measurement.acquisition import ScanAxis, SampleScanType
from measurement.reference import Reference
from offline_axis import Axis
import test_classic_scan


class Serial:
    def __init__(self, model, ready=b'1'):
        self.model = model
        self.ready = ready
        self.sent = []
        self.closed = False
        self.settings = {}

    def write(self, message):
        if len(self.sent) >= 90:
            raise AssertionError('unbounded polling')
        self.sent.append(message)
        if b'?' not in message and b' ' in message:
            key, value = message.split(b' ', 1)
            self.settings[key] = value

    def read(self, size):
        cmd = self.sent[-1]
        if cmd == b'*IDN?':
            return b'Stanford_Research_Systems,' + self.model + b',Mock,1\r\n'
        if cmd == b'*STB? 1':
            return self.ready
        return self.settings.get(cmd.rstrip(b'?'), b'0')

    def close(self):
        self.closed = True


class LockIn(TestCase):
    def setUp(self):
        self.transport = self.enterContext(patch('utilities.safe_serial.SafeSerial'))
        self.search = self.enterContext(patch('utilities.ports_finder.find_serial_ports',
                                              return_value=['COM22', 'COM23']))
        self.enterContext(patch('drivers.lockin.sleep'))
        self.enterContext(patch('drivers.sr_810.time.sleep'))

    def test_only_selected_port_is_addressed_and_identified_first(self):
        for model in ('SR 810', 'SR 860'):
            with self.subTest(model=model):
                link = Serial(model.replace(' ', '').encode())
                self.transport.reset_mock()
                self.transport.return_value = link
                instrument = middleware.Detector(False, model, 'COM23')
                self.search.assert_not_called()
                self.assertEqual([c.args[0] for c in self.transport.call_args_list], ['COM23'])
                self.assertEqual(link.sent[0], b'*IDN?')
                self.assertNotIn(b'*RST', link.sent)
                self.assertEqual(instrument.pa.port, 'COM23')
                del instrument

    def test_wrong_instrument_only_receives_identity_query(self):
        for model in ('SR 810', 'SR 860'):
            with self.subTest(model=model):
                link = Serial(b'OTHER')
                self.transport.return_value = link
                with self.assertRaises(RuntimeError):
                    middleware.Detector(False, model, 'COM23')
                self.assertEqual(link.sent, [b'*IDN?'])
                self.assertTrue(link.closed)

    def test_no_port_does_not_probe_other_instruments(self):
        with self.assertRaises((ValueError, RuntimeError)):
            middleware.Detector(False, 'SR 810', None)
        self.search.assert_not_called()
        self.transport.assert_not_called()

    def test_auto_gain_wait_expires_and_closes(self):
        link = Serial(b'SR810', b'0')
        self.transport.return_value = link
        with patch('time.monotonic', side_effect=[0, 1, 3600, 3601]):
            with self.assertRaises(TimeoutError):
                middleware.Detector(False, 'SR 810', 'COM23')
        self.assertTrue(link.closed)

    def test_cancel_during_auto_gain_closes_without_further_commands(self):
        from measurement.connection import DeviceConnection
        session = DeviceConnection(False, [('SR 810', 'COM23')], [], None, None, drivers=middleware)
        link = Serial(b'SR810', b'0')
        send = link.write
        def cancel_on_gain(command):
            send(command)
            if command == b'AGAN':
                session.cancel()
        link.write = cancel_on_gain
        self.transport.return_value = link
        with self.assertRaises(InterruptedError):
            session.open(None, lambda *_: None, lambda *_: None)
        self.assertTrue(link.closed)
        self.assertEqual(link.sent[-1], b'AGAN')

    def test_dummy_first_read(self):
        self.assertTrue(math.isfinite(middleware.Detector(True, 'SR 810').detect()))
        self.transport.assert_not_called()

    def test_empty_or_bad_measurement_cannot_be_saved(self):
        for cls in (sr_810.SR810, sr_860.SR860):
            for raw in (b'', b' \r\n', b'NaN', b'inf', b'bad'):
                with self.subTest(cls=cls, raw=raw):
                    meter = cls.__new__(cls)
                    meter.s = Mock()
                    meter.s.read.return_value = raw
                    with self.assertRaises((TimeoutError, ValueError, RuntimeError)):
                        meter.detect()

    def test_true_zero_valid_but_bad_status_invalid(self):
        meter = sr_860.SR860.__new__(sr_860.SR860)
        meter.s = Mock()
        meter.s.read.side_effect = [b'0\r\n', b'0\r\n']
        self.assertEqual(meter.detect(), 0)
        for flag in (b'', b'4', b'bad'):
            with self.subTest(flag=flag):
                meter.s.read.side_effect = [b'3.3\r\n', flag]
                with self.assertRaises((TimeoutError, ValueError, RuntimeError)):
                    meter.detect()


class ManualScan(TestCase):
    def fixture(self):
        case = test_classic_scan.OriginalTests('test_strict_grid')
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def test_profile_autosave_and_copy_use_the_scan_unit(self):
        from measurement.manual_control import execute
        from measurement.manual_log import ScanLog
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from threading import Event
        for axis, fixed, unit in [('theta2theta', False, 'deg'), ('detector', False, 'deg'),
                                  ('sample', True, 'index'), ('wave', False, 'nm')]:
            with self.subTest(axis=axis, fixed=fixed), TemporaryDirectory() as folder:
                root = Path(folder)
                command = dict(op='RUN', axis=axis, start=2, stop=2 if fixed else 3, step=1)
                with ScanLog(root, None, {}, [command], output=root) as log:
                    for event in execute(None, [command], dict(avg=1, delay=0, settle=0), Event()):
                        log.accept(event)
                out, = root.glob('*_det-0_*.csv')
                raw, = log.folder.glob('*.csv')
                for path in (out, raw):
                    self.assertIn(f'({unit})', path.read_text().split('Signal')[0])
                    if axis != 'wave':
                        self.assertNotIn('lambda_0', path.read_text())

    def test_lost_reply_keeps_both_csv_files_unpublished(self):
        for model, cls in [('SR 810', sr_810.SR810), ('SR 860', sr_860.SR860)]:
            with self.subTest(model=model):
                case = self.fixture()
                meter = middleware.Detector(True, model)
                meter.pa = cls.__new__(cls)
                meter.pa.s = Mock()
                meter.pa.s.read.return_value = b''
                case.ui.detectors = [meter]
                case.execute()
                self.assertTrue(case.errors)
                self.assertFalse(case.points or case.commits or list(case.root.glob('*.csv')))

    def test_theta_is_independent_of_channel_selection(self):
        for which in (0, 1, 2):
            case = self.fixture()
            ui = case.ui
            ui.detectors = [Axis(), Axis()]
            ui.enabled_detectors.setCurrentIndex(which)
            ui.scan_type_combo.setCurrentIndex(SampleScanType.THETA2THETA.value)
            for key, value in [('start', 10), ('end', 11), ('step', 1)]:
                getattr(ui, key+'_set_spinbox_2').setValue(value)
            case.scan.prepare(axis=ScanAxis.SAMPLE)
            case.scan.worker.run()
            case.scan._finished()
            self.assertFalse(case.errors)
            self.assertEqual(ui.motion_controllers.detector_rotation_axis.moves[-2:], [20, 22])
            traces = {}
            for index in ([0, 1] if not which else [which-1]):
                xs = [x for _, _, i, x, _ in case.points if i == index]
                self.assertEqual(xs, [10, 11])
                traces[index] = dict(x=xs, y=[1, 1])
                path, = case.root.glob(f'*_det-{index}_*.csv')
                text = path.read_text(encoding='utf8')
                self.assertEqual([float(row.split(',')[0]) for row in text.splitlines()
                                  if not row.startswith('#')], xs)
                self.assertIn('deg', text)
                raw, = case.root.glob(f'*_{index}_data.csv')
                self.assertEqual([float(row.split(',')[1]) for row in raw.read_text().splitlines()
                                  if not row.startswith('#')], [20, 22])
            if not which:
                pair = Reference.dual(traces[0], traces[1], 0, 1).scan()
                pair.point(0, 10, 6)
                self.assertEqual(pair.point(1, 10, 2), (0, 10, 3))
