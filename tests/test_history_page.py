"""Offscreen checks against the real Run store and the original chart."""
from importlib.util import find_spec
from unittest.mock import patch

from qt_fixture import WindowCase
from measurement.method import load
from utilities_qt.plot import MplCanvas


class HistoryTests(WindowCase):
    def setUp(self):
        super().setUp()
        self.assertIsNotNone(find_spec("utilities_qt.history_page"),
                             "原窗口缺少历史与报告页")
        from utilities_qt.history_page import HistoryPage
        self.w = self.boot()
        self.r = self.w.recipe
        self.r.timer.stop()
        self.page = self.w.findChild(HistoryPage) or HistoryPage(self.r)
        self.addCleanup(self.page.leave)

    def complete(self):
        r = self.r
        r.view.recipe_action.setChecked(True)
        r.sample.setText("VUV-1215-03")
        r.sizebox.setText("2 inch")
        r.batch.setText("B-261215")
        r.operator.setText("陈工")
        r.pick.setCurrentIndex(1)
        r.launch()
        for _ in range(18):
            if r.session.state == "confirm":
                r.session.confirm()
            r.session.tick(500)
        r.refresh()
        r.steps.selectRow(1)
        self.assertEqual(r.session.state, "review")


    def test_history_export_runs_outside_ui_and_preserves_selection(self):
        import threading
        from measurement import reporting
        self.complete()
        p = self.page
        p.enter()
        original = p.path
        ui_thread = threading.get_ident()
        started, release = threading.Event(), threading.Event()
        workers = []
        export = reporting.export_run

        def delayed(*args, **kwargs):
            workers.append(threading.get_ident())
            started.set()
            if workers[-1] != ui_thread:
                release.wait(5)
            return export(*args, **kwargs)

        with patch.object(reporting, 'export_run', delayed):
            try:
                p.export.click()
                self.wait_for(started.is_set)
                self.assertNotEqual(workers, [ui_thread])
                self.assertFalse(p.export.isEnabled())
                self.assertFalse(p.archive.isEnabled())
                p.search.setText('no-match')
                self.assertIsNone(p.path)
            finally:
                release.set()
            self.wait_for(lambda: bool(load(original)['reports']))
            self.assertIsNone(p.path)
            self.assertEqual(len(workers), 1)

    def test_boundary_review_available_on_history_page(self):
        self.complete()
        self.page.enter()
        self.assertIn("220 nm 交界", self.page.valid.toolTip())
        self.assertIn("300 nm 交界", self.page.valid.toolTip())

    def test_station_footer_distinguishes_simulation(self):
        ws = self.w.workspace
        ws.status()
        self.assertIn("三轴", ws.machine.text())
        self.assertIn("模拟", ws.machine.text())
        self.assertIn("校准", ws.machine.text())


    def test_failed_export_releases_actions_and_allows_retry(self):
        self.complete()
        page = self.page
        page.enter()
        with patch("measurement.reporting.export_run", side_effect=OSError("disk full")), \
                patch("PyQt5.QtWidgets.QMessageBox.warning") as warning:
            page.export.click()
            self.wait_for(lambda: warning.called)
            self.assertIn("disk full", str(warning.call_args))
            self.assertEqual(load(page.path)["reports"], [])
            self.assertTrue(page.export.isEnabled())
            self.assertTrue(page.archive.isEnabled())
        page.export.click()
        self.wait_for(lambda: page.reports.rowCount() == 1)

    def test_export_from_result_dialog_keeps_window_alive_until_finished(self):
        from utilities_qt.result_ui import ResultDialog
        self.complete()
        session = self.r.session
        dialog = ResultDialog(self.r, session.run, session.series(), self.r.export)
        dialog.save()
        self.assertFalse(dialog.folder.isVisibleTo(dialog))
        self.wait_for(lambda: not dialog.folder.isHidden())
        self.assertTrue(dialog.saved.exists())
        dialog.close()

    def test_one_shared_chart_and_explicit_overlay(self):
        self.complete()
        page = self.page
        chart = self.w.graph_result
        initial = chart.pts
        page.enter()
        self.assertEqual(page.findChildren(MplCanvas), [chart])
        self.assertEqual(page.details.rowCount(), 223)
        self.assertEqual(page.raw.rowCount(), 18)
        self.assertEqual([l.get_label() for l in chart.axes.lines], ["AVE"])
        page.metrics[3].click()
        self.assertEqual(len(chart.axes.lines), 3)
        page.metrics[1].click()
        self.assertEqual([l.get_label() for l in chart.axes.lines], ["S"])
        page.tabs.setCurrentIndex(1)
        page.raw.selectRow(1)
        self.assertEqual(chart.pts, initial)
        page.leave()
        self.assertFalse(self.w.display.reviewing)
        self.assertEqual(self.r.steps.currentRow(), 1)
        self.assertEqual(chart.pts, initial)

    def test_current_run_exports_and_archives_without_a_second_session(self):
        self.complete()
        p = self.page
        p.enter()
        self.assertIs(p.session, self.r.session)
        path = p.path
        p.export.click()
        self.wait_for(lambda: p.reports.rowCount() == 1)
        self.assertEqual(len(load(path)["reports"]), 1)
        with patch("utilities_qt.history_page.ask", return_value=True):
            p.archive.click()
        self.assertIsNone(self.r.session)
        self.assertEqual(load(path)["state"], "archived")
        self.assertTrue(p.archive.isHidden() or not p.archive.isEnabled())
        self.assertFalse(p.retest.isEnabled())
        self.assertEqual(p.path, path)
        self.assertEqual(len(self.w.graph_result.axes.lines), 1)

    def test_search_by_batch_and_no_stale_graph_or_actions(self):
        self.complete()
        p = self.page
        p.enter()
        p.search.setText("missing")
        self.assertIsNone(p.path)
        self.assertEqual(len(self.w.graph_result.axes.lines), 0)
        self.assertFalse(p.export.isEnabled())
        p.search.setText("B-261215")
        self.assertEqual(p.title.text(), "VUV-1215-03")
        self.assertEqual(len(self.w.graph_result.axes.lines), 1)

    def test_readonly_import_uses_the_same_table_and_chart(self):
        from test_reports import fixture
        from measurement.reporting import export_run
        folder = export_run(self.root/"old", *fixture(), workbook=True).parent
        paths = [str(f) for f in folder.glob("*.txt")]
        p = self.page
        p.enter()
        with patch("PyQt5.QtWidgets.QFileDialog.getOpenFileNames", return_value=(paths, "")), \
             patch("PyQt5.QtWidgets.QFileDialog.getExistingDirectory", return_value=str(folder)):
            p.import_button.click()
        self.assertEqual(p.path.name, "import.json")
        self.assertIsNone(self.r.session)
        self.assertFalse(p.retest.isEnabled())
        self.assertEqual(len(self.w.graph_result.axes.lines), 1)
        self.assertTrue(p.details.rowCount())
        self.assertFalse(p.archive.isEnabled())
        p.export.click()
        self.wait_for(lambda: p.reports.rowCount() == 1)
        self.assertEqual(len(load(p.path)["reports"]), 1)

    def test_manual_record_selects_first_valid_scan(self):
        from measurement.manual_log import ScanLog
        with ScanLog(self.root, None, {}, []) as log:
            log.accept(dict(kind="begin", axis="wave", total=1))
            log.accept(dict(kind="point", index=1, x=130., current=10.))
            log.accept(dict(kind="end", axis="wave", total=1, positions={}))
        p = self.page
        p.enter()
        self.assertEqual(p.path, log.path)
        self.assertEqual(self.w.graph_result.pts, [(130., 10.)])
        self.assertFalse(p.archive.isEnabled())
        self.assertFalse(p.export.isEnabled())

    def test_damaged_data_blocks_export_and_does_not_invent_a_curve(self):
        self.complete()
        entry = self.r.session.run["selected"][0]
        (self.r.session.folder / entry["path"]).write_text("invalid")
        self.page.enter()
        self.assertFalse(self.page.export.isEnabled())
        self.assertEqual(len(self.w.graph_result.axes.lines), 0)
        self.assertIn("校验", self.page.problem.text())

    def test_cross_band_cursor_and_uv_reset_on_record_change(self):
        from unittest.mock import Mock
        self.complete()
        page = self.page
        page.enter()
        with patch.object(self.w.graph_result, "spectrum", Mock(), create=True) as cursor:
            page.details.selectRow(91)
            cursor.select.assert_called_with(92)
        uv = [tuple(row)+(8.,10.,9.,1.) for row in page.data]
        with patch("utilities_qt.history_page.compare_csv", return_value=uv), \
                patch("PyQt5.QtWidgets.QFileDialog.getOpenFileName", return_value=("uv.csv","")):
            page.uv.click()
        self.assertEqual([line.get_label() for line in page.plot.axes.lines], ["AVE","UV AVE"])
        page.metrics[2].click()
        self.assertEqual([line.get_label() for line in page.plot.axes.lines], ["P","UV P"])
        page.refresh()
        self.assertIsNone(page.comparison)
        self.assertEqual(page.uv.text(), "UV 对比")
        self.assertEqual([line.get_label() for line in page.plot.axes.lines], ["AVE"])

    def test_empty_history_has_no_orphan_report_actions(self):
        p = self.page
        p.enter()
        self.assertFalse(p.open_report.isEnabled())
        self.assertFalse(p.location.isEnabled())
        self.assertFalse(p.export.isEnabled())
        self.assertFalse(p.archive.isEnabled())
        self.assertFalse(p.raw.rowCount())

    def test_retest_returns_to_selected_step_and_keeps_previous_attempt(self):
        from types import SimpleNamespace
        self.complete()
        p = self.page
        p.enter()
        p.tabs.setCurrentIndex(1)
        p.raw.selectRow(4)
        original = p.record["selected"][4]["id"]
        with patch.object(self.w.workspace, "show_page", side_effect=lambda index: p.leave()), \
                patch("PyQt5.QtWidgets.QInputDialog.getText", return_value=("重新调光", True)):
            p.retest_record()
        self.assertEqual(self.r.session.run["cursor"], 4)
        self.assertFalse(p.active)
        self.assertIn(original, [item["id"] for item in self.r.session.run["attempts"]])
        self.assertEqual(self.r.session.state, "confirm")
        self.r.stop_run()

    def test_recovery_requests_operator_check_before_continuing(self):
        from types import SimpleNamespace
        self.complete()
        self.r.session.retest(1, "复测")
        self.r.session.pause()
        self.r.reset()
        p = self.page
        p.enter()
        self.assertTrue(p.resume.isEnabled())
        with patch.object(self.w.workspace, "show_page", side_effect=lambda index: p.leave()):
            p.resume_record()
        self.assertEqual(self.r.session.state, "fault")
        self.assertEqual(self.r.session.run["cursor"], 1)
        self.r.stop_run()
