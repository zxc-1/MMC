"""Run the standard QApplication loop in an isolated process with virtual devices."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Entry(unittest.TestCase):
    def test_startup_twice_with_same_machine_without_homing(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            for phase in ["manual","reconnect"]:
                env=dict(os.environ, QT_QPA_PLATFORM="offscreen", MMC_TEST_DIR=tmp,
                         MMC_PHASE=phase, PYTHONPATH=str(Path(__file__).parent)+os.pathsep+
                         os.environ.get("PYTHONPATH",""))
                result=subprocess.run([sys.executable,"-B","-c",RESTART],cwd=root,env=env,
                                      capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr[-1500:])
                self.assertIn("verified "+phase,result.stdout)

    def test_normal_start_two_runs_and_exit(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", MMC_TEST_DIR=tmp)
            result = subprocess.run([sys.executable,"-B","-c",BOOT],cwd=root,env=env,
                                    capture_output=True,text=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr[-1800:])
            self.assertIn('2 archived',result.stdout)


RESTART = """
import mmc, os, sys, threading
from pathlib import Path
from unittest.mock import patch
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QLabel
from utilities_qt.start_confirmation import StartConfirmation
from test_instruments import SerialStub, synthetic_profile
from drivers.station_bench import Bench
root=Path(os.environ["MMC_TEST_DIR"])
phase=os.environ["MMC_PHASE"]
mmc.appDir=str(root)
os.chdir(root)
p=synthetic_profile()
opened, commands, asked = [], [], []
def port(name,**kwargs):
    key=next(k for k,v in p['ports'].items() if name==v)
    stub=SerialStub(key,commands)
    opened.append(stub)
    return stub
class Probe(mmc.MMC_Main):
    def __init__(self,*args,**kw):
        super().__init__(*args,**kw)
        self.station.factory=lambda p,c:Bench(p,c,port)
        self.check = QTimer(self)
        self.check.timeout.connect(self.confirm_reference)
        self.check.start(25)
        if phase=="manual":
            self.profiles.select(p)
            QTimer.singleShot(0,self.dmw.acc_button.click)
    def QMessageBoxYNC(self,*args):
        return 1
    def confirm_reference(self):
        dialog = QApplication.activeModalWidget()
        if dialog is None or QApplication.activeWindow() is not dialog:
            return
        assert isinstance(dialog, StartConfirmation)
        self.check.stop()
        text = " ".join(field.text() for field in dialog.findChildren(QLabel) if field.isVisible())
        assert threading.current_thread() is threading.main_thread()
        assert "129" in text and "180" in text and not self.main_gui_booted
        assert not asked
        asked.append(dialog.windowTitle())
        if phase=="reconnect":
            assert len(opened)==3 and self.station.bench.pos=={} and not self.station.bench.ready
        assert dialog.cancel.hasFocus() and not dialog.confirm.isDefault()
        assert not dialog.confirm.isEnabled()
        dialog.ack_check.click()
        assert dialog.confirm.isEnabled()
        dialog.confirm.click()
    def QMessageBoxCritical(self,*args):
        raise AssertionError(args)
    QMessageBoxWarning=QMessageBoxCritical
    def _show_main_gui(self,dummy):
        assert not dummy and len(asked)==1 and len(opened)==3
        assert self.station.bench.ready
        super()._show_main_gui(dummy)
        def exit_without_motion():
            from utilities_qt.exit_position import ExitPosition
            dialog = QApplication.activeModalWidget()
            assert isinstance(dialog, ExitPosition)
            assert "129" in dialog.detail.text()
            dialog.skip.click()
        QTimer.singleShot(40, exit_without_motion)
        QTimer.singleShot(0,self.close)
mmc.MMC_Main=Probe
with patch.object(mmc.QtCore.QStandardPaths,"writableLocation",return_value=str(root)), \
     patch.object(mmc.os.path,"expanduser",return_value=str(root)), \
     patch("middleware.find_all_ports",return_value=["COM97 serial","COM98 serial","COM99 serial"]), \
     patch("serial.Serial",side_effect=AssertionError("unexpected hardware")):
    assert mmc.main()==0
assert len(opened)==3 and all(p.closed for p in opened)
assert {cmd for _,cmd in commands}<={b" ",b"*IDN?",b"A16",b"A24",b"^",b"]"}
assert not (root/"MMC-Station"/"station-active.json").exists()
print("verified "+phase)
"""


BOOT = """
import mmc, os, sys, traceback
from pathlib import Path
from unittest.mock import patch
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
root=Path(os.environ['MMC_TEST_DIR'])
mmc.appDir=str(root)
os.chdir(root)
original=mmc.MMC_Main
class Probe(original):
    def __init__(self,*args,**kw):
        super().__init__(*args,**kw)
        assert self.dmw.isVisible()
        self.dmw.dum_checkbox.setChecked(True)
        QTimer.singleShot(0,self.dmw.acc_button.click)
    def QMessageBoxYNC(self,*a):
        return 1
    def QMessageBoxCritical(self,*a):
        raise AssertionError(a)
    QMessageBoxWarning=QMessageBoxCritical
    def _show_main_gui(self,dummy):
        super()._show_main_gui(dummy)
        QTimer.singleShot(0,self.work)
    def work(self):
        assert self.centralWidget() is self.centralwidget
        assert self.isVisible() and not self.dmw.isVisible()
        self.recipe_action.trigger()
        r=self.recipe
        r.timer.stop()
        for sample in ('A','B'):
            assert r.pick.currentData() is None and not r.start.isEnabled()
            r.sample.setText(sample)
            r.sizebox.setText('2 inch')
            r.operator.setText('TEST')
            assert not r.start.isEnabled()
            r.pick.setCurrentIndex(1)
            r.start.click()
            for i in range(18):
                if r.session.row['role']=='B':
                    assert r.session.state=='scanning' and not r.switch_dialog.isVisible()
                else:
                    assert r.session.state=='confirm'
                    r.confirm.click()
                r.session.tick(500)
                r.refresh()
            assert r.session.state=='review'
            assert r.export(False).is_file()
            r.archive()
        assert len(list(self.recipe_root.glob('*/run.json'))) == 2
        print('2 archived')
        self.close()
mmc.MMC_Main=Probe
with patch.object(mmc.QtCore.QStandardPaths,'writableLocation',return_value=str(root)),      patch.object(mmc.os.path,'expanduser',return_value=str(root)),      patch('serial.tools.list_ports.comports',return_value=[]),      patch('serial.Serial',side_effect=AssertionError('unexpected hardware')):
    sys.exit(mmc.main())
"""


class StartupDiagnostics(unittest.TestCase):
    def test_fault_logging_is_active_before_desktop_imports(self):
        # A native crash during Qt or matplotlib import cannot be caught by main().
        script = """
import faulthandler, sys
faulthandler.disable()
class Probe:
    def find_spec(self, name, path, target=None):
        if name == "PyQt5":
            print("fault logging", faulthandler.is_enabled())
            raise SystemExit(0)
sys.meta_path.insert(0, Probe())
import mmc
"""
        test = subprocess.run([sys.executable, "-B", "-c", script],
                              cwd=Path(__file__).resolve().parents[1], timeout=15,
                              capture_output=True, text=True)
        self.assertEqual(test.returncode, 0, test.stderr)
        self.assertIn("fault logging True", test.stdout)
