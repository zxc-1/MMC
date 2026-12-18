"""Machine settings for the existing MMC configuration dialog (G07–G11)."""
from PyQt5 import uic
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

from instruments.mcpherson import McPherson
from utilities_qt.appearance import action_icon
from utilities_qt.configuration import CALIBRATION
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import bar, label


FIELDS = {
    "scan_start_delay": "scan_start_delay",
    "detection_delay": "detection_delay",
    "per_detection_averages": "per_detection_averages",
    "grating_density": "grating_density",
    "zero_ofst": "zero_offset_in",
    "max_pos": "max_pos_sbox",
    "min_pos": "min_pos_sbox",
    "fw_offset": "fw_offset",
    "sr_offset": "sr_offset",
    "st_offset": "st_offset",
    "sa_offset": "sa_offset",
    "dr_offset": "dr_offset",
    "fw_max_pos": "fw_max",
    "fw_min_pos": "fw_min",
    "smr_max_pos": "smr_max",
    "smr_min_pos": "smr_min",
    "sma_max_pos": "sma_max",
    "sma_min_pos": "sma_min",
    "smt_max_pos": "smt_max",
    "smt_min_pos": "smt_min",
    "dr_max_pos": "dr_max",
    "dr_min_pos": "dr_min",
    "fw_sp": "fw_steps_per_deg",
    "sr_sp": "smr_steps_per_deg",
    "sa_sp": "sma_steps_per_deg",
    "st_sp": "smt_steps_per_deg",
    "dr_sp": "dr_steps_per_deg",
}


def _field_cell(caption, widget):
    col = QVBoxLayout()
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(6)
    col.addWidget(label(caption, "note"))
    col.addWidget(widget)
    return col


def _build_axis_table(rows):
    """Build a bordered 5-column axis parameter table matching G08–G11."""
    wrap = QFrame()
    wrap.setObjectName("portsGrid")
    v = QVBoxLayout(wrap)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)

    head = QFrame()
    head.setObjectName("portsHead")
    hg = QGridLayout(head)
    hg.setContentsMargins(16, 9, 16, 9)
    hg.setHorizontalSpacing(12)
    for col, title in enumerate(("轴", "步数 / 单位", "原点偏移", "下限", "上限")):
        hg.addWidget(label(title, "note"), 0, col)
        hg.setColumnStretch(col, 1)
    v.addWidget(head)

    body = QWidget()
    bg = QGridLayout(body)
    bg.setContentsMargins(16, 10, 16, 12)
    bg.setHorizontalSpacing(12)
    bg.setVerticalSpacing(10)
    for r_idx, (axis_name, sp_box, off_box, min_box, max_box, unit) in enumerate(rows):
        for box in (off_box, min_box, max_box):
            box.setSuffix(f" {unit}" if unit != "°" else "°")
        for box in (sp_box, off_box, min_box, max_box):
            box.setButtonSymbols(box.NoButtons)
            box.setProperty("noButtons", True)
            apply_mono(box)
        bg.addWidget(label(axis_name), r_idx, 0)
        bg.addWidget(sp_box, r_idx, 1)
        bg.addWidget(off_box, r_idx, 2)
        bg.addWidget(min_box, r_idx, 3)
        bg.addWidget(max_box, r_idx, 4)
    for col in range(5):
        bg.setColumnStretch(col, 1)
    v.addWidget(body)
    return wrap


def _warn_banner(dialog):
    box = QFrame()
    box.setObjectName("warnBanner")
    row = QHBoxLayout(box)
    row.setContentsMargins(14, 10, 14, 10)
    row.setSpacing(9)
    ic = QLabel()
    ic.setFixedSize(18, 18)
    ic.setAlignment(Qt.AlignCenter)
    dialog._warn_icons.append(ic)
    row.addWidget(ic, 0, Qt.AlignVCenter)
    row.addWidget(label("核实机械行程和标定凭证后再调整参数。"), 1)
    return box


