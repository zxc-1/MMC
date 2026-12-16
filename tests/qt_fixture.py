"""Use the normal device manager, without opening ports or reading user settings."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch


class WindowCase(TestCase):
    def setUp(self):
        import mmc
        from utilities_qt.widgets import app_instance
        self.app = app_instance()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.errors = []
        def warn(*args):
            self.errors.append(args)
        for p in (patch.object(mmc,'appDir',str(self.root)),
                  patch.object(mmc,'application',self.app,create=True),
                  patch.object(mmc.os.path,'expanduser',return_value=str(self.root)),
                  patch.object(mmc.log,'logging_to_file',return_value=True),
                  patch.object(mmc.log,'LOG_LEVEL_TERMINAL',99),
                  patch('serial.Serial',side_effect=AssertionError("opened a real port")),
                  patch('serial.tools.list_ports.comports',return_value=[]),
                  patch.object(mmc.MMC_Main,'QMessageBoxCritical',side_effect=warn),
                  patch.object(mmc.MMC_Main,'QMessageBoxWarning',side_effect=warn),
                  patch.object(mmc.MMC_Main,'QMessageBoxYNC',return_value=1)):
            p.start()
            self.addCleanup(p.stop)
        self.window = mmc.MMC_Main(self.app,recipe_root=self.root)
        self.addCleanup(self.cleanup_window)
        self.app.processEvents()

    def wait_for(self, condition, seconds=5):
        end = monotonic()+seconds
        while monotonic()<end:
            self.app.processEvents()
            if condition():
                return
            sleep(.005)
        self.fail(f"timeout, dialogs {self.errors}")

    def await_render(self, recipe, condition):
        def rendered():
            recipe.tick()
            return condition()
        self.wait_for(rendered)

    def cleanup_window(self):
        w=self.window
        w.device_timer.stop()
        if getattr(w, "recipe", None) is not None:
            w.recipe.timer.stop()
            session = w.recipe.session
            if session and session.state in ("scanning", "stopping"):
                session.stop()
                session.worker.join(4)
                self.assertFalse(session.worker.is_alive())
                w.recipe.workflow.poll()
        if w.connecting_devices:
            w.connect_devices_thread.cancel()
        w.connect_devices_thread.wait(2000)
        w.update_position_displays_thread.quit()
        w.update_position_displays_thread.wait(2000)
        w.dmw.hide()
        w.hide()
        w.deleteLater()
        self.app.processEvents()

    def boot(self):
        w=self.window
        w.dmw.dum_checkbox.setChecked(True)
        w.dmw.acc_button.click()
        self.wait_for(lambda: w.main_gui_booted)
        self.assertEqual(self.errors,[])
        return w
