# Extracted from MMC 0.9.7, Copyright (C) 2022 Mit Bailey, GPL-3.0-or-later.
"""Translate the original settings dialogs to calibration and detector settings (C08)."""
from PyQt5 import uic
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from measurement.calibration import steps_per_nm
from utilities import log
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import label


def _example_formula(op_idx, meas_first):
    a, b = (12, 3) if meas_first else (3, 12)
    if op_idx == 0:
        return f"{a}  ×  {b}  =  {a * b:g}"
    if op_idx == 1:
        return f"{a}  ÷  {b}  =  {a / b:g}"
    if op_idx == 2:
        return f"{a}  +  {b}  =  {a + b:g}"
    return f"{a}  −  {b}  =  {a - b:g}"


def show_window_spectral_ops(host, exeDir):
    from utilities_qt.panels import configure_reference

    if host.manual_busy() or host.recipe.session is not None:
        return
    if host.spectral_ops_win is None:
        from utilities_qt import theme
        dialog = QDialog(host)
        uic.loadUi(exeDir + "/ui/spectral_ops.ui", dialog)
        host.spectral_ops_win = dialog
        dialog.setWindowTitle("MMC  ·  单通道光谱运算")
        dialog.setFixedWidth(452)

        host.spectral_operation = dialog.operation_qcb
        host.measure_first = dialog.order_meas_ref_qrb
        host.reference_first = dialog.order_ref_meas_qrb
        host.spectral_accept = dialog.sops_accept

        # Hide legacy ∑ symbol label and reparent into V4 dialog structure (C08.png).
        dialog.label_3.setText("")
        dialog.label_3.hide()
        legacy_hold = QWidget(dialog)
        legacy_hold.hide()
        root = dialog.layout()
        while root.count():
            item = root.takeAt(0)
            if item.widget():
                item.widget().setParent(legacy_hold)
            elif item.layout():
                sub = item.layout()
                while sub.count():
                    si = sub.takeAt(0)
                    if si.widget():
                        si.widget().setParent(legacy_hold)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QFrame()
        head.setObjectName("switchHead")
        h_row = QHBoxLayout(head)
        h_row.setContentsMargins(24, 18, 24, 16)
        h_row.setSpacing(13)
        badge = QFrame()
        badge.setObjectName("dialogIconBadge")
        badge.setProperty("tone", "accent")
        badge.setFixedSize(38, 38)
        bl = QHBoxLayout(badge)
        bl.setContentsMargins(0, 0, 0, 0)
        dialog._head_icon = QLabel()
        dialog._head_icon.setAlignment(Qt.AlignCenter)
        bl.addWidget(dialog._head_icon)
        h_row.addWidget(badge, 0, Qt.AlignVCenter)
        dialog.label_4.setObjectName("title")
        dialog.label_4.setText("单通道光谱运算")
        h_row.addWidget(dialog.label_4, 1, Qt.AlignVCenter)
        root.addWidget(head)

        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 18)
        body.setSpacing(14)

        for i, text in enumerate(("乘法   ×", "除法   ÷", "加法   +", "减法   −")):
            host.spectral_operation.setItemText(i, text)
        body.addWidget(label("运算方式", "note"))
        body.addWidget(host.spectral_operation)

        # Clean order dropdown synced bidirectionally with measure_first / reference_first radio buttons!
        dialog._order_combo = QComboBox(dialog)
        dialog._order_combo.addItems(["测量值 ÷ 参考值", "参考值 ÷ 测量值"])
        body.addWidget(label("运算顺序", "note"))
        body.addWidget(dialog._order_combo)
        # Keep radio buttons hidden in legacy_hold so programmatic tests on host.measure_first/reference_first work!

        ex_card = QFrame()
        ex_card.setObjectName("axisCard")
        ex_row = QHBoxLayout(ex_card)
        ex_row.setContentsMargins(16, 12, 16, 12)
        ex_row.addWidget(label("示例", "note"))
        ex_row.addStretch()
        dialog._example_value = apply_mono(label("12  ÷  3  =  4", "action"))
        dialog._example_value.setStyleSheet("font-size:16px; font-weight:700;")
        ex_row.addWidget(dialog._example_value)
        body.addWidget(ex_card)

        info_box = QFrame()
        info_box.setObjectName("infoBanner")
        ib_row = QHBoxLayout(info_box)
        ib_row.setContentsMargins(14, 10, 14, 10)
        ib_row.setSpacing(9)
        dialog._info_icon = QLabel()
        dialog._info_icon.setFixedSize(18, 18)
        dialog._info_icon.setAlignment(Qt.AlignCenter)
        info_txt = label("应用后用于新的单通道参考运算，双通道公式保持不变。")
        info_txt.setWordWrap(True)
        ib_row.addWidget(dialog._info_icon, 0, Qt.AlignVCenter)
        ib_row.addWidget(info_txt, 1)
        body.addWidget(info_box)
        root.addLayout(body)

        foot = QFrame()
        foot.setObjectName("dialogFooter")
        f_row = QHBoxLayout(foot)
        f_row.setContentsMargins(24, 14, 24, 14)
        f_row.setSpacing(10)
        f_row.addStretch()
        cancel = QPushButton("取消", dialog)
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(dialog.reject)
        host.spectral_accept.setText("应用")
        host.spectral_accept.setObjectName("primary")
        host.spectral_accept.setCursor(Qt.PointingHandCursor)
        host.spectral_accept.clicked.connect(dialog.accept)
        f_row.addWidget(cancel)
        f_row.addWidget(host.spectral_accept)
        root.addWidget(foot)

        symbols = ("×", "÷", "+", "−")

        def sync_order_labels(*_):
            idx = host.spectral_operation.currentIndex()
            sym = symbols[idx] if 0 <= idx < len(symbols) else host.fir_order_ref_op.itemText(idx)
            m_txt = f"测量值 {sym} 参考值"
            r_txt = f"参考值 {sym} 测量值"
            host.measure_first.setText(m_txt)
            host.reference_first.setText(r_txt)
            dialog._order_combo.blockSignals(True)
            dialog._order_combo.setItemText(0, m_txt)
            dialog._order_combo.setItemText(1, r_txt)
            dialog._order_combo.setCurrentIndex(0 if host.measure_first.isChecked() else 1)
            dialog._order_combo.blockSignals(False)
            dialog._example_value.setText(_example_formula(idx, host.measure_first.isChecked()))

        def on_combo_order(c_idx):
            host.measure_first.setChecked(c_idx == 0)
            host.reference_first.setChecked(c_idx == 1)
            sync_order_labels()

        dialog._order_combo.currentIndexChanged.connect(on_combo_order)
        host.measure_first.toggled.connect(sync_order_labels)
        host.spectral_operation.currentIndexChanged.connect(sync_order_labels)
        sync_order_labels()

        def apply_sops_theme():
            p = theme.palette()
            dialog.setStyleSheet(font_rule() + theme.qss_dialog())
            dialog._head_icon.setPixmap(theme.vector_pixmap("calculator", p["accent"], 18))
            dialog._info_icon.setPixmap(theme.vector_pixmap("info_circle", p["accent"], 16))

        apply_sops_theme()
        theme.subscribe(apply_sops_theme)
        dialog.destroyed.connect(lambda: theme.unsubscribe(apply_sops_theme))

    host.spectral_operation.setCurrentIndex(host.fir_order_ref_op.currentIndex())
    host.measure_first.setChecked(host.reference_order_meas_ref)
    host.reference_first.setChecked(not host.reference_order_meas_ref)
    host.spectral_ops_win._order_combo.setCurrentIndex(0 if host.reference_order_meas_ref else 1)
    if host.spectral_ops_win.exec() == QDialog.Accepted:
        try:
            configure_reference(host, host.spectral_operation.currentIndex(), host.measure_first.isChecked())
        except ValueError as error:
            host.QMessageBoxWarning("光谱运算", str(error))


def update_detection_delay(host):
    log.info("Detection delay changed to: %s s" % (host.machine_conf_win.detection_delay.value()))
    host.detection_delay = host.machine_conf_win.detection_delay.value()
    for det in host.detectors:
        if det is not None:
            det.detect_delay = host.detection_delay


def update_scan_start_delay(host):
    log.info("Scan start delay changed to: %s s" % (host.machine_conf_win.scan_start_delay.value()))
    host.scan_start_delay = host.machine_conf_win.scan_start_delay.value()


def update_per_detection_averages(host):
    log.info("Per detection averages changed to: %s" % (host.machine_conf_win.per_detection_averages.value()))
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
        host.machine_conf_win.override_steps_per_nm.isChecked()
    )


def _set_steps(host, value):
    axis = host.motion_controllers.main_drive_axis
    if axis is None:
        return
    axis.set_steps_per_value(value)
    if host.machine_conf_win is not None:
        host.machine_conf_win.steps_per_nm.setText(f"{axis.get_steps_per_value():g}")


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