def _build_speed_table(host, dialog):
    dialog.move_speeds = []
    dialog.home_speeds = []
    wrap = QFrame()
    wrap.setObjectName("portsGrid")
    v = QVBoxLayout(wrap)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)

    head = QFrame()
    head.setObjectName("portsHead")
    hg = QGridLayout(head)
    hg.setContentsMargins(16, 9, 16, 9)
    hg.setHorizontalSpacing(14)
    for col, title in enumerate(("控制器", "移动速度倍率", "回零速度倍率")):
        hg.addWidget(label(title, "note"), 0, col)
    hg.setColumnStretch(0, 1)
    hg.setColumnStretch(1, 1)
    hg.setColumnStretch(2, 1)
    v.addWidget(head)

    body = QWidget()
    bg = QGridLayout(body)
    bg.setContentsMargins(16, 10, 16, 12)
    bg.setHorizontalSpacing(14)
    bg.setVerticalSpacing(10)
    r_idx = 0
    for device in host.mtn_ctrls:
        if device is None:
            continue
        name = device.short_name() if hasattr(device, "short_name") else device.long_name()
        port = device.port_name()
        title = f"{name}   ({port})" if port else name
        bg.addWidget(label(title), r_idx, 0)
        for col_i, group in ((1, dialog.move_speeds), (2, dialog.home_speeds)):
            field = QDoubleSpinBox()
            field.setDecimals(8)
            field.setRange(0, 1)
            field.setValue(1)
            field.setButtonSymbols(field.NoButtons)
            field.setProperty("noButtons", True)
            apply_mono(field)
            bg.addWidget(field, r_idx, col_i)
            group.append(field)
        r_idx += 1
    if r_idx == 0:
        bg.addWidget(label("当前无已连接运动控制器", "note"), 0, 0, 1, 3)
    bg.setColumnStretch(0, 1)
    bg.setColumnStretch(1, 1)
    bg.setColumnStretch(2, 1)
    v.addWidget(body)
    return wrap


