"""Regression tests for Phase 4 audit fixes: logging, INI persistence, packaging, and dead-code cleanup."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from instruments.mcpherson import McPherson
from tools import stage_windows
from tools.windows_launcher import build as launcher_build
from utilities import config, log, port_probe, version


class Phase4AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_logger_routes_terminal_to_stderr_and_finish_clears_file(self):
        orig_term = log.LOG_LEVEL_TERMINAL
        orig_file = log.LOG_LEVEL_FILE
        orig_max = log.MAX_DIR_SIZE
        self.addCleanup(log.finish)
        def restore_levels():
            log.LOG_LEVEL_TERMINAL = orig_term
            log.LOG_LEVEL_FILE = orig_file
            log.MAX_DIR_SIZE = orig_max
        self.addCleanup(restore_levels)

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        log_dir = self.root / "logs"
        with patch.object(sys, "stdout", out_buf), patch.object(sys, "stderr", err_buf):
            log.LOG_LEVEL_TERMINAL = 0
            log.LOG_LEVEL_FILE = 0
            log.register(log_dir=log_dir)
            self.assertTrue(log.logging_to_file())
            log.info("真空紫外测试 128nm")
            log.finish()
            self.assertFalse(log.logging_to_file())

        self.assertEqual(out_buf.getvalue(), "")
        self.assertIn("真空紫外测试 128nm", err_buf.getvalue())
        files = list(log_dir.glob("*.txt"))
        self.assertEqual(len(files), 1)
        self.assertIn("真空紫外测试 128nm", files[0].read_text(encoding="utf-8"))

    def test_logger_survives_corrupt_log_cfg_and_blocked_cwd_logs(self):
        orig_term = log.LOG_LEVEL_TERMINAL
        orig_file = log.LOG_LEVEL_FILE
        orig_max = log.MAX_DIR_SIZE
        self.addCleanup(log.finish)
        def restore_levels():
            log.LOG_LEVEL_TERMINAL = orig_term
            log.LOG_LEVEL_FILE = orig_file
            log.MAX_DIR_SIZE = orig_max
        self.addCleanup(restore_levels)

        bad_cfg = self.root / "log.cfg"
        bad_cfg.write_text(
            "LOG_LEVEL_TERMINAL = not_an_int\nLOG_LEVEL_FILE = bad\nMAX_DIR_SIZE = oops\n",
            encoding="utf-8",
        )
        with patch.object(sys, "stderr", io.StringIO()):
            self.assertFalse(log._parse_log_cfg(bad_cfg))

        # Block './logs' by placing a regular file named 'logs' in CWD.
        blocker = self.root / "logs"
        blocker.write_text("not a directory", encoding="utf-8")
        fallback_appdata = self.root / "appdata"
        old_cwd = os.getcwd()
        os.chdir(self.root)
        try:
            with patch.dict(os.environ, {"LOCALAPPDATA": str(fallback_appdata)}), \
                 patch.object(sys, "stderr", io.StringIO()):
                log.register()
                self.assertTrue(log.logging_to_file())
                log.info("fallback log ok")
                log.finish()
        finally:
            os.chdir(old_cwd)
        self.assertTrue(list((fallback_appdata / "MMC" / "logs").glob("*.txt")))

    def test_config_reset_interpolation_utf8_gbk_and_corrupt_field_defaults(self):
        with patch.object(os.path, "expanduser", return_value=str(self.root)):
            config.reset_config(str(self.root))
        ini_path = self.root / "config.ini"
        self.assertTrue(ini_path.is_file())

        tricky_dir = str(self.root / "数据_100%_raw" / "%USERPROFILE%" / "中文目录")
        config.save_config(str(ini_path), mes_sign=-1, data_save_directory=tricky_dir)
        loaded = config.load_config(str(ini_path), True)
        self.assertEqual(loaded["measurementSign"], -1)
        self.assertEqual(loaded["dataSaveDirectory"], tricky_dir)

        # Legacy Windows GBK config file compatibility
        gbk_ini = self.root / "legacy_gbk.ini"
        text = ini_path.read_text(encoding="utf-8").replace(tricky_dir, "D:/测量数据/样品A")
        gbk_ini.write_bytes(text.encode("gb18030"))
        gbk_loaded = config.load_config(str(gbk_ini), True)
        self.assertEqual(gbk_loaded["dataSaveDirectory"], "D:/测量数据/样品A")

        # Corrupt individual fields must fall back cleanly without UnboundLocalError
        corrupt_text = (
            ini_path.read_text(encoding="utf-8")
            .replace("gratingdensity = 1200.0", "gratingdensity = invalid")
            .replace("zerooffset = 1", "zerooffset = bad_angle")
            .replace("measurementsign = -1", "measurementsign = 99")
            .replace("modelindex = 0", "modelindex = -7")
        )
        self.assertIn("measurementsign = 99", corrupt_text)
        self.assertIn("gratingdensity = invalid", corrupt_text)
        corrupt_ini = self.root / "corrupt_fields.ini"
        corrupt_ini.write_text(corrupt_text, encoding="utf-8")
        repaired = config.load_config(str(corrupt_ini), True)
        self.assertEqual(repaired["gratingDensity"], 1200.0)
        self.assertEqual(repaired["zeroOffset"], 1.0)
        self.assertEqual(repaired["measurementSign"], 1)
        self.assertEqual(repaired["modelIndex"], 0)

    def test_devman_config_missing_returns_dict_and_corrupt_does_not_crash_ui(self):
        from utilities_qt import device_manager

        missing = self.root / "devman.ini"
        created = config.load_config_devman(str(missing))
        self.assertIsInstance(created, dict)
        self.assertTrue(missing.is_file())
        self.assertEqual(created["numDetectors"], 1)

        corrupt = self.root / "corrupt_devman.ini"
        corrupt.write_text("[BROKEN]\nfoo=bar\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            config.load_config_devman(str(corrupt))
        self.assertEqual(corrupt.read_text(encoding="utf-8"), "[BROKEN]\nfoo=bar\n")

        host = MagicMock()
        self.assertIsNone(device_manager.restore_layout(host, str(corrupt)))
        self.assertEqual(corrupt.read_text(encoding="utf-8"), "[BROKEN]\nfoo=bar\n")

        fallback = self.root / "fallback_cfg"
        resolved = config.resolve_settings_dir(str(self.root / "nonexistent_ro_dir"), str(fallback))
        self.assertEqual(resolved, str(fallback))
        self.assertTrue(fallback.is_dir())

    def test_mcpherson_get_steps_per_nm_validation_and_single_string_error(self):
        val = McPherson.get_steps_per_nm(18000, "225", 1200)
        self.assertAlmostEqual(val, (18000 * 1200) / 3000)
        self.assertAlmostEqual(McPherson().get_steps_per_nm(18000, "225", 1200), val)

        with self.assertRaises(RuntimeError) as ctx:
            McPherson.get_steps_per_nm(18000, "272", 999)
        self.assertEqual(len(ctx.exception.args), 1)
        self.assertIsInstance(ctx.exception.args[0], str)
        self.assertIn("272", ctx.exception.args[0])

        with self.assertRaises(ValueError):
            McPherson.get_steps_per_nm(0, "225", 1200)
        with self.assertRaises(ValueError):
            McPherson.get_steps_per_nm(18000, "225", -100)

    def test_port_probe_preserves_pythonw_without_sibling_and_surfaces_crash_stderr(self):
        fake_pythonw = self.root / "isolated" / "pythonw.exe"
        fake_pythonw.parent.mkdir(parents=True)
        fake_pythonw.write_bytes(b"stub")

        ok = subprocess.CompletedProcess([], 0, json.dumps(["COM3"]).encode("ascii"), b"")
        with patch.object(sys, "executable", str(fake_pythonw)), \
             patch.object(sys, "frozen", False, create=True), \
             patch("subprocess.run", return_value=ok) as run_mock:
            self.assertEqual(port_probe.query("COM"), ["COM3"])
            self.assertEqual(run_mock.call_args.args[0][0], str(fake_pythonw))

        crash = subprocess.CompletedProcess([], 3, b"", b"first line\nfatal DLL init error\n")
        with patch.object(sys, "stderr", io.StringIO()), \
             patch("subprocess.run", return_value=crash):
            with self.assertRaises(OSError) as ctx:
                port_probe.query("KST")
            self.assertIn("0x00000003", str(ctx.exception))
            self.assertIn("fatal DLL init error", str(ctx.exception))

    def test_launcher_version_sync_and_stage_windows_nested_destination(self):
        self.assertEqual(launcher_build.read_mmc_version(), version.__version__)
        main_c = (stage_windows.ROOT / "tools" / "windows_launcher" / "main.c").read_text(encoding="utf-8")
        self.assertNotIn("0.9.9-rc3", main_c)
        self.assertIn("--self-test", main_c)
        self.assertIn("status == 2", main_c)

        # Verify stage_windows creates missing parent directories and ignores __pycache__
        from tests.test_windows_stage import PortableRuntime
        case = PortableRuntime("test_existing_bridge_is_reused_and_only_staged_bindings_change")
        case.setUp()
        try:
            case.bridge()
            pycache = case.app / "launcher" / "__pycache__"
            pycache.mkdir(parents=True)
            (pycache / "stale.cpython-312.pyc").write_bytes(b"pyc")
            case.out = case.root / "deep" / "nested" / "MMCS"
            case.stage()
            self.assertTrue((case.out / "MMCS.exe").is_file())
            self.assertFalse((case.out / "app" / "launcher" / "__pycache__").exists())
        finally:
            case.doCleanups()

    def test_kst_and_safe_serial_do_not_deadlock_when_gc_collects_inside_lock(self):
        import gc
        from drivers.tl_kst101 import ThorlabsKST101

        class CycleHolder:
            def __init__(self, dev):
                self.dev = dev
                self.self_ref = self

        stale = ThorlabsKST101.__new__(ThorlabsKST101)
        stale._dev = None
        stale._polling = False
        stale.serial = "26000099"
        holder = CycleHolder(stale)
        del stale
        del holder

        with ThorlabsKST101.LOCK:
            gc.collect()


if __name__ == "__main__":
    unittest.main()
