"""Assemble the original MMC main form once, after device acquisition."""
import weakref

from PyQt5 import QtCore, QtGui
from PyQt5.QtWidgets import (QComboBox, QDoubleSpinBox, QLabel, QSpinBox, QStatusBar,
                             QVBoxLayout, QWidget)
from utilities import version
from measurement.workspace import WorkspaceState
from utilities_qt import scan
from utilities_qt.axis_bindings import AxisBindings
from utilities_qt.datatable import DataTableWidget
from utilities_qt.plot import MeasurementPlot


def initialize_state(host, dummy):
    host.reference = host.reference_scan = None
    host.reference_number = None
    host.machine_conf_win = None
    host.grating_conf_win = None
    host.spectral_ops_win = None
    host.grating_density_in = None
    mode = "SIM" if dummy else ("HW · Recipe" if host.station.bench else "HW")
    host.setWindowTitle(f"{version.__long_name__} ({version.__version__}-{host.git_hash} · {mode})")
    host.is_conv_set = False  # Use this flag to set conversion
    host.stop_scan_button.setEnabled(False)
    if dummy:
        host.end_set_spinbox.setValue(10.0)
    host.pulse_timer = QtCore.QTimer(host)
    host.pulse_timer.timeout.connect(host.control_pulse)
    host.pulse_timer.start(50)
    host.scan_remaining_timer = QtCore.QTimer(host)
    host.scan_time_left = 0.0


def connect_actions(host):
    host.spectral_math.hide()
    host.actionImport_Config.triggered.connect(host.config_import)
    host.actionExport_Config.triggered.connect(host.config_export)
    host.actionSave_Current_Config.triggered.connect(host.config_save)
    host.save_data_button.clicked.connect(host.save_data_cb)
    host.delete_data_button.clicked.connect(host.delete_data_cb)
    host.open_queue_file_button.clicked.connect(host.load_queue_file)
    host.begin_queue_button.clicked.connect(host.begin_queue)
    host.master_stop_button.clicked.connect(
        host.stop_master_button_pressed)
    host.clear_plots_button.clicked.connect(
        host.clear_all_graphs)
    host.pos_set_spinbox.setValue(0)
    host.save_config_button.clicked.connect(
        host.show_window_machine_config)
    host.begin_scan_button.clicked.connect(host.scan_button_pressed)
    host.begin_scan_top.clicked.connect(host.scan_button_pressed)
    host.stop_scan_button.clicked.connect(
        host.stop_master_button_pressed)
    host.move_pos_button.clicked.connect(
        host.move_to_position_button_pressed)
    host.start_set_spinbox.valueChanged.connect(host.start_changed)
    host.end_set_spinbox.valueChanged.connect(host.stop_changed)
    host.step_set_spinbox.valueChanged.connect(host.step_changed)
    host.pos_set_spinbox.valueChanged.connect(host.manual_pos_changed)
    host.machine_configuration.triggered.connect(
        host.show_window_machine_config)
    host.invert_mes.toggled.connect(host.invert_mes_toggled)
    host.autosave_data.toggled.connect(
        host.autosave_data_toggled)
    host.autosave_dir_prompt.triggered.connect(
        host.autosave_dir_triggered)
    host.actionLicensing.triggered.connect(
        host.open_licensing_hyperlink)
    host.actionManual_2.triggered.connect(
        host.open_manual_hyperlink)
    host.actionOriginalManual = host.menuHelp.addAction("原版手册（PDF）")
    host.actionOriginalManual.triggered.connect(host.open_original_manual)
    host.actionSource_Code.triggered.connect(
        host.open_source_hyperlink)
    host.home_button.clicked.connect(host.manual_home)
    host.home_all_axes.clicked.connect(host.home_all)
    host.sample_rotate_home_button.clicked.connect(host.manual_home_smr)
    host.sample_trans_home_button.clicked.connect(host.manual_home_smt)
    host.sample_rotate_move_button.clicked.connect(
        host.move_to_position_button_pressed_sr)
    host.sample_trans_move_button.clicked.connect(
        host.move_to_position_button_pressed_st)
    host.sample_angle_move_button.clicked.connect(
        host.move_to_position_button_pressed_sa)
    host.sample_angle_home_button.clicked.connect(host.manual_home_sma)
    host.detector_rotate_home_button.clicked.connect(host.manual_home_dmr)
    host.detector_rotate_move_button.clicked.connect(
        host.move_to_position_button_pressed_dr)
    host.scan_type_combo.addItem('Rotation')
    host.scan_type_combo.addItem('Translation')
    host.scan_type_combo.addItem('Rot-Det Theta2Theta')
    host.begin_scan_button_3.clicked.connect(
        host.scan_sm_button_pressed)
    host.stop_scan_button_3.clicked.connect(
        host.stop_master_button_pressed)
    host.begin_scan_button_4.clicked.connect(
        host.scan_dm_button_pressed)
    host.stop_scan_button_4.clicked.connect(
        host.stop_master_button_pressed)


