#
# @file sr860.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Detector Driver for the SR860 Lock-In Amplifier.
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

from .lockin import LockIn


class SR860(LockIn):
    def __init__(self, port: str, *, cancelled=None):
        self.connect(port, .25, cancelled)

    def configure(self):
        # SR860 Programming, pp. 112–114, 147. LOCL is unavailable over RS-232.
        self.settings(b'ERRE 255', b'OFLT 11', b'OFSL 1', b'SYNC 1',
                      b'IVMD 0', b'ISRC 0', b'ICPL 0', b'IGND 0')

    def detect(self):
        value = self.read_x(b'OUTP? 0')
        # ERRS? returns and clears the full error byte (pp. 150, 154).
        status = self.query(b'ERRS?')
        if status != b'0':
            raise RuntimeError(f"SR860 ERRS? 异常 ({status!r})")
        return value

    def short_name(self):
        return 'SR860'

    def long_name(self):
        return 'Stanford Research Systems 860 Lock-In Amplifier'

class SR860_DUMMY:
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
        return 'SR860'

    def long_name(self):
        return 'Stanford Research Systems 860 Lock-In Amplifier'