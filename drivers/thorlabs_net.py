#
# @file thorlabs_net.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief Load the Windows Kinesis assemblies for the Thorlabs K-Cube.
# @version See Git tags for version information.
# @date 2024.05.23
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

import os
from pathlib import Path
import sys

if sys.platform != "win32":
    raise OSError("Kinesis requires Windows x64")

candidates = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Thorlabs" / "Kinesis",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Thorlabs" / "Kinesis",
]
directory = next((d for d in candidates if (d / "Thorlabs.MotionControl.DeviceManagerCLI.dll").is_file()),
                 candidates[0])
assemblies = [directory / f"Thorlabs.MotionControl.{name}.dll"
              for name in ("DeviceManagerCLI", "GenericMotorCLI", "KCube.StepperMotorCLI")]
for library in assemblies:
    if not library.is_file():
        raise FileNotFoundError(library)

import clr

if str(directory) not in sys.path:
    sys.path.append(str(directory))
_dll_path = os.add_dll_directory(str(directory))
for library in assemblies:
    clr.AddReference(str(library))

from Thorlabs.MotionControl.DeviceManagerCLI import DeviceConfiguration, DeviceManagerCLI
from Thorlabs.MotionControl.GenericMotorCLI import MotorDirection
from Thorlabs.MotionControl.KCube.StepperMotorCLI import KCubeStepper
from System import Int32
