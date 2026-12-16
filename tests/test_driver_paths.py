import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from importlib import import_module


class DeviceRegression(unittest.TestCase):
    def verify_import(self):
        try:
            return import_module('middleware')
        except ModuleNotFoundError as exc:
            self.fail(f"driver package is not standalone: {exc}")

    def test_no_reset_on_discovery(self):
        for path in ('drivers/ki_picoammeter.py', 'middleware.py'):
            self.assertNotIn("write(b'*RST')",(Path(__file__).resolve().parents[1]/path).read_text())

    def test_no_bad_sample_in_average(self):
        m=self.verify_import()
        det=m.Detector.__new__(m.Detector)
        det.pa=m.ki_pico.KI_Picoammeter.__new__(m.ki_pico.KI_Picoammeter)
        det.pa.s=Mock()
        det.pa.s.read.side_effect=[b'2e-12A,1,0\n']+[b'']*10
        det.detect_delay=0
        det.per_detection_averages=2
        with self.assertRaises(TimeoutError):
            det.detect()

    def test_busy(self):
        m=self.verify_import()
        with patch.object(m.log,'warn'):
            ma=m.mp789.MP_789A_4.__new__(m.mp789.MP_789A_4)
            ma._homing=ma._backlash_lock=False
            ma._moving=True
            with self.assertRaises(RuntimeError):
                ma.move_to(10,0)
            ra=m.mp792.MP_792.__new__(m.mp792.MP_792)
            ra._is_homing=ra._backlash_lock_l=[False]*4
            ra._is_moving_l=[False,True,False,False]
            with self.assertRaises(RuntimeError):
                ra.move_to(10,2,0)

    def test_main_driver_requires_exact_idle(self):
        m=self.verify_import()
        ma=m.mp789.MP_789A_4.__new__(m.mp789.MP_789A_4)
        ma.s=Mock()
        ma.moving_poll_mutex=Mock()
        with patch.object(m.log,'debug'),patch.object(m.mp789.time,'sleep'):
            ma.s.xfer.return_value=b'^ 10\r\n#\r\n'
            self.assertTrue(ma._is_moving())
            ma.s.xfer.return_value=b'^ 0\r\n#\r\n'
            self.assertFalse(ma._is_moving())

    def test_rotary_stop_leaves_position_uncommitted(self):
        m=self.verify_import()
        dev=m.mp792.MP_792.__new__(m.mp792.MP_792)
        dev._position=[0]*4
        dev._is_moving_l=[False]*4
        dev._move_speed_mult_l=[1]*4
        dev._is_homing=dev._backlash_lock_l=[False]*4
        dev.stop_queued_l=[0]*4
        dev.s=Mock()
        dev._enact_speed_factor=Mock()
        def interrupt(_):
            dev.stop_queued_l[2]=1
            dev._is_moving_l[2]=False
        with patch.object(m.mp792.time,'sleep',interrupt),patch.object(m.log,'info'):
            with self.assertRaises(InterruptedError):
                dev.move_relative(43,2)
        self.assertEqual(dev._position[2],0)
