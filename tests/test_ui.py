from qt_fixture import WindowCase
import unittest
from pathlib import Path


class Flow(WindowCase):
    def setUp(self):
        super().setUp()
        self.owner=self.boot()
        self.owner.recipe_action.trigger()
        self.w=self.owner.recipe
        self.w.timer.stop()

    def prepare(self):
        w=self.w
        w.sample.setText("S1")
        w.operator.setText("Operator")
        w.sizebox.setText("2 inch")
        w.pick.setCurrentIndex(1)

    def test_original_stop_and_exclusion(self):
        m=self.owner
        self.prepare()
        r=self.w
        r.start.click()
        self.assertFalse(m.begin_scan_button.isEnabled())
        self.assertFalse(m.begin_queue_button.isEnabled())
        m.disable_movement_sensitive_buttons(False)
        self.assertFalse(m.begin_scan_button.isEnabled())
        self.assertTrue(m.master_stop_button.isEnabled())
        r.confirm.click()
        self.await_render(r, lambda: bool(r.plot.pts))
        self.assertIs(m.graph_result,r.plot)
        self.assertTrue(r.plot.isVisible())
        self.assertIsInstance(r.plot, type(m.graph_result))
        self.assertEqual(len(r.plot.pts),12)
        self.assertIs(r.progress,m.progressbar)
        self.assertIn("Run",m.status_label.text())
        self.assertFalse(m.close())
        m.master_stop_button.click()
        self.await_render(r, lambda: r.session.state == "stopped")
        self.assertEqual(r.session.state,"stopped")
        self.assertEqual(r.session.run['cursor'],0)
        r.back.click()
        self.assertTrue(m.begin_scan_button.isEnabled())
        self.assertEqual(r.pick.currentIndex(),0)

    def test_original_scan_blocks_run(self):
        self.prepare()
        claim=self.owner.operations.claim("manual")
        self.w.ready()
        self.assertFalse(self.w.start.isEnabled())
        claim.release()

    def test_run_tables_and_control_area(self):
        w=self.owner
        w.resize(1398,847)
        r=self.w
        self.prepare()
        self.app.processEvents()
        self.assertTrue(w.table_tabs.isAncestorOf(r.plan))
        self.assertTrue(r.plan.isVisible())
        self.assertEqual(w.scrollArea_2.horizontalScrollBar().maximum(),0)
        self.assertTrue(r.start.visibleRegion().contains(r.start.rect().center()))
        self.assertFalse(w.save_data_button.isEnabled())
        r.start.click()
        self.app.processEvents()
        self.assertTrue(w.table_tabs.isAncestorOf(r.steps))
        self.assertTrue(r.steps.isVisible())
        self.assertTrue(r.confirm.visibleRegion().contains(r.confirm.rect().center()))
        r.stop.click()
        r.back.click()
        w.recipe_action.trigger()
        self.assertIs(w.table_tabs.currentWidget(),w.table_tabs.widget(1))

    def test_flow(self):
        w=self.w
        w.show()
        self.app.processEvents()
        w.sample.setText("A01")
        w.operator.setText("张")
        w.sizebox.setText("2 inch")
        self.assertFalse(w.start.isEnabled())
        w.pick.setCurrentIndex(1)

        self.assertTrue(w.start.isEnabled())
        w.start.click()
        self.assertEqual(w.session.state,'confirm')
        for i in range(18):
            w.confirm.click()
            self.assertEqual(w.session.state,'scanning')
            w.session.tick(1000)
            w.refresh()
        self.assertEqual(w.session.state,'review')
        self.assertEqual(len(w.result_rows),223)
        w.steps.selectRow(1)
        self.assertEqual(w.plot.pts,w.session.series()[1])
        self.assertIn("反射光",w.current.text())
        w.export(False)
        self.assertEqual(len(w.session.run["reports"]),1)
        w.archive()
        self.assertEqual(w.pick.currentIndex(),0)
        self.assertEqual(w.sample.text(),'')
        self.assertEqual(w.history.rowCount(),1)
        self.assertFalse(w.start.isEnabled())

    def test_mode(self):
        w=self.w
        w.mode.setCurrentIndex(1)
        self.assertEqual(w.pick.count(),1)
        self.assertEqual(w.mode.count(),2)
        self.assertFalse(w.mode.isEnabled())
        self.assertFalse(w.start.isEnabled())
        self.assertIsNone(w.session)

    def test_disconnect_on_return_from_review(self):
        from unittest.mock import Mock
        w=self.w
        session=Mock(state='review')
        w.workflow.session=session
        w.reset()
        session.disconnect.assert_called_once()

    def test_new_recipe(self):
        from measurement.method import template
        w=self.w
        i=w.lib.draft(dict(template(),name="常规镀膜"))
        w.reload()
        w.recipes.selectRow(i)
        w.trial()
        w.sample.setText("T1")
        w.sizebox.setText("2 inch")
        w.operator.setText("测试")
        w.launch()
        for _ in range(18):
            if w.session.state == "confirm":
                w.session.confirm()
            w.session.tick(500)
        w.archive()
        w.lib.publish(i)
        w.reload()
        w.mode.setCurrentIndex(1)
        self.assertEqual(w.pick.count(),2)
        self.assertEqual(w.pick.itemData(1),i)
        self.assertFalse(w.start.isEnabled())

    def test_profile_editor_roundtrip_in_memory(self):
        from test_instruments import synthetic_profile
        from utilities_qt.profile_ui import ProfileDialog
        from copy import deepcopy
        p=synthetic_profile()
        expected=deepcopy(p)
        dlg=ProfileDialog(self.w,p)
        self.assertEqual(dlg.values(),p)
        dlg.checks['wavelength'].setChecked(False)
        with self.assertRaises(ValueError):
            dlg.values()
        self.assertEqual(expected,p)
        self.assertIsNone(self.w.station.bench)
        dlg.close()
        blank=ProfileDialog(self.w,None)
        with self.assertRaises(ValueError):
            blank.values()
        self.assertFalse(any(c.isChecked() for c in blank.checks.values()))
        blank.close()

    def test_new_sample_guidance_and_version_comparison(self):
        from measurement.method import template
        w=self.w
        self.assertEqual(w.plan_view.currentIndex(),0)
        w.pick.setCurrentIndex(1)
        self.assertEqual(w.plan_view.currentIndex(),1)
        w.lib.draft(dict(template(),avg=4))
        w.reload()
        self.assertIn("软件平均",w.revision_text())
        self.assertIn("1 → 4",w.revision_text())
        self.assertEqual(w.plan_view.currentIndex(),0)
        self.assertIsNone(w.pick.currentData())

    def test_report_import_is_readonly_in_same_history(self):
        from test_reports import fixture
        from measurement import reporting
        from unittest.mock import patch
        from utilities_qt.result_ui import ResultDialog
        w=self.w
        run,curves=fixture()
        folder=reporting.export_run(self.root/'input',run,curves,workbook=True).parent
        logs=[str(f) for f in folder.glob('*.txt')]
        with patch('utilities_qt.recipe_ui.QFileDialog.getOpenFileNames',return_value=(logs,'')), \
             patch('utilities_qt.recipe_ui.QFileDialog.getExistingDirectory',return_value=str(folder)), \
             patch.object(ResultDialog,'exec',return_value=0):
            w.import_measurements()
            self.assertEqual(w.history.rowCount(),1)
            w.history.selectRow(0)
            self.assertIn('导入',w.history.item(0,2).text())
            w.reopen()
            self.assertIsNone(w.session)
            w.reexport()
        self.assertFalse(list(self.root.glob("*/run.json")))
        self.assertEqual(len(list(self.root.glob("*/import.json"))),1)

    def test_profile_port_listing_never_opens_a_port(self):
        from utilities_qt.profile_ui import ProfileDialog
        from unittest.mock import patch
        with patch('serial.Serial',side_effect=AssertionError("port opened")), \
             patch('utilities.ports_finder.find_com_ports',return_value=['COM14  Meter']) as finder:
            dlg=ProfileDialog(self.w,None)
            finder.assert_not_called()
            dlg.list_ports()
            self.assertIn('COM14',dlg.port_list.text())
            self.assertEqual(dlg.fields['meter'].text(),'')
            self.assertFalse(dlg.enabled.isChecked())
            dlg.close()

    def test_profile_dialog_and_dmw_ini_prefill_keep_safety_interlocks(self):
        from unittest.mock import patch
        from instruments.mcpherson import McPherson
        from utilities import config
        from utilities_qt.profile_ui import PARAMS, ProfileDialog

        legacy_csv_ini = self.root / "legacy_settings.csv"
        config.save_config(
            str(legacy_csv_ini),
            mes_sign=-1,
            model_index=McPherson.MONO_MODELS.index("248"),  # '248' has no geometric constant, relies on saved md_sp
            md_sp=5319.22,
            zero_ofst=0.75,
            sr_sp=320.5,
            sr_offset=1.5,
        )
        dlg = ProfileDialog(self.w, None)
        for chk in dlg.checks.values():
            chk.setChecked(True)
        dlg.enabled.setChecked(True)
        with patch("serial.Serial", side_effect=AssertionError("port opened")), \
             patch("utilities_qt.profile_ui.QFileDialog.getOpenFileName", return_value=(str(legacy_csv_ini), "")):
            dlg.ini_button.click()

        self.assertEqual(dlg.fields["sign"].text(), "-1")
        self.assertEqual(dlg.axis.item(PARAMS.index("steps"), 0).text(), "5319.22")
        self.assertEqual(dlg.axis.item(PARAMS.index("offset"), 0).text(), "0.75")
        self.assertEqual(dlg.axis.item(PARAMS.index("steps"), 1).text(), "320.5")
        self.assertEqual(dlg.axis.item(PARAMS.index("offset"), 1).text(), "1.5")
        self.assertFalse(dlg.enabled.isChecked())
        self.assertFalse(any(c.isChecked() for c in dlg.checks.values()))
        with self.assertRaises(ValueError):
            dlg.values()
        dlg.close()

    def test_completed_curve_label_matches_visible_points(self):
        w=self.w
        w.sample.setText("A1")
        w.operator.setText("测试员")
        w.sizebox.setText("2 inch")
        w.pick.setCurrentIndex(1)
        w.launch()
        w.proceed()
        w.session.tick(500)
        w.refresh()
        self.assertIn("反射光",w.current.text())
        self.assertIn("上一条",w.readout.text())
        self.assertIn("入射光",w.readout.text())
        w.proceed()
        self.assertFalse(w.plot.pts)
        self.assertNotIn("上一条",w.readout.text())
        w.stop_run()

    def test_plan_tracks_operator_actions(self):
        w=self.w
        w.pick.setCurrentIndex(1)
        self.assertIn("12 次",w.summary.text())
        self.assertIn("核对",w.summary.text())
        self.assertIn("滤光片 1",w.plan.item(0,4).text())


    def test_measurement_results_in_place(self):
        from zipfile import ZipFile
        from unittest.mock import patch
        from utilities_qt.result_ui import ResultDialog
        w=self.w
        w.sample.setText("A1")
        w.operator.setText("师傅")
        w.sizebox.setText("2 inch")
        w.pick.setCurrentIndex(1)
        w.launch()
        for _ in range(18):
            if w.session.state == "confirm":
                w.session.confirm()
            w.session.tick(500)
        w.refresh()
        with patch("PyQt5.QtGui.QDesktopServices.openUrl",side_effect=AssertionError):
            path=w.export(False)
            self.assertEqual(path.suffix,'.xlsx')
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
            dlg=ResultDialog(w,w.session.run,w.session.series(),w.export)
            self.assertEqual(dlg.rows.rowCount(),223)
            self.assertIn('AVE',dlg.rows.horizontalHeaderItem(6).text())
            dlg.close()
        w.archive()
        self.assertEqual(w.pick.currentIndex(),0)
        self.assertEqual(w.history.rowCount(),1)
        w.history.selectRow(0)
        self.assertEqual(len(w.historical().run['reports']),1)
        self.assertEqual(w.historical().state,'archived')
