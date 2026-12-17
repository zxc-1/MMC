"""Device selection for the original MMC Designer form."""
import hashlib

from PyQt5 import QtGui, uic
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QComboBox, QDialog, QHBoxLayout, QMessageBox, QPushButton
from utilities_qt.bootstrap import drivers as middleware
from utilities.config import save_config_devman, load_config_devman
from utilities import log, version
from utilities_qt.appearance import device_manager
from utilities_qt.station_controls import Profiles


class DeviceRows:
    def __init__(self, layout, first_row, port, model, supported):
        self.layout = layout
        self.rows = [first_row]
        self.ports = [port]
        self.models = [model]
        self.supported = supported
        model.addItems(supported)

    def resize(self, count, devices):
        while len(self.ports) > count:
            row = self.rows.pop()
            self.layout.removeItem(row)
            for widget in (self.ports.pop(), self.models.pop()):
                widget.setParent(None)
                widget.deleteLater()
            row.deleteLater()
        while len(self.ports) < count:
            port, model = QComboBox(), QComboBox()
            self.fill(port, devices)
            model.addItems(self.supported)
            row = QHBoxLayout()
            row.addWidget(port, 4)
            row.addWidget(model, 1)
            self.layout.addLayout(row)
            self.rows.append(row)
            self.ports.append(port)
            self.models.append(model)

    @staticmethod
    def fill(combo, devices):
        old = combo.currentText()
        combo.clear()
        combo.addItem("请选择设备端口")
        combo.addItems(devices)
        if old in devices:
            combo.setCurrentIndex(1 + devices.index(old))

    def choices(self):
        return [(model.currentText(), port.currentText().split()[0])
                for port, model in zip(self.ports, self.models) if port.currentIndex() > 0]


def refresh(host):
    offline = host.dmw.dum_checkbox.isChecked()
    host.discovery_error = ""
    warning = ""
    try:
        devices = (middleware.ports_finder.generate_virtual_ports(32)
                   if offline else middleware.find_all_ports(False))
        warning = "" if offline else middleware.ports_finder.apt_error
    except (ImportError, OSError, RuntimeError) as error:
        devices = []
        host.discovery_error = f"串口查询失败 · {error}"
        log.warn(host.discovery_error)
    message = host.discovery_error or warning
    host.dmw.mtn_combo.setToolTip(warning)
    host.dmw.label_2.setText(f"{message}\n已暂停自动刷新。处理后点击重试，也可使用模拟模式。"
                           if message else host.device_hint)
    host.discovery_retry.setVisible(bool(message))
    if message or offline:
        host.device_timer.stop()
    elif not host.device_timer.isActive():
        host.device_timer.start(10000)
    text = "".join(f"{item}\n" for item in devices)
    if host.dmw_list == "~DEVICE LIST~\n" + text:
        return
    host.dev_list = list(devices)
    host.dmw_list = "~DEVICE LIST~\n" + text
    host.dev_list_hash = hashlib.md5(text.encode()).hexdigest()
    for group in (host.detector_rows, host.controller_rows):
        for port in group.ports:
            group.fill(port, host.dev_list)


def bind(host, dialog):
    host.detector_rows = DeviceRows(dialog.detector_combo_layout, dialog.detector_combo_sublayout,
                                    dialog.samp_combo, dialog.samp_model_combo,
                                    middleware.Detector.SupportedDevices)
    host.controller_rows = DeviceRows(dialog.mtn_ctrl_combo_layout, dialog.mtn_ctrl_combo_sublayout,
                                     dialog.mtn_combo, dialog.mtn_model_combo,
                                     middleware.MotionController.SupportedDevices)


def setup(host, form, resource_dir, dummy):
    dialog = QDialog(host)
    uic.loadUi(form, dialog)
    host.dmw = dialog
    dialog.setWindowTitle(f"{version.__long_name__} ({version.__version__}-{host.git_hash})")
    device_manager(host)
    host.dmw_list = ""
    host.dev_list = []
    host.discovery_error = ""
    host.device_hint = dialog.label_2.text()
    dialog.label_2.setWordWrap(True)
    host.discovery_retry = QPushButton("重试设备查询", dialog)
    dialog.layout().addWidget(host.discovery_retry)
    host.discovery_retry.clicked.connect(lambda: host.devman_list_devices())
    host.device_timer = QTimer(host)
    host.device_timer.timeout.connect(host.devman_list_devices)
    host.num_detectors = host.num_motion_controllers = 1
    bind(host, dialog)
    dialog.acc_button.clicked.connect(host.connect_devices)
    dialog.cancel_button.clicked.connect(host.cancel_connect_devices)
    dialog.cancel_button.setEnabled(False)
    dialog.dum_checkbox.setChecked(dummy)
    dialog.dum_checkbox.toggled.connect(host.change_device_mode)
    dialog.num_detectors.valueChanged.connect(host.update_num_detectors_ui)
    dialog.num_motion_controllers.valueChanged.connect(host.update_num_motion_controllers_ui)
    for add, sub, field in ((dialog.d_add, dialog.d_sub, dialog.num_detectors),
                            (dialog.mc_add, dialog.mc_sub, dialog.num_motion_controllers)):
        add.clicked.connect(field.stepUp)
        sub.clicked.connect(field.stepDown)
    if dummy:
        host.change_device_mode(True)
    else:
        host.devman_list_devices(True)
    host.profiles = Profiles(host)
    dialog.rejected.connect(host.device_manager_closed)
    dialog.installEventFilter(host)
    host.anim_dmw_load_spinner = QtGui.QMovie(resource_dir + "/res/131.gif")
    dialog.load_spinner.setMovie(host.anim_dmw_load_spinner)
    dialog.show()
    if not log.logging_to_file():
        host.QMessageBoxCritical("Log File Error", "无法创建日志文件，请检查日志目录的写入权限。")


