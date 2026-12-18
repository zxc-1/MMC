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
from threading import Lock, RLock
from utilities import log
# from _typeshed import ReadableBuffer

safe_ports = {}
_registry = RLock()


def safe_close(port):
    port.close()


def SafeSerial(port: str, baudrate: int, timeout: float | None = None):
    with _registry:
        existing = safe_ports.get(port)
        if existing is not None:
            if existing._baudrate != baudrate:
                raise ValueError(f"Port {port} already open at {existing._baudrate} baud")
            return existing
    created = _SafeSerial(port, baudrate, timeout)
    with _registry:
        existing = safe_ports.get(port)
        if existing is not None:
            created._close_unregistered()
            if existing._baudrate != baudrate:
                raise ValueError(f"Port {port} already open at {existing._baudrate} baud")
            return existing
        safe_ports[port] = created
        return created


class _SafeSerial:
    READ_DELAY = 0.05
    READ_SIZE = 128

    def __init__(self, port: str, baudrate: int, timeout: float | None = None,
                 write_timeout: float | None = None):
        self._port = port
        self._baudrate = baudrate
        self._m = Lock()
        self._closed = False
        w_timeout = write_timeout if write_timeout is not None else (max(1.0, float(timeout)) if timeout else 2.0)
        for attempt in range(11):
            try:
                try:
                    self._s = serial.Serial(
                        port=port, baudrate=baudrate, timeout=timeout, write_timeout=w_timeout
                    )
                except TypeError:
                    self._s = serial.Serial(port, baudrate, timeout=timeout)
                    self._s.write_timeout = w_timeout
                break
            except (OSError, serial.SerialException) as error:
                if attempt == 10:
                    raise
                log.warn("Failed to open", port, error)
                time.sleep(.25)

    def _close_unregistered(self):
        with self._m:
            if not self._closed:
                self._s.close()
                self._closed = True

    def close(self):
        if self._closed:
            return
        with _registry, self._m:
            if self._closed:
                return
            self._s.close()
            self._closed = True
            if safe_ports.get(self._port) is self:
                del safe_ports[self._port]

    def _require_open(self):
        if self._closed:
            raise OSError(f"Serial port {self._port} is closed")

    def write(self, buf):
        with self._m:
            return self._write(buf)

    def _write(self, buf):
        self._require_open()
        wire = buf + b'\r\n'
        written = self._s.write(wire)
        if written is not None and written != len(wire):
            raise OSError(f"Short write on {self._port}: {written}/{len(wire)}")
        return written

    def read(self, size: int = READ_SIZE, terminator: bytes | None = None):
        with self._m:
            return self._read(size, terminator=terminator)

    def _read(self, size: int, terminator: bytes | None = None):
        self._require_open()
        if terminator is not None and hasattr(self._s, "read_until"):
            return self._s.read_until(terminator, size=size)
        time.sleep(self.READ_DELAY)
        return self._s.read(size)

    def query(self, buf, size: int = READ_SIZE, terminator: bytes | None = b'\n'):
        with self._m:
            self._require_open()
            if hasattr(self._s, "reset_input_buffer"):
                self._s.reset_input_buffer()
            self._write(buf)
            return self._read(size, terminator=terminator)

    def xfer(self, tx_buf, rx_buf_size: int = READ_SIZE, custom_delay: float = 0.1,
             terminator: bytes | None = b'#\r\n'):
        delay = max(self.READ_DELAY, custom_delay)
        with self._m:
            self._require_open()
            use_until = terminator is not None and hasattr(self._s, "read_until")
            if hasattr(self._s, "reset_input_buffer"):
                self._s.reset_input_buffer()
            reply = None
            for msg in tx_buf:
                self._write(msg)
                if use_until:
                    reply = self._s.read_until(terminator, size=rx_buf_size)
                else:
                    time.sleep(delay)
                    reply = self._read(rx_buf_size)
                    time.sleep(delay)
            return reply