def initialize_reference(host):
    for i in range(host.num_detectors):
        host.ref_det.addItem(f"Det {i+1}")
        host.sample_det.addItem(f"Det {i+1}")
    host.ref_collapsed = False
    host.advanced_opbox.hide()
    host.ref_collapsed = True
    host.ref_area.setVisible(False)
    host.ref_collap.setText('参考运算')
    from utilities_qt.panels import configure_reference
    host.label_30.setText("测量值")
    host.fir_order_ref_set.setText("选择参考")
    host.fir_order_ref_op.setMaximumWidth(64)
    host.fir_order_ref_op.setToolTip("已启用时可从设置菜单更改光谱运算")
    configure_reference(host, host.fir_order_ref_op.currentIndex(), True)
    host.ref0_data = None
    host.ref1_data = None
    host.ref2_data = None
    host.fir_order_ref_set.clicked.connect(host.set_ref)
    host.sec_order_ref_setr1.clicked.connect(host.set_ref1)
    host.sec_order_ref_setr2.clicked.connect(host.set_ref2)
    host.ref_collap.clicked.connect(host.collapse_ref)
    host.ref_reset.clicked.connect(host.reset_ref)
    host.ref_enact.clicked.connect(host.enact_ref)
    host.ref_reset.setDisabled(True)
    host.ref_advanced.toggled.connect(host.toggle_ref)


def attach_table(host, index):
    table = DataTableWidget(host.table_tabs.widget(index), busy=host.runtime.manual_busy,
                            scanning=host.runtime.scanning)
    layout = QVBoxLayout(host.table_tabs.widget(index))
    layout.addWidget(table)
    return table


def setup_tables(host):
    host.table_result = attach_table(host, 0)
    host.table_result.is_result = True
    host.table_list = []
    for index in range(host.num_detectors):
        name = f"Detector {index+1}"
        if index:
            host.table_tabs.addTab(QWidget(), name)
        host.table_list.append(attach_table(host, index + 1))
        host.enabled_detectors.addItem(name)


def setup_indicators(host, resource_dir):
    for key in ("mda", "fwa", "sra", "saa", "sta", "dra"):
        name = f"mgw_{key}_load_spinner"
        movie = QtGui.QMovie(resource_dir + '/res/Thin stripes.gif')
        getattr(host, key + "_load_spinner").setMovie(movie)
        setattr(host, "anim_" + name, movie)
        setattr(host, "anim_" + name + "_running", False)


def setup_scan(host, dummy):
    if not dummy and not host.station.bench:
        host.runtime.motion.homing = True
        host.scan_status_update("HOMING")
    host.current_position = 0
    host.view_state = WorkspaceState()
    tables = (host.table_result, *host.table_list)
    host.display = MeasurementPlot(
        state=host.view_state, title=host.plotTitle, clear=host.clear_plots_button,
        layout=host.plotLayout, header=host.plotHeader, tabs=host.table_tabs, tables=tables,
        units=tuple("pA" if d.model == "KI 6485" else "V" for d in host.detectors),
        busy=host.runtime.manual_busy)
    for table in tables:
        table.curves_changed.connect(host.display.draw_table)
    host.graph_result = host.display.canvas
    host.display.restore()
    host.scan = scan.Scan(weakref.proxy(host), heartbeat=host.heartbeat)
    host.setStatusBar(QStatusBar())
    host.copyright_label = QLabel()
    host.copyright_label.setText('Copyright (c) Mit Bailey 2024')
    host.statusBar().addPermanentWidget(host.copyright_label)
    host.manual_position = (host.pos_set_spinbox.value())
    host.startpos = (host.start_set_spinbox.value())
    host.stoppos = (host.end_set_spinbox.value())
    host.cw_rules = []  # List to hold the actual rules.
    from utilities_qt.filter_rules import FilterRules
    host.rules = FilterRules(host.scroll_area_layout, host.filter_wheel_add_rule_button)
    host.invert_mes.setChecked(host.mes_sign == -1)
    host.update_movement_limits_gui()
    host.table_result.updatePlots(0)
    for table in host.table_list:
        table.updatePlots(0)