def connect_devices(host, *, automatic=False):
    if host.main_gui_booted or host.connecting_devices or host.connect_devices_thread.isRunning():
        return
    try:
        host.connect_devices_thread.disconnect()
    except RuntimeError as exc:
        host.QMessageBoxCritical("上次连接尚未释放", str(exc))
        return
    host.dummy = host.dmw.dum_checkbox.isChecked()
    detectors = host.detector_rows.choices()
    controllers = host.controller_rows.choices()
    if (len(controllers) != host.num_motion_controllers or not controllers
            or (host.num_detectors > 1 and len(detectors) != host.num_detectors)):
        host.QMessageBoxWarning("Connection", "Select a port for each controller and detector.")
        return
    if not host.dummy:
        for model, port in detectors + controllers:
            is_cube = model == middleware.MotionController.SupportedDevices[0]
            if is_cube != port.isdecimal():
                warning = middleware.ports_finder.apt_error if is_cube else ""
                host.QMessageBoxWarning("Connection", warning or "KST 请选择设备序列号，串口仪器请选择串口。")
                return
    ports = [port for _, port in detectors + controllers]
    if len(set(ports)) != len(ports):
        host.QMessageBoxWarning("Connection", "Each device needs its own port.")
        return
    profile = host.profiles.selected
    if automatic and (not profile or host.dummy or host.station.locked):
        return
    if not host.dummy and host.station.locked:
        if host.QMessageBoxQuestion("Check position", "上次停机未确认。已现场核实设备静止、位置及连接状态？") != QMessageBox.Yes:
            return
        host.station.acknowledge_stop()
    if profile:
        try:
            host.profiles.validate_selection(detectors,controllers)
        except ValueError as exc:
            host.QMessageBoxWarning("Station",str(exc))
            return
    elif not host.dummy:
        if host.QMessageBoxQuestion("Connect devices",
                "Connecting may initialize instruments and home axes. Check the ports, "
                "calibration and motion area before proceeding. Continue?") != QMessageBox.Yes:
            return
        try:
            host.save_config_devman(host.settings_dir + '/devman.ini')
        except OSError as exc:
            log.warn('Could not save device manager layout:', exc)
    try:
        host.connect_devices_thread.configure(host.dummy, detectors, controllers, host.station, profile,
                                              automatic=automatic)
    except Exception as exc:
        host.runtime.link.failed()
        host.QMessageBoxCritical("设备配置失败", str(exc))
        return
    host.device_timer.stop()
    host.dmw.load_spinner.show()
    host.anim_dmw_load_spinner.start()
    host.dmw.cancel_button.setEnabled(True)
    host.dmw.acc_button.setEnabled(False)
    host.dmw.dum_checkbox.setEnabled(False)
    try:
        host.connect_devices_thread.start()
    except Exception as exc:
        host.runtime.link.failed()
        host._connect_devices_failure_cleanup()
        host.QMessageBoxCritical("设备连接失败", str(exc))


def save_layout(host, path: str):
    detector_spinbox_indices = []
    detector_model_spinbox_indices = []
    motion_controller_spinbox_indices = []
    motion_controller_model_spinbox_indices = []

    for i in range(host.num_detectors):
        detector_spinbox_indices.append(
            host.detector_rows.ports[i].currentIndex())
        detector_model_spinbox_indices.append(
            host.detector_rows.models[i].currentIndex())

    for i in range(host.num_motion_controllers):
        motion_controller_spinbox_indices.append(
            host.controller_rows.ports[i].currentIndex())
        motion_controller_model_spinbox_indices.append(
            host.controller_rows.models[i].currentIndex())

    save_config_devman(path, host.dev_list_hash, host.num_detectors, host.num_motion_controllers, detector_spinbox_indices,
                       motion_controller_spinbox_indices, detector_model_spinbox_indices, motion_controller_model_spinbox_indices)

def restore_layout(host, path: str):
    try:
        devman_config = load_config_devman(path)
    except (ValueError, OSError) as exc:
        log.warn('Ignoring invalid device manager layout:', exc)
        return None

    if devman_config is None:
        log.error('Failed to load previous device manager layout.')
        return None

    if devman_config['devListHash'] != host.dev_list_hash:
        log.info(
            'Cannot load previous device manager layout since the device configuration has changed.')
        return None

    host.num_detectors = devman_config['numDetectors']
    host.num_motion_controllers = devman_config['numMotionControllers']

    host.dmw.num_detectors.setValue(host.num_detectors)
    host.update_num_detectors_ui(force=True)

    host.dmw.num_motion_controllers.setValue(
        host.num_motion_controllers)
    host.update_num_motion_controllers_ui(force=True)

    for i in range(host.num_detectors):
        det_idx = devman_config['detectorIndices'][i]
        if 0 <= det_idx < host.detector_rows.ports[i].count():
            host.detector_rows.ports[i].setCurrentIndex(det_idx)
        det_mod_idx = devman_config['detectorModelIndices'][i]
        if 0 <= det_mod_idx < host.detector_rows.models[i].count():
            host.detector_rows.models[i].setCurrentIndex(det_mod_idx)

    for i in range(host.num_motion_controllers):
        ctrl_idx = devman_config['controllerIndices'][i]
        if 0 <= ctrl_idx < host.controller_rows.ports[i].count():
            host.controller_rows.ports[i].setCurrentIndex(ctrl_idx)
        ctrl_mod_idx = devman_config['controllerModelIndices'][i]
        if 0 <= ctrl_mod_idx < host.controller_rows.models[i].count():
            host.controller_rows.models[i].setCurrentIndex(ctrl_mod_idx)
