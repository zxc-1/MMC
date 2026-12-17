# Extracted from MMC 0.9.7, Copyright (C) 2022 Mit Bailey, GPL-3.0-or-later.
"""Translate the original settings dialogs to calibration and detector settings."""
from PyQt5 import uic
from PyQt5.QtWidgets import QDialog, QPushButton

from measurement.calibration import steps_per_nm
from utilities import log


def show_window_spectral_ops(host, exeDir):
    from utilities_qt.panels import configure_reference

    if host.manual_busy() or host.recipe.session is not None:
        return
    if host.spectral_ops_win is None:
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        dialog = QDialog(host)
        uic.loadUi(exeDir + '/ui/spectral_ops.ui', dialog)
        host.spectral_ops_win = dialog
        apply_sops_theme = lambda: dialog.setStyleSheet(font_rule() + theme.qss_dialog())
        apply_sops_theme()
        theme.subscribe(apply_sops_theme)
        dialog.destroyed.connect(lambda: theme.unsubscribe(apply_sops_theme))
        host.spectral_operation = dialog.operation_qcb
        host.measure_first = dialog.order_meas_ref_qrb
        host.reference_first = dialog.order_ref_meas_qrb
        host.spectral_accept = dialog.sops_accept
        host.spectral_accept.setObjectName("primary")
        dialog.setWindowTitle("MMC  ·  光谱运算")
        dialog.label_4.setText("单通道参考运算")
        dialog.label_4.setObjectName("title")
        dialog.groupBox_2.setTitle("运算方式")
        dialog.groupBox.setTitle("运算顺序")
        for i, text in enumerate(("乘法", "除法", "加法", "减法")):
            host.spectral_operation.setItemText(i, text)
        def show_order(index):
            symbol = host.fir_order_ref_op.itemText(index)
            host.measure_first.setText(f"测量值 {symbol} 参考值")
            host.reference_first.setText(f"参考值 {symbol} 测量值")
        show_order(host.spectral_operation.currentIndex())
        host.spectral_operation.currentIndexChanged.connect(show_order)
        host.spectral_accept.setText("应用")
        host.spectral_accept.clicked.connect(dialog.accept)
        cancel = QPushButton("取消", dialog)
        dialog.horizontalLayout_2.insertWidget(1, cancel)
        cancel.clicked.connect(dialog.reject)
        dialog.resize(360, 310)

    host.spectral_operation.setCurrentIndex(host.fir_order_ref_op.currentIndex())
    host.measure_first.setChecked(host.reference_order_meas_ref)
    host.reference_first.setChecked(not host.reference_order_meas_ref)
    if host.spectral_ops_win.exec() == QDialog.Accepted:
        try:
            configure_reference(host, host.spectral_operation.currentIndex(), host.measure_first.isChecked())
        except ValueError as error:
            host.QMessageBoxWarning("光谱运算", str(error))


def update_detection_delay(host):
    log.info("Detection delay changed to: %s s" %
             (host.machine_conf_win.detection_delay.value()))
    host.detection_delay = host.machine_conf_win.detection_delay.value()
    for det in host.detectors:
        if det is not None:
            det.detect_delay = host.detection_delay

def update_scan_start_delay(host):
    log.info("Scan start delay changed to: %s s" %
             (host.machine_conf_win.scan_start_delay.value()))
    host.scan_start_delay = host.machine_conf_win.scan_start_delay.value()

def update_per_detection_averages(host):
    log.info("Per detection averages changed to: %s" %
             (host.machine_conf_win.per_detection_averages.value()))
    host.per_detection_averages = host.machine_conf_win.per_detection_averages.value()
    for det in host.detectors:
        if det is not None:
            det.per_detection_averages = host.per_detection_averages


def update_movement_limits_gui(host):
    host.pos_set_spinbox.setMaximum(host.max_pos)
    host.pos_set_spinbox.setMinimum(host.min_pos)

    host.start_set_spinbox.setMaximum(host.max_pos)
    host.start_set_spinbox.setMinimum(host.min_pos)

    host.end_set_spinbox.setMaximum(host.max_pos)
    host.end_set_spinbox.setMinimum(host.min_pos)

def apply_machine_conf(host):  # 'Calculate Steps per Nanometer' button.
    host.grating_density = host.machine_conf_win.grating_density.value()
    log.debug(host.grating_density)

    host.update_movement_limits_gui()

    host.update_offsets()

    calculate_and_apply_steps_per_nm(host, force_recalculate=True)

def update_override_button(host):
    host.machine_conf_win.enact_override.setEnabled(
        host.machine_conf_win.override_steps_per_nm.isChecked())

def _set_steps(host, value):
    axis = host.motion_controllers.main_drive_axis
    if axis is None:
        return
    axis.set_steps_per_value(value)
    if host.machine_conf_win is not None:
        host.machine_conf_win.steps_per_nm.setText(str(axis.get_steps_per_value()))


def override_steps_per_nm(host):
    if host.machine_conf_win.override_steps_per_nm.isChecked():
        value = host.machine_conf_win.steps_per_nm_override.value()
        _set_steps(host, value)
        host.md_sp = value


def calculate_and_apply_steps_per_nm(host, *, force_recalculate=False):
    if host.motion_controllers.main_drive_axis is None:
        return
    try:
        saved = 0 if force_recalculate else host.md_sp
        value = steps_per_nm(host.model_index, host.grating_density, saved)
        _set_steps(host, value)
        if force_recalculate:
            host.md_sp = value
    except Exception as exc:
        log.error(exc)
        host.QMessageBoxCritical("Failed to Update Values", str(exc) + " Please check the model and grating density.")
