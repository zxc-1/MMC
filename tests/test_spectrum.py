"""Validate the plot with a real canvas and Matplotlib pointer events."""
from unittest import TestCase

import numpy as np
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from utilities_qt.spectrum import Spectrum


class SpectrumTests(TestCase):
    def setUp(self):
        from utilities_qt import theme
        theme.set_theme(False, persist=False)
        self.canvas = FigureCanvasAgg(Figure(figsize=(8, 3), dpi=100))
        self.axes = self.canvas.axes = self.canvas.figure.subplots()
        self.axes.set_xlabel("Wavelength (nm)")
        self.axes.set_ylabel("Signal (pA)")

    def test_decorations_do_not_change_lines_data_or_limits(self):
        s = Spectrum(self.canvas)
        line, = self.axes.plot([130, 131, 132], [16, 19, 17])
        bounds = self.axes.dataLim.bounds
        s.refresh()
        self.canvas.draw()
        first = len(self.axes.get_children())
        s.refresh()
        self.canvas.draw()
        self.assertEqual(len(self.axes.get_children()), first)
        self.assertEqual(list(self.axes.lines), [line])
        np.testing.assert_array_equal(line.get_ydata(), [16, 19, 17])
        self.assertEqual(self.axes.dataLim.bounds, bounds)
        self.assertEqual(len(self.axes.images), 1)
        self.assertEqual(line.get_color(), "#235FF5")
        self.assertEqual(self.axes.get_xlabel(), "Wavelength (nm)")

    def test_hover_uses_nearest_actual_measurement_and_ignores_gaps(self):
        s = Spectrum(self.canvas)
        self.axes.plot([130, 131, 132], [10, np.nan, 17.143])
        s.refresh()
        self.canvas.draw()
        x, y = self.axes.transData.transform((131.8, 17))
        self.canvas.callbacks.process("motion_notify_event", MouseEvent(
            "motion_notify_event", self.canvas, x, y))
        self.assertEqual(s.tooltip.xy, (132, 17.143))
        self.assertTrue(s.tooltip.get_visible())
        self.assertIn("17.143 pA", s.tooltip.get_text())
        self.canvas.callbacks.process("axes_leave_event", MouseEvent(
            "axes_leave_event", self.canvas, 0, 0))
        self.assertFalse(s.tooltip.get_visible())

    def test_reflectance_selection_clear_and_comparison(self):
        self.axes.set_ylabel("Reflectance (%)")
        s = Spectrum(self.canvas)
        self.axes.plot([130, 131, 132], [61, 62, 63])
        s.refresh()
        self.assertEqual(self.axes.lines[0].get_color(), "#235FF5")
        s.select(1)
        self.assertEqual(s.tooltip.xy, (131, 62))
        self.assertIn("62.00 %", s.tooltip.get_text())
        self.axes.plot([130, 131, 132], [51, 54, 53])
        s.refresh()
        self.assertFalse(self.axes.images)
        self.assertNotEqual(self.axes.lines[0].get_color(), self.axes.lines[1].get_color())
        self.axes.clear()
        s.style()
        s.refresh()
        self.canvas.draw()
        self.assertFalse(self.axes.images)
        self.assertFalse(self.axes.lines)
        self.assertFalse(s.tooltip.get_visible())

    def test_one_point_and_all_missing_are_valid_displays(self):
        s = Spectrum(self.canvas)
        line, = self.axes.plot([130], [3.14])
        s.refresh()
        self.assertEqual(line.get_marker(), "o")
        self.assertFalse(self.axes.images)
        line.set_data([130, 131], [np.nan, np.nan])
        s.refresh()
        self.canvas.draw()
        self.assertFalse(s.tooltip.get_visible())
        self.assertFalse(self.axes.images)

    def test_comparison_legend_matches_the_selected_line_colors(self):
        s = Spectrum(self.canvas)
        self.axes.plot([1, 2], [1, 2], label="S", color="red")
        self.axes.plot([1, 2], [4, 3], label="P", color="orange")
        self.axes.legend()
        s.refresh()
        self.assertEqual([line.get_color() for line in self.axes.lines],
                         [line.get_color() for line in self.axes.legend_.get_lines()])

    def test_cursor_does_not_snap_to_out_of_view_measurements_after_zoom(self):
        s = Spectrum(self.canvas)
        self.axes.plot([130, 131, 134], [11, 20, 11])
        self.axes.set_xlim(130.5, 134.5)
        self.axes.set_ylim(10, 12)
        s.refresh()
        self.canvas.draw()
        x, y = self.axes.transData.transform((130.6, 11))
        self.canvas.callbacks.process("motion_notify_event", MouseEvent(
            "motion_notify_event", self.canvas, x, y))
        self.assertEqual(s.tooltip.xy, (134, 11))

    def test_live_acquisition_autoscales_with_real_data_and_pins_latest_point(self):
        self.canvas.lines = {"live": None}
        s = Spectrum(self.canvas)
        line, = self.axes.plot([220, 221], [50, 55])
        s.refresh()
        line.set_data([220, 221, 222], [50, 55, 51])
        self.axes.relim()
        self.axes.autoscale()
        s.refresh()
        self.assertEqual(s.tooltip.xy, (222, 51))
        self.assertIn("222.0 nm", s.tooltip.get_text())
        self.assertEqual(self.axes.dataLim.bounds, (220, 50, 2, 5))
        self.assertEqual(len(self.axes.lines), 1)
        self.assertEqual(len(self.axes.images), 1)
