#
# @file connect_devices.py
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

# OS and SYS Imports
from threading import Event

# PyQt Imports
from PyQt5.QtCore import (pyqtSignal, QThread)
from PyQt5.QtWidgets import (QMainWindow)

# Custom Imports
from measurement.connection import DeviceConnection
from utilities import log
import traceback

class ConnectDevices(QThread):
    SIGNAL_reference = pyqtSignal(object)
    SIGNAL_complete = pyqtSignal(object)
    SIGNAL_failure = pyqtSignal(object)
    SIGNAL_status = pyqtSignal(str)
    SIGNAL_load_bar = pyqtSignal(int)
    SIGNAL_qmsg_info = pyqtSignal(str, str)
    SIGNAL_qmsg_warn = pyqtSignal(str, str)
    SIGNAL_qmsg_crit = pyqtSignal(str, str)

    def __init__(self, parent: QMainWindow):
        super(ConnectDevices, self).__init__()
        self.SIGNAL_complete.connect(parent._connect_devices)
        self.SIGNAL_failure.connect(parent._connect_devices_failure_cleanup)
        self.SIGNAL_status.connect(parent._connect_devices_status)
        self.SIGNAL_load_bar.connect(parent._connect_devices_progress_anim)
        self.SIGNAL_qmsg_info.connect(parent.QMessageBoxInformation)
        self.SIGNAL_qmsg_warn.connect(parent.QMessageBoxWarning)
        self.SIGNAL_qmsg_crit.connect(parent.QMessageBoxCritical)

        self.link = parent.runtime.link
        self.cancelled = Event()
        self.connection = None
        self.reference = None

    def configure(self, dummy, detectors, controllers, station=None, profile=None, *, automatic=False):
        from utilities_qt.bootstrap import drivers
        self.connection = DeviceConnection(dummy, detectors, controllers, station, profile,
                                           drivers=drivers, automatic=automatic)
        self.link.prepare(self.connection)
        self.cancelled = self.connection.cancelled
        self.reference = None

    def verify_reference(self):
        """Only this connection may consume an answer from the device manager."""
        self.check()
        request = Event()
        self.reference = request
        self.SIGNAL_reference.emit(request)
        while not request.wait(.1):
            if self.cancelled.is_set():
                return False
        return not self.cancelled.is_set()

    def cancel(self):
        self.cancelled.set()
        if self.reference is not None:
            self.reference.set()
        if self.connection:
            self.connection.cancel()

    def disconnect(self):
        self.link.disconnect()

    def check(self):
        if self.cancelled.is_set():
            raise InterruptedError('Connection cancelled. Verify the device state before retrying.')

    def run(self):
        connection = self.connection
        try:
            self.SIGNAL_load_bar.emit(0)
            connection.open(self.verify_reference, self.SIGNAL_status.emit, self.SIGNAL_load_bar.emit)
        except Exception as error:
            log.error(traceback.format_exc())
            self.SIGNAL_status.emit(str(error))
            self.SIGNAL_failure.emit(connection)
            if not isinstance(error, InterruptedError):
                self.SIGNAL_qmsg_warn.emit("Connection failure", str(error))
            return
        self.SIGNAL_load_bar.emit(10000)
        self.SIGNAL_complete.emit(connection)
