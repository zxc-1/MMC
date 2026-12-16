"""The live table publishes every point without copying the complete trace."""
import unittest

from PyQt5.QtWidgets import QWidget
from utilities_qt.datatable import DataTableWidget
from utilities_qt.widgets import app_instance


class PlotHost(QWidget):
    scanRunning = True

    def __init__(self):
        super().__init__()
        self.updates = []

    def update_plots(self, detector, data, result):
        if data:
            self.updates.append(len(data[0][0]))


class TraceBufferTests(unittest.TestCase):
    def setUp(self):
        self.app = app_instance()
        self.host = PlotHost()
        self.addCleanup(self.host.deleteLater)
        self.table = DataTableWidget(self.host, busy=lambda: True, scanning=lambda: True)
        self.table.curves_changed.connect(self.host.update_plots)
        self.table.insertData(0, 0, None, None, {})

    def test_burst_keeps_all_points_and_flushes_last_plot(self):
        t = self.table
        for i in range(4096):
            t.insertDataAt(0, 0, i, i * 2)
        t.markInsertFinished(0, 0)
        self.assertEqual(self.host.updates[-1], 4096)
        self.assertLess(len(self.host.updates), 10)
        self.assertEqual(t.item(0, 5).text(), "4096")
        data, _ = t.save_data_auto(0, 0)
        self.assertEqual(list(data["x"]), list(range(4096)))
        self.assertEqual(list(data["y"]), list(range(0, 8192, 2)))

    def test_unequal_columns_leave_previous_trace_intact(self):
        t = self.table
        t.insertDataAt(0, 0, [1, 2], [3, 4])
        with self.assertRaises(ValueError):
            t.insertDataAt(0, 0, [3, 4], [5])
        self.assertEqual(list(t.store.records[0,0]["x"]), [1, 2])
        with self.assertRaises(ValueError):
            t.insertData(0, 0, [1], [], {})
        self.assertEqual(list(t.store.records[0,0]["y"]), [3, 4])

    def test_reuse_after_abort_drops_old_points_and_pending_redraw(self):
        t = self.table
        t.insertDataAt(0, 0, 1, 2)
        t.insertDataAt(0, 0, 2, 3)
        t.insertData(0, 0, None, None, {})
        t.insertDataAt(0, 0, [11, 12], [5, 6])
        t.markInsertFinished(0, 0)
        self.assertEqual(t.rowCount(), 1)
        self.assertEqual(list(t.store.records[0,0]["x"]), [11, 12])
        self.assertEqual(t.item(0, 5).text(), "2")

    def test_reallocation_is_logarithmic(self):
        t = self.table
        previous = None
        allocations = 0
        for i in range(2049):
            t.insertDataAt(0, 0, i, i)
            x = t.store.records[0,0]["x"]
            storage = x if x.base is None else x.base
            if storage is not previous:
                allocations += 1
                previous = storage
        self.assertLessEqual(allocations, 13)

    def test_detached_model_retains_completed_data_and_overlay(self):
        from measurement.traces import TraceStore
        store = TraceStore()
        for scan in (7, 9):
            key = (scan, 1)
            store.begin(key, {"unit": "nm"})
            store.append(key, scan, scan+1)
            self.assertEqual(store.export(key), (None, None))
            store.finish(key)
        store.focus((7, 1))
        self.assertEqual([record[-1] for record in store.curves()], [(7, 1)])
        store.visible((9, 1), True)
        self.assertEqual(len(store.curves()), 2)
        store.remove((7, 1))
        self.assertEqual(list(store.export((9, 1))[0]["y"]), [10])
        self.assertEqual(store.keys, [(9, 1)])
        self.assertNotIn("plot_cb", store.export((9, 1))[0])
