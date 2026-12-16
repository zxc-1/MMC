"""Layout and interaction checks across the six approved workspace states."""
from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QFrame
from qt_fixture import WindowCase


class WorkspaceFrames(WindowCase):
    def setUp(self):
        super().setUp()
        self.w = self.boot()
        self.ws = self.w.workspace
        self.r = self.w.recipe
        self.r.timer.stop()
        self.w.resize(1536, 960)
        self.app.processEvents()

    def test_panels_remain_registered_when_changing_pages(self):
        for i in (0, 1, 2, 3, 0):
            self.ws.show_page(i)
            self.app.processEvents()
            page = self.ws.extra.get(i, self.ws)
            side = page.left if i == 1 else page.sidebar
            with self.subTest(page=i):
                self.assertTrue(side.isVisible())
                pos = side.mapTo(self.w, QPoint())
                for actual, expected in zip((pos.x(), pos.y(), side.width(), side.height()),
                                            (20, 84, 414, 820)):
                    self.assertAlmostEqual(actual, expected, delta=2)

    def test_chart_and_actions_are_not_squeezed_by_hidden_controls(self):
        self.assertGreaterEqual(self.w.begin_scan_button.height(), 44)
        self.assertGreaterEqual(self.w.start_set_spinbox.height(), 38)
        stats = self.w.findChild(QFrame, "statistics")
        self.assertGreaterEqual(stats.height(), 94)
        self.assertLessEqual(stats.height(), 104)
        self.assertAlmostEqual(self.ws.area.records.mapTo(self.w, QPoint()).y(), 610, delta=3)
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
        self.assertEqual(r.plan.verticalScrollBar().maximum(), 0)
        self.assertGreaterEqual(r.plan.rowHeight(0), 38)
        self.assertEqual(r.plan.item(0, 2).text(), "S")
        self.assertEqual(r.plan.item(9, 2).text(), "P")
        badge = r.plan.visualItemRect(r.plan.item(0, 2))
        cell = r.plan.viewport().grab(badge).toImage()
        sample = cell.pixelColor(badge.width() // 2 - 8, badge.height() // 2)
        self.assertGreater(sample.blue(), sample.red())
        self.assertTrue(r.plan.viewport().rect().contains(r.plan.visualItemRect(r.plan.item(17, 2))))
        r.start.click()
        r.confirm.click()
        self.await_render(r, lambda: bool(r.plot.pts))
        self.assertTrue(r.steps.isVisible())
        self.assertEqual(r.steps.currentRow(), r.session.run["cursor"])
        self.assertGreaterEqual(r.steps.rowHeight(0), 38)
        self.assertEqual(r.steps.item(r.steps.currentRow(), 7).text(), "采集中")
        self.assertEqual(self.ws.area.stop.text(), "停止")
        self.assertTrue(self.ws.area.stop.isEnabled())
        self.w.master_stop_button.click()

    def test_plot_and_records_match_card_edges(self):
        stats = self.ws.statistics
        pos = lambda widget: widget.mapTo(self.w, QPoint()).y()
        self.assertAlmostEqual(pos(stats) + stats.height(), 594, delta=2)
        self.assertAlmostEqual(pos(self.w.table_tabs), 611, delta=2)
        self.assertFalse(self.w.save_data_button.icon().isNull())
        self.assertFalse(self.w.delete_data_button.icon().isNull())
        self.assertTrue(self.w.display.canvas.toolbar.actions())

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
