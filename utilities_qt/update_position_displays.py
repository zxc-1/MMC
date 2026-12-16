#
# @file update_position_displays.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief
# @version See Git tags for version information.
# @date 2023.02.1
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

from threading import Lock
from PyQt5.QtCore import QThread, QTimer, pyqtSignal
from measurement.positions import AXIS_NAMES, poll


class UpdatePositionDisplays(QThread):
    frame = pyqtSignal(int, object)

    def __init__(self, receive, cadence=1000):
        super().__init__()
        self.frame.connect(receive)
        self._cadence = cadence
        self._lock = Lock()
        self._axes = ()
        self._generation = 0

    def configure(self, controllers):
        axes = tuple(getattr(controllers, name) for name in AXIS_NAMES)
        with self._lock:
            self._axes = axes
            self._generation += 1

    def current(self, generation):
        with self._lock:
            return generation == self._generation

    def run(self):
        def update():
            with self._lock:
                axes, generation = self._axes, self._generation
            if axes:
                self.frame.emit(generation, poll(axes))

        timer = QTimer()
        timer.timeout.connect(update)
        timer.start(self._cadence)
        self.exec()
        timer.stop()