def setup_panels(host, show_filter, show_sample, show_detector):
    host.mda_collapsed = False
    host.main_drive_area_collap.clicked.connect(host.collapse_mda)
    host.fwa_collapsed = False
    host.filter_wheel_area_collap.clicked.connect(host.collapse_fwa)
    host.sa_collapsed = False
    host.sample_area_collap.clicked.connect(host.collapse_sa)
    host.da_collapsed = False
    host.detector_area_collap.clicked.connect(host.collapse_da)
    host.collapse_fwa()
    if not show_filter:
        host.findChild(QLabel, 'label_9').setEnabled(False)
        host.filter_wheel_axis.setMaxCount(0)
        host.filter_wheel_area_collap.setText('X')
        host.filter_wheel_area_collap.setEnabled(False)
    if not show_sample:
        host.findChild(QLabel, 'label_10').setEnabled(False)
        host.sample_rot_axis.setMaxCount(0)
        host.sample_angle_axis.setMaxCount(0)
        host.sample_trans_axis.setMaxCount(0)
        host.sample_area_collap.setText('X')
        host.sample_area_collap.setEnabled(False)
    if not show_detector:
        host.findChild(QLabel, 'label_11').setEnabled(False)
        host.detector_axis.setMaxCount(0)
        host.detector_area_collap.setText('X')
        host.detector_area_collap.setEnabled(False)


def setup_interlocks(host):
    controls = [
        host.begin_scan_button,
        host.begin_scan_top,
        host.start_set_spinbox,
        host.end_set_spinbox,
        host.step_set_spinbox,
        host.save_config_button,
        host.pos_set_spinbox,
        host.move_pos_button,
        host.machine_configuration,
        host.actionImport_Config,
        host.actionExport_Config,
        host.save_data_button,
        host.delete_data_button,
        host.main_drive_axis,
        host.filter_wheel_axis,
        host.sample_rot_axis,
        host.sample_angle_axis,
        host.sample_trans_axis,
        host.detector_axis,
        host.filter_wheel_pos_set_spinbox,
        host.filter_wheel_move_pos_button,
        host.filter_wheel_home_button,
        host.filter_wheel_add_rule_button,
        host.sample_rotate_spin,
        host.sample_trans_spin,
        host.sample_rotate_home_button,
        host.sample_trans_home_button,
        host.sample_rotate_move_button,
        host.sample_trans_move_button,
        host.detector_rotate_spin,
        host.detector_rotate_home_button,
        host.detector_rotate_move_button,
        host.scan_type_combo,
        host.start_set_spinbox_2,
        host.end_set_spinbox_2,
        host.step_set_spinbox_2,
        host.scan_repeats_3,
        host.begin_scan_button_3,
        host.start_set_spinbox_3,
        host.end_set_spinbox_3,
        host.step_set_spinbox_3,
        host.scan_repeats_4,
        host.begin_scan_button_4,
        host.sample_angle_move_button,
        host.sample_angle_home_button,
    ]
    host.movement_sensitive_metalist = [
        controls, host.rules.filter_positions, host.rules.filter_steps,
        host.rules.filter_remove_buttons, host.rules.filter_apply_buttons,
    ]
    for kind in (QDoubleSpinBox, QSpinBox, QComboBox):
        for control in host.findChildren(kind):
            control.installEventFilter(host)


def apply_configuration(host, dummy):
    if host.station.bench:
        host.zero_ofst = host.station.profile['axes']['wave']['offset']
        host.md_sp = host.station.profile['axes']['wave']['steps']
    else:
        from utilities_qt.configuration import apply_calibration
        apply_calibration(host)
        if dummy or host.md_sp > 0:
            host.calculate_and_apply_steps_per_nm()
    host.autosave_data.setChecked(host.autosave_data_bool)


def attach_workspace(host):
    from measurement.control import DriverPort, VerifiedPort
    from utilities_qt.recipe_ui import RecipeControls
    if host.station.bench:
        from utilities_qt.station_controls import StationControls
        host.station_controls = StationControls(host)
        host.station_controls.constrain()
        port = VerifiedPort(host.station_controls.jobs, host.station_controls.started)
    else:
        for field in (host.currpos_nm, host.fwa_pos, host.sra_pos, host.saa_pos, host.sta_pos, host.dra_pos):
            field.setText('—')
        port = DriverPort(host.runtime.motion, host.motion_controllers, host.scan,
                          host.update_position_displays_thread.configure)
    from utilities_qt.view_bindings import recipe_panel
    host.recipe = RecipeControls(recipe_panel(host), host.recipe_root, host.runtime)
    host.display.restore_run = host.recipe.restore_curve
    host.runtime.control.bind(port, host.recipe.workflow)
    from utilities_qt.appearance import main_window
    main_window(host)


def assemble(host, dummy, resource_dir, *, show_filter, show_sample, show_detector):
    initialize_state(host, dummy)
    initialize_reference(host)
    setup_indicators(host, resource_dir)
    setup_tables(host)
    host.axis_bindings = AxisBindings(host, show_filter)
    connect_actions(host)
    setup_scan(host, dummy)
    setup_panels(host, show_filter, show_sample, show_detector)
    setup_interlocks(host)
    apply_configuration(host, dummy)
    attach_workspace(host)
    if not host.station.bench:
        host.update_position_displays_thread.start()
