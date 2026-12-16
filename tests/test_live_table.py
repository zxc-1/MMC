"""Exercise the real MMC Main, table, queue, Qt delivery and CSV using offline axes."""
import unittest
import time
from unittest.mock import patch, MagicMock
from tempfile import TemporaryDirectory
from pathlib import Path
from test_classic_scan import Axis, Number


class QtFlow(unittest.TestCase):
    def test_transaction_on_real_table(self):
        import mmc
        from utilities_qt.widgets import app_instance
        from utilities_qt.scan import Scan
        from measurement.operations import Runtime
        from measurement.control import DriverPort
        from utilities_qt.datatable import DataTableWidget
        app=app_instance()
        self.addCleanup(app.processEvents)
        class Offline(mmc.MMC_Main):
            def __init__(self):
                mmc.QMainWindow.__init__(self)
                self.errors=[]
                self.runtime=Runtime(None)
                self.operations=self.runtime.operations
                self.moving=False
                self.done=False
            def update_plots(self,*args): pass
            def scan_progress(self,*args): pass
            def scan_status_update(self,*args): pass
            def disable_movement_sensitive_buttons(self,*args): pass
            def update_scan_timer_stage1(self): pass
            def QMessageBoxCritical(self,*args): self.errors.append(args)
            def scan_complete(self): self.done=True
        w=Offline()
        self.addCleanup(w.deleteLater)
        w.table_list=[DataTableWidget(w, busy=w.manual_busy, scanning=lambda: w.scanRunning)]
        w.table_result=DataTableWidget(w, busy=w.manual_busy, scanning=lambda: w.scanRunning)
        w.detectors=[Axis()]
        w.motion_controllers=mmc.mcl.MotionControllerList()
        w.motion_controllers.main_drive_axis=Axis()
        w.global_scan_id=w.zero_ofst=w.scan_start_delay=0
        w.scan_remaining_timer=mmc.QTimer()
        w.mes_sign=1
        w.reference=w.reference_scan=None
        w.autosave_data_bool=False
        w.enabled_detectors=Number(0)
        w.start_set_spinbox,w.end_set_spinbox,w.step_set_spinbox=map(Number,[1,3,1])
        w.scan=Scan(w)
        w.runtime.control.bind(DriverPort(w.runtime.motion, w.motion_controllers, w.scan, None), None)
        w.scan.hold_seconds=0
        with TemporaryDirectory() as tmp, patch.object(mmc.log,'debug'), patch.object(mmc.log,'info'):
            folder=Path(tmp)/"路径 with space"
            w.scan_queue=[f'SAVENEXT {folder}','RUN MDA 1 3 1','MOVE MDA 8']
            w.begin_queue()
            due=time.monotonic()+3
            while not w.done and time.monotonic()<due:
                app.processEvents()
                time.sleep(.001)
            w.scan.worker.wait(3000)
            app.processEvents()
            self.assertEqual(w.errors,[])
            self.assertTrue(w.done)
            self.assertEqual(w.global_scan_id,1)
            self.assertEqual(w.motion_controllers.main_drive_axis.moves[-1],8)
            files=list(folder.glob('*_det-0_0.csv'))
            self.assertEqual(len(files),1)
            self.assertEqual(len([l for l in files[0].read_text().splitlines() if not l.startswith('#')]),3)
