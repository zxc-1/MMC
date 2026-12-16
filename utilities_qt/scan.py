#
# @file scan.py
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

"""Qt adapter for the shared manual and queue engine."""
from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot, QThread
from measurement.watchdog import ControlLost
from measurement.tasks import ManualTask
from measurement.control import ManualRequest
from measurement.acquisition import (AXES, Acquisition, Cancelled, Equipment, Events,
                                     Settings, ScanAxis, SampleScanType, wavelengths)


def manual_request(view, axis=ScanAxis.MAIN, *, lines=None, move=False):
    values = dict(first_id=view.global_scan_id,
                  output=view.data_save_directory if view.autosave_data_bool else None,
                  averages=getattr(view, "per_detection_averages", 1),
                  delay=getattr(view, "detection_delay", 0), settle=view.scan_start_delay)
    if move or lines is not None:
        return ManualRequest(**values, lines=tuple(lines) if lines is not None else None)
    suffix, field = {ScanAxis.MAIN: ("", "scan_repeats"),
                     ScanAxis.SAMPLE: ("_2", "scan_repeats_3"),
                     ScanAxis.DETECTOR: ("_3", "scan_repeats_4")}[axis]
    counter = getattr(view, field, None)
    grid = tuple(getattr(view, name + "_set_spinbox" + suffix).value()
                 for name in ("start", "end", "step"))
    return ManualRequest(**values, axis=axis, mode=view.scan_type_combo.currentIndex(),
                         grid=grid, repeats=int(counter.value()) if counter is not None else 0)


class Worker(QThread):
    error = pyqtSignal(str, str)

    def __init__(self, job, request, queued, repeats):
        self.repeats = repeats
        super().__init__()
        self.job = job
        self.request = request
        self.queued = queued

    def run(self):
        try:
            if self.queued:
                self.job.queue(self.request)
            else:
                self.job.series(*self.request, repeats=self.repeats)
        except (Cancelled, ControlLost):
            self.job.events.status("STOPPED")
        except Exception as error:
            self.error.emit("Queue failed" if self.queued else "Scan failed", str(error))


class Scan(QObject):
    """Lives on the UI thread. Only signals and frozen values cross the boundary."""
    status = pyqtSignal(str)
    progress = pyqtSignal(int, float)
    begin = pyqtSignal(int, int, int, dict)
    point = pyqtSignal(int, int, int, float, float)
    commit = pyqtSignal(object, int, int, str, object)
    controls = pyqtSignal(str, tuple)
    hold_seconds = 1.0
    wavelengths = staticmethod(wavelengths)

    def __init__(self, view, *, heartbeat=None):
        super().__init__()
        self.view = view
        self.heartbeat = heartbeat
        self.status.connect(view.scan_status_update)
        self.progress.connect(view.scan_progress)
        self.begin.connect(view.scan_data_begin)
        self.point.connect(view.scan_data_update)
        self.commit.connect(self._commit)
        self.controls.connect(self._display)
        self.worker = self.claim = None
        self.ctrl_axis = ScanAxis.MAIN

    def _controls(self, axis):
        suffix = {ScanAxis.MAIN: "", ScanAxis.SAMPLE: "_2", ScanAxis.DETECTOR: "_3"}[axis]
        return tuple(getattr(self.view, field + "_set_spinbox" + suffix)
                     for field in ("start", "end", "step"))

    @pyqtSlot(str, tuple)
    def _display(self, code, values):
        axis, sample_type, _ = AXES[code]
        if axis == ScanAxis.SAMPLE:
            self.view.scan_type_combo.setCurrentIndex(sample_type.value)
        for ctrl, value in zip(self._controls(axis), values):
            ctrl.setValue(value)

    @pyqtSlot(object, int, int, str, object)
    def _commit(self, identity, which, number, kind, folder):
        if self.claim is identity:
            self.view.scan_data_complete(which, number, kind, folder)

    def prepare(self, axis=ScanAxis.MAIN, *, queue=None, form=None):
        view = self.view
        claim = ManualTask(view.operations, queue is not None)
        try:
            form = form or manual_request(view, axis, lines=queue)
            motors = view.motion_controllers
            equipment = Equipment(motors.main_drive_axis, motors.sample_rotation_axis,
                                  motors.sample_translation_axis, motors.detector_rotation_axis,
                                  tuple(view.detectors))
            settings = Settings(form.first_id, view.enabled_detectors.currentIndex(),
                                view.mes_sign, view.zero_ofst, form.settle, form.output,
                                getattr(view, "dummy", False) is True, self.hold_seconds)
            if queue is None:
                request = (axis, SampleScanType(form.mode), form.grid)
            else:
                request = form.lines
            emit = self.commit.emit
            events = Events(lambda *args: emit(claim, *args), self.status.emit, self.progress.emit,
                            self.begin.emit, self.point.emit, self.controls.emit)
            job = Acquisition(equipment, settings, events)
            self.finishing = False
            self.worker = Worker(job, request, queue is not None, form.repeats)
            self.worker.finished.connect(self._finished)
            self.worker.error.connect(view.QMessageBoxCritical)
            self.ctrl_axis, self.claim = axis, claim
            view.disable_movement_sensitive_buttons(True)
        except Exception:
            self.claim = None
            claim.finish()
            raise

    def start(self, axis=ScanAxis.MAIN, *, queue=None, form=None):
        try:
            self.prepare(axis, queue=queue, form=form)
        except Exception as error:
            self.view.QMessageBoxCritical("Scan", str(error))
            return
        try:
            if self.heartbeat:
                self.worker.job.supervise(self.heartbeat)
            self.worker.start()
        except Exception as error:
            self._finished()
            self.view.QMessageBoxCritical("Scan", str(error))

    def report_timeout(self):
        if not self.claim:
            return
        if self.finishing:
            self._finished()
            return
        message = self.claim.timeout(self.worker.job)
        if message:
            self.view.scan_status_update("CHECK POSITION")
            self.view.QMessageBoxCritical("测量中断", message)

    @pyqtSlot()
    def _finished(self):
        if not self.claim:
            return
        self.finishing = True
        claim, job = self.claim, self.worker.job
        if not claim.finish(job):
            self.view.scan_status_update("CHECK POSITION")
            return
        self.claim = None
        message = claim.timeout(job)
        self.view.scan_complete()
        if message:
            self.view.QMessageBoxCritical("测量中断", message)

    @property
    def success(self):
        return self.worker.job.success and not self.worker.job.cancelled.is_set()

    def isRunning(self):
        return self.claim is not None

    def cancel(self):
        if self.claim:
            self.worker.job.cancel()
