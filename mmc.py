#
# @file mmc.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief The MMC GUI and program.
# @version See Git tags for version information.
# @date 2022.08.03
#
# @copyright Copyright (c) 2022
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
#

"""Single MMC entry point and Qt main window."""

import faulthandler
import sys

# The Windows launcher captures stderr. Imports themselves can fail in native code.
if sys.stderr is not None:
    faulthandler.enable()

if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--port-probe':
    from utilities.port_probe import main as probe_ports
    probe_ports(sys.argv[2])
    raise SystemExit(0)

from PyQt5 import QtCore
from utilities import log
from utilities import motion_controller_list as mcl
from utilities_qt import panels, settings_actions
from utilities_qt import axis_actions, connect_devices, device_manager, machine_settings
from utilities_qt import update_position_displays
import webbrowser
from utilities.config import load_config_devman, save_config_devman, load_config, reset_config, resolve_settings_dir
from utilities_qt.plot import MplCanvas
from utilities_qt.scan_events import ScanEvents, _in_run
import weakref
from PyQt5 import QtGui
from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QMainWindow, QMessageBox, QPushButton
from PyQt5.QtCore import pyqtSignal, QEvent, QTimer, QPropertyAnimation, QEasingCurve
from PyQt5 import uic
import os
import subprocess
from pathlib import Path

# Obtains the executable directory (as exeDir) and the application directory (as appDir) for future use.
try:
    exeDir = sys._MEIPASS
except Exception:
    exeDir = str(Path(__file__).resolve().parent)

if getattr(sys, 'frozen', False):
    appDir = os.path.dirname(sys.executable)
elif __file__:
    appDir = os.path.dirname(__file__)


from utilities_qt.bootstrap import drivers as mw, runtime

if not QApplication.instance():
    QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

# Setup fonts variables.
digital_7_italic_22 = None
digital_7_16 = None

def _has_enabler(filename: str) -> bool:
    return any(
        os.path.isfile(candidate)
        for candidate in (filename, os.path.join(appDir, filename), os.path.join(exeDir, filename))
    )


# Determines which enabler files exist - these will enable certain experimental or advanced sections of the program.
SHOW_FILTER_WHEEL = _has_enabler('enable.exp')
# SHOW_SAMPLE_MOVEMENT = os.path.isfile('enable.adv')
SHOW_SAMPLE_MOVEMENT = True
# SHOW_DETECTOR_ROTATION = os.path.isfile('enable.adv')
SHOW_DETECTOR_ROTATION = True
ALLOW_DUMMY_MODE = _has_enabler('enable.dev')

# Classes.

