# Extracted from MMC 0.9.7, Copyright (C) 2022 Mit Bailey, GPL-3.0-or-later.
"""Reference selection and presentation on the original Designer form."""
from utilities import log


def toggle(host, key, area, button, *, reference=False):
    name = key + "_collapsed"
    collapsed = not getattr(host, name)
    setattr(host, name, collapsed)
    area.setVisible(not collapsed)
    show, hide = ("参考运算", "收起运算") if reference else ("展开", "收起")
    button.setText(show if collapsed else hide)
    if reference and hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()


def _check_table_tab_valid(host):
    if not 0 < host.table_tabs.currentIndex() <= len(host.table_list):
        log.warn('No table selected.')
        host.QMessageBoxWarning(
            'Cannot Set Reference', 'Cannot set reference data from Result tab. Please select a detector table entry.')
        return

    return host.table_tabs.currentIndex()

def _pick_reference(host, field, button):
    detector = _check_table_tab_valid(host)
    if detector is None:
        return
    data, metadata = host.table_list[detector - 1].saveDataCb()
    if not metadata:
        host.QMessageBoxWarning("参考运算", "请选择一条已完成的扫描")
        return
    setattr(host, field, dict(x=data["x"].copy(), y=data["y"].copy(),
                              axis=metadata.get("axis"), fixed_position=metadata.get("fixed_position")))
    button.setText(f"D{detector}S{metadata['scan_id']}")
    if hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()

def set_ref(host):
    _pick_reference(host, "ref0_data", host.fir_order_ref_set)

def set_ref1(host):
    _pick_reference(host, "ref1_data", host.sec_order_ref_setr1)

def set_ref2(host):
    _pick_reference(host, "ref2_data", host.sec_order_ref_setr2)

def configure_reference(host, operation, measurement_first):
    """Validate the new order against the active curve before changing any controls."""
    from measurement.reference import Reference
    active = host.reference
    if active is not None and not active.channels:
        values = dict(x=active.x, y=active.y, axis=active.axis, fixed_position=active.fixed_position)
        host.reference = Reference.simple(values, operation,
                                          reference_first=not measurement_first)
    host.reference_order_meas_ref = measurement_first
    host.fir_order_ref_op.setCurrentIndex(operation)
    layout = host.simple_opbox.layout()
    left, right = host.label_30, host.fir_order_ref_set
    if not measurement_first:
        left, right = right, left
    for index, widget in enumerate((left, host.fir_order_ref_op, right)):
        layout.removeWidget(widget)
        layout.insertWidget(index, widget)
    if hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()


def reset_ref(host):
    if host.reference_scan is not None:
        host.table_result.discard_partial(host.reference_number)
    host.reference = host.reference_scan = None
    host.ref0_data = host.ref1_data = host.ref2_data = None
    host.fir_order_ref_set.setText("选择参考")
    host.fir_order_ref_op.setEnabled(True)
    host.sec_order_ref_setr1.setText('Set S0')
    host.sec_order_ref_setr2.setText('Set R0')
    host.ref_reset.setDisabled(True)
    host.ref_enact.setDisabled(False)
    host.table_result.updatePlots(-1)
    if hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()

def toggle_ref(host):
    """ Swaps between showing the simple and advanced referencing system.
    """

    if host.ref_advanced.isChecked():
        host.simple_opbox.hide()
        host.advanced_opbox.show()
    else:
        host.simple_opbox.show()
        host.advanced_opbox.hide()
    if hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()

def enact_ref(host):
    from measurement.reference import Reference
    try:
        if host.ref_advanced.isChecked():
            model = Reference.dual(host.ref1_data, host.ref2_data,
                                   host.sample_det.currentIndex(), host.ref_det.currentIndex())
        else:
            model = Reference.simple(host.ref0_data, host.fir_order_ref_op.currentIndex(),
                                     reference_first=not host.reference_order_meas_ref)
    except ValueError as error:
        host.QMessageBoxWarning("参考运算", str(error))
        return
    host.reference = model
    host.fir_order_ref_op.setDisabled(not model.channels)
    host.ref_enact.setDisabled(True)
    host.ref_reset.setDisabled(False)
    host.table_result.updatePlots(-1)
    if hasattr(host, "workspace"):
        host.workspace.sync_ref_drawer()
