#
# @file scan_events.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief The MMC GUI and program.
# @version See Git tags for version information.
# @date 2022.08.03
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

"""MMC scan controls and presentation of one-way acquisition events."""
from pathlib import Path

from PyQt5.QtWidgets import QFileDialog

from utilities import log
from measurement.scan_output import filename
from measurement.exports import CsvRequest, save_once
from utilities_qt import scan


def _in_run(window):
    recipe = vars(window).get("recipe")
    return recipe is not None and recipe.session is not None


class ScanEvents:
    @property
    def scanRunning(self):
        return self.operations.owner in ("manual", "queue")

    def begin_queue(self):
        if self.operations.busy or self.moving:
            return
        if self.scan_queue is None:
            log.warn('Cannot Execute Scan Queue: No queue file loaded.')
            self.QMessageBoxWarning(
                'Cannot Execute Scan Queue', 'No queue file loaded.')
            return

        log.info('Queue Executor Thread starting.')
        try:
            self.runtime.control.start(scan.manual_request(self, lines=self.scan_queue))
        except Exception as error:
            self.QMessageBoxWarning("Manual control", str(error))

    def save_data_cb(self):
        if self.table_tabs.currentIndex() == 0:
            table = self.table_result
        else:
            table = self.table_list[self.table_tabs.currentIndex() - 1]

        if not table.selectedItem:
            self.QMessageBoxWarning('Save CSV', 'Select a completed scan first.')
            return

        if self.runtime.exports.busy:
            self.QMessageBoxWarning("Save CSV", "请等待 CSV 保存完成")
            return
        requests, rows = [], []
        try:
            for key in table.store.selected:
                data, metadata = table.store.export(key)
                if not data or not metadata or metadata["scan_id"] != key[0]:
                    raise ValueError("请选择已完成的扫描记录")
                target, _ = QFileDialog.getSaveFileName(
                    self, "Save CSV", str(Path.home() / "Documents" / filename(metadata, key[1])),
                    "CSV (*.csv)")
                if target:
                    requests.append(CsvRequest.snapshot(target, key[1], metadata, data,
                                                        self.dummy, replace=True))
                    rows.append((key, data))
            if requests:
                self.runtime.exports.submit(requests)
                self._export_rows = table, rows
        except (ValueError, OSError, KeyError, RuntimeError) as exc:
            self.QMessageBoxCritical("Save CSV", str(exc))

    def receive_exports(self):
        result = self.runtime.exports.poll()
        if result is None:
            return
        count, error = result
        table, rows = self._export_rows
        self._export_rows = None
        for key, original in rows[:count]:
            if table.store.records.get(key) is original:
                table.mark_saved(key)
        if error:
            self.QMessageBoxCritical("Save CSV", error)

    def save_data_auto(self, table, which_detector, scanIdx=None, button=False, *, directory=None):
        """Legacy one-shot calls outside the desktop acquisition path."""
        if button:
            return self.save_data_cb()
        data, metadata = (table.saveDataCb() if scanIdx is None else
                          table.save_data_auto(scanIdx=scanIdx, which_detector=which_detector))
        if not directory and self.autosave_data_bool:
            directory = self.data_save_directory
        saved = save_once(data, metadata, which_detector, scanIdx, directory,
                          getattr(self, "dummy", False) is True)
        if saved and hasattr(table, "mark_saved"):
            table.mark_saved((metadata["scan_id"], which_detector))
        return saved

    def homing_finished(self):
        if not self.scanRunning and not _in_run(self):
            self.scan_status_update("IDLE")

    def manual_busy(self):
        return self.runtime.manual_busy()

    def disable_movement_sensitive_buttons(self, disable: bool):
        in_run = self.recipe is not None and self.recipe.session is not None
        busy = disable or self.operations.busy or self.moving
        disable = busy or self.operations.motion_blocked or (self.station_controls is not None and self.station.locked)
        self.begin_queue_button.setDisabled(disable)
        self.home_all_axes.setDisabled(disable)
        for uiel in self.movement_sensitive_metalist:
            for uie in uiel:
                if uie is not None:
                    uie.setDisabled(disable)

        self.axis_bindings.refresh_actions(disable)
        self.stop_scan_button.setEnabled(self.scanRunning or in_run)
        if self.recipe is not None:
            self.recipe.sync_record_actions()
            self.clear_plots_button.setEnabled(not busy)
            if not in_run:
                self.recipe.set_mode_enabled(not busy)
            if hasattr(self.recipe, "workspace"):
                self.recipe.workspace.status()
        if self.station_controls:
            self.station_controls.constrain()

    def scan_status_update(self, status):
        if status == "IDLE" and self.operations.motion_blocked:
            status = "CHECK POSITION"
        status = {"IDLE":"就绪", "HOMING":"回零中", "PREPARING":"准备中", "MOVING":"移动中",
                  "SAMPLING":"采集中", "HOLDING":"等待稳定", "STOPPED":"已停止",
                  "RUNNING":"执行中", "CHECK POSITION":"请核对位置", "ZEROING":"定位中"}.get(status,status)
        self.status_label.setText(
            '<html><head/><body><p><span style=" font-weight:600;">%s</span></p></body></html>' % (status))

    def scan_progress(self, curr_percent, secs_remaining):
        """ Updates the progress bar to reflect the current scan progress.

        Called from a signal in scan.py.

        Args:
            curr_percent (_type_): _description_
        """

        self.progressbar.setProperty("manualComplete", False)
        self.progressbar.setValue(curr_percent)

        # New average = old average * (n-1)/n + new value /n

        MIN_TIME = 10.0

        if secs_remaining < MIN_TIME:
            self.scan_time_left = 0.0
        else:
            n = 10.0
            self.scan_time_left = self.scan_time_left * (n - 1.0) / n + secs_remaining / n

        log.debug('scan_progress:', curr_percent)

    def update_scan_timer_stage1(self):
        try:
            if not getattr(self, '_scan_timer_connected', False):
                self.scan_remaining_timer.timeout.connect(self.update_scan_timer_stage2)
                self._scan_timer_connected = True
            self.scan_remaining_timer.start(250)
        except Exception as e:
            log.error(f"Failed to start scan timer: {e}")

    def update_scan_timer_stage2(self):
        try:
            self.scan_time_left -= 0.25

            MIN_TIME = 10.0

            if self.scan_time_left < MIN_TIME:
                self.scan_time_left = 0.0
                self.scan_time.setText(f"")
            else:
                self.scan_time.setText(f"{self.scan_time_left:.1f} s")
        except Exception as e:
            log.error(f"Failed to update scan timer: {e}")

    def scan_complete(self):
        if not self.scan.success:
            # A failed scan did not advance global_scan_id. Release its slot before reuse.
            for table in [*self.table_list, self.table_result]:
                table.discard_partial(self.global_scan_id)
        self.reference_scan = None
        self.scan_remaining_timer.stop()
        self.scan_time.setText("")
        self.scan_status_update("IDLE")
        points = getattr(self, "committed_points", 0)
        complete = self.scan.success and bool(points)
        self.progressbar.setProperty("committedPoints", points if complete else 0)
        self.progressbar.setProperty("manualComplete", complete)
        self.progressbar.setValue(100 if complete else 0)
        if not self.scan.worker.queued and self.scan.success:
            count = {scan.ScanAxis.MAIN: self.scan_repeats,
                     scan.ScanAxis.SAMPLE: self.scan_repeats_3,
                     scan.ScanAxis.DETECTOR: self.scan_repeats_4}[self.scan.ctrl_axis]
            count.setValue(0)
        self.disable_movement_sensitive_buttons(False)

    def scan_data_begin(self, which_detector: int, det_idx: int, scans_global_scan_id: int, metadata: dict):
        self.committed_points = 0
        if hasattr(self, "progressbar"):
            self.progressbar.setProperty("manualComplete", False)
            self.progressbar.setValue(0)
        self.scan_remaining_timer.stop()

        self.update_scan_timer_stage1()

        if scans_global_scan_id != self.global_scan_id:
            log.error('Global scan ID mismatch %d != %d' %
                      (scans_global_scan_id, self.global_scan_id))

        if self.reference_active:
            try:
                self.reference.check_coordinates(metadata)
                if which_detector and self.reference.channels:
                    raise ValueError("双通道参考运算需要同时采集两个探测器")
            except ValueError as error:
                self.reference_scan = None
                self.statusBar().showMessage(f"参考运算中止，保留原始数据 · {error}")
            else:
                if self.reference_number != scans_global_scan_id or self.reference_scan is None:
                    self.reference_number = scans_global_scan_id
                    self.reference_scan = self.reference.scan()
                if not self.reference.channels or det_idx == self.reference.channels[0]:
                    self.table_result.insertData(det_idx, scans_global_scan_id, None, None, metadata)

        # Keep the chosen channel when all detectors are acquiring. A results
        # tab with no live reference would otherwise leave the graph blank.
        display = vars(self).get("display")
        if display and not display.run_mode:
            if which_detector:
                self.table_tabs.setCurrentIndex(det_idx + 1)
            elif (self.table_tabs.currentIndex() > len(self.table_list)
                  or (self.table_tabs.currentIndex() == 0 and self.reference_scan is None)):
                self.table_tabs.setCurrentIndex(1)
        self.table_list[det_idx].insertData(
            det_idx, self.global_scan_id, None, None, metadata)

    def scan_data_update(self, which_detector: int, scan_idx: int, det_idx: int, xdata: float, ydata: float):
        self.table_list[det_idx].insertDataAt(det_idx, scan_idx, xdata, ydata)
        if self.reference_scan is None:
            return
        try:
            result = self.reference_scan.point(det_idx, xdata, ydata)
        except ValueError as error:
            self.reference_scan = None
            self.table_result.discard_partial(scan_idx)
            self.statusBar().showMessage(f"参考运算中止，保留原始数据 · {error}")
            return
        if result is not None:
            channel, x, y = result
            self.table_result.insertDataAt(channel, scan_idx, x, y)

    def scan_data_complete(self, which_detector: int, scan_idx: int, scan_class: str, directory=None):
        """Render a published scan. The worker has already committed all channels."""
        if scan_idx != self.global_scan_id:
            return
        indices = range(len(self.table_list)) if which_detector == 0 else [which_detector - 1]
        self.global_scan_id = scan_idx + 1
        for index in indices:
            table = self.table_list[index]
            table.markInsertFinished(index, scan_idx)
            if directory is not None:
                table.mark_saved((scan_idx, index))
            key = (scan_idx, index)
            self.committed_points = len(table.store.records[key]["x"])
            if key in self.table_result.store.records:
                derived = self.table_result.store.records[key]
                raw = table.store.records[key]
                if (self.reference_scan is not None and self.reference_number == scan_idx
                        and not self.reference_scan.pending
                        and len(derived["x"]) == len(raw["x"]) == len(self.reference_scan.reference.x)):
                    self.table_result.markInsertFinished(index, scan_idx)
                else:
                    self.table_result.discard_partial(scan_idx)
                    self.statusBar().showMessage("参考曲线点数不一致，已保留原始数据")
        self.reference_scan = None

    def start_manual(self, axis, key):
        if self.manual_busy() or self.operations.busy:
            return
        try:
            self.runtime.control.start(scan.manual_request(self, axis))
        except Exception as error:
            self.QMessageBoxWarning("Manual control", str(error))

    def scan_button_pressed(self):
        self.start_manual(scan.ScanAxis.MAIN, "wave")

    def scan_sm_button_pressed(self):
        self.start_manual(scan.ScanAxis.SAMPLE, "sample")

    def scan_dm_button_pressed(self):
        self.start_manual(scan.ScanAxis.DETECTOR, "detector")

    def stop_master_button_pressed(self):
        try:
            kind = self.runtime.control.stop()
        except Exception as exc:
            self.QMessageBoxCritical("Stop not confirmed", str(exc))
            return
        if kind == "recipe":
            self.recipe.refresh()
        else:
            for field in (self.scan_repeats, self.scan_repeats_3, self.scan_repeats_4):
                field.setValue(0)
