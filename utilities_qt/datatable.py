#
# @file datatable.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief
# @version See Git tags for version information.
# @date 2022.09.07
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

from __future__ import annotations

from measurement.traces import TraceStore
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QHeaderView,
                             QMessageBox, QTableWidget, QTableWidgetItem)


class DataTableWidget(QTableWidget):
    """One row per (scan, detector). Selection, visibility and storage are separate."""
    curves_changed = pyqtSignal(int, object, bool)

    def __init__(self, parent, *, busy, scanning, store=None):
        super().__init__(0, 8, parent)
        self.store = store if store is not None else TraceStore()
        self.busy, self.scanning = busy, scanning
        self._pending = set()
        self._refresh = QTimer(self)
        self._refresh.setSingleShot(True)
        self._refresh.timeout.connect(self._flush)
        self.is_result = False
        self.setHorizontalHeaderLabels(["记录名称", "采集时间", "起点 (nm)", "终点 (nm)", "步长 (nm)", "点数", "叠加", "状态"])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.itemSelectionChanged.connect(self.__tableSelectAction)
        self.itemChanged.connect(self.__nameUpdated)

    @property
    def selectedItem(self):
        return sorted(index.row() for index in self.selectionModel().selectedRows())

    def insertData(self, det_idx, global_scan_id, xdata, ydata, metadata,
                   btn_disabled=True, name_editable=True):
        key = (global_scan_id, det_idx)
        self.store.begin(key, metadata, xdata, ydata, complete=not btn_disabled)
        self._pending.discard(key)
        self.clearSelection()
        row = self.store.keys.index(key)
        if row == self.rowCount():
            self.insertRow(row)
        self.focus_trace(None)
        self.store.visible(key, True)
        check = QCheckBox()
        check.setChecked(True)
        check.setDisabled(btn_disabled)
        check.setAccessibleName(f"叠加扫描 {global_scan_id + 1}")
        check.stateChanged.connect(lambda state: self.__plotCheckboxCb(key, state))
        self.setCellWidget(row, 6, check)
        self.blockSignals(True)
        try:
            for col in range(8):
                cell = QTableWidgetItem(f"扫描 {global_scan_id + 1:02d}" if col == 0 else "")
                if col or not name_editable or btn_disabled:
                    cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                cell.setTextAlignment(Qt.AlignCenter)
                self.setItem(row, col, cell)
        finally:
            self.blockSignals(False)
        stamp = metadata.get("tstamp")
        self.item(row,1).setText(stamp.strftime("%H:%M:%S") if stamp else "—")
        self.item(row,7).setText("采集中" if btn_disabled else "未保存")
        self.updateTableDisplay(det_idx, global_scan_id)
        self.scrollToItem(self.item(row, 0))
        return global_scan_id

    def insertDataAt(self, det_idx, global_scan_id, xdata, ydata):
        key = (global_scan_id, det_idx)
        if key not in self.store.records:
            return self.insertData(det_idx, global_scan_id, xdata, ydata, {})
        data = self.store.records[key]
        first = not len(data["x"])
        self.store.append(key, xdata, ydata)
        if first or len(data["x"]) <= 2 or not self.scanning():
            self.updateTableDisplay(det_idx, global_scan_id)
        else:
            self._pending.add(key)
            if not self._refresh.isActive():
                self._refresh.start(40)
        return global_scan_id

    def _flush(self):
        for scan_id, detector in tuple(self._pending):
            self.updateTableDisplay(detector, scan_id)

    def discard_partial(self, number):
        """Withdraw only unfinished rows if scan or reference calculation fails."""
        detectors = set()
        for row in reversed(range(len(self.store.keys))):
            key = self.store.keys[row]
            if key[0] != number or self.store.ready(key):
                continue
            detectors.add(key[1])
            self.removeRow(row)
            self.store.remove(key)
            self._pending.discard(key)
        if detectors:
            for det_idx in sorted(detectors):
                self.updatePlots(det_idx)
        elif self.is_result:
            self.updatePlots(0)

    def markInsertFinished(self, det_idx, global_scan_id):
        key = (global_scan_id, det_idx)
        if key in self._pending:
            self.updateTableDisplay(det_idx, global_scan_id)
        self.store.finish(key)
        self.cellWidget(self.store.keys.index(key), 6).setEnabled(True)
        cell = self.item(self.store.keys.index(key), 0)
        cell.setFlags(cell.flags() | Qt.ItemIsEditable)
        row = self.store.keys.index(key)
        if not self.store.records[key]["saved"]:
            self.item(row,7).setText("未保存")

    def mark_saved(self, key):
        self.store.mark_saved(key)
        cell = self.item(self.store.keys.index(key), 7)
        cell.setText("已保存")
        cell.setForeground(QColor("#008970"))

    def focus_trace(self, key):
        self.store.focus(key)
        for row, record in enumerate(self.store.keys):
            checked = record == key
            box = self.cellWidget(row, 6)
            if box is None:
                continue
            previous = box.blockSignals(True)
            box.setChecked(checked)
            box.blockSignals(previous)

    def updateTableDisplay(self, det_idx, global_scan_id=None):
        # Keep the editor and checkbox alive as new measurements arrive.
        if global_scan_id is not None:
            key = (global_scan_id, det_idx)
            self._pending.discard(key)
            row = self.store.keys.index(key)
            xs = self.store.records[key]["x"]
            values = [xs[0], xs[-1], xs[1]-xs[0] if len(xs)>1 else None] if len(xs) else [None]*3
            self.item(row,5).setText(str(len(xs)))
            wavelength = self.store.metadata[key].get("x_unit") == "nm"
            self._sync_unit_headers()
            for col, value in enumerate(values, 2):
                text = "—"
                if value is not None:
                    number = float(value)
                    if wavelength and not 0 < abs(number) < .001:
                        text = f"{number:.3f}"
                    else:
                        text = str(round(number, 6))
                self.item(row, col).setText(text)
        self.updatePlots(det_idx)

    def _sync_unit_headers(self):
        units = {
            self.store.metadata.get(k, {}).get("x_unit", "nm")
            for k in self.store.keys
        }
        if len(units) == 1:
            x_unit, = units
            unit_label = {"nm": "nm", "deg": "°", "mm": "mm", "index": "序号"}.get(x_unit, x_unit)
            suffix = f" ({unit_label})" if unit_label else ""
        else:
            suffix = ""
        for idx_col, prefix in ((2, "起点"), (3, "终点"), (4, "步长")):
            h_item = self.horizontalHeaderItem(idx_col)
            if h_item is not None:
                h_item.setText(f"{prefix}{suffix}")

    def updatePlots(self, det_idx):
        self.curves_changed.emit(det_idx, self.store.curves(), self.is_result)

    def __nameUpdated(self, cell):
        if cell.column() == 0 and 0 <= cell.row() < len(self.store.keys):
            key = self.store.keys[cell.row()]
            data = self.store.records[key]
            name = cell.text().strip()
            default_names = {f"扫描 {key[0] + 1}", f"扫描 {key[0] + 1:02d}"}
            data["name"] = "" if name in default_names else name
            self.updatePlots(key[1])

    def __plotCheckboxCb(self, key, state):
        self.store.visible(key, state == Qt.Checked)
        self.updatePlots(key[1])

    def saveDataCb(self):
        return self.save_data_auto()

    def save_data_auto(self, scanIdx=None, which_detector=None):
        if scanIdx is None:
            if not self.store.selected:
                return None, None
            key = self.store.selected[0]
        else:
            key = (scanIdx, which_detector)
        return self.store.export(key)

    def delDataCb(self):
        if self.busy():
            return
        # Deleting from the end keeps all remaining row numbers valid.
        for row in reversed(self.selectedItem):
            key = self.store.keys[row]
            data = self.store.records[key]
            if not self.store.ready(key):
                continue
            name = self.item(row, 0).text()
            msg = f"从当前表移除 {name}（{len(data['x'])} 点）？已保存的文件会保留。"
            if QMessageBox.question(self, "删除记录", msg, QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                continue
            self.removeRow(row)
            self.store.remove(key)
            self._pending.discard(key)
            self._sync_unit_headers()
            self.updatePlots(key[1])

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete:
            self.delDataCb()
        else:
            super().keyPressEvent(event)

    def __tableSelectAction(self):
        self.store.select(self.selectedItem)
        if len(self.store.selected) == 1 and not self.scanning():
            key, = self.store.selected
            self.focus_trace(key)
            self.updatePlots(key[1])