def _assemble_v4_mcw(host, dialog, *, show_filter, show_sample, show_detector):
    dialog._warn_icons = []
    # Eliminate legacy emoji from label_59 completely.
    dialog.label_59.setText("")
    dialog.label_59.hide()

    legacy_hold = QWidget(dialog)
    legacy_hold.hide()
    root = dialog.layout()
    while root.count():
        item = root.takeAt(0)
        if item.widget():
            item.widget().setParent(legacy_hold)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)

    # --- Header Band (G07.png) ---
    head = QFrame()
    head.setObjectName("switchHead")
    head_row = QHBoxLayout(head)
    head_row.setContentsMargins(24, 18, 24, 16)
    head_row.setSpacing(13)
    badge = QFrame()
    badge.setObjectName("dialogIconBadge")
    badge.setProperty("tone", "accent")
    badge.setFixedSize(38, 38)
    bl = QHBoxLayout(badge)
    bl.setContentsMargins(0, 0, 0, 0)
    dialog._head_icon = QLabel()
    dialog._head_icon.setAlignment(Qt.AlignCenter)
    bl.addWidget(dialog._head_icon)
    head_row.addWidget(badge, 0, Qt.AlignVCenter)
    dialog.label_61.setObjectName("title")
    dialog.label_61.setText("机台参数配置")
    head_row.addWidget(dialog.label_61, 1, Qt.AlignVCenter)
    root.addWidget(head)

    # --- Tabs ---
    tabs = dialog.tabWidget
    tabs.setParent(dialog)
    tabs.setObjectName("mcwTabs")
    while tabs.count():
        w_old = tabs.widget(0)
        tabs.removeTab(0)
        w_old.setParent(legacy_hold)

    # Tab 0: 单色仪 (G07.png)
    t_mono = QWidget()
    m_col = QVBoxLayout(t_mono)
    m_col.setContentsMargins(24, 18, 24, 16)
    m_col.setSpacing(16)
    m_col.addWidget(label("光栅与步数", "heading"))

    dialog.grating_density.setSuffix(" lines/mm")
    dialog.grating_density.setButtonSymbols(dialog.grating_density.NoButtons)
    dialog.grating_density.setProperty("noButtons", True)
    apply_mono(dialog.grating_density)
    dialog.update_conf_btn.setText("计算每纳米步数")
    dialog.update_conf_btn.setMinimumHeight(38)

    g_row = QHBoxLayout()
    g_row.setSpacing(12)
    g_row.addLayout(_field_cell("系统型号", dialog.models), 3)
    g_row.addLayout(_field_cell("光栅密度", dialog.grating_density), 3)
    btn_col = QVBoxLayout()
    btn_col.setContentsMargins(0, 0, 0, 0)
    btn_col.setSpacing(6)
    btn_col.addWidget(label("", "note"))
    btn_col.addWidget(dialog.update_conf_btn)
    g_row.addLayout(btn_col, 3)
    m_col.addLayout(g_row)

    steps_card = QFrame()
    steps_card.setObjectName("axisCard")
    sc_row = QHBoxLayout(steps_card)
    sc_row.setContentsMargins(16, 12, 16, 12)
    sc_row.setSpacing(10)
    sc_row.addWidget(label("每纳米步数", "note"))
    apply_mono(dialog.steps_per_nm)
    dialog.steps_per_nm.setObjectName("stepsHero")
    sc_row.addWidget(dialog.steps_per_nm)
    sc_row.addWidget(label("steps/nm", "note"))
    sc_row.addStretch()
    dialog.override_steps_per_nm.setText("手动指定")
    dialog.steps_per_nm_override.setButtonSymbols(dialog.steps_per_nm_override.NoButtons)
    dialog.steps_per_nm_override.setProperty("noButtons", True)
    dialog.steps_per_nm_override.setFixedWidth(104)
    apply_mono(dialog.steps_per_nm_override)
    dialog.enact_override.setText("应用覆盖值")
    sc_row.addWidget(dialog.override_steps_per_nm)
    sc_row.addWidget(dialog.steps_per_nm_override)
    sc_row.addWidget(dialog.enact_override)
    m_col.addWidget(steps_card)

    m_col.addWidget(label("位置与行程", "heading"))
    for box in (dialog.zero_offset_in, dialog.min_pos_sbox, dialog.max_pos_sbox):
        box.setSuffix(" nm")
        box.setButtonSymbols(box.NoButtons)
        box.setProperty("noButtons", True)
        apply_mono(box)
    lim_row = QHBoxLayout()
    lim_row.setSpacing(12)
    lim_row.addLayout(_field_cell("原点偏移", dialog.zero_offset_in), 1)
    lim_row.addLayout(_field_cell("下限", dialog.min_pos_sbox), 1)
    lim_row.addLayout(_field_cell("上限", dialog.max_pos_sbox), 1)
    m_col.addLayout(lim_row)
    m_col.addStretch()
    tabs.addTab(t_mono, "单色仪")

    # Tab 1: 样品台 (G08.png)
    if show_sample:
        t_samp = QWidget()
        s_col = QVBoxLayout(t_samp)
        s_col.setContentsMargins(24, 18, 24, 16)
        s_col.setSpacing(14)
        s_col.addWidget(label("运动参数", "heading"))
        s_col.addWidget(_build_axis_table([
            ("样品台旋转", dialog.smr_steps_per_deg, dialog.sr_offset, dialog.smr_min, dialog.smr_max, "°"),
            ("样品台平移", dialog.smt_steps_per_deg, dialog.st_offset, dialog.smt_min, dialog.smt_max, "mm"),
            ("样品角度", dialog.sma_steps_per_deg, dialog.sa_offset, dialog.sma_min, dialog.sma_max, "°"),
        ]))
        s_col.addWidget(_warn_banner(dialog))
        s_col.addStretch()
        tabs.addTab(t_samp, "样品台")

    # Tab 2: 探测器 (G09.png)
    if show_detector:
        t_det = QWidget()
        d_col = QVBoxLayout(t_det)
        d_col.setContentsMargins(24, 18, 24, 16)
        d_col.setSpacing(14)
        d_col.addWidget(label("运动参数", "heading"))
        d_col.addWidget(_build_axis_table([
            ("探测器旋转", dialog.dr_steps_per_deg, dialog.dr_offset, dialog.dr_min, dialog.dr_max, "°"),
        ]))
        d_col.addWidget(_warn_banner(dialog))
        d_col.addStretch()
        tabs.addTab(t_det, "探测器")

    # Tab 3: 速度与采集 (G10.png)
    t_spd = QWidget()
    sp_col = QVBoxLayout(t_spd)
    sp_col.setContentsMargins(24, 18, 24, 16)
    sp_col.setSpacing(16)
    sp_col.addWidget(label("速度倍率", "heading"))
    sp_col.addWidget(_build_speed_table(host, dialog))
    sp_col.addWidget(label("采集条件", "heading"))
    for spin, suf in (
        (dialog.scan_start_delay, " s"),
        (dialog.detection_delay, " s"),
        (dialog.per_detection_averages, " 次"),
    ):
        spin.setSuffix(suf)
        spin.setButtonSymbols(spin.NoButtons)
        spin.setProperty("noButtons", True)
        apply_mono(spin)
    acq_row = QHBoxLayout()
    acq_row.setSpacing(12)
    acq_row.addLayout(_field_cell("扫描前等待", dialog.scan_start_delay), 1)
    acq_row.addLayout(_field_cell("每点延时", dialog.detection_delay), 1)
    acq_row.addLayout(_field_cell("每点平均次数", dialog.per_detection_averages), 1)
    sp_col.addLayout(acq_row)
    sp_col.addStretch()
    tabs.addTab(t_spd, "速度与采集")

    # Tab 4: 滤光轮 (G11.png)
    if show_filter:
        t_fw = QWidget()
        f_col = QVBoxLayout(t_fw)
        f_col.setContentsMargins(24, 18, 24, 16)
        f_col.setSpacing(14)
        f_col.addWidget(label("运动参数", "heading"))
        f_col.addWidget(_build_axis_table([
            ("滤光轮", dialog.fw_steps_per_deg, dialog.fw_offset, dialog.fw_min, dialog.fw_max, "°"),
        ]))
        f_col.addWidget(_warn_banner(dialog))
        f_col.addStretch()
        tabs.addTab(t_fw, "滤光轮")

    tabs.setCurrentIndex(0)
    root.addWidget(tabs, 1)

    # --- Footer ---
    foot = QFrame()
    foot.setObjectName("dialogFooter")
    f_row = QHBoxLayout(foot)
    f_row.setContentsMargins(24, 14, 24, 14)
    f_row.setSpacing(10)
    f_row.addWidget(label("手动控制  /  机台参数", "hint"))
    f_row.addStretch()
    cancel_btn = QPushButton("取消")
    cancel_btn.clicked.connect(dialog.reject)
    dialog.mcw_accept.setText("确认")
    dialog.mcw_accept.setObjectName("primary")
    for btn in (cancel_btn, dialog.mcw_accept):
        btn.setCursor(Qt.PointingHandCursor)
    f_row.addWidget(cancel_btn)
    f_row.addWidget(dialog.mcw_accept)
    root.addWidget(foot)
    dialog.resize(748, 540)


