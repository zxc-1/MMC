"""Machine settings for the existing MMC configuration dialog."""
from PyQt5 import uic
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QDoubleSpinBox
from instruments.mcpherson import McPherson
from utilities_qt.configuration import CALIBRATION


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


def _speed_fields(host, dialog):
    layout = QVBoxLayout(dialog.speed_groupBox)
    host.machine_conf_win.move_speeds = []
    host.machine_conf_win.home_speeds = []
    for device in host.mtn_ctrls:
        if device is None:
            continue
        layout.addWidget(QLabel(f"{device.port_name()}: {device.long_name()}"))
        row = QHBoxLayout()
        for kind, group in (("Move", host.machine_conf_win.move_speeds),
                            ("Home", host.machine_conf_win.home_speeds)):
            row.addWidget(QLabel(kind + ":"))
            field = QDoubleSpinBox()
            field.setDecimals(8)
            field.setRange(0, 1)
            field.setValue(1)
            row.addWidget(field)
            group.append(field)
        layout.addLayout(row)


def setup(host, resource_dir, *, show_filter, show_sample, show_detector):
    from utilities_qt import theme
    from utilities_qt.typography import font_rule
    dialog = QDialog(host)
    uic.loadUi(resource_dir + "/ui/machine_config.ui", dialog)
    host.machine_conf_win = dialog
    dialog.setWindowTitle("MMC  ·  机台参数配置")
    apply_theme = lambda: dialog.setStyleSheet(font_rule() + theme.qss_dialog())
    apply_theme()
    theme.subscribe(apply_theme)
    dialog.destroyed.connect(lambda: theme.unsubscribe(apply_theme))
    _speed_fields(host, dialog)
    host.machine_conf_win.models.addItems(McPherson.MONO_MODELS)
    host.machine_conf_win.enact_override.setEnabled(False)
    host.axis_bindings.attach_config()
    for spin in (dialog.scan_start_delay, dialog.detection_delay):
        if not spin.suffix():
            spin.setSuffix(" s")
    for name, enabled in (("filter_wheel_tab", show_filter), ("sample_tab", show_sample),
                          ("detector_tab", show_detector)):
        if not enabled:
            dialog.tabWidget.removeTab(dialog.tabWidget.indexOf(getattr(dialog, name)))
    host.machine_conf_win._show_filter = show_filter
    host.machine_conf_win._show_sample = show_sample
    host.machine_conf_win._show_detector = show_detector
    host.machine_conf_win.scan_start_delay.valueChanged.connect(
        host.update_scan_start_delay)
    host.machine_conf_win.detection_delay.valueChanged.connect(
        host.update_detection_delay)
    host.machine_conf_win.per_detection_averages.valueChanged.connect(
        host.update_per_detection_averages)
    host.machine_conf_win.models.currentIndexChanged.connect(
        host.update_model_index)
    host.machine_conf_win.update_conf_btn.clicked.connect(
        host.apply_machine_conf)
    host.machine_conf_win.override_steps_per_nm.stateChanged.connect(
        host.update_override_button)
    host.machine_conf_win.enact_override.clicked.connect(
        host.override_steps_per_nm)
    host.machine_conf_win.mcw_accept.clicked.connect(host.accept_mcw)
    host.machine_conf_win.fw_steps_per_deg.valueChanged.connect(
        host.update_steps_per)
    host.machine_conf_win.smr_steps_per_deg.valueChanged.connect(
        host.update_steps_per)
    host.machine_conf_win.sma_steps_per_deg.valueChanged.connect(
        host.update_steps_per)
    host.machine_conf_win.smt_steps_per_deg.valueChanged.connect(
        host.update_steps_per)
    host.machine_conf_win.dr_steps_per_deg.valueChanged.connect(
        host.update_steps_per)
    host.machine_conf_win.zero_offset_in.valueChanged.connect(
        host.update_offsets)
    host.machine_conf_win.fw_offset.valueChanged.connect(
        host.update_offsets)
    host.machine_conf_win.sr_offset.valueChanged.connect(
        host.update_offsets)
    host.machine_conf_win.sa_offset.valueChanged.connect(
        host.update_offsets)
    host.machine_conf_win.st_offset.valueChanged.connect(
        host.update_offsets)
    host.machine_conf_win.dr_offset.valueChanged.connect(
        host.update_offsets)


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
    host.machine_conf_win.steps_per_nm.setText(str(steps) if steps else "NOT CALCULATED")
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
