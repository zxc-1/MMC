#
# @file safe_serial.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Mutex-locked serial communications.
# @version See Git tags for version information.
# @date 2023.03.17
# 
# @copyright Copyright (c) 2022
# 
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
#

import time
import serial
from threading import Lock
from utilities import log
# from _typeshed import ReadableBuffer

safe_ports = {}
_registry = Lock()


def safe_close(port):
    port.close()


def SafeSerial(port: str, baudrate: int, timeout: float = ...):
    with _registry:
        if port not in safe_ports:
            safe_ports[port] = _SafeSerial(port, baudrate, timeout)
        return safe_ports[port]


class _SafeSerial:
    READ_DELAY = 0.05
    READ_SIZE = 128

    def __init__(self, port: str, baudrate: int, timeout: float = ...):
        self._port = port
        self._m = Lock()
        self._closed = False
        for attempt in range(11):
            try:
                self._s = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
                break
            except (OSError, serial.SerialException) as error:
                if attempt == 10:
                    raise
                log.warn("Failed to open", port, error)
                time.sleep(.25)

    def close(self):
        with _registry, self._m:
            if self._closed:
                return
            self._s.close()
            self._closed = True
            if safe_ports.get(self._port) is self:
                del safe_ports[self._port]

    def write(self, buf):
        with self._m:
            return self._write(buf)

    def _write(self, buf):
        return self._s.write(buf + b'\r\n')

    def read(self, size: int = READ_SIZE):
        with self._m:
            return self._read(size)

    def _read(self, size: int):
        time.sleep(self.READ_DELAY)
        return self._s.read(size)

    def xfer(self, tx_buf, rx_buf_size: int = READ_SIZE, custom_delay: float = 0.1):
        delay = max(self.READ_DELAY, custom_delay)
        with self._m:
            reply = None
            for msg in tx_buf:
                self._write(msg)
                time.sleep(delay)
                reply = self._read(rx_buf_size)
                time.sleep(delay)
            return reply
