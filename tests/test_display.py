"""Interaction tests on the Designer main window. Only virtual hardware is used."""
from qt_fixture import WindowCase
from utilities_qt.plot import MplCanvas
from PyQt5.QtWidgets import QTabWidget
from PyQt5.QtCore import QTimer
import numpy as np


class Display(WindowCase):
    def setUp(self):
        super().setUp()
        self.w = self.boot()
        self.r = self.w.recipe
        self.r.timer.stop()

    def add_curve(self, n, y):
        t = self.w.table_list[0]
        x = np.array([130., 131.])
        t.insertData(0, n, x, np.array([y, y+1.]), {}, btn_disabled=False)

    def test_one_canvas_no_graph_selector(self):
        w = self.w
        self.assertEqual(len(w.findChildren(MplCanvas)), 1)
        self.assertIsNone(w.findChild(QTabWidget,"graph_tabs"))
        self.assertIs(self.r.plot, w.graph_result)
        self.assertTrue(self.r.plot.isVisible())

    def test_row_selection_is_the_only_default_trace(self):
        self.add_curve(0, 13)
        self.add_curve(1, 33)
        w = self.w
        self.assertEqual(len(w.graph_result.axes.lines), 1)
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[33,34])
        w.table_list[0].selectRow(0)
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[13,14])
        w.table_tabs.setCurrentIndex(0)
        self.assertFalse(w.graph_result.axes.lines)
        w.table_tabs.setCurrentIndex(1)
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[13,14])

    def test_compare_only_when_requested_and_clear_preserves_data(self):
        self.add_curve(0, 13)
        self.add_curve(1, 33)
        w=self.w
        t=w.table_list[0]
        t.cellWidget(0,6).click()
        self.assertEqual(len(w.graph_result.axes.lines),2)
        w.clear_plots_button.click()
        self.assertFalse(w.graph_result.axes.lines)
        self.assertEqual(len(t.store.records),2)
        t.selectRow(0)
        self.assertEqual(len(w.graph_result.axes.lines),1)

    def prepare(self):
        w,r=self.w,self.r
        w.recipe_action.trigger()
        r.sample.setText("REF-01")
        r.operator.setText("Test")
        r.sizebox.setText("2 inch")
        r.pick.setCurrentIndex(1)

    def test_modes_reuse_control_area_and_record_table(self):
        w=self.w
        for width,height in [(1366,768),(1152,720)]:
            w.resize(width,height)
            self.app.processEvents()
            self.assertTrue(w.begin_scan_button.isVisible())
            self.prepare()
            self.app.processEvents()
            self.assertFalse(w.begin_scan_button.isVisible())
            self.assertTrue(self.r.start.visibleRegion().contains(self.r.start.rect().center()))
            self.assertTrue(self.r.plan.isVisible())
            self.assertFalse(w.master_stop_button.isVisible())
            self.assertFalse(w.table_tabs.tabBar().isVisible())
            self.assertFalse(w.save_data_button.isVisible())
            w.recipe_action.trigger()

    def test_live_trace_wins_until_stop_then_manual_selection_restored(self):
        w,r=self.w,self.r
        self.add_curve(0, 15)
        self.prepare()
        self.assertFalse(w.graph_result.axes.lines)
        r.start.click()
        r.confirm.click()
        self.await_render(r, lambda: bool(r.plot.pts))
        w.table_list[0].updatePlots(0)
        self.assertIs(r.plot,w.graph_result)
        self.assertEqual(len(w.graph_result.axes.lines),1)
        self.assertEqual(len(w.graph_result.axes.lines[0].get_ydata()),12)
        self.assertFalse(w.recipe_action.isEnabled())
        w.master_stop_button.click()
        self.await_render(r, lambda: r.session.state == "stopped")
        r.back.click()
        w.recipe_action.trigger()
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[15,16])
        self.assertTrue(w.graph_result.toolbar.isEnabled())

    def test_report_borrows_plot_and_restores_it(self):
        from utilities_qt.result_ui import ResultDialog
        from test_reports import fixture
        self.add_curve(0, 20)
        w=self.w
        dlg=ResultDialog(self.r,*fixture(),lambda:None)
        snapshot=[]
        def check():
            snapshot.append((dlg.plot is w.graph_result,len(dlg.plot.axes.lines)))
            dlg.accept()
        QTimer.singleShot(0,check)
        dlg.exec()
        self.assertEqual(snapshot,[(True,1)])
        self.assertTrue(w.graph_result.isVisible())
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[20,21])

    def test_primary_actions_are_unique_and_localized(self):
        w=self.w
        w.resize(1280,720)
        self.app.processEvents()
        self.assertEqual(w.master_stop_button.text(),"停止")
        self.assertIn("开始",w.begin_scan_button.text())
        self.assertFalse(w.begin_scan_top.isVisible())
        self.assertFalse(w.stop_scan_button.isVisible())
        self.assertTrue(w.begin_scan_button.visibleRegion().contains(w.begin_scan_button.rect().center()))
        self.assertTrue(w.recipe.manual.isChecked())
        w.recipe.run_mode.click()
        self.assertTrue(w.recipe.isVisible())
        self.assertFalse(w.scrollArea_2.isVisible())
        self.assertFalse(w.recipe.manual.isChecked())
        w.recipe.manual.click()
        self.assertTrue(w.scrollArea_2.isVisible())

    def test_no_placeholder_axes_before_the_first_point(self):
        self.prepare()
        self.assertFalse(self.w.graph_result.axes.axison)
        self.assertFalse(self.w.graph_result.isVisible())
        self.assertTrue(self.r.plan.isVisible())
        self.r.start.click()
        self.r.confirm.click()
        self.await_render(self.r, lambda: bool(self.r.plot.pts))
        self.assertTrue(self.w.graph_result.axes.axison)
        self.assertFalse(self.w.display.empty_state.isVisible())
        self.w.master_stop_button.click()

    def test_manual_mode_does_not_hide_stop_mid_scan(self):
        w=self.w
        claim=w.operations.claim("manual")
        w.disable_movement_sensitive_buttons(True)
        self.assertFalse(w.recipe.run_mode.isEnabled())
        self.assertFalse(w.recipe.history_button.isEnabled())
        self.assertTrue(w.master_stop_button.isEnabled())
        claim.release()
        w.disable_movement_sensitive_buttons(False)
        self.assertTrue(w.recipe.run_mode.isEnabled())

    def test_no_clipped_fields_or_spurious_data_in_compact_layout(self):
        w = self.w
        w.resize(1280,720)
        w.currpos_nm.setText("1234.5678")
        self.app.processEvents()
        self.assertGreaterEqual(w.currpos_nm.width(), w.currpos_nm.sizeHint().width())
        self.assertTrue(w.begin_scan_button.visibleRegion().boundingRect().contains(w.begin_scan_button.rect()))
        self.assertEqual(w.table_list[0].rowCount(), 0)
        self.assertFalse(w.graph_result.toolbar.isVisible())
        self.prepare()
        self.app.processEvents()
        self.assertGreaterEqual(self.r.desc.width(), self.r.desc.fontMetrics().horizontalAdvance(self.r.desc.text()))

    def test_report_preserves_the_selected_measurement(self):
        self.prepare()
        r = self.r
        r.start.click()
        for _ in range(18):
            r.confirm.click()
            r.session.tick(1000)
            r.refresh()
        r.steps.selectRow(1)
        selected = r.plot.pts
        from utilities_qt.result_ui import ResultDialog
        dlg = ResultDialog(r,r.session.run,r.session.series(),lambda:None)
        QTimer.singleShot(0,dlg.accept)
        dlg.exec()
        self.assertEqual(r.steps.currentRow(),1)
        self.assertEqual(r.plot.pts,selected)

    def test_new_scan_does_not_leave_an_old_selection_active_for_delete(self):
        self.add_curve(0, 13)
        t = self.w.table_list[0]
        t.selectRow(0)
        self.add_curve(1, 33)
        self.assertNotIn(0, t.selectedItem or [])
        self.assertEqual(list(self.w.graph_result.axes.lines[0].get_ydata()),[33,34])

    def test_scan_started_from_results_shows_signal_and_position_units(self):
        w = self.w
        w.table_tabs.setCurrentIndex(0)
        w.scan_data_begin(1,0,w.global_scan_id,{"x_unit":"nm"})
        w.scan_data_update(1,w.global_scan_id,0,130.,.25)
        self.assertEqual(w.table_tabs.currentIndex(),1)
        self.assertEqual(len(w.graph_result.axes.lines),1)
        self.assertEqual(w.graph_result.axes.get_xlabel(),"Wavelength (nm)")
        self.assertTrue(w.graph_result.toolbar.isVisible())

    def test_updates_keep_the_same_table_controls_and_plot_line(self):
        w = self.w
        w.scan_data_begin(0,0,w.global_scan_id,{"x_unit":"deg"})
        t = w.table_list[0]
        w.scan_data_update(0,w.global_scan_id,0,1.,2.)
        cell = t.item(0,2)
        line = w.graph_result.axes.lines[0]
        w.scan_data_update(0,w.global_scan_id,0,2.,3.)
        self.assertIs(t.item(0,2),cell)
        self.assertIs(w.graph_result.axes.lines[0],line)
        self.assertEqual(w.graph_result.axes.get_xlabel(),"Angle (deg)")
        self.assertEqual(t.item(0,3).text(),"2.0")


    def test_delete_targets_current_table_only(self):
        from unittest.mock import patch
        w = self.w
        with patch.object(w.table_result, "delDataCb") as result, patch.object(w.table_list[0], "delDataCb") as current:
            w.delete_data_cb()
            current.assert_called_once_with()
            result.assert_not_called()

    def test_delete_keeps_correct_rows_after_multiple_scans(self):
        from unittest.mock import patch
        t = self.w.table_list[0]
        for i in range(3):
            self.add_curve(i, 10+i)
        t.selectRow(1)
        from PyQt5.QtWidgets import QMessageBox
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            self.w.delete_data_cb()
        self.assertEqual(t.store.keys, [(0,0), (2,0)])
        self.assertEqual(t.rowCount(),2)
        self.assertNotIn((1,0), t.store.records)
        t.selectRow(1)
        self.assertEqual(list(self.w.graph_result.axes.lines[0].get_ydata()),[12,13])


    def test_only_selected_records_allow_saving_and_removal(self):
        w = self.w
        self.assertFalse(w.save_data_button.isEnabled())
        self.assertFalse(w.delete_data_button.isEnabled())
        self.add_curve(0, 13)
        w.table_list[0].selectRow(0)
        self.assertTrue(w.save_data_button.isEnabled())
        w.table_tabs.setCurrentIndex(0)
        self.assertFalse(w.save_data_button.isEnabled())
        w.table_tabs.setCurrentIndex(1)
        self.assertTrue(w.delete_data_button.isEnabled())
        w.clear_plots_button.click()
        self.assertFalse(w.delete_data_button.isEnabled())

    def test_comparison_uses_matching_metric_without_extra_lines(self):
        from unittest.mock import patch
        from utilities_qt.result_ui import ResultDialog
        from test_reports import fixture
        dlg = ResultDialog(self.r, *fixture(), lambda: None)
        rows = [tuple(row)+(10.,20.,15.,1.) for row in dlg.data]
        traces = []
        def inspect():
            dlg.load_uv()
            for index in (0,1,2):
                dlg.metric.setCurrentIndex(index)
                traces.append([line.get_label() for line in dlg.plot.axes.lines])
            dlg.accept()
        with patch("utilities_qt.result_ui.QFileDialog.getOpenFileName",return_value=("uv.csv","")), \
             patch("measurement.uv_compare.compare_csv",return_value=rows):
            QTimer.singleShot(0,inspect)
            dlg.exec()
        self.assertEqual(traces, [["AVE","UV AVE"],["S","UV S"],["P","UV P"]])

    def test_menus_and_uncluttered_idle_display(self):
        w = self.w
        self.assertEqual(w.actionImport_Config.text(),"导入配置")
        self.assertFalse(w.display.readout.isVisible())
        self.assertFalse(w.clear_plots_button.isVisible())
        self.assertTrue(w.display.empty_state.isVisible())
        self.add_curve(0, 33)
        self.assertFalse(w.display.empty_state.isVisible())
        self.assertTrue(w.graph_result.toolbar.isVisible())
        self.assertTrue(w.workspace.point_label.isVisible())


    def test_view_menu_and_measurement_keep_layout_in_sync(self):
        w = self.w
        w.actionShow_Main_Drive.trigger()
        self.assertFalse(w.main_drive_area.isVisible())
        w.main_drive_area_collap.click()
        self.assertTrue(w.actionShow_Main_Drive.isChecked())
        w.actionShow_Data_Table.trigger()
        self.assertFalse(w.frame_10.isVisible())
        self.prepare()
        self.assertTrue(w.frame_10.isVisible())
        self.assertFalse(w.actionShow_Data_Table.isEnabled())
        w.recipe.manual.click()
        self.assertFalse(w.frame_10.isVisible())
        w.actionShow_Data_Table.trigger()
        self.assertTrue(w.table_tabs.isVisible())

    def test_single_channel_shows_source_and_no_empty_tools(self):
        w = self.w
        self.assertTrue(w.enabled_detectors.isVisible())
        self.assertFalse(w.graph_result.toolbar.isVisible())
        self.assertFalse(w.display.readout.isVisible())
        self.prepare()
        self.assertIn("130", self.r.plan.item(0,3).text())
        self.assertIn("220", self.r.plan.item(0,3).text())
        self.assertFalse(w.graph_result.axes.lines)


class MultiDetector(WindowCase):
    def test_all_detectors_acquire_but_only_one_is_drawn(self):
        self.window.dmw.d_add.click()
        w = self.boot()
        self.assertEqual(len(w.table_list),2)
        self.assertEqual(len(w.findChildren(MplCanvas)),1)
        w.table_tabs.setCurrentIndex(0)
        for n in range(2):
            w.scan_data_begin(0,n,w.global_scan_id,{"x_unit":"nm"})
            w.scan_data_update(0,w.global_scan_id,n,130.,float(n+1))
        self.assertEqual(w.table_tabs.currentIndex(),1)
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[1.])
        w.table_tabs.setCurrentIndex(2)
        self.assertEqual(len(w.graph_result.axes.lines),1)
        self.assertEqual(list(w.graph_result.axes.lines[0].get_ydata()),[2.])
        w.scan_data_begin(1,0,w.global_scan_id+1,{"x_unit":"nm"})
        self.assertEqual(w.table_tabs.currentIndex(),1)
