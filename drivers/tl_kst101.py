#
# @file _thorlabs_kst_advanced.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief High-level ThorLabs KST driver wrapper.
# @version See Git tags for version information.
# @date 2024.05.06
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

from threading import RLock
from time import sleep

from .stagedevice import StageDevice


def _kinesis():
    """Load the Windows-only bridge on demand, including when listing K-Cubes."""
    try:
        from . import thorlabs_net
        return thorlabs_net
    except Exception as error:
        raise RuntimeError(f"请检查 64 位 Kinesis 和 Python.NET · {error}") from error


class ThorlabsKST101(StageDevice):
    OPEN_DEVICES = set()
    LOCK = RLock()

    @staticmethod
    def _list_devices_unlocked():
        api = _kinesis()
        try:
            api.DeviceManagerCLI.BuildDeviceList()
            return list(map(str, api.DeviceManagerCLI.GetDeviceList(api.KCubeStepper.DevicePrefix)))
        except Exception as error:
            raise RuntimeError(f"KST device enumeration failed · {error}") from error

    @classmethod
    def list_devices(cls):
        # Building the list is passive. Do not connect to other USB devices to get labels.
        with cls.LOCK:
            return cls._list_devices_unlocked()

    def __init__(self, ser, pollingIntervalMs=250):
        self._dev = None
        self._polling = False
        self.serial = str(ser)
        self._home_speed_mult = self._move_speed_mult = 1
        if not self.serial.isascii() or not self.serial.isdecimal():
            raise ValueError("Select the KST serial number")
        with self.LOCK:
            if self.serial in self.OPEN_DEVICES:
                raise RuntimeError(f"KST {self.serial} already open")
            if self.serial not in self._list_devices_unlocked():
                raise RuntimeError(f"KST {self.serial} not found")
            self.api = _kinesis()
            try:
                dev = self._dev = self.api.KCubeStepper.CreateKCubeStepper(self.serial)
                if dev is None:
                    raise RuntimeError("No K-Cube controller")
                dev.Connect(self.serial)
                sleep(.25)
                if not self.api.DeviceManagerCLI.IsDeviceConnected(self.serial):
                    raise RuntimeError("Connection check failed")
                if str(dev.GetDeviceInfo().SerialNumberText) != self.serial:
                    raise RuntimeError("Controller serial number mismatch")
                if not dev.IsSettingsInitialized():
                    dev.WaitForSettingsInitialized(5000)
                    if not dev.IsSettingsInitialized():
                        raise TimeoutError("Kinesis settings timeout")
                option = self.api.DeviceConfiguration.DeviceSettingsUseOptionType.UseFileSettings
                config = dev.LoadMotorConfiguration(dev.DeviceID, option)
                self._stage = str(config.DeviceSettingsName).strip()
                if self._stage.upper() != "ZFS25B":
                    raise RuntimeError(f"Expected ZFS25B in Kinesis, got {self._stage!r}")
                if dev.StartPolling(pollingIntervalMs) is False:
                    raise RuntimeError("Could not start position polling")
                self._polling = True
                sleep(pollingIntervalMs / 1000)
                if dev.EnableDevice() is False:
                    raise RuntimeError("KST enable failed")
                sleep(.25)
                self.OPEN_DEVICES.add(self.serial)
            except Exception as error:
                self._disconnect()
                raise RuntimeError(f"KST {self.serial} · {error}") from error

    def _disconnect(self):
        dev = self._dev
        if dev is None:
            return
        try:
            if self._polling:
                dev.StopPolling()
        finally:
            try:
                dev.Disconnect()
            finally:
                self._dev = None
                self._polling = False
                self.OPEN_DEVICES.discard(self.serial)

    def _require_dev(self):
        dev = self._dev
        if dev is None:
            raise RuntimeError(f"KST {self.serial} is closed")
        return dev

    def close(self):
        if self._dev is None and self.serial not in self.OPEN_DEVICES:
            return
        with self.LOCK:
            self._disconnect()

    def backend(self):
        return 'Thorlabs'

    def get_stage(self):
        return self._stage

    def home(self, timeout_ms=90000):
        with self.LOCK:
            return self._require_dev().Home(timeout_ms)

    def get_position(self):
        with self.LOCK:
            return int(self._require_dev().Position_DeviceUnit)

    def stop(self):
        # A controller may require manual homing after a stop. Never start it here.
        with self.LOCK:
            return self._require_dev().Stop(0)

    def is_moving(self):
        with self.LOCK:
            return str(self._require_dev().State) in ("Moving", "Homing")

    def is_homing(self):
        with self.LOCK:
            return str(self._require_dev().State) == "Homing"

    def move_to(self, position, backlash=None, timeout_ms=60000):
        target = int(position)
        if not -2**31 <= target < 2**31:
            raise ValueError(f"KST position out of Int32 range: {target}")
        with self.LOCK:
            return self._require_dev().MoveTo_DeviceUnit(target, timeout_ms)

    def move_relative(self, steps, timeout_ms=60000):
        delta = int(steps)
        if not -2**31 < delta < 2**31:
            raise ValueError(f"KST relative steps out of Int32 range: {delta}")
        if delta:
            direction = self.api.MotorDirection
            with self.LOCK:
                return self._require_dev().MoveRelative_DeviceUnit(
                    direction.Forward if delta > 0 else direction.Backward,
                    self.api.Int32(abs(delta)), timeout_ms)

    def set_home_speed_mult(self, speed):
        self._home_speed_mult = speed

    def set_move_speed_mult(self, speed):
        self._move_speed_mult = speed

    def short_name(self):
        return 'KSTX01'

    def long_name(self):
        return 'Thorlabs ' + self.short_name()


class KSTDummy(StageDevice):
    @staticmethod
    def list_devices():
        return ['DUMMY_DEVICE_1']

    def __init__(self, port):
        self.serial = port
        self._position = 0
        self._home_speed_mult = self._move_speed_mult = 1

    def get_stage(self):
        return 'ZFS25B'

    def backend(self):
        return 'Thorlabs'

    def home(self):
        self._position = 0
        return True

    def close(self):
        pass

    def stop(self):
        pass

    def is_moving(self):
        return False

    def is_homing(self):
        return False

    def get_position(self):
        return self._position

    def move_to(self, position, backlash=None):
        self._position = position

    def move_relative(self, steps):
        self._position += steps

    def set_home_speed_mult(self, speed):
        self._home_speed_mult = speed

    def set_move_speed_mult(self, speed):
        self._move_speed_mult = speed

    def short_name(self):
        return 'KSTX01 DUMMY'

    def long_name(self):
        return 'Thorlabs ' + self.short_name()
