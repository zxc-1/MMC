"""Integrated machine profiles never open ports or replace a running configuration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from measurement.method import load, save
from measurement.station import Station
from test_instruments import synthetic_profile
from utilities_qt.widgets import app_instance


class DevicePageTests(TestCase):
    def setUp(self):
        from utilities_qt.device_page import DevicePage
        self.app = app_instance()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "设备档案.json"
        self.station = Station()
        self.view = SimpleNamespace(simulated=True)
        self.page = DevicePage(SimpleNamespace(view=self.view, station=self.station))
        self.addCleanup(self.page.deleteLater)
        self.page.resize(1230, 654)
        self.page.show()
        self.app.processEvents()
        self.addCleanup(self.page.hide)

    def test_form_and_footer_fit_the_workbench(self):
        p = self.page
        self.assertEqual([p.editor.tabs.tabText(i) for i in range(4)],
                         ["设备与端口", "轴与限位", "光路位置表", "核验记录"])
        self.assertIn("模拟", p.mode.text())
        for field in [p.editor.fields["machine"], p.editor.order, p.apply_button, p.save_button]:
            self.assertTrue(field.visibleRegion().contains(field.rect().center()))
        self.assertFalse(p.editor.enabled.isChecked())
        self.assertFalse(p.editor.isVisible())
        self.assertTrue(all(v.text() == "未连接" for v in p.hardware.values()))

    def test_port_lookup_only_enumerates_and_does_not_change_existing_config(self):
        p = self.page
        p.ports["main"].setEditText("COM7")
        with patch("utilities.ports_finder.find_com_ports", return_value=["COM8 Adapter"]), \
             patch("serial.Serial", side_effect=AssertionError("opened serial port")):
            p.list_ports()
        self.assertGreaterEqual(p.ports["main"].findText("COM8"), 0)
        self.assertEqual(p.editor.fields["main"].text(), "COM7")
        self.assertFalse(p.editor.fields["meter"].text())
        self.assertIsNone(self.station.bench)

    def test_validated_copy_never_mutates_the_connected_profile(self):
        p = self.page
        source = synthetic_profile()
        save(self.path, source)
        self.view.simulated = False
        self.station.profile = synthetic_profile()
        self.station.bench = SimpleNamespace(ready=True)
        self.station.profile["machine"] = "Active"
        p.refresh()
        self.assertIn("Active", p.machine.text())
        with patch("serial.Serial", side_effect=AssertionError("opened serial port")), \
             patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
            self.assertEqual(p.editor.values(), source)
            p.apply_button.click()
        self.assertIn("重新", p.editor.error.text())
        self.assertEqual(self.station.profile["machine"], "Active")
        self.assertIn("Active", p.machine.text())
        p.ports["main"].setEditText("COM99")
        self.assertFalse(p.editor.enabled.isChecked())
        self.assertFalse(any(c.isChecked() for c in p.editor.checks.values()))
        p.refresh()
        self.assertEqual(p.editor.fields["main"].text(), "COM99")
        self.assertEqual(self.station.profile["ports"]["main"], "COM97")
        self.station.locked = True
        p.refresh()
        self.assertIn("核实", p.mode.text())

    def test_invalid_file_cannot_replace_working_draft(self):
        p = self.page
        p.editor.fields["machine"].setText("保留草稿")
        save(self.path, dict(synthetic_profile(),valid_until="2000-01-01"))
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
        self.assertIn("到期", p.editor.error.text())
        self.assertEqual(p.editor.fields["machine"].text(), "保留草稿")
        self.assertIsNone(self.station.profile)

    def test_save_round_trip_and_refuse_overwrite(self):
        p = self.page
        src = self.path.with_name("源.json")
        save(src, synthetic_profile())
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(src), "")):
            p.load_profile()
        with patch("utilities_qt.profile_ui.QFileDialog.getSaveFileName", return_value=(str(self.path), "")):
            p.save_button.click()
            self.assertEqual(load(self.path), synthetic_profile())
            p.save_button.click()
            self.assertNotIn("已另存", p.editor.error.text())
            self.assertEqual(load(self.path), synthetic_profile())

    def test_changing_verified_ports_invalidates_badge_and_update_status(self):
        p = self.page
        self.view.simulated = False
        self.station.profile = synthetic_profile()
        self.station.bench = SimpleNamespace(ready=True)
        save(self.path, self.station.profile)
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
        p.verify()
        self.assertEqual(p.purpose.text(), "已核验副本")
        self.assertEqual(p.hardware["main"].text(), "已连接")
        p.ports["main"].setEditText("COM9")
        self.assertNotIn("已核验", p.purpose.text())
        self.assertEqual(p.hardware["main"].text(), "端口不同")

    def test_incomplete_positions_do_not_drop_previous_editor(self):
        p = self.page
        p.editor.fields["machine"].setText("保留草稿")
        save(self.path, dict(synthetic_profile(), positions=[{"angle": 15, "Z":[0, 0]}]))
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
        self.assertEqual(p.editor.fields["machine"].text(), "保留草稿")
        self.assertIn("未载入", p.editor.error.text())

    def test_switch_describes_reconnect_without_disconnecting(self):
        with patch.object(self.station, "disconnect") as disconnect:
            self.page.switch()
            self.assertIn("重新启动", self.page.editor.error.text())
            disconnect.assert_not_called()

    def test_invalid_optical_target_preserves_open_form(self):
        p = self.page
        p.editor.fields["machine"].setText("保留草稿")
        source = synthetic_profile()
        source["positions"][0]["F"][0] = 9000
        save(self.path, source)
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
        self.assertEqual(p.editor.fields["machine"].text(), "保留草稿")
        self.assertIn("限位", p.editor.error.text())

    def test_prefill_ini_populates_unambiguous_fields_preserves_draft_and_clears_checks(self):
        from instruments.mcpherson import McPherson
        from utilities import config
        from utilities_qt.profile_ui import PARAMS

        p = self.page
        source = synthetic_profile()
        source["machine"] = "VUV-01"
        save(self.path, source)
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            p.load_profile()
        p.verify()
        self.assertEqual(p.purpose.text(), "已核验副本")
        self.assertTrue(p.editor.enabled.isChecked())
        self.assertTrue(all(c.isChecked() for c in p.editor.checks.values()))

        model_idx = McPherson.MONO_MODELS.index("225")
        expected_wave_steps = McPherson.get_steps_per_nm(
            McPherson.MONO_STEPS_PER_REV["225"], "225", 1200.0
        )
        ini_path = self.path.with_name("legacy_machine.ini")
        config.save_config(
            str(ini_path),
            mes_sign=-1,
            model_index=model_idx,
            current_grating_density=1200.0,
            md_sp=expected_wave_steps,
            zero_ofst=1.25,
            min_pos=-10.0,
            max_pos=380.0,
            rsamp_axis_index=2,
            rsamp_axis_dev_name="MP792_1",
            sr_sp=400.0,
            sr_offset=0.0,
            smr_min_pos=-45.0,
            smr_max_pos=90.0,
            detector_axis_index=3,
            detector_axis_dev_name="MP792_3",
            dr_sp=800.0,
            dr_offset=-180.0,
            dr_min_pos=-9999.0,
            dr_max_pos=9999.0,
        )

        self.view.simulated = False
        self.station.profile = synthetic_profile()
        self.station.profile["machine"] = "ConnectedLive"
        self.station.bench = SimpleNamespace(ready=True)

        with patch("serial.Serial", side_effect=AssertionError("opened serial port")), \
             patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(ini_path), "")):
            p.ini_button.click()

        def cell(row_key, col_idx):
            return p.editor.axis.item(PARAMS.index(row_key), col_idx).text()

        self.assertEqual(p.editor.fields["sign"].text(), "-1")
        self.assertEqual(p.sign_combo.currentText(), "-1")
        self.assertAlmostEqual(float(cell("steps", 0)), expected_wave_steps, places=4)
        self.assertEqual(cell("offset", 0), "1.25")
        self.assertEqual(cell("minimum", 0), "-10")
        self.assertEqual(cell("maximum", 0), "380")

        self.assertEqual(cell("axis", 1), "1")
        self.assertEqual(cell("steps", 1), "400")
        self.assertEqual(cell("offset", 1), "0")
        self.assertEqual(cell("minimum", 1), "-45")
        self.assertEqual(cell("maximum", 1), "90")

        self.assertEqual(cell("axis", 2), "3")
        self.assertEqual(cell("steps", 2), "800")
        self.assertEqual(cell("offset", 2), "-180")
        # Default ±9999 placeholder limits from INI must NOT overwrite existing detector limits
        self.assertEqual(cell("minimum", 2), str(source["axes"]["detector"]["minimum"]))
        self.assertEqual(cell("maximum", 2), str(source["axes"]["detector"]["maximum"]))

        # Existing non-INI draft metadata & connected live profile remain untouched
        self.assertEqual(p.editor.fields["machine"].text(), "VUV-01")
        self.assertEqual(p.editor.fields["main"].text(), "COM97")
        self.assertEqual(self.station.profile["machine"], "ConnectedLive")

        # Safety interlock: all 9 checks and approval must be reset after prefill
        self.assertFalse(p.editor.enabled.isChecked())
        self.assertFalse(any(c.isChecked() for c in p.editor.checks.values()))
        self.assertEqual(p.purpose.text(), "待核验副本")

    def test_prefill_ini_flags_conflicting_monochromator_steps_and_rejects_measurement_csv(self):
        from utilities import config
        from utilities_qt.profile_ui import PARAMS

        p = self.page
        ini_path = self.path.with_name("conflict.ini")
        config.save_config(
            str(ini_path),
            model_index=0,
            current_grating_density=1200.0,
            md_sp=5319.22,
            zero_ofst=2.5,
        )
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(ini_path), "")):
            p.ini_button.click()

        self.assertEqual(p.editor.axis.item(PARAMS.index("steps"), 0).text(), "")
        self.assertEqual(p.editor.axis.item(PARAMS.index("offset"), 0).text(), "2.5")
        self.assertIn("5319.22", p.editor.error.text())

        bad_csv = self.path.with_name("measured_trace.csv")
        bad_csv.write_text("160.0,1.23e-11\n160.2,1.45e-11\n", encoding="utf-8")
        p.editor.fields["machine"].setText("KeepDraft")
        with patch("utilities_qt.device_page.QFileDialog.getOpenFileName", return_value=(str(bad_csv), "")):
            p.ini_button.click()
        self.assertEqual(p.editor.fields["machine"].text(), "KeepDraft")
        self.assertEqual(p.editor.axis.item(PARAMS.index("offset"), 0).text(), "2.5")
        self.assertIn("无法读取", p.editor.error.text())
