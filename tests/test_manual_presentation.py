"""The manual workbench presents real measurements in the approved layout."""
from unittest.mock import patch
from PyQt5.QtGui import QPalette
from qt_fixture import WindowCase


class ManualPresentation(WindowCase):
    def setUp(self):
        super().setUp()
        self.w = self.boot()
        self.w.resize(1440, 900)
        self.app.processEvents()

    def test_scan_inputs_hide_redundant_zeroes_without_losing_precision(self):
        field = self.w.start_set_spinbox
        field.setValue(130)
        self.assertEqual(field.text(), "130.000 nm")
        field.setValue(130.123456)
        self.assertEqual(field.value(), 130.123456)
        self.assertEqual(field.text(), "130.123456 nm")

    def test_complete_scan_keeps_completion_status_until_next_scan(self):
        w = self.w
        with patch('drivers.mp_789a_4.MP_789A_4.WR_DLY', 0):
            w.autosave_data_bool = False
            w.scan.hold_seconds = 0
            w.start_set_spinbox.setValue(1)
            w.end_set_spinbox.setValue(3)
            w.step_set_spinbox.setValue(1)
            w.begin_scan_button.click()
            self.wait_for(lambda: not w.scanRunning)
        w.workspace.update_values()
        self.assertEqual(w.progressbar.value(), 100)
        # Motion feedback can arrive after the worker has committed the last point.
        if w.moving:
            self.assertFalse(w.begin_scan_button.isEnabled())
        self.wait_for(lambda: not w.manual_busy(), seconds=10)
        self.assertEqual(w.progressbar.value(), 100)
        self.assertEqual(w.workspace.progress_heading.text(), "上次扫描已完成")
        self.assertTrue(w.begin_scan_button.isEnabled())
        self.assertEqual(w.begin_scan_button.palette().color(QPalette.Button).name(), '#1d62ed')

    def test_next_scan_clears_previous_completion(self):
        w = self.w
        w.progressbar.setProperty("manualComplete", True)
        w.workspace.update_values()
        w.scan_data_begin(1, 0, 0, {"x_unit":"nm"})
        w.workspace.update_values()
        self.assertEqual(w.workspace.progress_heading.text(), "扫描进度")
        self.assertEqual(w.progressbar.value(), 0)

    def test_success_does_not_relabel_a_different_record_as_the_last_scan(self):
        w = self.w
        with patch('drivers.mp_789a_4.MP_789A_4.WR_DLY', 0):
            w.autosave_data_bool = False
            w.scan.hold_seconds = 0
            w.start_set_spinbox.setValue(1)
            w.end_set_spinbox.setValue(3)
            w.step_set_spinbox.setValue(1)
            w.begin_scan_button.click()
            self.wait_for(lambda: not w.scanRunning)
        w.table_list[0].insertData(0, 1, [4., 5.], [10., 20.], {"x_unit":"nm"}, btn_disabled=False)
        w.workspace.update_values()
        self.assertEqual(w.workspace.finished_count.text(), "3 / 3 点")

    def test_table_formats_positions_but_exports_original_measurements(self):
        table = self.w.table_list[0]
        xs = [129.999996, 130.999991]
        table.insertData(0, 0, xs, [1., 2.], {'x_unit': 'nm'}, btn_disabled=False)
        self.assertEqual(table.item(0, 2).text(), '130.000')
        self.assertEqual(table.item(0, 4).text(), '1.000')
        data, _ = table.save_data_auto(0, 0)
        self.assertEqual(list(data['x']), xs)
        table.mark_saved((0, 0))
        self.assertEqual(table.item(0, 7).foreground().color().name(), '#008970')

    def test_live_chart_does_not_include_the_gradient_image_as_measurement(self):
        canvas = self.w.display.canvas
        canvas.update_plots([([130., 131.], [4., 5.], '扫描 1', (0, 0))])
        canvas.update_plots([([130., 131., 132.], [4., 5., 6.], '扫描 1', (0, 0))])
        canvas.draw()
        self.assertGreater(canvas.axes.get_xlim()[0], 129)
        self.assertLess(canvas.axes.get_xlim()[1], 133)
        self.assertEqual(list(canvas.axes.lines[0].get_xdata()), [130., 131., 132.])

    def test_small_chart_keeps_cursor_inside_canvas(self):
        canvas = self.w.display.canvas
        canvas.pts = [(0., 0.), (1., .58), (2., 1.)]
        canvas.resize(820, 182)
        canvas.draw()
        canvas.spectrum.select(1)
        canvas.draw()
        tooltip = canvas.spectrum.tooltip
        bounds = tooltip.get_bbox_patch().get_window_extent(canvas.get_renderer())
        self.assertLessEqual(bounds.y1, canvas.figure.bbox.y1)
        self.assertGreaterEqual(bounds.y0, 0)

    def test_axis_captions_use_the_available_chinese_font(self):
        canvas = self.w.display.canvas
        canvas.xlabel = "Wavelength (nm)"
        canvas.pts = [(130., 4.), (131., 5.)]
        canvas.draw()
        self.assertIn('波长 (nm)', [text.get_text() for text in canvas.axes.texts])
        self.assertIn('光电流 (pA)', [text.get_text() for text in canvas.axes.texts])

    def test_manual_controls_fit_at_design_size(self):
        self.assertFalse(self.w.scrollArea_2.verticalScrollBar().isVisible())
        self.assertEqual(self.w.scrollArea_2.verticalScrollBar().maximum(), 0)
        self.assertEqual(self.w.scrollArea_2.horizontalScrollBar().maximum(), 0)
