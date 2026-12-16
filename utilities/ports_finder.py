#
# @file ports_finder.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Provides a layer of abstraction between the MMC GUI and the underlying hardware device drivers.
# @version See Git tags for version information.
# @date 2022.09.23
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

import sys
from utilities.port_probe import query
from utilities import log

apt_error = ""


def find_com_ports():
    return query("COM") if sys.platform == "win32" else _com_ports()


def _com_ports():
    import serial.tools.list_ports
    ports = serial.tools.list_ports.comports()

    dev_list = []
    for port, desc, hwid in sorted(ports):
        dev_list.append("%s %s %s"%(port, desc, hwid))
    return dev_list

def find_serial_ports():
    """Ask the OS about ports without opening (or toggling lines on) any of them."""
    return query("SERIAL") if sys.platform == "win32" else _serial_ports()


def _serial_ports():
    import serial.tools.list_ports
    return [port for port, _, _ in serial.tools.list_ports.comports()]


def find_apt_ports():
    return query("KST") if sys.platform == "win32" else _apt_ports()


def _apt_ports():
    from drivers.tl_kst101 import ThorlabsKST101
    return [f"{serial} Thorlabs KST" for serial in ThorlabsKST101.list_devices()]


def generate_virtual_ports(num):
    virt_dev_list = []
    for i in range(num):
        virt_dev_list.append('VIRTUAL_%d - For testing purposes.'%(i))
    return virt_dev_list

def find_all_ports(virtualize, include_apt=False):
    global apt_error
    ports = list(find_com_ports())
    if include_apt:
        try:
            ports.extend(find_apt_ports())
            apt_error = ""
        except (ImportError, OSError, RuntimeError) as error:
            message = f"Kinesis · {error}"
            if message != apt_error:
                log.warn(message)
            apt_error = message
    if virtualize:
        ports.extend(generate_virtual_ports(5))
    return ports
