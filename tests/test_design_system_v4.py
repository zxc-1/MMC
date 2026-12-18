"""TDD verification for the 1536x960 high-fidelity UI specification (Phase 1 & Phase 2)."""
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtWidgets import QFrame, QLabel
from qt_fixture import WindowCase
from utilities_qt import theme


class DesignSystemV4Tests(WindowCase):
    def setUp(self):
        super().setUp()
        theme.set_theme(False)
        self.addCleanup(theme.set_theme, False)
        self.w = self.boot()
        self.ws = self.w.workspace
        self.r = self.w.recipe
        self.r.timer.stop()
        self.w.resize(1536, 960)
        self.app.processEvents()

    def test_color_tokens_match_design_specification(self):
        light = theme.LIGHT
        dark = theme.DARK
        self.assertEqual(light["topnav"].upper(), "#0C1B34")
        self.assertEqual(light["canvas"].upper(), "#F1F4F9")
        self.assertEqual(light["surface"].upper(), "#FFFFFF")
        self.assertEqual(light["text1"].upper(), "#15233A")
        self.assertEqual(light["text2"].upper(), "#596982")
        self.assertEqual(light["border"].upper(), "#DFE5EF")
        self.assertEqual(light["accent_solid"].upper(), "#205BE5")
        self.assertEqual(light["plot_curve"].upper(), "#235FF5")
        self.assertEqual(light["ok"].upper(), "#08795C")
        self.assertEqual(light["warn"].upper(), "#9C5709")
        self.assertEqual(light["danger"].upper(), "#CF3143")

        self.assertEqual(dark["canvas"].upper(), "#090F1A")
        self.assertEqual(dark["surface"].upper(), "#121D2C")
        self.assertEqual(dark["topnav"].upper(), "#0B1422")
        self.assertEqual(dark["text1"].upper(), "#EDF2FC")
        self.assertEqual(dark["text2"].upper(), "#B4C2D6")
        self.assertEqual(dark["border"].upper(), "#29394E")
        self.assertEqual(dark["accent"].upper(), "#85B6FF")
        self.assertEqual(dark["plot_curve"].upper(), "#639DFF")

    def test_top_horizontal_nav_and_page_header_geometry(self):
        # No legacy left rail; top horizontal navigation is 68px high across full width.
        self.assertIsNone(self.w.findChild(QFrame, "rail"))
        top_nav = self.w.findChild(QFrame, "topNav")
        self.assertIsNotNone(top_nav)
        self.assertEqual(top_nav.height(), 68)
        self.assertEqual(top_nav.mapTo(self.w, QPoint()).y(), 0)
        self.assertEqual([b.text() for b in self.ws.nav],
                         ["测量工作台", "配方库", "历史与报告", "设备与校准"])
        # Nav buttons are laid out horizontally left-to-right.
        nav_xs = [b.mapTo(self.w, QPoint()).x() for b in self.ws.nav]
        self.assertEqual(nav_xs, sorted(nav_xs))
        self.assertEqual(len(set(b.mapTo(self.w, QPoint()).y() for b in self.ws.nav)), 1)

        # Page header region is 76px high below topNav (y=68..144).
        page_header = self.w.findChild(QFrame, "pageHeader")
        self.assertIsNotNone(page_header)
        self.assertEqual(page_header.height(), 76)
        self.assertAlmostEqual(page_header.mapTo(self.w, QPoint()).y(), 68, delta=2)

        # Bottom status bar is 46px high (y=914..960).
        bottom = self.w.findChild(QFrame, "bottom")
        self.assertIsNotNone(bottom)
        self.assertEqual(bottom.height(), 46)
        self.assertAlmostEqual(bottom.mapTo(self.w, QPoint()).y(), 914, delta=2)

    def test_workbench_places_356px_control_sidebar_on_right_with_28px_margins_and_18px_gap(self):
        # Main area left edge = 28px, right control sidebar = 356px at x=1152 (gap 18px, right margin 28px).
        graph_pos = self.ws.area.graph.mapTo(self.w, QPoint())
        side_pos = self.ws.sidebar.mapTo(self.w, QPoint())
        self.assertAlmostEqual(graph_pos.x(), 28, delta=3)
        self.assertAlmostEqual(self.ws.sidebar.width(), 356, delta=2)
        self.assertAlmostEqual(side_pos.x(), 1536 - 28 - 356, delta=3)
        self.assertAlmostEqual(side_pos.x() - (graph_pos.x() + self.ws.area.graph.width()), 18, delta=3)

        # Core live readouts use 30px font size at 1536x960.
        for stat in self.ws.stats:
            self.assertAlmostEqual(stat.font().pixelSize(), 30, delta=2)
        # Primary action button height is 46px.
        self.assertAlmostEqual(self.w.begin_scan_button.height(), 46, delta=2)

    def test_library_page_v4_layout_and_range_visualizer(self):
        self.ws.show_page(1)
        self.app.processEvents()
        lib = self.ws.extra[1]
        # PageHeader holds [导入记录] and [新建配方]; left sidebar stacks full-width search and status filter.
        self.assertTrue(self.ws.hdr_lib_new.isVisible())
        self.assertTrue(self.ws.hdr_lib_import.isVisible())
        self.assertEqual(lib.search.width(), lib.status.width())
        self.assertGreater(lib.status.mapTo(self.w, QPoint()).y(), lib.search.mapTo(self.w, QPoint()).y() + 34)
        # Right header holds [版本对比] and [复制修订], plus contextual subtitle and 40x40 icon badge.
        self.assertTrue(lib.right.isAncestorOf(lib.compare))
        self.assertTrue(lib.subtitle.isVisible())
        # Tab 2 (判定范围) contains the visual range bar widget.
        lib.editor.tabs.setCurrentIndex(2)
        self.app.processEvents()
        self.assertIsNotNone(getattr(lib.editor, "range_bar", None))
        self.assertTrue(lib.editor.range_bar.isVisible())

    def test_history_page_v4_layout_and_bottom_footer(self):
        self.ws.show_page(2)
        self.app.processEvents()
        hist = self.ws.extra[2]
        # PageHeader holds [打开数据目录] and [导入旧测量]; left sidebar stacks full-width search and status filter.
        self.assertTrue(self.ws.hdr_hist_folder.isVisible())
        self.assertTrue(self.ws.hdr_hist_import.isVisible())
        self.assertEqual(hist.search.width(), hist.filter.width())
        self.assertEqual(hist.filter.itemText(0), "全部状态")
        # Bottom details card has dedicated footer housing run info on left and [查看原始文件] on right.
        self.assertIsNotNone(getattr(hist, "details_footer", None))
        self.assertTrue(hist.details_footer.isAncestorOf(hist.location))

    def test_device_page_v4_prism_banner_and_check_cards(self):
        self.ws.show_page(3)
        self.app.processEvents()
        dev = self.ws.extra[3]
        # Left sidebar starts with flush PrismBanner and 160.8 nm hero peak readout.
        self.assertIsNotNone(getattr(dev, "conn_prism", None))
        self.assertTrue(dev.conn_prism.isVisible())
        self.assertEqual(dev.peak_readout.text(), "160.8")
        # Tab 3 (核验记录) renders 9 numbered verification cards (01..09).
        dev.editor.tabs.setCurrentIndex(3)
        self.app.processEvents()
        self.assertEqual(len(dev.editor.checks), 9)
        self.assertEqual(len(getattr(dev.editor, "check_cards", ())), 9)

    def test_startup_and_safety_dialogs_v4_components(self):
        from test_instruments import synthetic_profile
        from utilities_qt.start_confirmation import StartConfirmation
        from utilities_qt.exit_position import ExitPosition
        # 1. DeviceManager has left dark prism hero panel and segmented mode switch synced with dum_checkbox.
        dmw = self.w.dmw
        self.assertIsNotNone(dmw.findChild(QFrame, "dmwHero"))
        self.assertIsNotNone(dmw.findChild(QFrame, "modeStrip"))
        # 2. StartConfirmation renders 3 separate #axisCard frames and explicit ack checkbox gating confirm.
        sc = StartConfirmation(synthetic_profile(), self.w)
        self.addCleanup(sc.deleteLater)
        self.assertEqual(len(sc.findChildren(QFrame, "axisCard")), 3)
        self.assertFalse(sc.confirm.isEnabled())
        sc.ack_check.setChecked(True)
        self.assertTrue(sc.confirm.isEnabled())
        # 3. SwitchDialog renders dialogIconBadge and warnBanner.
        sw = self.r.switch_dialog
        self.assertIsNotNone(sw.findChild(QFrame, "dialogIconBadge"))
        self.assertIsNotNone(sw.findChild(QFrame, "warnBanner"))
        # 4. ExitPosition renders 3 separate #axisCard frames and dialogIconBadge.
        from types import SimpleNamespace
        self.w.station.profile = synthetic_profile()
        self.w.station.bench = SimpleNamespace(ready=True, pos={"wave": 12900, "sample": 0, "detector": 0},
                                               profile=self.w.station.profile, wave_shift=0)
        ep = ExitPosition(self.w)
        self.addCleanup(ep.deleteLater)
        self.assertEqual(len(ep.findChildren(QFrame, "axisCard")), 3)
        self.assertIsNotNone(ep.findChild(QFrame, "dialogIconBadge"))
        self.w.station.bench = None
        self.w.station.profile = None

    def test_step6_settings_help_and_result_dialogs_v4(self):
        from unittest.mock import patch
        from PyQt5.QtWidgets import QDialog
        from utilities_qt.result_ui import ResultDialog
        from test_reports import fixture

        with patch.object(QDialog, "exec", return_value=0):
            self.w.show_window_machine_config()
            self.w.show_window_spectral_ops()

        # 1. Machine settings replaces legacy emoji with vector dialogIconBadge and 5 localized tabs.
        mcw = self.w.machine_conf_win
        self.assertIsNotNone(mcw.findChild(QFrame, "dialogIconBadge"))
        tab_titles = [mcw.tabWidget.tabText(i) for i in range(mcw.tabWidget.count())]
        self.assertEqual(tab_titles[0], "单色仪")
        self.assertIn("速度与采集", tab_titles)
        self.assertNotIn("🛠", [lbl.text() for lbl in mcw.findChildren(QLabel)])

        # 2. Spectral ops dialog builds V4 header badge and live example formula card.
        sops = self.w.spectral_ops_win
        self.assertIsNotNone(sops.findChild(QFrame, "dialogIconBadge"))
        self.assertIsNotNone(getattr(sops, "_example_value", None))
        self.assertNotIn("∑", [lbl.text() for lbl in sops.findChildren(QLabel) if lbl.isVisible()])

        # 3. Help dialog renders V4 header badge, title label, and footer close button.
        self.w.actionManual_2.trigger()
        self.app.processEvents()
        hd = self.w.help_dialog
        self.assertIsNotNone(hd.findChild(QFrame, "dialogIconBadge"))
        self.assertIsNotNone(hd.findChild(QFrame, "dialogFooter"))
        hd.close()

        # 4. ResultDialog renders V4 header badge, segmented metric strip, and dialogFooter.
        rd = ResultDialog(self.r, *fixture(), lambda *a, **kw: None)
        self.addCleanup(rd.deleteLater)
        self.assertIsNotNone(rd.findChild(QFrame, "dialogIconBadge"))
        self.assertIsNotNone(rd.findChild(QFrame, "modeStrip"))
        self.assertIsNotNone(rd.findChild(QFrame, "dialogFooter"))

    def test_ref_drawer_single_dual_reset_and_active_lock(self):
        t = self.w.table_list[0]
        t.insertData(0, 0, [200.0, 210.0], [10.0, 20.0], {"x_unit": "nm", "axis": "wave", "scan_id": 0})
        t.markInsertFinished(0, 0)
        t.insertData(0, 1, [200.0, 210.0], [5.0, 10.0], {"x_unit": "nm", "axis": "wave", "scan_id": 1})
        t.markInsertFinished(0, 1)

        self.w.ref_collap.click()
        self.app.processEvents()
        self.assertTrue(self.ws.ref_drawer.isVisible())
        # Selecting single-channel reference via combo and enabling works and locks drawer inputs.
        self.ws.ref0_combo.setCurrentIndex(1)
        self.assertIsNotNone(self.w.ref0_data)
        self.w.ref_enact.click()
        self.assertIsNotNone(self.w.reference)
        self.assertFalse(self.ws.ref0_combo.isEnabled())
        self.assertFalse(self.ws.ref_dual_btn.isEnabled())

        # Resetting while drawer is open clears ref0_data and keeps it None (no auto-rebind).
        self.w.ref_reset.click()
        self.assertIsNone(self.w.reference)
        self.assertIsNone(self.w.ref0_data)
        self.assertTrue(self.ws.ref0_combo.isEnabled())

        # Dual-channel selection via combos populates ref1_data & ref2_data and enables Reference.dual.
        self.w.sample_det.addItems(["探测器 1", "探测器 2"])
        self.w.ref_det.addItems(["探测器 1", "探测器 2"])
        self.w.sample_det.setCurrentIndex(0)
        self.w.ref_det.setCurrentIndex(1)
        self.ws.ref_dual_btn.click()
        self.ws.ref2_combo.setCurrentIndex(1)
        self.ws.ref1_combo.setCurrentIndex(2)
        self.assertIsNotNone(self.w.ref2_data)
        self.assertIsNotNone(self.w.ref1_data)
        self.w.ref_enact.click()
        self.assertIsNotNone(self.w.reference)
        self.assertTrue(self.w.reference.channels)
        self.w.ref_reset.click()

    def test_dmw_spin_arrows_port_summary_and_no_leaked_legacy_controls(self):
        from PyQt5.QtWidgets import QAbstractSpinBox
        dmw = self.w.dmw
        self.assertEqual(dmw.num_motion_controllers.buttonSymbols(), QAbstractSpinBox.UpDownArrows)
        self.assertEqual(dmw.num_detectors.buttonSymbols(), QAbstractSpinBox.UpDownArrows)
        # Legacy nested .ui widgets neither paint visually at (0,0) nor capture keyboard focus.
        self.assertNotEqual(dmw.label_3.parentWidget(), dmw)
        self.assertEqual(dmw.dum_checkbox.size().width(), 0)
        self.assertEqual(dmw.dum_checkbox.focusPolicy(), Qt.NoFocus)

        dmw.dum_checkbox.setChecked(False)
        self.w.dev_list = ["COM3 serial", "COM4 serial"]
        for port in self.w.controller_rows.ports:
            self.w.controller_rows.fill(port, self.w.dev_list)
        self.w.profiles.clear()
        self.w.controller_rows.ports[0].setCurrentIndex(1)
        self.assertIn("已选择 1 台设备", dmw._footer_summary.text())

    def test_segmented_strips_stay_checked_on_repeated_click(self):
        from utilities_qt.result_ui import ResultDialog
        from test_reports import fixture

        dmw = self.w.dmw
        dmw.dum_checkbox.setChecked(True)
        self.assertTrue(dmw._mode_sim_btn.isChecked())
        dmw._mode_sim_btn.click()
        self.assertTrue(dmw._mode_sim_btn.isChecked())

        self.w.ref_collap.click()
        self.assertTrue(self.ws.ref_single_btn.isChecked())
        self.ws.ref_single_btn.click()
        self.assertTrue(self.ws.ref_single_btn.isChecked())

        rd = ResultDialog(self.r, *fixture(), lambda *a, **kw: None)
        self.addCleanup(rd.deleteLater)
        self.assertTrue(rd._metric_btns[0].isChecked())
        rd._metric_btns[0].click()
        self.assertTrue(rd._metric_btns[0].isChecked())

    def test_no_parentless_widgets_no_fabricated_sim_angles_and_4part_station_status(self):
        from types import SimpleNamespace
        from PyQt5.QtWidgets import QApplication
        from test_instruments import synthetic_profile

        self.r.run_mode.click()
        self.r.sample.setText("REV-01")
        self.r.sizebox.setText("2 inch")
        self.r.operator.setText("QA")
        self.r.pick.setCurrentIndex(1)
        self.app.processEvents()
        self.r.start.click()
        self.r.switch_dialog.confirm.click()
        self.r.session.tick(200)
        self.r.refresh()
        self.app.processEvents()

        # No unparented QLabel/QWidget top-level popup windows may exist.
        stray = [
            w for w in QApplication.topLevelWidgets()
            if w is not self.w and w is not self.w.dmw and isinstance(w, QLabel)
        ]
        self.assertEqual(stray, [])
        # Without imported axes_deg or bound rotation axes, simulated recipe must not fabricate 15°/30°.
        self.assertEqual(self.ws.stats[2].text(), "—")
        self.assertEqual(self.ws.stats[3].text(), "—")
        self.r.switch_dialog.stop.click()
        self.w.master_stop_button.click()

        # 4-part station_status in instrument mode preserves wavelength calibration segment.
        from dataclasses import replace
        prof = synthetic_profile()
        old_view = self.r.view
        try:
            self.w.station.profile = prof
            self.w.station.bench = SimpleNamespace(
                ready=True, pos={"wave": 0, "sample": 0, "detector": 0}, profile=prof, wave_shift=0
            )
            self.r.view = replace(old_view, simulated=False)
            self.ws.status()
            self.assertIn("未校准", self.ws.machine.text())
        finally:
            self.r.view = old_view
            self.w.station.bench = None
            self.w.station.profile = None

    def test_datatable_default_name_mixed_units_library_guard_footer_tone_and_sops_formula(self):
        from unittest.mock import patch
        from utilities_qt.settings_actions import _example_formula

        # 1. DataTableWidget zero-padded default name & mixed units header
        t = self.w.table_list[0]
        t.insertData(0, 0, [130.0, 140.0], [1.0, 2.0], {"x_unit": "nm"})
        t.markInsertFinished(0, 0)
        self.assertEqual(t.horizontalHeaderItem(2).text(), "起点 (nm)")
        t.item(0, 0).setText("扫描 01")
        self.assertEqual(t.store.records[(0, 0)]["name"], "")
        t.insertData(0, 1, [10.0, 20.0], [3.0, 4.0], {"x_unit": "deg"})
        t.markInsertFinished(0, 1)
        self.assertEqual(t.horizontalHeaderItem(2).text(), "起点")

        # 2. LibraryPage.trial() catches ValueError instead of escaping
        self.ws.show_page(1)
        lib = self.ws.extra[1]
        with patch.object(self.r, "trial", side_effect=ValueError("试测拦截")), \
             patch("utilities_qt.library_page.QMessageBox.warning") as warn:
            lib.trial()
            self.assertEqual(warn.call_count, 1)

        # 3. DevicePage footer error resets tone without sticky inline green stylesheet
        self.ws.show_page(3)
        dev = self.ws.extra[3]
        dev._set_footer_error("核验通过", tone="ok")
        self.assertEqual(dev.editor.error.property("tone"), "ok")
        self.assertEqual(dev.editor.error.styleSheet(), "")
        dev.editor.invalidate()
        self.assertEqual(dev.editor.error.property("tone"), "warn")

        # 4. Spectral ops example formula responds to meas_first on division
        self.assertEqual(_example_formula(1, True), "12  ÷  3  =  4")
        self.assertEqual(_example_formula(1, False), "3  ÷  12  =  0.25")
