#
# @file sr810.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Detector Driver for the SR810 Lock-In Amplifier.
# @version See Git tags for version information.
# @date 2023.08.08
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

# NOTES ABOUT LOCKIN
# INTERFACE >>> Setup
# GPIB/RS232:   RS232
# ADDRESS:      12
# BAUD:         9600
# PARITY:       None

import time

from .lockin import LockIn


class SR810(LockIn):
    # SR810 RS-232 responses terminate with CR (\r, 0x0D) by default.
    TERMINATOR = b'\r'

    def __init__(self, man_port: str = None, *, cancelled=None):
        self.connect(man_port, 1, cancelled)

    def configure(self):
        self.settings(b'LOCL 0', b'OFLT 9', b'OFSL 1', b'SYNC 1', b'ISRC 0',
                      b'ICPL 0', b'IGND 0')
        self.check()
        self.s.write(b'AGAN')
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.cancelled is not None:
                if self.cancelled.wait(.1):
                    raise InterruptedError("已取消连接")
            else:
                time.sleep(.1)
            ready = self.query(b'*STB? 1')
            if ready == b'1':
                break
            if ready != b'0':
                raise RuntimeError(f"SR810 invalid ready bit ({ready!r})")
        else:
            raise TimeoutError("SR810 auto gain failed to finish within 30 s")
        self.settings(b'RMOD 1', b'ILIN 3')

    def detect(self):
        return self.read_x(b'OUTP? 1')

    def short_name(self):
        return 'SR810'

    def long_name(self):
        return 'Stanford Research Systems 810 Lock-In Amplifier'

class SR810_DUMMY:
    def __init__(self, man_port: str = None):
        self.prev_mes = 0

    def detect(self):
        import numpy as np

        mes = self.prev_mes + np.random.normal(0, 1)
        self.prev_mes = mes

        return mes

    def close(self):
        pass

    def __del__(self):
        pass

    def short_name(self):
        return 'SR810'

    def long_name(self):
        return 'Stanford Research Systems 810 Lock-In Amplifier'