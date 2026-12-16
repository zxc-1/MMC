"""The real Save CSV button must remain responsive during slow storage."""
from datetime import datetime
from threading import Event, get_ident
from unittest.mock import patch

from qt_fixture import WindowCase


class SaveWorker(WindowCase):
    def selected(self):
        w = self.boot()
        table = w.table_list[0]
        w.table_tabs.setCurrentIndex(1)
        meta = dict(scan_id=7, tstamp=datetime.now(), steps_per_value=123,
                    mm_per_nm=2, zero_ofst=0)
        table.insertData(0, 7, [130, 131], [1.5, 1.7], meta, btn_disabled=False)
        table.selectRow(0)
        self.app.processEvents()
        self.assertIn((7, 0), table.store.selected)
        return w, table

    def test_stalled_disk_does_not_own_the_ui_or_mark_a_trace_before_commit(self):
        from measurement import scan_output
        w, table = self.selected()
        file = self.root / "用户选择.csv"
        publish = scan_output.publish_csv
        caller, writers = get_ident(), []
        started, release = Event(), Event()

        def slow(*args, **kwargs):
            writers.append(get_ident())
            started.set()
            release.wait(2)
            publish(*args, **kwargs)

        with patch("PyQt5.QtWidgets.QFileDialog.getSaveFileName", return_value=(str(file), "")), \
                patch.object(scan_output, "publish_csv", side_effect=slow):
            try:
                w.save_data_cb()
                self.assertTrue(started.wait(1), self.errors)
                self.assertNotIn(caller, writers)
                self.assertFalse(table.store.records[7, 0]["saved"])
                self.assertFalse(w.runtime.can_close)
                table.clearSelection()
            finally:
                release.set()
            self.wait_for(lambda: table.store.records[7, 0]["saved"])
        self.assertTrue(w.runtime.can_close)
        self.assertIn("1.5", file.read_text())
        self.assertEqual(self.errors, [])

    def test_failed_save_is_delivered_once_on_the_ui_thread(self):
        w, table = self.selected()
        threads = []
        with patch("PyQt5.QtWidgets.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "failed.csv"), "")), \
                patch("measurement.scan_output.publish_csv", side_effect=OSError("disk full")), \
                patch.object(w, "QMessageBoxCritical", side_effect=lambda *args: threads.append((get_ident(), args))):
            w.save_data_cb()
            self.assertEqual(threads, [])
            self.wait_for(lambda: bool(threads))
        self.assertEqual(len(threads), 1)
        self.assertEqual(threads[0][0], get_ident())
        self.assertIn("disk full", str(threads[0][1]))
        self.assertFalse(table.store.records[7, 0]["saved"])
        self.assertTrue(w.runtime.can_close)
