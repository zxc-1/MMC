"""TDD regression suite for V4 post-audit driver, core, UI, theme, and performance fixes."""
import errno
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCloseEvent, QColor
from PyQt5.QtWidgets import QApplication, QInputDialog, QLabel, QMessageBox

import middleware
from drivers.ki_picoammeter import KI_Picoammeter
from drivers.mp_789a_4 import MP_789A_4
from drivers.mp_792 import MP_792
from drivers.sr_810 import SR810, SR810_DUMMY
from drivers.sr_860 import SR860, SR860_DUMMY
from measurement.scan_output import publish_new
from qt_fixture import WindowCase
from test_instruments import synthetic_profile
from utilities import config as config_mod
from utilities import safe_serial
from utilities_qt import appearance, profile_ui, theme, typography
from utilities_qt.widgets import ColumnLayout, set_pill


class CoreAndDriverHardeningTests(TestCase):
    def test_sr810_uses_cr_terminator_on_safeserial_and_cancel_wait(self):
        """SR810 RS-232 replies end with CR (\\r), not LF (\\n), and dummy lock-ins implement close()."""
        calls = []

        class FakeSafeSerial:
            def query(self, cmd, size=128, terminator=b"\n"):
                calls.append((cmd, terminator))
                if cmd == b"*IDN?":
                    return b"Stanford_Research_Systems,SR810,1234,1.0\r"
                if cmd == b"*STB? 1":
                    return b"1\r"
                key = cmd.rstrip(b"?")
                return last_set.get(key, b"0") + b"\r"

            def write(self, cmd):
                if b" " in cmd:
                    k, v = cmd.split(b" ", 1)
                    last_set[k] = v

            def close(self):
                pass

        FakeSafeSerial.__name__ = "_SafeSerial"
        last_set = {}
        fake_port = FakeSafeSerial()
        cancel_ev = Event()
        with patch("utilities.safe_serial.SafeSerial", return_value=fake_port):
            dev = SR810("COM9", cancelled=cancel_ev)
            self.assertTrue(calls)
            # SR810 must terminate on \r (not block waiting for \n)
            self.assertTrue(all(term == b"\r" for _, term in calls), calls)
            dev.close()

        # SR860 keeps \n terminator
        calls.clear()
        last_set.clear()
        with patch("utilities.safe_serial.SafeSerial", return_value=FakeSafeSerial()):
            # Override IDN for SR860
            orig_q = FakeSafeSerial.query
            FakeSafeSerial.query = lambda self_s, cmd, size=128, terminator=b"\n": (
                calls.append((cmd, terminator)) or (
                    b"Stanford_Research_Systems,SR860,1234,1.0\r\n" if cmd == b"*IDN?"
                    else (last_set.get(cmd.rstrip(b"?"), b"0") + b"\n")
                )
            )
            try:
                dev860 = SR860("COM10", cancelled=Event())
                self.assertTrue(all(term == b"\n" for _, term in calls), calls)
                dev860.close()
            finally:
                FakeSafeSerial.query = orig_q

        # Dummy lock-ins must expose close()
        d1, d2 = SR810_DUMMY(), SR860_DUMMY()
        d1.close()
        d2.close()

    def test_mp789_and_mp792_monitor_does_not_clear_moving_before_step_command(self):
        """Background monitor must not poll ^ and clear _moving while pre-move setup is running."""
        dev = MP_789A_4.__new__(MP_789A_4)
        dev._position = 0
        dev._moving = True
        dev._poll_armed = False
        dev._homing = False
        dev._backlash_lock = False
        dev._move_speed_mult = 1.0
        dev.stop_queued = 0
        dev._shutdown = Mock()
        dev._shutdown.wait.side_effect = [False, True]
        dev._is_moving = Mock(return_value=False)

        # While _moving is True (claimed by move_to) but _poll_armed is False (step cmd not sent yet),
        # movement_status_thread must NOT call _is_moving() or clear dev._moving!
        dev.movement_status_thread()
        dev._is_moving.assert_not_called()
        self.assertTrue(dev._moving)

        # Empty timeout on move command must raise TimeoutError instead of advancing open-loop position
        dev._moving = False
        dev.s = Mock()
        dev._enact_speed_factor = Mock()
        dev.s.xfer.side_effect = [b"] 0\r\n#\r\n", b""]
        with patch.object(MP_789A_4, "WR_DLY", 0):
            with self.assertRaises(TimeoutError):
                dev.move_relative(50)
        self.assertEqual(dev._position, 0)

    def test_mp792_detect_axes_uses_bitmask_not_substring(self):
        """Status 194 (0xC0 | 0x02) has disconnected bits 0xC0 set and must NOT mark axis alive."""
        dev = MP_792.__new__(MP_792)
        dev.num_axes = 4
        dev.axis_alive = [False] * 4
        dev.s = Mock()
        # Axis 2 -> 0 (alive), others -> 194 (0xC0 | 0x02, disconnected!)
        responses = {
            b"A16": b"] 0\r\n#\r\n",
            b"A0": b"] 194\r\n#\r\n",
            b"A24": b"] 192\r\n#\r\n",
            b"A8": b"] 195\r\n#\r\n",
        }
        dev.s.xfer.side_effect = lambda cmds, **kw: responses[cmds[0]]
        dev._detect_axes()
        self.assertEqual(dev.axis_alive, [False, False, True, False])

    def test_motion_controller_offset_or_settled_move_does_not_falsely_report_moving(self):
        """Changing offset or finishing a move must not cause 4-5s of false is_moving() == True."""
        ctrl = middleware.MotionController.__new__(middleware.MotionController)
        ctrl._steps_per_value = 100.0
        ctrl._offset = 0.0
        ctrl._multi_axis = False
        ctrl._motor_ctrl = Mock()
        ctrl._motor_ctrl.get_position.return_value = 1000
        ctrl._motor_ctrl.is_moving.return_value = False
        ctrl._worker = None
        ctrl._motion_error = None
        ctrl._moving = False
        ctrl._homing = False
        ctrl._state_lock = None
        from collections import deque
        ctrl._position_history = deque([0.0] * 5, maxlen=5)

        ctrl.set_offset(5.0)
        pos = ctrl.get_position()
        self.assertAlmostEqual(pos, 5.0)
        self.assertFalse(ctrl.is_moving())

    def test_publish_new_falls_back_when_hardlink_unsupported(self):
        """exFAT / FAT32 / SMB filesystems raising EOPNOTSUPP on os.link must still publish atomically."""
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "scan.part"
            dst = root / "scan.csv"
            src.write_text("130.0,12.5\n", encoding="utf-8")
            with patch("os.name", "posix"), \
                 patch("os.link", side_effect=OSError(errno.EOPNOTSUPP, "Operation not supported")):
                publish_new(src, dst)
            self.assertFalse(src.exists())
            self.assertEqual(dst.read_text(encoding="utf-8"), "130.0,12.5\n")

    def test_safe_serial_sets_write_timeout_and_ki_requires_explicit_port(self):
        """SafeSerial must set write_timeout and KI_Picoammeter(None) must not probe all system ports."""
        with patch("utilities.safe_serial.serial.Serial") as serial_cls:
            inst = safe_serial._SafeSerial("COM88", 9600, timeout=1.5)
            _, kwargs = serial_cls.call_args
            self.assertIn("write_timeout", kwargs)
            self.assertIsNotNone(kwargs["write_timeout"])
            inst._close_unregistered()

        with patch("utilities.ports_finder.find_serial_ports", return_value=["COM1", "COM2"]) as finder, \
             patch("utilities.safe_serial.SafeSerial") as open_port:
            with self.assertRaises((ValueError, RuntimeError)):
                KI_Picoammeter(3, None)
            open_port.assert_not_called()

    def test_config_sanitizes_nan_inf_and_out_of_range_model_index(self):
        """load_config must reject/sanitize NaN/inf floats and out-of-range modelIndex."""
        with TemporaryDirectory() as tmp:
            ini = Path(tmp) / "config.ini"
            config_mod.reset_config(str(ini))
            txt = ini.read_text(encoding="utf-8")
            txt = txt.replace("gratingDensity = 1200.0", "gratingDensity = nan")
            txt = txt.replace("modelIndex = 0", "modelIndex = 999")
            ini.write_text(txt, encoding="utf-8")
            loaded = config_mod.load_config(str(ini), True)
            import math
            self.assertTrue(math.isfinite(loaded["gratingDensity"]))
            self.assertEqual(loaded["modelIndex"], 0)

    def test_frozen_meipass_asset_resolution(self):
        """Frozen builds must resolve bundled assets via sys._MEIPASS when present."""
        with TemporaryDirectory() as tmp:
            with patch("sys._MEIPASS", tmp, create=True), patch("sys.frozen", True, create=True):
                self.assertEqual(typography._resource_root(), Path(tmp))
                self.assertEqual(appearance._resource_root(), Path(tmp))
                self.assertEqual(profile_ui._resource_root(), Path(tmp))


