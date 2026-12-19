# McPherson Monochromator Controller Software

MMC controls monochromators, motion controllers and detectors from the original Qt desktop window.
Use the [current operating guide and lab acceptance record](documentation/Recipe-Runs.md) for this fork.
The [original manual, Rev. 3](documentation/manual.pdf) covers the legacy controls.
See [Architecture](documentation/Architecture.md) for the scan engine and device boundaries.

## Running MMC

On Windows 10/11 x64, extract the complete `MMCS.zip` to a writable local directory.
Start `MMCS/MMCS.exe` and keep its sibling `app` directory in place. Builds are distributed through
[this fork's releases](https://github.com/zxc-1/MMC/releases) after merge. This development branch
still requires Windows and instrument acceptance.

For a first offline check, use a clean test account, disconnect physical hardware and select simulation.
The Help menu opens this build's guide and the original PDF locally. About opens the license and
[this repository](https://github.com/zxc-1/MMC).

## Devices and measurements

- A verified station uses the MP 789A-4, MP 792 and KI 6485. Startup may reconnect a remembered
  station and check devices. Confirm actual starting positions before enabling its open-loop axes.
  Neither startup nor confirmation commands a move. Concurrent motion requires a verified profile.
- Select one recipe for each single-sample run. The program waits for confirmation of manual filter,
  sample/direct-beam and polarization changes. A detector-only background step runs automatically.
- Manual connections also support SR810 and SR860 serial instruments and the KST101 with a ZFS25B.
  Check all ports, travel limits and calibrations before confirming a manual connection. Legacy
  controller initialization may move equipment. A software stop does not guarantee a physical stop.
- Set the SR810 front-panel output to RS-232 before connecting. Both lock-ins use 9600 baud.
  A missing reply, invalid reading or SR860 error byte interrupts the scan. A numerical zero is valid.
  In theta–2theta scans, each channel uses the sample angle. The raw file records both axis positions.
- Export settings as `.ini`. The import dialog also reads older INI settings named `.csv`.
  Use Save selected record for measurement CSV files.

## Thorlabs setup

Only the KST hardware path needs [64-bit Kinesis](https://www.thorlabs.com/software_pages/ViewSoftwarePage.cfm?Code=Motion_Control&viewtab=0).
Install it under `C:\Program Files\Thorlabs\Kinesis`, open it once, verify the serial number and
ZFS25B stage settings, then close Kinesis. Select the matching USB serial number in MMC.
The controller is enabled after these checks. Stop does not trigger a home command.
If enumeration fails, inspect the controller selector tooltip and the logs. Check for the
Python.NET bridge under `app/runtime/pythonnet/runtime/Python.Runtime.dll` and verify the
runtime manifest. Kinesis itself is installed separately. The simulator and serial devices
can run without Kinesis.

## Windows startup troubleshooting

The Windows device manager queries serial ports and Kinesis in separate processes.
A native driver failure is shown in the device manager with its exit code and pauses
refresh. Available serial instruments and the explicit simulation mode remain usable.
After correcting the driver installation, click **重试设备查询**. An unavailable KST
cannot be selected or connected. Hardware initialization and measurement still use
the selected driver and require the normal instrument acceptance checks.

For the upstream startup issue, check `app/runtime/pythonnet/runtime/Python.Runtime.dll`:
open Properties and use **Unblock** if Windows shows that option for the downloaded file.
For KST hardware, install 64-bit Kinesis in `C:\Program Files\Thorlabs\Kinesis` and run
it once before MMC. A missing Kinesis installation is reported explicitly; serial and
simulation use do not require it. Use a writable extraction directory. The upstream
README also suggests administrator mode for permissions problems; the portable build
does not require elevation by default.

The launcher enables fault reporting before application imports and writes
`%LOCALAPPDATA%\MMC\startup.log`, including native probe tracebacks. The original
[upstream troubleshooting](https://github.com/mitbailey/MMC#troubleshooting) documents
startup symptoms; a `0xC0000005` code alone does not identify a specific DLL.

## Development and packaging

All platforms load the bundled Frex Sans GB, Inter, and DejaVu Sans Mono typefaces for
both widgets and plots so UI typography matches the design specification identically
without system font installation. Keep the entire `fonts/ui` directory, including
its licenses and provenance manifest, in distributions. Startup logs record the
selected font families and any font-loading failures.

Launch from the checkout with `python mmc.py` in a Python 3.12 environment with PyQt5,
Matplotlib, NumPy, openpyxl and pyserial. Upstream `mitbailey/MMC` pinned older source versions;
the embedded Windows runtime tracks its packages in `app/runtime-packages.json`. The full test suite also
uses openpyxl and Node.js. On macOS run
`QT_QPA_PLATFORM=offscreen python3 -B -m unittest discover -s tests -p 'test_*.py'`.

The historical PyInstaller recipes are `pyinstaller mmc.spec` for directory mode and
`pyinstaller mmc_onefile.spec` for single-file mode. The portable Windows build uses the
existing x64 launcher and embedded Python 3.12 runtime. See the [offline staging instructions](documentation/Windows.md).
Do not reuse native Python 3.9 modules in this runtime.

## Reporting problems

Open an [issue in this fork](https://github.com/zxc-1/MMC/issues) with the build, device model,
steps, expected behavior and actual result. Remove identifying information from logs and examples.
Submit changes against this fork's `master` branch.

# Licensing

    Copyright (C) 2023  Mit Bailey

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
