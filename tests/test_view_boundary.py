"""The original Designer widgets can share views without a main window reference."""
import inspect

from qt_fixture import WindowCase


class ViewBoundary(WindowCase):
    def test_navigation_history_plot_and_tables_do_not_keep_the_window(self):
        w = self.boot()
        w.workspace.show_page(2)
        history = w.workspace.extra[2]
        for component in (w.workspace, w.display, w.recipe, history, w.table_result, *w.table_list):
            with self.subTest(component=type(component).__name__):
                refs = [key for key, value in vars(component).items() if value is w]
                self.assertEqual(refs, [])
        w.workspace.show_page(0)
        self.assertIs(w.display.canvas, w.graph_result)

    def test_plot_and_navigation_have_explicit_inputs(self):
        from utilities_qt.plot import MeasurementPlot
        from utilities_qt.workbench import Workspace
        for view in (Workspace, MeasurementPlot):
            with self.subTest(view=view.__name__):
                params = inspect.signature(view).parameters
                self.assertIn("state", params)
                self.assertNotIn("host", params)
                self.assertNotIn("w", params)

    def test_busy_and_table_selection_are_observable_without_window_slots(self):
        w = self.boot()
        self.assertIsNot(getattr(w.table_result.busy, "__self__", None), w)
        self.assertIsNot(getattr(w.display.busy, "__self__", None), w)
        with w.operations.claim("manual"):
            self.assertTrue(w.table_result.busy())
            w.workspace.show_page(2)
            self.assertEqual(w.workspace.active, 0)
        w.table_tabs.setCurrentIndex(1)
        self.assertEqual(w.view_state.table, 1)