def setup(host, resource_dir, *, show_filter, show_sample, show_detector):
    from utilities_qt import theme
    dialog = QDialog(host)
    uic.loadUi(resource_dir + "/ui/machine_config.ui", dialog)
    host.machine_conf_win = dialog
    dialog.setWindowTitle("MMC  ·  机台参数配置")

    _assemble_v4_mcw(
        host, dialog,
        show_filter=show_filter, show_sample=show_sample, show_detector=show_detector,
    )

    def _apply_theme():
        p = theme.palette()
        dialog.setStyleSheet(font_rule() + theme.qss_dialog())
        dialog.steps_per_nm.setStyleSheet(f"color:{p['accent']}; font-size:22px; font-weight:700;")
        dialog._head_icon.setPixmap(theme.vector_pixmap("sliders", p["accent"], 18))
        for ic in dialog._warn_icons:
            ic.setPixmap(theme.vector_pixmap("alert", p["warn"], 16))
        action_icon(dialog.update_conf_btn, "calculator", p["icon"], 5)
        action_icon(dialog.mcw_accept, "check", "#FFFFFF", 4)

    _apply_theme()
    theme.subscribe(_apply_theme)
    dialog.destroyed.connect(lambda: theme.unsubscribe(_apply_theme))

    host.machine_conf_win.models.addItems(McPherson.MONO_MODELS)
    host.machine_conf_win.enact_override.setEnabled(False)
    host.axis_bindings.attach_config()
    host.machine_conf_win._show_filter = show_filter
    host.machine_conf_win._show_sample = show_sample
    host.machine_conf_win._show_detector = show_detector
    host.machine_conf_win.scan_start_delay.valueChanged.connect(host.update_scan_start_delay)
    host.machine_conf_win.detection_delay.valueChanged.connect(host.update_detection_delay)
    host.machine_conf_win.per_detection_averages.valueChanged.connect(host.update_per_detection_averages)
    host.machine_conf_win.models.currentIndexChanged.connect(host.update_model_index)
    host.machine_conf_win.update_conf_btn.clicked.connect(host.apply_machine_conf)
    host.machine_conf_win.override_steps_per_nm.stateChanged.connect(host.update_override_button)
    host.machine_conf_win.enact_override.clicked.connect(host.override_steps_per_nm)
    host.machine_conf_win.mcw_accept.clicked.connect(host.accept_mcw)
    host.machine_conf_win.fw_steps_per_deg.valueChanged.connect(host.update_steps_per)
    host.machine_conf_win.smr_steps_per_deg.valueChanged.connect(host.update_steps_per)
    host.machine_conf_win.sma_steps_per_deg.valueChanged.connect(host.update_steps_per)
    host.machine_conf_win.smt_steps_per_deg.valueChanged.connect(host.update_steps_per)
    host.machine_conf_win.dr_steps_per_deg.valueChanged.connect(host.update_steps_per)
    host.machine_conf_win.zero_offset_in.valueChanged.connect(host.update_offsets)
    host.machine_conf_win.fw_offset.valueChanged.connect(host.update_offsets)
    host.machine_conf_win.sr_offset.valueChanged.connect(host.update_offsets)
    host.machine_conf_win.sa_offset.valueChanged.connect(host.update_offsets)
    host.machine_conf_win.st_offset.valueChanged.connect(host.update_offsets)
    host.machine_conf_win.dr_offset.valueChanged.connect(host.update_offsets)


