"""Exercise the original drivers without opening hardware."""
import unittest
from unittest.mock import patch
from utilities import safe_serial
from drivers.mp_789a_4 import MP_789A_4
from drivers.mp_792 import MP_792


class Wire:
    def __init__(self, **settings):
        self.closes = 0
        self.error = False

    def close(self):
        self.closes += 1

    def write(self, msg):
        if self.error:
            raise OSError("disconnected")
        return len(msg)

    def read(self, size):
        return b" #\r\n"


class Ports(unittest.TestCase):
    def setUp(self):
        for ctx in (patch.object(safe_serial, "safe_ports", {}),
                    patch("serial.Serial", Wire), patch("utilities.safe_serial.time.sleep"),
                    patch("utilities.ports_finder.find_serial_ports", return_value=["COM94"]),
                    patch("utilities.log.info"), patch("utilities.log.debug")):
            ctx.start()
            self.addCleanup(ctx.stop)

    def unlock_if_needed(self, port):
        if port._m.locked():
            port._m.release()

    def test_close_evicts_cached_connection(self):
        a = safe_serial.SafeSerial("COM91", 9600, .1)
        self.addCleanup(self.unlock_if_needed, a)
        a.close()
        b = safe_serial.SafeSerial("COM91", 9600, .1)
        self.assertIsNot(a, b)
        a.close()
        self.assertEqual(a._s.closes, 1)
        self.assertIs(b, safe_serial.SafeSerial("COM91", 9600, .1))
        b.close()

    def test_error_releases_exchange_mutex(self):
        port = safe_serial.SafeSerial("COM92", 9600, .1)
        self.addCleanup(self.unlock_if_needed, port)
        port._s.error = True
        with self.assertRaisesRegex(OSError, "disconnected"):
            port.xfer([b"query"])
        self.assertFalse(port._m.locked())
        port.close()

    def test_failed_open_not_cached(self):
        with patch("serial.Serial", side_effect=OSError("not present")), patch("utilities.log.warn"):
            with self.assertRaisesRegex(OSError, "not present"):
                safe_serial.SafeSerial("COM93", 9600, .1)
        self.assertNotIn("COM93",safe_serial.safe_ports)

    def test_both_motion_drivers_stop_status_workers_before_port_close(self):
        for cls in (MP_789A_4, MP_792):
            with self.subTest(driver=cls):
                driver = cls("COM94")
                self.addCleanup(driver.close)
                self.assertTrue(driver.movement_status_tid.is_alive())
                driver.close()
                self.assertFalse(driver.movement_status_tid.is_alive())
                self.assertNotIn("COM94",safe_serial.safe_ports)

    def test_bad_handshake_releases_port(self):
        for cls in (MP_789A_4, MP_792):
            with self.subTest(driver=cls), patch.object(Wire, "read", return_value=b"bad"):
                with self.assertRaisesRegex(RuntimeError, "Invalid response"):
                    cls("COM94")
                self.assertNotIn("COM94",safe_serial.safe_ports)
