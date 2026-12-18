from qt_fixture import WindowCase
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest


class Workbench(WindowCase):
    def setUp(self):
        super().setUp()
        self.w = self.boot()
        self.r = self.w.recipe
        self.r.timer.stop()
        self.w.resize(1366,768)
        self.app.processEvents()

    def prepare(self):
        r = self.r
        r.run_mode.click()
        r.sample.setText("REF-03")
        r.sizebox.setText("2 inch")
        r.operator.setText("QA")
        r.pick.setCurrentIndex(1)

    def test_one_calibration_action_only_reports_success_once(self):
        from unittest.mock import patch
        self.w.workspace.show_page(3)
        page = self.w.workspace.extra[3]
        with patch("PyQt5.QtWidgets.QMessageBox.information") as info, patch(
                "PyQt5.QtWidgets.QMessageBox.question",side_effect=AssertionError("extra confirmation")):
            page.calibrate_button.click()
            self.wait_for(lambda:info.called)
            self.assertEqual(info.call_count,1)
            self.assertEqual(info.call_args.args[2],"校准完成")
            self.assertEqual(page.wave.points[page.wave.canvas.spectrum.selected][0],160.8)
            self.assertFalse(self.w.operations.busy)
            self.assertIsNone(self.w.station.bench)
            self.assertIn("模拟",page.wave_status.text())

    def test_record_simulation_displays_angles_from_the_selected_scan(self):
        from measurement.record_recipe import read_recipe
        from test_record_recipe import SOURCE
        r = self.r
        self.prepare()
        i = r.lib.draft(read_recipe(SOURCE))
        r.reload()
        r.recipes.selectRow(i)
        r.trial()
        r.start.click()
        for x,y in [(0,180), (24,48), (24,66)]:
            if r.session.state == "confirm":
                r.switch_dialog.confirm.click()
            # Observe the first available batch before a short scan advances.
            if not r.session.points:
                r.session.tick(1)
            self.assertEqual(r.session.state, "scanning")
            r.refresh()
            self.assertEqual([v.text() for v in self.w.workspace.stats[2:4]], [str(x), str(y)])
            r.session.tick(1500)
            r.refresh()
        self.w.master_stop_button.click()

    def test_switch_shows_only_actionable_items(self):
        self.prepare()
        r = self.r
        r.start.click()
        d = r.switch_dialog
        self.assertEqual(len(d.changed), 3)
        d.confirm.click()
        r.session.tick(1000)
        r.refresh()
        self.assertEqual(d.changed, ["placement"])
        self.assertIn("样品", d.banner.text())
        self.assertFalse(d.cells["filter"][3].isVisible())
        self.assertFalse(d.cells["pol"][3].isVisible())
        self.assertTrue(d.cells["placement"][3].isVisible())
        d.stop.click()

    def test_switches_wait_for_operator(self):
        self.prepare()
        r = self.r
        r.start.click()
        for i in range(18):
            d = r.switch_dialog
            if r.session.row["role"] == "B":
                self.assertEqual(r.session.state, "scanning")
                self.assertFalse(d.isVisible())
                self.assertIn("自动", r.notice.text())
                r.session.tick(1000)
                r.refresh()
                continue
            self.assertTrue(d.isVisible())
            self.assertTrue(d.isModal())
            if i == 0:
                self.assertEqual(set(d.changed), {"pol","filter","placement"})
            if i == 1:
                self.assertIn("placement",d.changed)
            if i == 3:
                self.assertIn("filter",d.changed)
            if i == 9:
                self.assertIn("pol",d.changed)
            r.tick()
            self.assertEqual(len(r.session.run["attempts"]),i)
            if i == 1:
                QTest.keyClick(d,Qt.Key_Escape)
                r.tick()
                self.assertFalse(d.isVisible())
                self.assertEqual(r.session.state,"confirm")
                self.assertEqual(len(r.session.run["attempts"]),i)
                r.check_switch.click()
                self.assertTrue(d.isVisible())
            r.confirm.click()
            self.assertFalse(d.isVisible())
            self.assertEqual(r.session.state,"scanning")
            r.session.tick(1000)
            r.refresh()
        self.assertEqual(r.session.state,"review")
        self.assertFalse(r.switch_dialog.isVisible())

    def test_background_with_filter_change_only_highlights_filter(self):
        self.prepare()
        r=self.r
        idx=r.pick.currentData()
        r.lib.items[idx]["recipe"]["order"]=["angle","pol","role","band"]
        r.preview()
        r.start.click()
        for _ in range(6):
            r.confirm.click()
            r.session.tick(1000)
            r.refresh()
        self.assertEqual(r.session.row["role"],"B")
        self.assertTrue(r.switch_dialog.isVisible())
        self.assertEqual(r.switch_dialog.changed,["filter"])
        self.assertNotIn("光路",r.session.prompt)
        self.assertIn("背景光",r.switch_dialog.detail.text())
        self.assertIn("样品",r.switch_dialog.cells["placement"][3].text())
        self.w.master_stop_button.click()

    def test_cannot_confirm_after_dismissal_or_stop(self):
        self.prepare()
        r = self.r
        r.start.click()
        d = r.switch_dialog
        QTest.keyClick(d,Qt.Key_Return)
        self.assertEqual(r.session.state,"confirm")
        d.close()
        r.confirm.click()
        self.assertEqual(r.session.state,"confirm")
        r.check_switch.click()
        d.stop.click()
        self.assertEqual(r.session.state,"stopped")
        self.assertFalse(r.session.run["attempts"])
        self.assertFalse(d.isVisible())

    def test_pause_and_resume_requires_a_fresh_check(self):
        from unittest.mock import patch
        self.prepare()
        r = self.r
        r.start.click()
        r.switch_dialog.later.click()
        r.pause.click()
        self.assertEqual(r.session.state,"paused")
        with patch("utilities_qt.recipe_ui.ask",return_value=True):
            r.check_switch.click()
        self.assertTrue(r.switch_dialog.isVisible())
        self.assertEqual(len(r.switch_dialog.changed),3)
        r.switch_dialog.later.click()
        r.tick()
        self.assertFalse(r.session.run["attempts"])
        self.w.master_stop_button.click()

    def test_manual_queue_and_plot_switches_preserve_inputs(self):
        w=self.w
        ws=w.workspace
        ws.queue_link.click()
        self.assertTrue(w.begin_queue_button.isVisible())
        w.scan_data_begin(0,0,0,{"x_unit":"nm"})
        w.scan_data_update(0,0,0,131.,1.258)
        self.assertEqual(w.table_tabs.currentIndex(),1)
        self.assertEqual(len(w.graph_result.axes.lines),1)
        self.assertEqual(ws.stats[1].text(),"1.258")
        self.assertEqual(ws.units[1].text(),"pA")

    def test_original_axis_mapping_remains_accessible_while_idle(self):
        ws = self.w.workspace
        self.assertTrue(ws.axis_config.isAncestorOf(self.w.sample_rot_axis))
        self.assertTrue(ws.axis_config.isAncestorOf(self.w.detector_axis))
        self.assertTrue(ws.axis_action.isEnabled())
        self.prepare()
        self.r.start.click()
        self.assertFalse(ws.axis_action.isEnabled())
        self.assertIn("入射光",self.r.switch_dialog.cells["placement"][3].text())
        self.r.switch_dialog.stop.click()

    def test_closed_confirmation_stays_pending_on_refresh(self):
        self.prepare()
        r=self.r
        r.start.click()
        r.switch_dialog.close()
        r.refresh()
        self.assertFalse(r.switch_dialog.isVisible())
        self.assertEqual(r.session.state, "confirm")
        self.assertFalse(r.session.run["attempts"])
        r.check_switch.click()
        self.assertTrue(r.switch_dialog.isVisible())
        r.confirm.click()
        r.confirm.click()
        self.assertEqual(len(r.session.run["attempts"]),1)
        self.w.master_stop_button.click()

    def test_designer_controls_follow_six_designs(self):
        from PyQt5.QtCore import QPoint
        w,r=self.w,self.r
        self.assertEqual([b.text() for b in w.workspace.nav],["测量工作台","配方库","历史与报告","设备与校准"])
        self.assertTrue(w.workspace.sidebar.isAncestorOf(w.begin_scan_button))
        self.assertGreater(w.workspace.sidebar.mapTo(w, QPoint()).x(),
                           w.table_tabs.mapTo(w, w.table_tabs.rect().topLeft()).x() + 500)
        self.prepare()
        self.assertFalse(w.graph_result.isVisible())
        self.assertTrue(r.plan.isVisible())
        self.assertEqual(r.plan.rowCount(),18)
        self.assertGreater(r.plan.height(),420)
        r.start.click()
        r.confirm.click()
        self.await_render(r, lambda: bool(r.plot.pts))
        self.app.processEvents()
        self.assertTrue(w.graph_result.isVisible())
        self.assertTrue(r.steps.isVisible())
        self.assertEqual(r.steps.item(0,6).text(),"12 / 91")
        self.assertIn("12",w.workspace.point_label.text())
        self.assertNotIn("<",w.workspace.point_label.text())
        self.assertFalse(r.readout.isVisible())
        self.assertTrue(w.master_stop_button.isVisible())
        w.master_stop_button.click()

    def test_table_reports_known_count_and_storage(self):
        t = self.w.table_list[0]
        t.insertData(0,0,[1.,2.],[20.,21.],{},btn_disabled=False)
        self.assertEqual(t.columnCount(),8)
        self.assertEqual(t.item(0,5).text(),"2")
        self.assertIn("未保存",t.item(0,7).text())

    def test_navigation_returns_same_plot_after_review(self):
        self.prepare()
        r,ws=self.r,self.w.workspace
        r.start.click()
        for _ in range(18):
            r.confirm.click()
            r.session.tick(1500)
            r.refresh()
        r.steps.selectRow(2)
        self.wait_for(lambda:not self.w.manual_busy(),10)
        r.show_report.click()
        self.assertEqual(ws.active,2)
        self.assertEqual(len(r.plot.axes.lines),1)
        ws.nav[0].click()
        self.assertEqual(ws.active,0)
        self.assertEqual(r.steps.currentRow(),2)
        self.assertEqual(r.plot.pts,r.session.series()[2])

    def test_entering_report_refreshes_navigation_after_idle_transition(self):
        self.prepare()
        w, r, ws = self.w, self.r, self.w.workspace
        r.start.click()
        for _ in range(18):
            if r.session.state == "confirm":
                r.confirm.click()
            r.session.tick(1500)
            r.refresh()
        w.moving = True
        ws.status()
        self.assertFalse(ws.nav[0].isEnabled())
        w.moving = False
        r.show_report.click()
        self.assertEqual(ws.active, 2)
        ws.nav[0].click()
        self.assertEqual(ws.active, 0)