# The main MMC program and GUI class.
class MMC_Main(QMainWindow, ScanEvents):
    # STARTUP PROCEDURE
    # Begins by starting the Device Manager window.
    # Once devices are selected and connected, the Main GUI window is launched.

    # MMC_Main.__init__() --> show_window_device_manager() >>> emits device_manager_ready_signal
    # --> autoconnect_devices() >>> emits devices_auto_connected_signal
    # --> devices_auto_connected()
    # IF devices connected --> _show_main_gui()
    # ELSE allow user to interact w/ device manager

    SIGNAL_device_manager_ready = pyqtSignal()

    EXIT_CODE_FINISHED = 0
    EXIT_CODE_REBOOT = 1

    # Destructor
    def __del__(self):
        if not getattr(self, '_initialized', False):
            return
        if self.motion_controllers is not None:
            del self.motion_controllers
        if self.mtn_ctrls is not None:
            del self.mtn_ctrls
        if self.detectors is not None:
            del self.detectors
        if self.dev_finder is not None:
            self.dev_finder.done = True
            del self.dev_finder

    # Constructor
    def __init__(self, application, uiresource=None, *, recipe_root=None):
        from utilities_qt.typography import configure
        configure(application)
        super().__init__()
        self.application = application
        self.recipe_root = recipe_root or Path(appDir) / 'MMC-Station'
        self.runtime = runtime(self.recipe_root)
        self.station = self.runtime.station
        self.operations = self.runtime.operations
        self.heartbeat = self.runtime.heartbeat
        self.recipe = None
        self.station_controls = None
        self.settings_dir = resolve_settings_dir(
            appDir,
            QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppConfigLocation),
        )
        self.global_scan_id = 0
        self.scan_start_delay = 0.0
        self.detection_delay = 0.0
        self.per_detection_averages = 1

        self.git_hash = 'R'
        if (Path(exeDir) / '.git').exists():
            try:
                self.git_hash = subprocess.check_output(
                    ['git', 'rev-parse', '--short', 'HEAD'], cwd=exeDir, timeout=3
                ).decode('ascii').strip()
            except (OSError, subprocess.SubprocessError) as error:
                log.warn("Cannot read build revision", error)

        self.selected_config_save_path = os.path.expanduser(
            '~/Documents') + '/mcpherson_mmc/config.ini'

        # Handles the initial showing of the UI.
        self.mtn_ctrls = []
        self.detectors = []

        self.connect_devices_thread = connect_devices.ConnectDevices(
            weakref.proxy(self))

        self.update_position_displays_thread = update_position_displays.UpdatePositionDisplays(
            self.receive_positions)


        self._startup_args = self.application.arguments()

        uic.loadUi(uiresource or str(Path(exeDir) / 'ui' / 'main_window.ui'), self)

        self.setWindowIcon(QtGui.QIcon(exeDir + '/res/faviconV2.png'))

        self.SIGNAL_device_manager_ready.connect(self.connect_devices)

        self.main_gui_booted = False
        self.dmw = None
        self.show_window_device_manager()
        self.dev_finder = None

        self.scan_queue = None

        self.motion_controllers = mcl.MotionControllerList()
        self._initialized = True

        # Load Configuration File
        
        self.movement_sensitive_buttons_disabled = False

        self.movement_mults_load_success = False
        self.load_config(self.settings_dir, False)

        self.manual_position = 0  # 0 nm
        self.startpos = 0
        self.stoppos = 0
        self.steppos = 0.1

        self.reference_order_meas_ref = True
        QTimer.singleShot(0, self.profiles.startup)

    @property
    def connecting_devices(self):
        return self.runtime.link.connecting

    @property
    def moving(self):
        return self.runtime.motion.moving

    @moving.setter
    def moving(self, active):
        self.runtime.motion.set_moving(active)

    @property
    def homing_started(self):
        return self.runtime.motion.homing

    def eventFilter(self, source, event):
        if source is self.dmw and self.connecting_devices and (
                event.type() == QEvent.Close or
                (event.type() == QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape)):
            self.cancel_connect_devices()
            event.ignore()
            return True
        if event.type() == QEvent.Wheel:
            return True
        return super().eventFilter(source, event)

    # Screen shown during startup to disable premature user interaction as well as handle device-not-found issues.
    def show_window_device_manager(self):
        if self.dmw is None:
            device_manager.setup(self, exeDir + "/ui/device_manager.ui", exeDir, ALLOW_DUMMY_MODE)
        else:
            self.dmw.show()

    def device_manager_closed(self):
        if not self.main_gui_booted and not self.connecting_devices:
            if self.device_timer is not None:
                self.device_timer.stop()
            if self.connect_devices_thread.isRunning():
                self.connect_devices_thread.wait(5000)
            self.application.quit()

    def closeEvent(self, event):
        if getattr(self, "recipe", None) and self.recipe.exports.busy:
            event.ignore()
            self.statusBar().showMessage("Excel 正在导出，完成后可关闭窗口", 5000)
            return
        blocker = self.runtime.close_blocker
        if blocker:
            event.ignore()
            self.QMessageBoxWarning(*blocker)
            return
        if self.station_controls:
            from utilities_qt.exit_position import allow_exit
            event.ignore()
            if not allow_exit(self):
                return
        answer = 1 if self.station_controls else self.QMessageBoxYNC(
            'Exit Confirmation', "Do you want to save all current settings and values?")
        event.ignore()
        if answer == 0:
            log.info('Exiting program and saving current configuration.')
            try:
                self.save_config(os.path.join(self.settings_dir, 'config.ini'))
            except Exception as exc:
                log.error('Failed to save configuration on exit:', exc)
                self.QMessageBoxWarning("保存配置失败", f"未能写入配置文件，将继续断开设备并退出：\n{exc}")
            event.accept()
        elif answer == 1:
            log.info('Exiting program without saving current configuration.')
            event.accept()
        else:
            log.info('Canceling program exit.')
        if event.isAccepted():
            pos_running = self.update_position_displays_thread.isRunning()
            try:
                self.runtime.release_run()
                if pos_running:
                    self.update_position_displays_thread.quit()
                    self.update_position_displays_thread.wait()
                self.connect_devices_thread.disconnect()
            except Exception as exc:
                if pos_running and not self.station_controls:
                    self.update_position_displays_thread.start()
                event.ignore()
                self.QMessageBoxCritical("断开设备失败", str(exc))
            else:
                if getattr(self, "pulse_timer", None) is not None:
                    self.pulse_timer.stop()
                if getattr(self, "device_timer", None) is not None:
                    self.device_timer.stop()
                if getattr(self, "scan_remaining_timer", None) is not None:
                    self.scan_remaining_timer.stop()
                if getattr(self, "recipe", None) is not None:
                    self.recipe.timer.stop()
                    if hasattr(self.recipe, "workspace"):
                        self.recipe.workspace.clock.stop()
                        dev_page = self.recipe.workspace.extra.get(3)
                        if dev_page is not None and hasattr(dev_page, "wave"):
                            dev_page.wave.timer.stop()
                if getattr(self, "station_controls", None) is not None:
                    self.station_controls.timer.stop()

    def update_num_detectors_ui(self, force=False):
        self.num_detectors = self.dmw.num_detectors.value()
        self.detector_rows.resize(self.num_detectors, self.dev_list)

    def update_num_motion_controllers_ui(self, force=False):
        self.num_motion_controllers = self.dmw.num_motion_controllers.value()
        self.controller_rows.resize(self.num_motion_controllers, self.dev_list)

    def change_device_mode(self, offline):
        self.dmw_list = ''
        self.devman_list_devices()
        if offline:
            if hasattr(self, 'profiles'):
                self.profiles.clear()
            for i, combo in enumerate(self.detector_rows.ports):
                combo.setCurrentIndex(i+1)
                self.detector_rows.models[i].setCurrentIndex(0)
            for i, combo in enumerate(self.controller_rows.ports):
                combo.setCurrentIndex(i+1+self.num_detectors)
                self.controller_rows.models[i].setCurrentIndex(1 if i == 0 else 2)
        device_manager.sync_dmw_state(self)

    def connect_devices(self, *, automatic=False):
        device_manager.connect_devices(self, automatic=automatic)

    def cancel_connect_devices(self):
        if self.connecting_devices:
            self.connect_devices_thread.cancel()
            self.dmw.cancel_button.setEnabled(False)
            self._connect_devices_status("Cancelling after the current device operation…")
            device_manager.sync_dmw_state(self)

    def _connect_devices(self, connection):
        if connection is not self.runtime.link.pending:
            return
        try:
            accepted = self.runtime.link.accept(connection)
        except Exception as exc:
            self.QMessageBoxCritical("断开设备失败", str(exc))
            accepted = False
        if not accepted:
            self._connect_devices_failure_cleanup()
            return
        self.detectors = connection.detectors
        if connection.profile is not None:
            self.profiles.remember()
        self.num_detectors = len(self.detectors)
        self.mtn_ctrls = connection.axes
        self.dmw.cancel_button.setEnabled(False)
        self.dmw.acc_button.setEnabled(True)
        self.dmw.dum_checkbox.setEnabled(True)
        if getattr(self, "anim", None) is not None:
            self.anim.stop()
        self.dmw.loading_bar.setValue(0)
        self.dmw.current_loading_status.setText("")
        self.anim_dmw_load_spinner.stop()
        self.dmw.load_spinner.hide()
        self.device_timer.stop()
        device_manager.sync_dmw_state(self)
        self._show_main_gui(connection.dummy)

    def _connect_devices_failure_cleanup(self, connection=None):
        if connection is not None and not self.runtime.link.failed(connection):
            return
        self.dmw.dum_checkbox.setEnabled(True)
        if (not self.discovery_error and not mw.ports_finder.apt_error
                and not self.dmw.dum_checkbox.isChecked()):
            self.device_timer.start(10000)
        if getattr(self, "anim", None) is not None:
            self.anim.stop()
        self.dmw.loading_bar.setValue(0)
        self.dmw.cancel_button.setEnabled(False)
        self.dmw.acc_button.setEnabled(True)
        self.anim_dmw_load_spinner.stop()
        self.dmw.load_spinner.hide()
        device_manager.sync_dmw_state(self)

    def _connect_devices_status(self, message):
        self.dmw.current_loading_status.setText(message)

    def _connect_devices_progress_anim(self, value):
        if getattr(self, "anim", None) is not None:
            self.anim.stop()
        self.anim = QPropertyAnimation(
            targetObject=self.dmw.loading_bar, propertyName=b"value")
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.setStartValue(self.dmw.loading_bar.value())
        self.anim.setEndValue(value)
        self.anim.setDuration(5000)
        self.anim.start()

    def _show_main_gui(self, dummy: bool):
        if self.main_gui_booted:
            return
        from utilities_qt.window_setup import assemble
        assemble(self, dummy, exeDir, show_filter=SHOW_FILTER_WHEEL,
                 show_sample=SHOW_SAMPLE_MOVEMENT, show_detector=SHOW_DETECTOR_ROTATION)
        self.main_gui_booted = True
        self.show()
        self.dmw.close()

    def clear_all_graphs(self):
        self.display.clear_current()

    def config_import(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "导入配置", directory=self.selected_config_save_path,
            filter="MMC 配置 (*.ini *.csv)")
        if not path:
            return
        try:
            self.load_config(path, True)
        except Exception as error:
            self.QMessageBoxWarning("导入配置失败", str(error))

    def config_export(self):
        name, _ = QFileDialog.getSaveFileName(
            self, "导出配置", directory=self.selected_config_save_path, filter="MMC 配置 (*.ini)")
        if not name:
            return
        path = Path(name)
        if not path.suffix:
            path = Path(name + ".ini")
            if path.exists() and self.QMessageBoxQuestion(
                    "覆盖配置", f"已存在 {path.name}，确认覆盖？") != QMessageBox.Yes:
                return
        if path.suffix.lower() != ".ini":
            self.QMessageBoxWarning("导出配置失败", "请使用 .ini 扩展名。测量数据请用「保存选中记录」。")
            return
        try:
            self.save_config(str(path))
        except Exception as error:
            self.QMessageBoxWarning("导出配置失败", str(error))
        else:
            self.selected_config_save_path = str(path)

    # Triggered from QAction 'Save Current Config'.
    def config_save(self):
        answer = self.QMessageBoxQuestion(
            'Save Configuration', 'Save current configuration? This will override the configuration saved from the previous exit.')

        if answer == QMessageBox.Yes:
            try:
                self.save_config(os.path.join(self.settings_dir, 'config.ini'))
            except Exception as error:
                self.QMessageBoxWarning("保存配置失败", str(error))

    def save_config(self, path: str):
        from utilities_qt.configuration import save
        save(self, path)

    def load_config(self, path: str, is_import: bool):
        from utilities_qt.configuration import restore
        try:
            snapshot = load_config(path, is_import)
        except Exception as exc:
            if not is_import:
                raise RuntimeError(f"Configuration unreadable, original file retained: {path}") from exc
            self.QMessageBoxCritical("导入配置失败", f"请选择 MMC 的 INI 配置或旧版配置文件。\n{exc}")
            return
        restore(self, snapshot)

    def save_config_devman(self, path):
        device_manager.save_layout(self, path)

    def load_config_devman(self, path):
        return device_manager.restore_layout(self, path)

    def load_queue_file(self):
        queue_dir = next(
            (d for d in ('./queues', os.path.join(appDir, 'queues'), os.path.join(exeDir, 'queues')) if os.path.isdir(d)),
            './queues',
        )
        queueFileName, _ = QFileDialog.getOpenFileName(
            self, "Open Queue File", directory=queue_dir, filter='*.txt')

        if queueFileName == '':
            log.debug('No file selected.')
            self.QMessageBoxInformation(
                'No File Selected', 'No queue file was selected.')
            return

        try:
            from measurement.commands import read_queue
            self.scan_queue = read_queue(Path(queueFileName))
        except (OSError, UnicodeError) as exc:
            self.scan_queue = None
            self.QMessageBoxWarning("Queue", str(exc))

    def collapse_ref(self):
        panels.toggle(self, "ref", self.ref_area, self.ref_collap, reference=True)

    def collapse_mda(self):
        panels.toggle(self, "mda", self.main_drive_area, self.main_drive_area_collap)

    def collapse_fwa(self):
        panels.toggle(self, "fwa", self.filter_wheel_area, self.filter_wheel_area_collap)

    def collapse_sa(self):
        panels.toggle(self, "sa", self.sample_area, self.sample_area_collap)

    def collapse_da(self):
        panels.toggle(self, "da", self.detector_area, self.detector_area_collap)

    def devman_list_devices(self, first_time=False):
        device_manager.refresh(self)
        if first_time:
            device_manager.restore_layout(self, self.settings_dir + "/devman.ini")

    def set_ref(self):
        panels.set_ref(self)

    def set_ref1(self):
        panels.set_ref1(self)

    def set_ref2(self):
        panels.set_ref2(self)

    @property
    def reference_active(self):
        return self.reference is not None

    def reset_ref(self):
        panels.reset_ref(self)

    def toggle_ref(self):
        panels.toggle_ref(self)

    def enact_ref(self):
        panels.enact_ref(self)

    def delete_data_cb(self):
        index = self.table_tabs.currentIndex()
        if not self.manual_busy() and 0 <= index <= len(self.table_list):
            table = self.table_result if index == 0 else self.table_list[index - 1]
            table.delDataCb()

    def open_manual_hyperlink(self):
        from utilities_qt.help_view import show_document
        show_document(self, Path(exeDir) / "documentation" / "Recipe-Runs.md", "MMC 使用说明与现场验收")

    def open_original_manual(self):
        manual = Path(exeDir) / "documentation" / "manual.pdf"
        if not manual.is_file() or not webbrowser.open(manual.resolve().as_uri()):
            self.QMessageBoxWarning("无法打开原版手册", str(manual))

    def open_source_hyperlink(self):
        if not webbrowser.open("https://github.com/zxc-1/MMC"):
            self.QMessageBoxWarning("无法打开源代码", "https://github.com/zxc-1/MMC")

    def open_licensing_hyperlink(self):
        from utilities_qt.help_view import show_document
        show_document(self, Path(exeDir) / "COPYING", "许可协议")

    def home_all(self):
        axis_actions.request_home(self)

    def manual_home(self):
        axis_actions.request_home(self, "mda")

    def manual_home_smr(self):
        axis_actions.request_home(self, "sra")

    def manual_home_sma(self):
        axis_actions.request_home(self, "saa")

    def manual_home_smt(self):
        axis_actions.request_home(self, "sta")

    def manual_home_dmr(self):
        axis_actions.request_home(self, "dra")

    def autosave_dir_triggered(self):
        directory = QFileDialog.getExistingDirectory(
            self, '选择自动保存目录', self.data_save_directory, options=QFileDialog.ShowDirsOnly)
        if directory:
            self.data_save_directory = directory

    def invert_mes_toggled(self, state):
        if not self.scanRunning:
            self.mes_sign = -1 if state else 1
        else:
            blocked = self.invert_mes.blockSignals(True)
            self.invert_mes.setChecked(self.mes_sign == -1)
            self.invert_mes.blockSignals(blocked)

    def autosave_data_toggled(self, state):
        if not self.scanRunning:
            log.debug(f'autosave_data_bool was    {self.autosave_data_bool}')
            self.autosave_data_bool = state
            self.autosave_data.setChecked(self.autosave_data_bool)
            log.debug(f'autosave_data_bool set to {self.autosave_data_bool}')
        else:
            log.error('Cannot change autosave data setting while a scan is running.')
            blocked = self.autosave_data.blockSignals(True)
            self.autosave_data.setChecked(self.autosave_data_bool)
            self.autosave_data.blockSignals(blocked)

    def update_plots(self, det_idx: int, data: list, is_result: bool = False):
        self.display.draw_table(det_idx, data, is_result)

    @QtCore.pyqtSlot()
    def control_pulse(self):
        message = self.runtime.pulse(self.scan)
        axis_actions.warning(self, message)
        self.receive_exports()

    def receive_positions(self, generation, frame):
        if not self.update_position_displays_thread.current(generation):
            return
        update = self.runtime.observe(frame)
        if update.errors:
            for message in update.errors:
                log.error(message)
            self.statusBar().showMessage(" / ".join(update.errors))
        axis_actions.warning(self, update.warning)
        if update.home_finished:
            self.homing_finished()
        self.display_positions(list(update.positions))

    def update_axes_info(self, *state):
        self.runtime.motion.set_moving(any(state[1::3]) or any(state[2::3]))
        self.display_positions(list(state[::3]))

    def display_positions(self, positions):
        busy = self.scanRunning or self.moving
        self.disable_movement_sensitive_buttons(busy)
        if not busy:
            for key in ("mda", "fwa", "sra", "saa", "sta", "dra"):
                axis_actions.indicator(self, key, False)
        if _in_run(self) and self.recipe.session.source == "sim":
            positions[0] = self.station.sim_position["wave"]
        self.current_position = positions[0]
        labels = (self.currpos_nm, self.fwa_pos, self.sra_pos, self.saa_pos, self.sta_pos, self.dra_pos)
        for label, value in zip(labels, positions):
            label.setText("—" if value is None else f"{value:.4f}")

    def move_to_position_button_pressed(self):
        axis_actions.move(self, "mda")

    def move_to_position_button_pressed_sr(self):
        axis_actions.move(self, "sra")

    def move_to_position_button_pressed_sa(self):
        axis_actions.move(self, "saa")

    def move_to_position_button_pressed_st(self):
        axis_actions.move(self, "sta")

    def move_to_position_button_pressed_dr(self):
        axis_actions.move(self, "dra")

    def start_changed(self):
        log.info("Start changed to: %s mm" % (self.start_set_spinbox.value()))
        self.startpos = (self.start_set_spinbox.value())
        log.debug(self.startpos)

    def stop_changed(self):
        log.info("Stop changed to: %s mm" % (self.end_set_spinbox.value()))
        self.stoppos = (self.end_set_spinbox.value())
        log.debug(self.stoppos)

    def step_changed(self):
        log.info("Step changed to: %s mm" % (self.step_set_spinbox.value()))
        self.steppos = (self.step_set_spinbox.value())
        log.debug(self.steppos)

    def manual_pos_changed(self):
        log.info("Manual position changed to: %s mm" %
                 (self.pos_set_spinbox.value()))
        self.manual_position = (self.pos_set_spinbox.value())

    def update_model_index(self):
        self.model_index = self.machine_conf_win.models.currentIndex()

    def show_window_spectral_ops(self):
        settings_actions.show_window_spectral_ops(self, exeDir)

    def show_window_machine_config(self):
        if self.station_controls:
            from measurement.station_devices import position_summary
            self.QMessageBoxInformation("Station", position_summary(self.station.profile))
            return
        if self.machine_conf_win is None:
            machine_settings.setup(self, exeDir, show_filter=SHOW_FILTER_WHEEL,
                                   show_sample=SHOW_SAMPLE_MOVEMENT, show_detector=SHOW_DETECTOR_ROTATION)
        machine_settings.refresh(self)
        self.machine_conf_win.exec()

    def update_detection_delay(self):
        settings_actions.update_detection_delay(self)

    def update_scan_start_delay(self):
        settings_actions.update_scan_start_delay(self)

    def update_per_detection_averages(self):
        settings_actions.update_per_detection_averages(self)

    # None main axis steps per updater
    def update_steps_per(self):
        machine_settings.update_calibration(self, offsets=False)

    def update_offsets(self):
        machine_settings.update_calibration(self, offsets=True)

    def update_movement_limits_gui(self):
        settings_actions.update_movement_limits_gui(self)

    def apply_machine_conf(self):
        settings_actions.apply_machine_conf(self)

    def update_override_button(self):
        settings_actions.update_override_button(self)

    def override_steps_per_nm(self):
        settings_actions.override_steps_per_nm(self)

    def calculate_and_apply_steps_per_nm(self):
        settings_actions.calculate_and_apply_steps_per_nm(self)

    def accept_mcw(self):
        try:
            machine_settings.accept(self)
        except (OSError, ValueError, RuntimeError) as exc:
            self.QMessageBoxCritical("Configuration", str(exc))

    def QMessageBoxYNC(self, title: str, msg: str):
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self.application.setQuitOnLastWindowClosed(False)
        log.info('QMessageBoxYNC:', title, msg)
        try:
            msgbox = QMessageBox(self)
            msgbox.setStyleSheet(font_rule() + theme.qss_dialog())
            msgbox.setWindowTitle(title)
            msgbox.setText(msg)
            save_btn = QPushButton('保存')
            save_btn.setObjectName('primary')
            save_button = msgbox.addButton(save_btn, QMessageBox.YesRole)
            msgbox.addButton(QPushButton('不保存'), QMessageBox.NoRole)
            msgbox.addButton(QPushButton('取消'), QMessageBox.RejectRole)
            msgbox.setDefaultButton(save_button)
            return msgbox.exec()
        finally:
            self.application.setQuitOnLastWindowClosed(True)

    def _dialog_parent(self):
        if not getattr(self, "main_gui_booted", False) and getattr(self, "dmw", None) is not None:
            return self.dmw
        return self

    def QMessageBoxQuestion(self, title: str, msg: str):
        self.application.setQuitOnLastWindowClosed(False)
        log.info('QMessageBoxInformation:', title, msg)
        retval = QMessageBox.question(self._dialog_parent(), title, msg,
                                      QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                      QtWidgets.QMessageBox.No)
        self.application.setQuitOnLastWindowClosed(True)
        return retval

    def QMessageBoxInformation(self, title: str, msg: str):
        self.application.setQuitOnLastWindowClosed(False)
        log.info('QMessageBoxInformation:', title, msg)
        retval = QMessageBox.information(self._dialog_parent(), title, msg)
        self.application.setQuitOnLastWindowClosed(True)
        return retval

    def QMessageBoxWarning(self, title: str, msg: str):
        self.application.setQuitOnLastWindowClosed(False)
        log.warn('QMessageBoxWarning:', title, msg)
        retval = QMessageBox.warning(self._dialog_parent(), title, msg)
        self.application.setQuitOnLastWindowClosed(True)
        return retval

    def QMessageBoxCritical(self, title: str, msg: str):
        self.application.setQuitOnLastWindowClosed(False)
        log.error('QMessageBoxCritical:', title, msg)
        retval = QMessageBox.critical(self._dialog_parent(), title, msg)
        self.application.setQuitOnLastWindowClosed(True)
        return retval


def self_test():
    from measurement.diagnostics import self_test as run_checks
    return run_checks()


def main():
    global application
    if '--self-test' in sys.argv:
        return self_test()
    application = QApplication(sys.argv)
    from utilities_qt import theme
    theme.load_preference()
    root = Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)) / 'MMC-Station'
    root.mkdir(parents=True, exist_ok=True)
    lock = QtCore.QLockFile(str(root / 'station.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None, 'MMC', '已有测量程序在运行，或无法锁定数据目录。')
        return 2
    log.register()
    try:
        code = MMC_Main.EXIT_CODE_REBOOT
        while code == MMC_Main.EXIT_CODE_REBOOT:
            window = MMC_Main(application, recipe_root=root)
            code = application.exec()
            window.deleteLater()
            application.processEvents()
            del window
        return code
    finally:
        if lock.isLocked():
            lock.unlock()
        log.finish()


if __name__ == '__main__':
    sys.exit(main())
