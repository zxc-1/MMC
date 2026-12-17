"""Connect Designer controls to presentation components once during assembly."""
from dataclasses import dataclass
from typing import Callable

from PyQt5.QtWidgets import QAction, QWidget


@dataclass(frozen=True)
class RecordActions:
    tabs: QWidget
    tables: tuple
    export: tuple
    reference: tuple

    def refresh(self, blocked):
        index = self.tabs.currentIndex()
        blocked = blocked or not 0 <= index < len(self.tables) or not self.tables[index].store.exportable
        for action in self.export:
            action.setDisabled(blocked)
        for action in self.reference:
            action.setDisabled(blocked or index == 0)


@dataclass(frozen=True)
class RecipePanel:
    parent: QWidget
    display: object
    records: RecordActions
    menu: object
    recipe_action: QAction
    layout: object
    modes: object
    progress: QWidget
    stop: QWidget
    wavelength: QWidget
    show_manual: Callable
    message: Callable
    status: Callable
    interlock: Callable
    refresh_positions: Callable
    stop_measurement: Callable
    simulated: bool


def recipe_panel(window):
    window.recipe_action = QAction("配方测量", window, checkable=True)
    window.label_12.hide()
    records = RecordActions(
        window.table_tabs, (window.table_result, *window.table_list),
        (window.save_data_button, window.actionExport, window.delete_data_button),
        (window.fir_order_ref_set, window.sec_order_ref_setr1, window.sec_order_ref_setr2))

    def show_manual(active):
        window.scrollArea_2.setVisible(active)
        window.menuView.setEnabled(active)
        window.actionShow_Data_Table.setEnabled(active)
        window.frame_10.setVisible(not active or window.actionShow_Data_Table.isChecked())
        window.enabled_detectors.setVisible(active and len(window.table_list) > 1)
        for widget in (window.save_data_button, window.delete_data_button, window.ref_collap,
                       window.home_all_axes, window.begin_queue_button, window.open_queue_file_button):
            widget.setVisible(active)
        window.ref_area.setVisible(active and not window.ref_collapsed)
        window.label_13.setText("数据记录" if active else "扫描计划")
        records.tabs.tabBar().setVisible(active)

    return RecipePanel(
        window.centralWidget(), window.display, records, window.menuBar().addMenu("测量"),
        window.recipe_action, window.verticalLayout_5, window.horizontalLayout_22,
        window.progressbar, window.master_stop_button, window.currpos_nm, show_manual,
        window.statusBar().showMessage, window.scan_status_update, window.disable_movement_sensitive_buttons,
        window.station_controls.refresh_positions if window.station_controls else None,
        window.stop_master_button_pressed, window.dummy)


@dataclass(frozen=True)
class Toolbar:
    menus: tuple
    axes: tuple
    home: Callable
    spectral: Callable
    clear: Callable
    manual: Callable


@dataclass(frozen=True)
class ManualPanel:
    layout: object
    modes: object
    scroll: QWidget
    axis_views: tuple
    status: QWidget
    moves: tuple
    ranges: tuple
    repeats: tuple
    starts: tuple
    scan_type: QWidget
    autosave: QWidget
    directory: object


@dataclass(frozen=True)
class RecordPanel:
    layout: object
    title: QWidget
    tabs: QWidget
    tables: tuple
    tools: tuple
    queue_actions: tuple
    queue: Callable


@dataclass(frozen=True)
class WorkArea:
    layout: object
    hidden: QWidget
    sidebar: QWidget
    graph: QWidget
    records: QWidget
    show_records: object
    stop: QWidget
    detectors: QWidget
    progress: QWidget
    readings: Callable
    message: Callable
    directory: Callable


def attach_workbench(window):
    from utilities_qt.workbench import Workspace
    from utilities_qt import theme
    from utilities_qt.typography import font_rule
    w = window
    # The old position strip and plot tools leave 20px spacers after reparenting.
    for layout in (w.horizontalLayout_4, w.horizontalLayout_2, w.horizontalLayout_35):
        for index in reversed(range(layout.count())):
            if layout.itemAt(index).spacerItem() is not None:
                layout.takeAt(index)
    w.menuBar().hide()
    w.statusBar().hide()

    def _apply_window_theme():
        w.setStyleSheet(font_rule() + theme.qss_main())

    _apply_window_theme()
    theme.subscribe(_apply_window_theme)
    w.destroyed.connect(lambda: theme.unsubscribe(_apply_window_theme))
    toolbar = Toolbar(
        (w.menuFile, w.menuEdit, w.menuView, w.menuHelp, w.menuAbout),
        (w.main_drive_axis, w.sample_rot_axis, w.sample_trans_axis, w.sample_angle_axis, w.detector_axis),
        w.home_all_axes.click, w.show_window_spectral_ops, w.clear_plots_button.click, w.actionManual_2.trigger)
    manual = ManualPanel(
        w.verticalLayout_5, w.horizontalLayout_22, w.scrollArea_2,
        (w.actionShow_Main_Drive, w.actionShow_Sample_Movement, w.actionShow_Detector_Rotation),
        w.status_label,
        ((w.pos_set_spinbox, w.move_pos_button, w.home_button, "nm"),
         (w.sample_rotate_spin, w.sample_rotate_move_button, w.sample_rotate_home_button, "°"),
         (w.sample_trans_spin, w.sample_trans_move_button, w.sample_trans_home_button, "mm"),
         (w.detector_rotate_spin, w.detector_rotate_move_button, w.detector_rotate_home_button, "°"),
         (w.sample_angle_spin, w.sample_angle_move_button, w.sample_angle_home_button, "°")),
        tuple(tuple(getattr(w, key + "_set_spinbox" + suffix) for key in ("start", "end", "step"))
              for suffix in ("", "_2", "_3")),
        (w.scan_repeats, w.scan_repeats_3, w.scan_repeats_4),
        (w.begin_scan_button, w.begin_scan_button_3, w.begin_scan_button_4),
        w.scan_type_combo, w.autosave_data, w.autosave_dir_prompt)
    for layout in (w.verticalLayout_40, w.horizontalLayout_35, w.verticalLayout_2):
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
    records = RecordPanel(w.verticalLayout_8, w.label_13, w.table_tabs, (w.table_result, *w.table_list),
                          (w.ref_collap, w.save_data_button, w.delete_data_button),
                          (w.open_queue_file_button, w.begin_queue_button), lambda: w.scan_queue)

    def readings():
        return (w.currpos_nm.text(), w.sra_pos.text() if w.rsamp_axis_index else "—",
                w.dra_pos.text() if w.detector_axis_index else "—")

    area = WorkArea(w.verticalLayout_6, w.frame_12, w.frame_9, w.frame_2, w.frame_10,
                    w.actionShow_Data_Table, w.master_stop_button, w.enabled_detectors, w.progressbar,
                    readings, w.statusBar().currentMessage, lambda: w.data_save_directory)
    w.workspace = Workspace(w.centralWidget(), state=w.view_state, recipe=w.recipe, display=w.display,
                            area=area, toolbar=toolbar, manual=manual, records=records)
    w.recipe.workspace = w.workspace