class V4UiAndPerfHardeningTests(WindowCase):
    def tearDown(self):
        theme.set_theme(False, persist=False)
        super().tearDown()

    def test_close_before_main_boot_does_not_raise_pulse_timer_error(self):
        """Closing MMC_Main while still in Device Manager (before _show_main_gui) must not crash."""
        w = self.window
        self.assertFalse(w.main_gui_booted)
        with patch.object(w, "QMessageBoxYNC", return_value=1):
            ev = QCloseEvent()
            w.closeEvent(ev)
            self.assertTrue(ev.isAccepted())

    def test_dark_mode_messagebox_and_inputdialog_have_dark_surface_contrast(self):
        """QMessageBox and QInputDialog parented to MMC_Main must receive dark background in dark mode."""
        w = self.boot()
        theme.set_theme(True, persist=False)
        self.app.processEvents()
        mb = QMessageBox(w)
        mb.setText("暗室对比度测试")
        mb.ensurePolished()
        bg = mb.palette().color(mb.backgroundRole())
        self.assertLess(bg.lightness(), 80, f"Expected dark QMessageBox background, got {bg.name()}")
        mb.deleteLater()

        inp = QInputDialog(w)
        inp.ensurePolished()
        ibg = inp.palette().color(inp.backgroundRole())
        self.assertLess(ibg.lightness(), 80, f"Expected dark QInputDialog background, got {ibg.name()}")
        inp.deleteLater()

    def test_history_fill_details_reuses_column_layout_and_shows_problem_and_guards_header(self):
        """HistoryPage must not leak ColumnLayout filters, must show problem banner, and must guard header import."""
        w = self.boot()
        r = w.recipe
        ws = w.workspace
        r.run_mode.click()
        r.sample.setText("S-HARDEN")
        r.sizebox.setText("2 inch")
        r.operator.setText("QA")
        r.pick.setCurrentIndex(1)
        r.launch()
        for _ in range(18):
            if r.session.state == "confirm":
                r.session.confirm()
            r.session.tick(500)
        r.refresh()

        ws.show_page(2)
        self.app.processEvents()
        page = ws.extra[2]

        for _ in range(4):
            page.fill_details()
        layouts_before = page.details.findChildren(ColumnLayout)
        self.assertEqual(len(layouts_before), 1)

        # Switch to 11-column UV comparison and resize: column widths must not be overwritten to 96px by leaked 7-col filter
        page.comparison = [tuple(row) + (60.0, 55.0, 57.5, -1.2) for row in page.data]
        page.fill_details()
        self.assertEqual(len(page.details.findChildren(ColumnLayout)), 1)
        w.resize(1440, 900)
        self.app.processEvents()
        self.assertNotEqual(page.details.columnWidth(0), page.details.columnWidth(1))

        # Corrupted raw scan must make problem label visible
        page.comparison = None
        page.tabs.setCurrentIndex(1)
        sel0 = page.record["selected"][0]
        csv_p = r.session.folder / sel0["path"]
        csv_p.write_text("corrupted", encoding="utf-8")
        page.draw_raw()
        self.assertFalse(page.problem.isHidden())

        # Header import button must catch exceptions via guard instead of crashing
        with patch.object(page, "import_measurements", side_effect=ValueError("损坏的旧记录")), \
             patch.object(QMessageBox, "warning") as warn_mock:
            ws.hdr_hist_import.click()
            self.assertTrue(warn_mock.called)

    def test_library_imported_subtitle_theme_toggle_wavelength_and_nan_log_scale(self):
        """Imported record draft shows source filename; theme toggle updates wavelength color; log scale handles NaN breaks."""
        from measurement.record_recipe import read_recipe
        from test_record_recipe import SOURCE

        w = self.boot()
        ws = w.workspace
        ws.show_page(1)
        self.app.processEvents()
        lib = ws.extra[1]
        data = read_recipe(SOURCE)
        lib.editing(True)
        lib.load(data, "draft")
        self.assertIn(SOURCE.name, lib.subtitle.text())
        lib.editing(False)

        # Theme toggle updates wavelength readout color without requiring resize
        ws.show_page(0)
        self.app.processEvents()
        theme.set_theme(True, persist=False)
        self.app.processEvents()
        self.assertIn(theme.DARK["accent"].lower(), ws.stats[0].styleSheet().lower())

        # Positive curve with NaN band breaks must use 'log' scale, not 'symlog'
        canvas = w.display.canvas
        canvas.update_plots([([130.0, 220.0, float("nan"), 220.0, 300.0], [55.0, 60.0, float("nan"), 60.2, 70.0], "AVE", "k1")])
        canvas.toolbar.toggle_log(True)
        self.assertEqual(canvas.axes.get_yscale(), "log")
        canvas.toolbar.toggle_log(False)

    def test_dmw_reconnect_visible_despite_apt_error_and_set_pill_skips_noop_repolish(self):
        """Serial station profile must still show auto-reconnect checkbox when Kinesis is absent."""
        w = self.window
        prof = synthetic_profile()
        with patch("middleware.find_all_ports", return_value=["COM97 serial", "COM98 serial", "COM99 serial"]):
            middleware.ports_finder.apt_error = "Thorlabs Kinesis not installed"
            try:
                w.devman_list_devices()
                w.profiles.select(prof)
                self.app.processEvents()
                self.assertFalse(w.profiles.reconnect.isHidden())
            finally:
                middleware.ports_finder.apt_error = ""

        # set_pill must not call repolish when pill kind is unchanged
        lbl = QLabel("测试")
        set_pill(lbl, "ok")
        with patch("utilities_qt.widgets.repolish") as rep_mock:
            set_pill(lbl, "ok")
            rep_mock.assert_not_called()
            set_pill(lbl, "warn")
            rep_mock.assert_called_once()
