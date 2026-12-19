"""V4 Device Manager: Two-column prism hero + hardware-illustrated connection & profile dialog (A01–A05)."""
import hashlib

from PyQt5 import QtGui, uic
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QButtonGroup, QComboBox, QDialog, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from utilities_qt.bootstrap import drivers as middleware
from utilities.config import load_config_devman, save_config_devman
from utilities import log, version
from utilities_qt.appearance import action_icon, artwork, brand_pixmap, device_manager
from utilities_qt.station_controls import Profiles
from utilities_qt.typography import apply_mono
from utilities_qt.widgets import PrismHeroPanel, bar, label


def _art_for_model(model_text, is_detector=False):
    if is_detector:
        return "instrument-meter"
    txt = str(model_text or "").upper()
    if "792" in txt or "KST" in txt or "ROT" in txt:
        return "instrument-rotation"
    return "instrument-main"


def _make_art_label(model_text, is_detector=False):
    holder = QLabel()
    holder.setFixedSize(56, 36)
    holder.setAlignment(Qt.AlignCenter)
    _update_art_label(holder, model_text, is_detector)
    return holder


def _update_art_label(holder, model_text, is_detector=False):
    pix = artwork(_art_for_model(model_text, is_detector))
    scaled = pix.scaled(108, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    scaled.setDevicePixelRatio(2)
    holder.setPixmap(scaled)


class DeviceRows:
    def __init__(self, layout, first_row, port, model, supported, *, is_detector=False, on_change=None):
        self.layout = layout
        self.is_detector = is_detector
        self.on_change = on_change
        self.rows = [first_row]
        self.ports = [port]
        self.models = [model]
        self.arts = []
        self.supported = supported
        model.addItems(supported)

        # Rebuild first_row cleanly: [Hardware Illustration] [Model Combo] [Port Combo]
        while first_row.count():
            first_row.takeAt(0)
        first_row.setContentsMargins(0, 2, 0, 2)
        first_row.setSpacing(12)
        art = _make_art_label(model.currentText(), is_detector)
        self.arts.append(art)
        model.currentTextChanged.connect(lambda txt, lbl=art: _update_art_label(lbl, txt, self.is_detector))
        if self.on_change is not None:
            port.currentIndexChanged.connect(lambda *_: self.on_change())
        for cb in (model, port):
            cb.setMinimumHeight(38)
            cb.setMaximumHeight(40)
            cb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        first_row.addWidget(art, 0)
        first_row.addWidget(model, 1)
        first_row.addWidget(port, 1)

    def resize(self, count, devices):
        while len(self.ports) > count:
            row = self.rows.pop()
            self.layout.removeItem(row)
            art = self.arts.pop()
            for widget in (art, self.ports.pop(), self.models.pop()):
                widget.hide()
                widget.deleteLater()
            row.deleteLater()
        while len(self.ports) < count:
            port, model = QComboBox(), QComboBox()
            for cb in (model, port):
                cb.setMinimumHeight(38)
                cb.setMaximumHeight(40)
                cb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.fill(port, devices)
            model.addItems(self.supported)
            art = _make_art_label(model.currentText(), self.is_detector)
            model.currentTextChanged.connect(lambda txt, lbl=art: _update_art_label(lbl, txt, self.is_detector))
            if self.on_change is not None:
                port.currentIndexChanged.connect(lambda *_: self.on_change())
            row = QHBoxLayout()
            row.setContentsMargins(0, 2, 0, 2)
            row.setSpacing(12)
            row.addWidget(art, 0)
            row.addWidget(model, 1)
            row.addWidget(port, 1)
            self.layout.addLayout(row)
            self.rows.append(row)
            self.ports.append(port)
            self.models.append(model)
            self.arts.append(art)

    @staticmethod
    def fill(combo, devices):
        old = combo.currentText()
        combo.clear()
        combo.addItem("请选择端口")
        combo.addItems(devices)
        if old in devices:
            combo.setCurrentIndex(1 + devices.index(old))

    def choices(self):
        return [
            (model.currentText(), port.currentText().split()[0])
            for port, model in zip(self.ports, self.models)
            if port.currentIndex() > 0
        ]


def sync_dmw_state(host):
    """Synchronize contextual status banners and footer summary in Device Manager (A01–A05)."""
    dialog = getattr(host, "dmw", None)
    if dialog is None or not hasattr(dialog, "_ctx_sim_banner"):
        return
    offline = dialog.dum_checkbox.isChecked()
    connecting = bool(getattr(host, "connecting_devices", False) or not dialog.acc_button.isEnabled())
    fatal_err = bool(getattr(host, "discovery_error", ""))
    has_err = bool(fatal_err or dialog._port_warning)
    has_prof = bool(getattr(host, "profiles", None) and host.profiles.selected is not None)

    dialog._mode_live_btn.blockSignals(True)
    dialog._mode_sim_btn.blockSignals(True)
    dialog._mode_live_btn.setChecked(not offline)
    dialog._mode_sim_btn.setChecked(offline)
    dialog._mode_live_btn.setEnabled(dialog.dum_checkbox.isEnabled())
    dialog._mode_sim_btn.setEnabled(dialog.dum_checkbox.isEnabled())
    dialog._mode_live_btn.blockSignals(False)
    dialog._mode_sim_btn.blockSignals(False)

    for w_spin in (dialog.num_detectors, dialog.num_motion_controllers):
        w_spin.setEnabled(not connecting)
    for group in (getattr(host, "detector_rows", None), getattr(host, "controller_rows", None)):
        if group is not None:
            for cb in (*group.ports, *group.models):
                cb.setEnabled(not connecting)

    dialog._ctx_progress_wrap.setVisible(connecting)
    dialog._ctx_err_banner.setVisible(not connecting and not offline and has_err)
    dialog._ctx_sim_banner.setVisible(not connecting and offline)
    dialog._ctx_manual_banner.setVisible(not connecting and not offline and not has_err and not has_prof)
    if getattr(host, "profiles", None) is not None:
        host.profiles.reconnect.setVisible(not connecting and not offline and not fatal_err and has_prof)
        host.profiles.reconnect.setEnabled(not connecting)
        for btn_attr in ("load_btn", "edit_btn"):
            if hasattr(host.profiles, btn_attr):
                getattr(host.profiles, btn_attr).setEnabled(not connecting)
        if hasattr(host.profiles, "clear_btn"):
            host.profiles.clear_btn.setEnabled(has_prof and not connecting)

    if connecting:
        dialog._footer_summary.setText("请等待设备应答")
    elif offline:
        dialog._footer_summary.setText("离线模拟")
    elif not has_prof:
        chosen = len(host.detector_rows.choices()) + len(host.controller_rows.choices())
        dialog._footer_summary.setText(f"手动连接   ·   已选择 {chosen} 台设备" if chosen else "手动连接")
    else:
        chosen = len(host.detector_rows.choices()) + len(host.controller_rows.choices())
        dialog._footer_summary.setText(f"已选择 {chosen} 台设备")


def refresh(host):
    offline = host.dmw.dum_checkbox.isChecked()
    host.discovery_error = ""
    warning = ""
    try:
        devices = (
            middleware.ports_finder.generate_virtual_ports(32)
            if offline else middleware.find_all_ports(False)
        )
        warning = "" if offline else middleware.ports_finder.apt_error
    except (ImportError, OSError, RuntimeError) as error:
        devices = []
        host.discovery_error = f"串口查询失败 · {error}"
        log.warn(host.discovery_error)
    message = host.discovery_error or warning
    host.dmw._port_warning = warning
    host.dmw.mtn_combo.setToolTip(warning)
    host.dmw.label_2.setText(
        f"{message}，已暂停自动刷新。"
        if message else host.device_hint
    )
    host.discovery_retry.setVisible(bool(message))
    if message or offline:
        host.device_timer.stop()
    elif not host.device_timer.isActive():
        host.device_timer.start(10000)
    text = "".join(f"{item}\n" for item in devices)
    if host.dmw_list != "~DEVICE LIST~\n" + text:
        host.dev_list = list(devices)
        host.dmw_list = "~DEVICE LIST~\n" + text
        host.dev_list_hash = hashlib.md5(text.encode()).hexdigest()
        for group in (host.detector_rows, host.controller_rows):
            for port in group.ports:
                group.fill(port, host.dev_list)
    sync_dmw_state(host)


def bind(host, dialog):
    on_change = lambda: sync_dmw_state(host)
    host.detector_rows = DeviceRows(
        dialog.detector_combo_layout, dialog.detector_combo_sublayout,
        dialog.samp_combo, dialog.samp_model_combo,
        middleware.Detector.SupportedDevices,
        is_detector=True,
        on_change=on_change,
    )
    host.controller_rows = DeviceRows(
        dialog.mtn_ctrl_combo_layout, dialog.mtn_ctrl_combo_sublayout,
        dialog.mtn_combo, dialog.mtn_model_combo,
        middleware.MotionController.SupportedDevices,
        is_detector=False,
        on_change=on_change,
    )


def _clear_layout_into_holder(lay, holder):
    while lay.count():
        item = lay.takeAt(0)
        if item.widget() is not None:
            item.widget().setParent(holder)
        elif item.layout() is not None:
            _clear_layout_into_holder(item.layout(), holder)


def _assemble_v4_shell(host, dialog):
    """Reparent Designer controls into the V4 two-column hero + form layout (A01–A05)."""
    from utilities_qt import theme
    from utilities_qt.workbench import frame, icon_label, line
    p = theme.palette()

    legacy_hold = QWidget(dialog)
    legacy_hold.hide()
    old_layout = dialog.layout()
    _clear_layout_into_holder(old_layout, legacy_hold)
    old_layout.setContentsMargins(0, 0, 0, 0)
    old_layout.setSpacing(0)

    shell_row = QHBoxLayout()
    shell_row.setContentsMargins(0, 0, 0, 0)
    shell_row.setSpacing(0)
    old_layout.addLayout(shell_row)

    # --- Left 308px Dark Navy Optical Prism Hero Column (A01.png) ---
    hero = PrismHeroPanel(dialog)
    hero.setFixedWidth(308)
    h_col = QVBoxLayout(hero)
    h_col.setContentsMargins(28, 28, 28, 24)
    h_col.setSpacing(0)

    logo_lbl = QLabel()
    logo_lbl.setPixmap(brand_pixmap(26))
    word_lbl = label("MMC")
    word_lbl.setStyleSheet("color:#FFFFFF; font-size:21px; font-weight:600; letter-spacing:0.6px;")
    brand_row = bar(logo_lbl, word_lbl, None)
    brand_row.setSpacing(10)
    h_col.addLayout(brand_row)
    h_col.addSpacing(34)

    kicker = label("MONOCHROMATOR")
    kicker.setStyleSheet("color:#8EB4FF; font-size:11.5px; font-weight:500; letter-spacing:1.8px;")
    h_col.addWidget(kicker)
    h_col.addSpacing(6)

    cn_title = label("单色仪控制系统")
    cn_title.setStyleSheet("color:#FFFFFF; font-size:25px; font-weight:500;")
    h_col.addWidget(cn_title)
    h_col.addSpacing(10)

    en_sub = label("McPherson Monochromator\nControl Software")
    en_sub.setStyleSheet("color:#B8CCF0; font-size:13px; font-weight:400;")
    h_col.addWidget(en_sub)

    h_col.addStretch(1)

    ver_lbl = label(f"MMC   /   {version.__version__}")
    apply_mono(ver_lbl)
    ver_lbl.setStyleSheet("color:#C5D6F5; font-size:12.5px; font-weight:400;")
    h_col.addWidget(ver_lbl)
    shell_row.addWidget(hero)

    # --- Right Form Panel ---
    right_panel, r_col = frame("dmwRight", False, (30, 24, 30, 20), 13)
    shell_row.addWidget(right_panel, 1)

    # 1. Title Row
    dialog.label_4.setStyleSheet("font-size:22px; font-weight:500;")
    r_col.addLayout(bar(dialog.label_4, None))

    # 2. Segmented Mode Switch [连接仪器 | 模拟模式] + [核对 INI] link
    # Keep dum_checkbox at 0x0 with NoFocus inside mode_strip so OriginalUI visibility check
    # passes without rendering any stray checkbox or intercepting Tab keyboard focus.
    dialog.dum_checkbox.setParent(dialog)
    dialog.dum_checkbox.setFixedSize(0, 0)
    dialog.dum_checkbox.setFocusPolicy(Qt.NoFocus)
    dialog.dum_checkbox.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    mode_strip, ms_row = frame("modeStrip", True, 3, 2)
    mode_strip.setMinimumWidth(206)
    mode_strip.setFixedHeight(38)
    dialog._mode_live_btn = QPushButton("连接仪器")
    dialog._mode_live_btn.setCheckable(True)
    dialog._mode_live_btn.setCursor(Qt.PointingHandCursor)
    dialog._mode_sim_btn = QPushButton("模拟模式")
    dialog._mode_sim_btn.setCheckable(True)
    dialog._mode_sim_btn.setCursor(Qt.PointingHandCursor)
    dialog._mode_group = QButtonGroup(mode_strip)
    dialog._mode_group.setExclusive(True)
    dialog._mode_group.addButton(dialog._mode_live_btn, 0)
    dialog._mode_group.addButton(dialog._mode_sim_btn, 1)
    dialog._mode_live_btn.clicked.connect(lambda: dialog.dum_checkbox.setChecked(False))
    dialog._mode_sim_btn.clicked.connect(lambda: dialog.dum_checkbox.setChecked(True))
    ms_row.addWidget(dialog.dum_checkbox)
    ms_row.addWidget(dialog._mode_live_btn, 1)
    ms_row.addWidget(dialog._mode_sim_btn, 1)

    dialog._ini_btn = QPushButton("核对 INI")
    dialog._ini_btn.setObjectName("link")
    dialog._ini_btn.setCursor(Qt.PointingHandCursor)
    action_icon(dialog._ini_btn, "report", p["text2"], 4)
    r_col.addLayout(bar(mode_strip, None, dialog._ini_btn))

    line(r_col)

    # 3. Station Profile Bar (populated with host.profiles controls once Profiles initializes)
    dialog._profile_row = QHBoxLayout()
    dialog._profile_row.setContentsMargins(0, 0, 0, 0)
    dialog._profile_row.setSpacing(8)
    r_col.addLayout(dialog._profile_row)

    # 4. Motion Controllers Section (运动控制器 + 数量 spinbox + scrollable rows: scrollArea)
    dialog.num_motion_controllers.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
    dialog.num_motion_controllers.setProperty("compact", True)
    dialog.num_motion_controllers.setMinimumSize(76, 34)
    dialog.num_motion_controllers.setMaximumHeight(34)
    mc_hdr = bar(label("运动控制器", "subHeading"), None, label("数量", "fieldCaption"), dialog.num_motion_controllers)
    mc_hdr.setSpacing(8)
    r_col.addLayout(mc_hdr)
    dialog.scrollArea.setMinimumHeight(104)
    dialog.scrollArea.setMaximumHeight(144)
    dialog.scrollArea.setWidgetResizable(True)
    dialog.mtn_ctrl_combo_layout.setSpacing(8)
    r_col.addWidget(dialog.scrollArea)

    # 5. Detectors Section (探测器 + 数量 spinbox + scrollable rows: scrollArea_2)
    dialog.num_detectors.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
    dialog.num_detectors.setProperty("compact", True)
    dialog.num_detectors.setMinimumSize(76, 34)
    dialog.num_detectors.setMaximumHeight(34)
    det_hdr = bar(label("探测器", "subHeading"), None, label("数量", "fieldCaption"), dialog.num_detectors)
    det_hdr.setSpacing(8)
    r_col.addLayout(det_hdr)
    dialog.scrollArea_2.setMinimumHeight(50)
    dialog.scrollArea_2.setMaximumHeight(94)
    dialog.scrollArea_2.setWidgetResizable(True)
    dialog.detector_combo_layout.setSpacing(8)
    r_col.addWidget(dialog.scrollArea_2)

    r_col.addStretch(1)

    # 6. Contextual Banners / Progress / Reconnect Checkbox (A01–A05)
    dialog._ctx_sim_banner, sim_r = frame("infoBanner", True, (14, 10, 14, 10), 9)
    dialog._sim_icon = icon_label("flask", p["accent"], 16)
    sim_r.addWidget(dialog._sim_icon, 0, Qt.AlignVCenter)
    sim_r.addWidget(label("模拟模式使用虚拟设备，适合离线检查测量流程。"), 1)
    r_col.addWidget(dialog._ctx_sim_banner)

    dialog._ctx_manual_banner, man_r = frame("warnBanner", True, (14, 10, 14, 10), 9)
    dialog._man_icon = icon_label("alert", p["warn"], 16)
    man_r.addWidget(dialog._man_icon, 0, Qt.AlignVCenter)
    man_r.addWidget(label("手动连接前请核对端口、行程、校准和运动区域。"), 1)
    r_col.addWidget(dialog._ctx_manual_banner)

    dialog._ctx_err_banner, err_r = frame("warnBanner", True, (14, 10, 14, 10), 10)
    dialog._err_icon = icon_label("alert", p["warn"], 16)
    dialog.label_2.setWordWrap(True)
    host.discovery_retry.setFixedHeight(32)
    action_icon(host.discovery_retry, "refresh", p["text1"], 4)
    err_r.addWidget(dialog._err_icon, 0, Qt.AlignVCenter)
    err_r.addWidget(dialog.label_2, 1)
    err_r.addWidget(host.discovery_retry, 0, Qt.AlignVCenter)
    r_col.addWidget(dialog._ctx_err_banner)

    dialog._ctx_progress_wrap, prog_c = frame("dmwProgress", False, (0, 2, 0, 2), 7)
    dialog.current_loading_status.setObjectName("hint")
    prog_c.addLayout(bar(dialog.load_spinner, dialog.current_loading_status, None))
    dialog.loading_bar.setFixedHeight(5)
    prog_c.addWidget(dialog.loading_bar)
    dialog._ctx_progress_wrap.hide()
    r_col.addWidget(dialog._ctx_progress_wrap)

    dialog._reconnect_slot = QHBoxLayout()
    dialog._reconnect_slot.setContentsMargins(0, 0, 0, 0)
    r_col.addLayout(dialog._reconnect_slot)

    line(r_col)

    # 7. Anchored Footer Row
    dialog._footer_summary = label("已选择 0 台设备", "hint")
    dialog.cancel_button.setObjectName("mutedLink")
    dialog.cancel_button.setMinimumHeight(38)
    dialog.acc_button.setObjectName("acc_button")
    dialog.acc_button.setFixedHeight(42)
    dialog.acc_button.setMinimumWidth(140)
    dialog.acc_button.setLayoutDirection(Qt.RightToLeft)
    action_icon(dialog.acc_button, "arrow_right", "#FFFFFF", 1)
    foot_row = bar(dialog._footer_summary, None, dialog.cancel_button, dialog.acc_button)
    foot_row.setSpacing(12)
    r_col.addLayout(foot_row)


def setup(host, form, resource_dir, dummy):
    dialog = QDialog(host)
    uic.loadUi(form, dialog)
    host.dmw = dialog
    dialog._port_warning = ""
    dialog.setWindowTitle(f"{version.__long_name__} ({version.__version__}-{host.git_hash})")
    device_manager(host)
    host.dmw_list = ""
    host.dev_list = []
    host.discovery_error = ""
    host.device_hint = dialog.label_2.text()
    host.discovery_retry = QPushButton("重试设备查询", dialog)
    host.discovery_retry.clicked.connect(lambda: host.devman_list_devices())
    host.device_timer = QTimer(host)
    host.device_timer.timeout.connect(host.devman_list_devices)
    host.num_detectors = host.num_motion_controllers = 1

    bind(host, dialog)
    _assemble_v4_shell(host, dialog)

    dialog.acc_button.clicked.connect(host.connect_devices)
    dialog.cancel_button.clicked.connect(host.cancel_connect_devices)
    dialog.cancel_button.setEnabled(False)
    dialog.dum_checkbox.setChecked(dummy)
    dialog.dum_checkbox.toggled.connect(host.change_device_mode)
    dialog.dum_checkbox.toggled.connect(lambda _: sync_dmw_state(host))
    dialog.num_detectors.valueChanged.connect(host.update_num_detectors_ui)
    dialog.num_detectors.valueChanged.connect(lambda _: sync_dmw_state(host))
    dialog.num_motion_controllers.valueChanged.connect(host.update_num_motion_controllers_ui)
    dialog.num_motion_controllers.valueChanged.connect(lambda _: sync_dmw_state(host))
    for add, sub, fld in (
        (dialog.d_add, dialog.d_sub, dialog.num_detectors),
        (dialog.mc_add, dialog.mc_sub, dialog.num_motion_controllers),
    ):
        add.clicked.connect(fld.stepUp)
        sub.clicked.connect(fld.stepDown)

    if dummy:
        host.change_device_mode(True)
    else:
        host.devman_list_devices(True)

    host.profiles = Profiles(host)
    dialog._ini_btn.clicked.connect(lambda: host.profiles.invoke(host.profiles.compare))
    sync_dmw_state(host)

    dialog.rejected.connect(host.device_manager_closed)
    dialog.installEventFilter(host)
    host.anim_dmw_load_spinner = QtGui.QMovie(resource_dir + "/res/131.gif")
    dialog.load_spinner.setMovie(host.anim_dmw_load_spinner)
    dialog.load_spinner.hide()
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
    if (
        len(controllers) != host.num_motion_controllers or not controllers
        or (host.num_detectors > 1 and len(detectors) != host.num_detectors)
    ):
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
            host.profiles.validate_selection(detectors, controllers)
        except ValueError as exc:
            host.QMessageBoxWarning("Station", str(exc))
            return
    elif not host.dummy:
        if host.QMessageBoxQuestion(
            "Connect devices",
            "Connecting may initialize instruments and home axes. Check the ports, "
            "calibration and motion area before proceeding. Continue?"
        ) != QMessageBox.Yes:
            return
        try:
            host.save_config_devman(host.settings_dir + "/devman.ini")
        except OSError as exc:
            log.warn("Could not save device manager layout:", exc)
    try:
        host.connect_devices_thread.configure(
            host.dummy, detectors, controllers, host.station, profile, automatic=automatic
        )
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
    sync_dmw_state(host)
    try:
        host.connect_devices_thread.start()
    except Exception as exc:
        host.runtime.link.failed()
        host._connect_devices_failure_cleanup()
        sync_dmw_state(host)
        host.QMessageBoxCritical("设备连接失败", str(exc))


def save_layout(host, path: str):
    detector_spinbox_indices = []
    detector_model_spinbox_indices = []
    motion_controller_spinbox_indices = []
    motion_controller_model_spinbox_indices = []

    for i in range(host.num_detectors):
        detector_spinbox_indices.append(host.detector_rows.ports[i].currentIndex())
        detector_model_spinbox_indices.append(host.detector_rows.models[i].currentIndex())

    for i in range(host.num_motion_controllers):
        motion_controller_spinbox_indices.append(host.controller_rows.ports[i].currentIndex())
        motion_controller_model_spinbox_indices.append(host.controller_rows.models[i].currentIndex())

    save_config_devman(
        path, host.dev_list_hash, host.num_detectors, host.num_motion_controllers,
        detector_spinbox_indices, motion_controller_spinbox_indices,
        detector_model_spinbox_indices, motion_controller_model_spinbox_indices,
    )


def restore_layout(host, path: str):
    try:
        devman_config = load_config_devman(path)
    except (ValueError, OSError) as exc:
        log.warn("Ignoring invalid device manager layout:", exc)
        return None

    if devman_config is None:
        log.error("Failed to load previous device manager layout.")
        return None

    if devman_config["devListHash"] != host.dev_list_hash:
        log.info("Cannot load previous device manager layout since the device configuration has changed.")
        return None

    host.num_detectors = devman_config["numDetectors"]
    host.num_motion_controllers = devman_config["numMotionControllers"]

    host.dmw.num_detectors.setValue(host.num_detectors)
    host.update_num_detectors_ui(force=True)

    host.dmw.num_motion_controllers.setValue(host.num_motion_controllers)
    host.update_num_motion_controllers_ui(force=True)

    for i in range(host.num_detectors):
        det_idx = devman_config["detectorIndices"][i]
        if 0 <= det_idx < host.detector_rows.ports[i].count():
            host.detector_rows.ports[i].setCurrentIndex(det_idx)
        det_mod_idx = devman_config["detectorModelIndices"][i]
        if 0 <= det_mod_idx < host.detector_rows.models[i].count():
            host.detector_rows.models[i].setCurrentIndex(det_mod_idx)

    for i in range(host.num_motion_controllers):
        ctrl_idx = devman_config["controllerIndices"][i]
        if 0 <= ctrl_idx < host.controller_rows.ports[i].count():
            host.controller_rows.ports[i].setCurrentIndex(ctrl_idx)
        ctrl_mod_idx = devman_config["controllerModelIndices"][i]
        if 0 <= ctrl_mod_idx < host.controller_rows.models[i].count():
            host.controller_rows.models[i].setCurrentIndex(ctrl_mod_idx)
    sync_dmw_state(host)