def _populate(field, value, *, index=False):
    blocked = field.blockSignals(True)
    try:
        if index:
            field.setCurrentIndex(value)
        else:
            field.setValue(value)
    finally:
        field.blockSignals(blocked)


def refresh(host):
    for key, field in FIELDS.items():
        _populate(getattr(host.machine_conf_win, field), getattr(host, key))
    _populate(host.machine_conf_win.models, host.model_index, index=True)
    for kind in ("move", "home"):
        values = getattr(host, kind + "_mults")
        fields = getattr(host.machine_conf_win, kind + "_speeds")
        if len(values) == len(fields):
            for field, value in zip(fields, values):
                _populate(field, value)
    axis = host.motion_controllers.main_drive_axis
    steps = axis.get_steps_per_value() if axis is not None else 0
    host.machine_conf_win.steps_per_nm.setText(f"{steps:g}" if steps else "未计算")
    host.axis_bindings.apply()


def update_calibration(host, *, offsets):
    for name, offset, steps in CALIBRATION:
        key = offset if offsets else steps
        if key not in FIELDS:
            continue
        value = getattr(host.machine_conf_win, FIELDS[key]).value()
        setattr(host, key, value)
        axis = getattr(host.motion_controllers, name)
        if axis is not None:
            if offsets:
                axis.set_offset(value)
            else:
                axis.set_steps_per_value(value)


def accept(host):
    limits = []
    enabled_tabs = (
        True,
        getattr(host.machine_conf_win, "_show_filter", True),
        getattr(host.machine_conf_win, "_show_sample", True),
        getattr(host.machine_conf_win, "_show_sample", True),
        getattr(host.machine_conf_win, "_show_sample", True),
        getattr(host.machine_conf_win, "_show_detector", True),
    )
    for visible, prefix in zip(enabled_tabs, ("", "fw_", "smr_", "sma_", "smt_", "dr_")):
        keys = (prefix + "max_pos", prefix + "min_pos")
        upper, lower = (getattr(host.machine_conf_win, FIELDS[key]).value() for key in keys)
        if visible and upper <= lower:
            host.QMessageBoxWarning("Configuration", "请检查各轴的上限和下限")
            return
        limits.append((visible, keys, upper, lower))
    if not host.machine_conf_win.override_steps_per_nm.isChecked():
        host.calculate_and_apply_steps_per_nm()
    host.axis_bindings.apply()
    host.update_offsets()
    host.update_steps_per()
    for (name, _, _), (visible, keys, upper, lower) in zip(CALIBRATION, limits):
        if not visible:
            continue
        setattr(host, keys[0], upper)
        setattr(host, keys[1], lower)
        axis = getattr(host.motion_controllers, name)
        if axis is not None:
            axis.set_limits(upper, lower)
    host.update_movement_limits_gui()
    host.home_mults = [field.value() for field in host.machine_conf_win.home_speeds]
    host.move_mults = [field.value() for field in host.machine_conf_win.move_speeds]
    devices = [d for d in host.mtn_ctrls if d is not None]
    for device, home, move in zip(devices, host.home_mults, host.move_mults):
        device.set_home_speed_mult(home)
        device.set_move_speed_mult(move)
    host.machine_conf_win.accept()
