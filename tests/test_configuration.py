from pathlib import Path
import unittest
from unittest.mock import patch,MagicMock
from tempfile import TemporaryDirectory


class ConfigTests(unittest.TestCase):
    def test_classic_starts_without_hardware(self):
        from utilities_qt.widgets import app_instance
        app=app_instance()
        m=self.mmc
        with patch.object(m,'appDir',str(self.root)),patch.object(m,'application',app,create=True), \
                patch.object(m.mw,'find_all_ports',return_value=[]), \
                patch.object(m.log,'logging_to_file',return_value=True), \
                patch.object(m.log,'debug'),patch.object(m.log,'info'), \
                patch.object(m.os.path,'expanduser',return_value=str(self.root)), \
                patch.object(m.MMC_Main,'QMessageBoxCritical',side_effect=AssertionError('startup error')):
            w=m.MMC_Main(app,str(Path(m.exeDir)/'ui'/'main_window.ui'))
            self.assertTrue(w.dmw.isVisible())
            self.assertFalse(w.connecting_devices)
            w.device_timer.stop()
            # The same application also runs the modal dialog tests.
            with patch.object(app, "quit") as quit_app:
                w.dmw.close()
                quit_app.assert_called_once()
            w.deleteLater()

    def setUp(self):
        import mmc
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.mmc=mmc

    def test_damaged_device_config_survives(self):
        path=self.root/'devman.ini'
        path.write_text('[OTHER]\nport=COM4')
        with self.assertRaises(ValueError):
            self.mmc.load_config_devman(str(path))
        self.assertIn('COM4',path.read_text())

    def test_never_reset_on_read_error(self):
        with patch.object(self.mmc,'load_config',side_effect=OSError('read')),patch.object(self.mmc,'reset_config') as reset:
            with self.assertRaises((RuntimeError,OSError)):
                self.mmc.MMC_Main.load_config(MagicMock(),str(self.root),False)
            reset.assert_not_called()

    def test_saved_calibration_wins(self):
        w=MagicMock(model_index=0,grating_density=1200,md_sp=5319.22)
        self.mmc.MMC_Main.calculate_and_apply_steps_per_nm(w)
        w.motion_controllers.main_drive_axis.set_steps_per_value.assert_called_once_with(5319.22)
