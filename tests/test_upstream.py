"""Contract tests against actual code from MMC 0.9.7, no connected equipment."""
import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class SourceTests(unittest.TestCase):
    def test_log_usable_before_start(self):
        try:
            from utilities import log
            self.assertFalse(log.logging_to_file())
        except (ModuleNotFoundError,NameError) as exc:
            self.fail(str(exc))

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def upstream(self):
        try:
            import mmc
        except ImportError as exc:
            self.fail('原版入口不能导入 '+str(exc))
        return mmc.MMC_Main

    def test_original_one_shot_save_when_autosave_is_off(self):
        cls=self.upstream()
        from datetime import datetime
        folder=self.root/'data with spaces'
        t=MagicMock()
        t.save_data_auto.return_value=({'x':[130,131],'y':[1.5,1.7]},
            {'scan_id':7,'tstamp':datetime(2026,12,15,7,4,2),'steps_per_value':123,'mm_per_nm':2,'zero_ofst':0})
        w=SimpleNamespace(autosave_data_bool=False, QMessageBoxCritical=MagicMock())
        cls.save_data_auto(w,t,0,scanIdx=7,directory=folder)
        self.assertTrue((folder/'20261215070402_det-0_7.csv').exists())
        self.assertFalse(cls.save_data_auto(w,t,0,scanIdx=7))

    def stop_fixture(self):
        from measurement.control import DriverPort
        from measurement.operations import Runtime
        w = MagicMock(scanRunning=True)
        w.runtime = Runtime(None)
        w.runtime.control.bind(DriverPort(w.runtime.motion, w.motion_controllers, w.scan, None), None)
        return w

    def test_original_stop_during_scan(self):
        cls=self.upstream()
        w=self.stop_fixture()
        cls.stop_master_button_pressed(w)
        w.scan.cancel.assert_called_once()
        w.motion_controllers.main_drive_axis.stop.assert_called_once()
        self.assertTrue(w.scanRunning)  # released only by finished

    def test_stop_fans_out_even_if_first_axis_fails(self):
        w=self.stop_fixture()
        w.motion_controllers.main_drive_axis.stop.side_effect=OSError('offline')
        self.upstream().stop_master_button_pressed(w)
        w.motion_controllers.sample_rotation_axis.stop.assert_called_once()
        w.QMessageBoxCritical.assert_called_once()

    def test_manual_save_without_selection(self):
        w=MagicMock()
        w.table_tabs.currentIndex.return_value=0
        w.table_result.selectedItem=None
        self.upstream().save_data_cb(w)
        w.QMessageBoxWarning.assert_called_once()

    def test_no_restart_while_worker_stopping(self):
        w=MagicMock(scanRunning=False)
        w.manual_busy.return_value=True
        self.upstream().start_manual(w,0,"wave")
        w.scan.start.assert_not_called()

    def test_completed_scan_is_rendered_once_without_writing_again(self):
        cls = self.upstream()
        w = MagicMock(global_scan_id=8, table_list=[MagicMock(), MagicMock()])
        for _ in range(2):
            cls.scan_data_complete(w, 2, 8, "main", self.root)
        self.assertEqual(w.global_scan_id, 9)
        w.table_list[1].markInsertFinished.assert_called_once_with(1, 8)
        w.table_list[1].mark_saved.assert_called_once_with((8, 1))
        w.table_list[0].mark_saved.assert_not_called()
        w.save_data_auto.assert_not_called()

    def test_reject_late_completion(self):
        w=MagicMock(global_scan_id=4,table_list=[MagicMock()])
        w.scan_repeats.value.return_value=0
        self.upstream().scan_data_complete(w,0,3,'main')
        w.save_data_auto.assert_not_called()
        self.assertEqual(w.global_scan_id,4)

    def test_unfinished_csv_not_published(self):
        from datetime import datetime
        w=MagicMock(autosave_data_bool=False)
        t=MagicMock()
        meta=dict(scan_id=0,tstamp=datetime.now())
        t.save_data_auto.return_value=({'x':[1,2],'y':[1]},meta)
        with self.assertRaises(ValueError):
            self.upstream().save_data_auto(w,t,0,scanIdx=0)
        self.assertEqual(list(self.root.iterdir()),[])
