"""Layout and interaction checks across the six approved workspace states."""
from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QFrame
from qt_fixture import WindowCase


class WorkspaceFrames(WindowCase):
    def setUp(self):
        from utilities_qt import theme
        theme.set_theme(False, persist=False)
        super().setUp()
        self.w = self.boot()
        self.ws = self.w.workspace
        self.r = self.w.recipe
        self.r.timer.stop()
        self.w.resize(1536, 960)
        self.app.processEvents()

    def test_readout_spacing_and_type_follow_the_scan_frame(self):
        from PyQt5.QtWidgets import QLabel
        values = sorted((label.mapTo(self.w, QPoint()).x(), label.font().pixelSize())
                        for label in self.ws.statistics.findChildren(QLabel)
                        if label.isVisible() and label.font().pixelSize() >= 20)
        self.assertEqual(len(values), 5)
        for (_, size), (x1, _), (x2, _) in zip(values, values, values[1:] + [(self.w.width(), 0)]):
            self.assertGreaterEqual(size, 20)
            self.assertGreater(x2 - x1, 100)
        self.assertGreater(self.w.start_set_spinbox.mapTo(self.w, QPoint()).y(), 350)

    def test_plan_header_positions_follow_design_column_widths(self):
        r = self.r
        r.run_mode.click()
        r.pick.setCurrentIndex(1)
        self.app.processEvents()
        header = r.plan.horizontalHeader()
        positions = [header.sectionViewportPosition(i) for i in range(8)]
        self.assertEqual(positions, sorted(positions))
        self.assertGreaterEqual(header.font().pixelSize(), 12)
        self.assertGreaterEqual(r.plan.font().pixelSize(), 13)

    def test_navigation_and_history_have_full_size_text(self):
        self.assertEqual([b.text() for b in self.ws.nav], ["测量工作台", "配方库", "历史与报告", "设备与校准"])
        self.ws.show_page(2)
        self.app.processEvents()
        grid = self.ws.extra[2].details
        self.assertGreaterEqual(grid.font().pixelSize(), 13)
        cols = [grid.columnViewportPosition(i) for i in range(7)]
        self.assertEqual(cols, sorted(cols))
        self.assertGreater(cols[-1], 600)

    def test_editor_and_device_detail_proportions(self):
        self.ws.show_page(1)
        self.app.processEvents()
        lib = self.ws.extra[1]
        with self.subTest(page="library"):
            self.assertLessEqual(lib.version.height(), 24)
            self.assertAlmostEqual(lib.save_button.width(), 112, delta=3)
        self.ws.show_page(3)
        self.app.processEvents()
        device = self.ws.extra[3]
        port = next(iter(device.ports.values()))
        with self.subTest(page="device"):
            self.assertGreater(port.mapTo(self.w, QPoint()).x(), 900)
            self.assertGreater(device.load_button.mapTo(self.w, QPoint()).y(), 250)

    def test_chart_gutters_and_tooltip_stay_readable(self):
        canvas = self.w.display.canvas
        canvas.pts = [(130., 62.), (131., 71.), (132., 64.)]
        self.app.processEvents()
        canvas.draw()
        canvas.spectrum.select(1)
        canvas.draw()
        ratio = canvas.figure.bbox.width / canvas.width()
        margin = (canvas.figure.bbox.width - canvas.axes.bbox.x1) / ratio
        self.assertAlmostEqual(margin, 42, delta=6)
        tip = canvas.spectrum.tooltip.get_bbox_patch().get_window_extent(canvas.get_renderer())
        self.assertGreaterEqual(tip.width / ratio, 124)
        self.assertGreaterEqual(tip.height / ratio, 61)
        self.assertLessEqual(tip.height / ratio, 72)
        # The two lines have separate contrast levels on the dark panel.
        pixels = canvas.grab().toImage()
        t = int((canvas.figure.bbox.height - tip.y1) / ratio * pixels.devicePixelRatio())
        l = int(tip.x0 / ratio * pixels.devicePixelRatio())
        right = int(tip.x1 / ratio * pixels.devicePixelRatio())
        height = int(tip.height / ratio * pixels.devicePixelRatio())
        def max_red(start, end):
            return max(pixels.pixelColor(x,y).red()
                       for y in range(t+start, t+end)
                       for x in range(l+8, right-8))
        self.assertLess(max_red(8, height//2-2), 230)
        self.assertGreater(max_red(height//2+2, height-8), 235)

    def test_chart_tools_return_to_measurement_without_losing_data(self):
        canvas = self.w.display.canvas
        data = [(130., 62.), (131., 71.), (132., 64.)]
        canvas.pts = data
        self.app.processEvents()
        tools = {a.toolTip(): a for a in canvas.toolbar.actions() if a.isVisible()}
        self.assertIn("定位读数", tools)
        self.assertIn("缩小", tools)
        tools["平移"].trigger()
        self.assertTrue(canvas.axes.get_navigate_mode())
        tools["定位读数"].trigger()
        self.assertFalse(canvas.axes.get_navigate_mode())
        span = lambda: abs(canvas.axes.get_xlim()[1] - canvas.axes.get_xlim()[0])
        original = span()
        tools["缩小"].trigger()
        self.assertGreater(span(), original)
        tools["还原视图"].trigger()
        self.assertAlmostEqual(span(), original)
        self.assertEqual(list(canvas.axes.lines[0].get_xdata()), [130., 131., 132.])

    def test_manual_tabs_start_with_data_and_keep_result_and_queue_accessible(self):
        tabs = self.w.table_tabs
        strip = self.ws.record_tabs
        self.assertEqual(strip.tabText(0), "探测器 1")
        self.assertEqual(strip.currentIndex(), 0)
        strip.setCurrentIndex(1)
        self.assertEqual(tabs.currentIndex(), 0)
        self.ws.open_queue()
        self.assertEqual(strip.currentIndex(), 2)
        strip.setCurrentIndex(0)
        self.assertEqual(tabs.currentIndex(), 1)
        self.r.run_mode.click()
        self.assertFalse(strip.isVisible())

    def test_manual_controls_follow_the_reference_baselines(self):
        ys = [f.mapTo(self.w, QPoint()).y() for f in (self.ws.axis, self.w.home_button,
                                                      self.w.start_set_spinbox, self.ws.auto)]
        self.assertEqual(ys, sorted(ys))
        self.assertGreater(ys[0], 150)
        self.ws.show_page(1)
        self.app.processEvents()
        page = self.ws.extra[1]
        self.assertEqual(page.status.width(), page.search.width())
        from PyQt5.QtWidgets import QStyle, QStyleOptionComboBox
        for box in (page.status, self.ws.pol, self.ws.band, self.ws.state_filter):
            style = QStyleOptionComboBox()
            box.initStyleOption(style)
            field = box.style().subControlRect(QStyle.CC_ComboBox, style, QStyle.SC_ComboBoxEditField, box)
            with self.subTest(combo=box.currentText()):
                self.assertGreaterEqual(field.width() + 8, box.fontMetrics().horizontalAdvance(box.currentText()))
        self.assertEqual(page.editor.angles.height(), page.editor.pols.height())
        self.assertGreater(page.editor.angles.mapTo(self.w, QPoint()).y(), 240)

    def test_manual_actions_use_the_designed_spacing(self):
        # Compare the ink on the actual button, not its style or layout properties.
        button = self.w.home_button
        surface = button.grab().toImage()
        scale = surface.width() / button.width()
        ink = [x for x in range(int(6*scale), int(surface.width()-6*scale))
               if any(surface.pixelColor(x,y).green() < 172
                      for y in range(int(7*scale), int(surface.height()-7*scale)))]
        self.assertTrue(ink)
        gaps = [(b-a-1)/scale for a,b in zip(ink, ink[1:])]
        self.assertGreaterEqual(max(gaps), 5)
        self.assertLessEqual(max(gaps), 10)

    def test_report_actions_and_tabs_follow_their_captions(self):
        self.ws.show_page(2)
        self.app.processEvents()
        page = self.ws.extra[2]
        for button, width in ((page.uv,107), (page.export,122), (page.archive,112)):
            with self.subTest(action=button.text()):
                self.assertGreaterEqual(button.sizeHint().width() if button.isHidden() else button.width(), width-3)
                self.assertAlmostEqual(button.width(), width, delta=3)
                self.assertGreaterEqual(button.width(), button.fontMetrics().horizontalAdvance(button.text())
                                        + button.iconSize().width() + 12)
        self.ws.show_page(3)
        self.app.processEvents()
        tabs = self.ws.extra[3].editor.tabs.tabBar()
        rect = tabs.tabRect(0)
        image = tabs.grab().toImage()
        scale = image.width()/tabs.width()
        bottom = int((rect.bottom()+1)*scale)-2
        line = [x for x in range(int(rect.x()*scale), int((rect.right()+1)*scale))
                if image.pixelColor(x,bottom).blue()-image.pixelColor(x,bottom).red() > 120]
        self.assertGreaterEqual(len(line)/scale, 64)

    def test_measurement_number_has_space_for_unit_and_precision(self):
        self.r.run_mode.click()
        self.r.pick.setCurrentIndex(1)
        self.r.sample.setText("VUV-1215-03")
        self.r.operator.setText("QA")
        self.r.sizebox.setText("2 inch")
        self.r.start.click()
        self.r.confirm.click()
        self.await_render(self.r, lambda: bool(self.r.plot.pts))
        self.app.processEvents()
        self.assertGreaterEqual(self.ws.sample.width(), self.ws.sample.fontMetrics().horizontalAdvance(self.ws.sample.text()))
        self.assertGreaterEqual(self.ws.stats[0].fontMetrics().horizontalAdvance("350.000"), 72)
        self.w.master_stop_button.click()

    def test_down_arrow_is_visible_against_the_input(self):
        self.r.run_mode.click()
        self.r.pick.setCurrentIndex(1)
        self.app.processEvents()
        combo = self.r.pick
        surface = combo.grab().toImage()
        scale = surface.width() / combo.width()
        center = surface.height() // 2
        ink = [x for x in range(int(surface.width()-28*scale), int(surface.width()-5*scale))
               if any(surface.pixelColor(x,y).green() < 185
                      for y in range(center-int(6*scale), center+int(6*scale)))]
        self.assertGreaterEqual(len(ink)/scale, 6)

    def test_report_filter_fits_the_selected_angle(self):
        self.ws.show_page(2)
        self.app.processEvents()
        pick = self.ws.extra[2].pick
        pick.clear()
        pick.addItems(["15°", "15° · 复测 3"])
        self.app.processEvents()
        self.assertAlmostEqual(pick.width(), 68, delta=2)
        pick.setCurrentIndex(1)
        self.app.processEvents()
        self.assertGreaterEqual(pick.width(), pick.fontMetrics().horizontalAdvance(pick.currentText()) + 30)

    def test_history_status_follows_the_sidebar_when_resized(self):
        from PyQt5.QtWidgets import QLabel
        self.ws.show_page(2)
        self.app.processEvents()
        page = self.ws.extra[2]
        from unittest.mock import patch
        fields = ["2026-12-15 12:00", "VUV-1215-03", "VUV 示范", "模拟采集", "待复核", "18", "VUV"]
        page.matches = [(str(i), fields, "") for i in range(8)]
        with patch.object(page, "select_record"):
            page.show_list(0)
        self.app.processEvents()
        self.w.resize(1280, 720)
        self.app.processEvents()
        self.app.processEvents()
        cell = page.records.itemWidget(page.records.item(0))
        status = next(widget for widget in cell.findChildren(QLabel) if widget.text() == "待复核")
        right = status.mapTo(page.records.viewport(), status.rect().topRight()).x()
        self.assertLessEqual(right, page.records.viewport().width() - 16)
        self.assertGreaterEqual(status.width(), status.fontMetrics().horizontalAdvance(status.text()))

    def test_panels_remain_registered_when_changing_pages(self):
        wb_box = None
        subpage_box = None
        for i in (0, 1, 2, 3, 0):
            self.ws.show_page(i)
            self.app.processEvents()
            page = self.ws.extra.get(i, self.ws)
            side = page.left if i == 1 else page.sidebar
            with self.subTest(page=i):
                self.assertTrue(side.isVisible())
                pos = side.mapTo(self.w, QPoint())
                box = (pos.x(), pos.y(), side.width(), side.height())
                if i == 0:
                    self.assertAlmostEqual(pos.x(), 1152, delta=2)
                    self.assertAlmostEqual(side.width(), 356, delta=2)
                    if wb_box is None:
                        wb_box = box
                    else:
                        for actual, expected in zip(box, wb_box):
                            self.assertAlmostEqual(actual, expected, delta=2)
                else:
                    self.assertAlmostEqual(pos.x(), 28, delta=2)
                    self.assertAlmostEqual(side.width(), 334, delta=2)
                    if subpage_box is None:
                        subpage_box = box
                    else:
                        for actual, expected in zip(box, subpage_box):
                            self.assertAlmostEqual(actual, expected, delta=2)

    def test_chart_and_actions_are_not_squeezed_by_hidden_controls(self):
        self.assertGreaterEqual(self.w.begin_scan_button.height(), 36)
        self.assertGreaterEqual(self.w.start_set_spinbox.height(), 34)
        stats = self.w.findChild(QFrame, "statistics")
        self.assertGreaterEqual(stats.height(), 78)
        self.assertLessEqual(stats.height(), 106)
        self.assertGreater(self.ws.area.records.mapTo(self.w, QPoint()).y(), 540)
        self.w.resize(1280, 720)
        self.app.processEvents()
        for action in (self.w.begin_scan_button, self.w.master_stop_button):
            self.assertTrue(action.visibleRegion().boundingRect().contains(action.rect()))

    def test_plan_and_acquisition_keep_the_same_split_and_show_active_step(self):
        r = self.r
        r.run_mode.click()
        r.sample.setText("FRAME-01")
        r.operator.setText("QA")
        r.sizebox.setText("2 inch")
        r.pick.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(r.plan.rowCount(), 18)
        self.assertEqual(r.plan.verticalScrollMode(), r.plan.ScrollPerPixel)
        self.assertGreaterEqual(r.plan.rowHeight(0), 38)
        self.assertEqual(r.plan.item(0, 2).text(), "S")
        self.assertEqual(r.plan.item(9, 2).text(), "P")
        pol_rect = r.plan.visualItemRect(r.plan.item(0, 2))
        pol_img = r.plan.viewport().grab(pol_rect).toImage()
        pol_ink = sum(pol_img.pixelColor(x, y).red() < 120 for y in range(pol_img.height())
                      for x in range(pol_img.width()))
        self.assertGreater(pol_ink, 6)
        self.assertTrue(r.plan.viewport().rect().contains(r.plan.visualItemRect(r.plan.item(13, 2))))
        r.plan.scrollToBottom()
        self.app.processEvents()
        self.assertTrue(r.plan.viewport().rect().contains(r.plan.visualItemRect(r.plan.item(17, 2))))
        r.plan.scrollToTop()
        self.app.processEvents()
        r.start.click()
        r.confirm.click()
        self.await_render(r, lambda: bool(r.plot.pts))
        self.assertTrue(r.steps.isVisible())
        self.assertEqual(self.ws.recipe_stack.currentWidget().verticalScrollBar().maximum(), 0)
        self.assertGreaterEqual(r.notice.contentsRect().height(), r.notice.fontMetrics().height())
        self.assertEqual(r.steps.currentRow(), r.session.run["cursor"])
        self.assertGreaterEqual(r.steps.rowHeight(0), 38)
        self.assertEqual(r.steps.item(r.steps.currentRow(), 7).text(), "采集中")
        status_rect = r.steps.visualItemRect(r.steps.item(r.steps.currentRow(), 7))
        status_cell = r.steps.viewport().grab(status_rect).toImage()
        sample = status_cell.pixelColor(24, status_rect.height() // 2)
        self.assertGreater(sample.blue(), sample.red())
        self.assertEqual(self.ws.plan_count.text(), "18")
        pill = self.ws.setup_plan_pill
        self.assertIn("18", pill.text())
        image = pill.grab().toImage()
        ink = sum(image.pixelColor(x, y).red() < 155 for y in range(image.height())
                  for x in range(image.width()))
        self.assertGreater(ink, 12, "the scan count must be readable inside its badge")
        self.assertEqual(self.ws.area.stop.text(), "停止")
        self.assertTrue(self.ws.area.stop.isEnabled())
        self.w.master_stop_button.click()

    def test_plot_and_records_match_card_edges(self):
        stats = self.ws.statistics
        pos = lambda widget: widget.mapTo(self.w, QPoint()).y()
        self.assertLess(pos(stats), pos(self.w.display.canvas))
        self.assertGreater(pos(self.w.table_tabs), pos(self.w.display.canvas) + 200)
        self.assertFalse(self.w.save_data_button.icon().isNull())
        self.assertFalse(self.w.delete_data_button.icon().isNull())
        self.assertTrue(self.w.display.canvas.toolbar.actions())
        for button in (self.w.save_data_button, self.w.delete_data_button):
            self.assertGreater(pos(button), pos(self.w.display.canvas))

    def test_history_detail_and_editor_have_room_for_reference_rows(self):
        self.ws.show_page(1)
        self.app.processEvents()
        lib = self.ws.extra[1]
        self.assertGreaterEqual(lib.list.item(0).sizeHint().height(), 84)
        self.assertGreaterEqual(lib.editor.bands.height(), 210)
        self.ws.show_page(2)
        self.app.processEvents()
        page = self.ws.extra[2]
        self.assertGreaterEqual(page.details.verticalHeader().defaultSectionSize(), 44)
        self.assertAlmostEqual(page.tabs.mapTo(self.w, QPoint()).y(), 573, delta=4)
        self.ws.show_page(3)
        self.app.processEvents()
        device = self.ws.extra[3]
        self.assertGreaterEqual(device.ports[next(iter(device.ports))].height(), 38)
        self.assertTrue(device.calibrate_button.isVisible())
        self.assertFalse(device.editor.tabs.widget(0).verticalScrollBar().isVisible())

    def test_returning_from_history_preserves_plot_header_order_and_theme_keeps_cursor(self):
        from utilities_qt import theme
        canvas = self.w.display.canvas
        canvas.pts = [(130., 12.), (160.8, 45.), (220., 18.)]
        canvas.spectrum.select(1)
        self.app.processEvents()
        theme.set_theme(True)
        self.addCleanup(theme.set_theme, False)
        self.app.processEvents()
        self.assertEqual(canvas.spectrum.selected, 1)
        self.assertTrue(canvas.spectrum.tooltip.get_visible())
        self.ws.show_page(2)
        self.app.processEvents()
        self.assertIn("归档", self.ws.page_context.text())
        self.ws.show_page(0)
        self.app.processEvents()
        lay = self.w.display.plot_layout
        header_idx = next(i for i in range(lay.count()) if lay.itemAt(i).layout() is self.w.display.header)
        canvas_idx = lay.indexOf(canvas)
        self.assertEqual(canvas_idx, header_idx + 1)
        self.assertLess(self.w.display.title.mapTo(self.w, QPoint()).y(), canvas.mapTo(self.w, QPoint()).y())
