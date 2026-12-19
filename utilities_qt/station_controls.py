"""Bind checked station profiles to MMC's existing device, table and motion controls."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QCheckBox, QFileDialog, QMessageBox, QPushButton, QLabel, QHBoxLayout

from measurement.manual_control import positions
from measurement.method import load, require, save
from measurement.station_devices import validated_steps
from utilities_qt.start_confirmation import StartConfirmation
from measurement.tasks import StationTasks



def _prompt_ini_action(parent, summary_text):
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle("INI 配置核对")
    box.setText(summary_text)
    prefill_btn = box.addButton("预填到档案编辑器", QMessageBox.ActionRole)
    close_btn = box.addButton("关闭", QMessageBox.RejectRole)
    box.setDefaultButton(close_btn)
    box.exec()
    return box.clickedButton() is prefill_btn


class Profiles:
    def __init__(self, host):
        from utilities_qt import theme
        from utilities_qt.appearance import action_icon
        p = theme.palette()
        self.host = host
        self.startup_file = host.recipe_root / "startup-station.json"
        host.connect_devices_thread.SIGNAL_reference.connect(self.verify_start)
        self.selected = None
        self.caption = QLabel()
        self.caption.setObjectName("datum")

        dmw = host.dmw
        cap_col_w = QLabel("机台档案")
        cap_col_w.setObjectName("fieldCaption")
        from PyQt5.QtWidgets import QVBoxLayout
        meta_col = QVBoxLayout()
        meta_col.setContentsMargins(0, 0, 0, 0)
        meta_col.setSpacing(2)
        meta_col.addWidget(cap_col_w)
        meta_col.addWidget(self.caption)

        self.load_btn = QPushButton("载入档案")
        self.edit_btn = QPushButton("编辑档案")
        self.clear_btn = QPushButton("清除选择")
        self.clear_btn.setObjectName("mutedLink")
        for btn, icon_n, slot in (
            (self.load_btn, "folder", self.load),
            (self.edit_btn, "edit", self.edit),
            (self.clear_btn, None, self.clear),
        ):
            btn.setFixedHeight(34)
            if icon_n:
                action_icon(btn, icon_n, p["icon"], 4)
            btn.clicked.connect(lambda _, action=slot: self.invoke(action))

        if hasattr(dmw, "_profile_row"):
            dmw._profile_row.addLayout(meta_col, 1)
            dmw._profile_row.addWidget(self.load_btn)
            dmw._profile_row.addWidget(self.edit_btn)
            dmw._profile_row.addWidget(self.clear_btn)
        else:
            row = QHBoxLayout()
            dmw.layout().insertLayout(dmw.layout().count() - 2, row)
            row.addLayout(meta_col, 1)
            row.addWidget(self.load_btn)
            row.addWidget(self.edit_btn)
            row.addWidget(self.clear_btn)

        self.reconnect = QCheckBox("下次自动连接此机台，启动时仍需确认三轴起点")
        self.reconnect.setChecked(True)
        self.reconnect.setToolTip("仅记住成功连接的已核验机台。每次启动都需人工确认三轴起点。")
        self.reconnect.clicked.connect(lambda checked: None if checked else self.forget())
        if hasattr(dmw, "_reconnect_slot"):
            dmw._reconnect_slot.addWidget(self.reconnect)
        self.clear()

    def startup(self):
        h = self.host
        if (not h.dmw.isVisible() or h.main_gui_booted or h.connecting_devices
                or h.dmw.dum_checkbox.isChecked()):
            return
        if not self.reconnect.isChecked() or not self.startup_file.is_file():
            return
        if h.station.locked:
            self.caption.setText("上次停机未确认，自动连接已暂停")
            return
        try:
            profile = load(self.startup_file)
            self.select(profile)
            h.connect_devices(automatic=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.caption.setText(f"未自动连接 · {exc}")

    def forget(self):
        try:
            self.startup_file.unlink(missing_ok=True)
        except OSError as exc:
            self.reconnect.setChecked(True)
            self.host.QMessageBoxWarning("自动连接", f"未能取消自动连接 · {exc}")
            return
        self.reconnect.setChecked(False)

    def remember(self):
        if self.reconnect.isChecked() and self.host.station.bench and self.host.station.bench.ready:
            try:
                save(self.startup_file, self.host.station.profile)
            except OSError as exc:
                self.host.QMessageBoxWarning("自动连接", f"未能记住机台 · {exc}")

    def verify_start(self, request):
        h = self.host
        worker = h.connect_devices_thread
        if request is not worker.reference or worker.cancelled.is_set():
            return
        profile = worker.connection.profile
        h._connect_devices_status("设备已连接，等待确认三轴起点")
        dialog = StartConfirmation(profile, h.dmw)
        try:
            accepted = dialog.exec() == StartConfirmation.Accepted
        finally:
            dialog.deleteLater()
        if request is not worker.reference or worker.cancelled.is_set():
            return
        if accepted:
            request.set()
        else:
            worker.cancel()

    def invoke(self, action):
        if self.host.connecting_devices:
            return
        try:
            action()
        except Exception as exc:
            self.host.QMessageBoxWarning("Station profile", str(exc))

    def clear(self):
        self.selected = None
        self.caption.setText("未选择档案")
        from utilities_qt.device_manager import sync_dmw_state
        sync_dmw_state(self.host)

    def load(self):
        path, _ = QFileDialog.getOpenFileName(self.host.dmw, "载入机台档案", "", "机台档案 (*.json)")
        if path:
            self.select(load(Path(path)))

    def compare(self):
        from measurement.calibration import read_instrument
        from utilities_qt.profile_ui import ProfileDialog
        path, _ = QFileDialog.getOpenFileName(self.host.dmw, "核对原始 INI 配置", "", "配置文件 (*.ini *.csv)")
        if not path:
            return
        ini_file = Path(path)
        summary = read_instrument(ini_file)
        if not _prompt_ini_action(self.host.dmw, summary):
            return
        dialog = ProfileDialog(self.host.dmw, deepcopy(self.selected))
        try:
            dialog.prefill_from_ini(ini_file)
            if dialog.exec():
                self.select(dialog.profile)
        finally:
            dialog.deleteLater()

    def edit(self):
        from utilities_qt.profile_ui import ProfileDialog
        dialog = ProfileDialog(self.host.dmw, deepcopy(self.selected))
        try:
            if dialog.exec():
                self.select(dialog.profile)
        finally:
            dialog.deleteLater()

    def select(self, profile):
        validated_steps(profile)
        h = self.host
        h.dmw.dum_checkbox.setChecked(False)
        keys = ("meter", "main", "rotation")
        names = [v.split()[0] for v in h.dev_list]
        for key in keys:
            require(profile["ports"][key] in names, "Device Manager 未找到 " + profile["ports"][key])
        h.dmw.num_detectors.setValue(1)
        h.dmw.num_motion_controllers.setValue(2)
        ports = h.detector_rows.ports + h.controller_rows.ports
        models = h.detector_rows.models + h.controller_rows.models
        for key, port, model, idx in zip(keys, ports, models, (0,1,2)):
            port.setCurrentIndex(1 + names.index(profile["ports"][key]))
            model.setCurrentIndex(idx)
        self.selected = deepcopy(profile)
        self.caption.setText(f"{profile['machine']}   ·   {profile['calibration_id']}")
        from utilities_qt.device_manager import sync_dmw_state
        sync_dmw_state(self.host)

    def validate_selection(self, detectors, controllers):
        ports = self.selected["ports"]
        require(detectors == [("KI 6485",ports["meter"])] and
                controllers == [("MP 789A-4",ports["main"]), ("MP 792",ports["rotation"])],
                "设备或串口与已选档案不符，请重新核对。")
        validated_steps(self.selected)


class StationControls:
    """Render the station task events and apply profile-specific UI constraints."""
    def __init__(self, host):
        self.host = host
        self.station = host.station
        self.jobs = StationTasks(self.station, host.recipe_root, heartbeat=host.heartbeat,
                                 operations=host.operations)
        self.timer = QTimer(host)
        self.timer.timeout.connect(self.poll)
        self.failed = False
        self.display(positions(self.station.bench))

    def refresh_positions(self):
        try:
            self.display(positions(self.station.bench))
        except ValueError:
            h = self.host
            for field in (h.currpos_nm, h.sra_pos, h.dra_pos):
                field.setText("—")
                field.setToolTip("位置未确认，请现场核验")

    def display(self, pos):
        h = self.host
        h.currpos_nm.setText(f"{pos['wave']:.4f}")
        h.sra_pos.setText(f"{pos['sample']:.4f}")
        h.dra_pos.setText(f"{pos['detector']:.4f}")

    def constrain(self):
        h = self.host
        for control in (h.home_button,h.home_all_axes,
                h.sample_rotate_home_button,h.detector_rotate_home_button,h.sample_trans_home_button,
                h.sample_angle_home_button,h.sample_angle_move_button,h.sample_trans_move_button,
                h.main_drive_axis,h.filter_wheel_axis,
                h.sample_rot_axis,h.sample_angle_axis,
                h.sample_trans_axis,h.detector_axis,
                h.actionImport_Config,h.actionExport_Config,h.actionSave_Current_Config,
                h.invert_mes):
            control.setDisabled(True)
            control.setToolTip("由已核验的机台档案指定。改变基准前须断开并重新核验。")

    def started(self):
        self.failed = False
        self.host.disable_movement_sensitive_buttons(True)
        self.host.scan_status_update("RUNNING")
        self.timer.start(35)

    def receive(self, event):
        h = self.host
        if self.failed:
            return
        self.display(event['positions'])
        kind = event['kind']
        if kind == 'begin':
            self.points = []
        elif kind == 'point':
            self.points.append((event['x'], event['current']))
            h.progressbar.setValue(int(event['index']*100/event['total']))
        elif kind == 'read':
            h.statusBar().showMessage(f"{event['current']:.7g} pA")
        elif kind == 'end':
            # The worker sends end only after ScanLog has flushed and re-read this scan.
            idx = h.global_scan_id
            key = 'sample' if event['axis']=='theta2theta' else event['axis']
            axis = self.station.profile["axes"][key]
            from measurement.scan_output import coordinates
            from measurement.calibration_trace import manual_metadata
            metadata = dict(tstamp=datetime.now(), steps_per_value=axis["steps"],
                            **coordinates(event["axis"], event["fixed"]),
                            axis=event["axis"], fixed_position=event.get("fixed_position"),
                            mm_per_nm=0, scan_id=idx,
                            **manual_metadata(key, self.station.profile, event.get("wavelength_calibration")))
            h.scan_data_begin(0,0,idx,metadata)
            if h.reference_active:
                for x,y in self.points:
                    h.scan_data_update(0,idx,0,x,y)
            elif self.points:
                h.table_list[0].insertDataAt(0, idx, *zip(*self.points))
            h.scan_data_complete(1, idx, key)
            h.table_list[0].mark_saved((idx, 0))

    def poll(self):
        h = self.host
        try:
            finished = self.jobs.poll(self.receive)
        except Exception as exc:
            self.timer.stop()
            self.failed = True
            try:
                h.runtime.control.stop()
            except Exception:
                pass
            h.QMessageBoxCritical("Manual data",str(exc))
            if self.jobs.thread is not None:
                self.timer.start(35)
            return
        if finished:
            self.timer.stop()
            self.refresh_positions()
            h.scan_remaining_timer.stop()
            h.disable_movement_sensitive_buttons(False)
            h.scan_status_update("CHECK POSITION" if self.station.locked else "IDLE")
            if self.jobs.error and not isinstance(self.jobs.error,InterruptedError):
                h.QMessageBoxCritical("Manual control",str(self.jobs.error))
            h.recipe.history_filter()
