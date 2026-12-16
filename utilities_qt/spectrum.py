"""Presentation and measurement cursor for the shared MMC spectrum canvas."""
from functools import lru_cache

import numpy as np
from matplotlib import font_manager
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.colors import to_rgba
from matplotlib.image import AxesImage
from matplotlib.markers import MarkerStyle
from matplotlib.path import Path
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import IdentityTransform


_LABELS = {
    "Wavelength (nm)": "波长 (nm)", "Angle (deg)": "角度 (°)",
    "Position (mm)": "位置 (mm)", "Sample index": "采样序号",
    "Signal (pA)": "光电流 (pA)", "Signal (V)": "电压 (V)",
    "Signal": "信号", "Reflectance (%)": "反射率 (%)", "Result": "计算结果",
}


@lru_cache(maxsize=1)
def _chinese_font():
    fonts = {font.name for font in font_manager.fontManager.ttflist}
    return next((name for name in ("PingFang SC", "Source Han Sans CN", "Microsoft YaHei", "Hiragino Sans GB",
                                  "Noto Sans CJK SC", "SimHei", "SimSun") if name in fonts), None)


class Spectrum:
    def __init__(self, canvas):
        self.canvas = canvas
        self.ax = canvas.axes
        self.style()
        canvas.mpl_connect("motion_notify_event", self._hover)
        canvas.mpl_connect("axes_leave_event", self._leave)

    def style(self):
        """Called once after each axes.clear(). Only actual measurements are lines."""
        ax = self.ax
        ax.set_axisbelow(True)
        ax.grid(True, axis="y", color="#e1e9f5", linewidth=.7)
        ax.grid(True, axis="x", color="#dce6f6", linewidth=.7, linestyle=(0, (3, 3)))
        ax.tick_params(length=0, pad=6, labelsize=9.5, colors="#546c8c")
        ax.xaxis.set_major_locator(MaxNLocator(nbins=9))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=7))
        ax.margins(x=.015, y=.11)
        for edge, spine in ax.spines.items():
            spine.set_visible(edge in ("left", "bottom"))
            spine.set_color("#b4c5de")
        # Preserve the canonical axis labels used by the original data tools.
        font = _chinese_font()
        for axis in (ax.xaxis, ax.yaxis):
            label = axis.label
            translated = _LABELS.get(label.get_text())
            if font and translated:
                label.set_alpha(0)
                caption = ax.annotate(translated, (.5, .5), xycoords=label,
                                      ha="center", va="center", rotation=label.get_rotation(),
                                      fontfamily=font, fontsize=9, color="#465f80")
                caption.set_in_layout(False)
        self.shade = None
        self.selected = None
        self.guide = LineCollection([], transform=ax.get_xaxis_transform(), linewidths=.8,
                                    linestyles=(0, (3, 3)), alpha=.55, zorder=3)
        ax.add_collection(self.guide, autolim=False)
        marker = MarkerStyle("o")
        self.point = PathCollection([marker.get_path().transformed(marker.get_transform())],
                                    sizes=[190, 48], offset_transform=ax.transData,
                                    transform=IdentityTransform(), linewidths=[0, 1.6],
                                    edgecolors=["none", "white"], zorder=4)
        ax.add_collection(self.point, autolim=False)
        self.tooltip = ax.annotate("", (0, 0), textcoords="offset points", xytext=(14, 12),
                                   color="white", fontsize=10, linespacing=1.7, zorder=5,
                                   bbox=dict(boxstyle="round,pad=.82", fc="#192e47", ec="none"))
        self.tooltip.set_in_layout(False)
        self._hide()

    def clear_shade(self):
        # Older Matplotlib versions include AxesImage.extent in relim().
        if self.shade is not None:
            self.shade.remove()
            self.shade = None

    def refresh(self):
        """Refresh the display without touching the arrays or changing the zoom."""
        ax = self.ax
        self._hide()
        self.selected = None
        self.clear_shade()
        reflectance = ax.get_ylabel() == "Reflectance (%)"
        color = "#008a89" if reflectance else "#2166ff"
        for i, line in enumerate(ax.lines):
            if i == 0:
                line.set_color(color)
            line.set_linewidth(1.45)
            count = len(line.get_xdata())
            line.set_marker("o" if count == 1 or (count < 100 and not reflectance) else "")
            line.set_markersize(6 if count == 1 else 2.8)
            line.set_markeredgewidth(.55)
            line.set_markeredgecolor("white")
        if len(ax.lines) != 1:
            if ax.legend_ is not None:
                for handle, line in zip(ax.legend_.get_lines(), ax.lines):
                    handle.set_color(line.get_color())
            return
        data = ax.lines[0].get_xydata()
        valid = np.isfinite(data).all(axis=1)
        # Separate closed polygons avoid shading over gaps at band boundaries.
        edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        bottom = ax.get_ylim()[0]
        parts = []
        for start, end in edges.reshape(-1, 2):
            if end - start >= 2:
                part = data[start:end]
                parts.append(Path(np.vstack(([part[0, 0], bottom], part,
                                             [part[-1, 0], bottom], [part[0, 0], bottom])),
                                  closed=True))
        if parts:
            gradient = np.tile(to_rgba(color), (128, 1, 1))
            gradient[:, 0, 3] = np.linspace(.025, .20, 128)
            self.shade = AxesImage(ax, extent=(0, 1, 0, 1), transform=ax.transAxes,
                                   interpolation="bilinear", origin="lower", zorder=1)
            self.shade.set_data(gradient)
            ax.add_artist(self.shade)
            self.shade.set_clip_path(Path.make_compound_path(*parts), ax.transData)
        if valid.any() and "live" in getattr(self.canvas, "lines", {}):
            self.selected = np.flatnonzero(valid)[-1]
            self._display(ax.lines[0], self.selected)

    def _hide(self):
        for artist in (self.tooltip, self.point, self.guide):
            artist.set_visible(False)

    def _display(self, line, index):
        x, y = line.get_xydata()[index]
        if not (np.isfinite(x) and np.isfinite(y)):
            self._hide()
            return
        color = line.get_color()
        self.guide.set_segments([[(x, 0), (x, 1)]])
        self.guide.set_color(color)
        self.point.set_offsets([(x, y), (x, y)])
        self.point.set_facecolors([to_rgba(color, .15), color])
        xunit = {"Wavelength (nm)": " nm", "Angle (deg)": "°",
                 "Position (mm)": " mm"}.get(self.ax.get_xlabel(), "")
        yunit = {"Signal (pA)": " pA", "Signal (V)": " V",
                 "Reflectance (%)": " %"}.get(self.ax.get_ylabel(), "")
        value = f"{y:.2f}" if yunit == " %" else f"{y:.3f}"
        if y and (abs(y) < .001 or abs(y) >= 1e6):
            value = f"{y:.4g}"
        position = f"{x:.3f}" if xunit == " nm" else f"{x:.6f}"
        position = position.rstrip("0").rstrip(".")
        if xunit and "." not in position:
            position += ".0"
        self.tooltip.set_text(f"{position}{xunit}\n{value}{yunit}")
        self.tooltip.xy = (x, y)
        px, py = self.ax.transData.transform((x, y))
        left = px > self.ax.bbox.x0 + self.ax.bbox.width * .55
        # Choose the side with more canvas space, including the tick margins.
        above = py < self.canvas.figure.bbox.height / 2
        self.tooltip.set_ha("right" if left else "left")
        self.tooltip.set_va("bottom" if above else "top")
        # Keep the value next to the point in short report panels.
        gap = 5 if self.canvas.figure.bbox.height < 2.2 * self.canvas.figure.dpi else 14
        self.tooltip.set_position((-16 if left else 16, gap if above else -gap))
        for artist in (self.tooltip, self.point, self.guide):
            artist.set_visible(True)

    def select(self, index):
        """Pin the primary series at an actual sample, or clear with None."""
        self.selected = None
        self._hide()
        if self.ax.lines and index is not None and 0 <= index < len(self.ax.lines[0].get_xdata()):
            self.selected = index
            self._display(self.ax.lines[0], index)
        self.canvas.draw_idle()

    def _leave(self, event):
        if self.tooltip.get_visible():
            self.select(self.selected)

    def _hover(self, event):
        if event.inaxes is not self.ax or self.ax.get_navigate_mode():
            return
        best = np.inf
        match = None
        x0, x1 = sorted(self.ax.get_xlim())
        y0, y1 = sorted(self.ax.get_ylim())
        for line in self.ax.lines:
            points = line.get_xydata()
            xs, ys = points.T
            valid = np.flatnonzero((x0 <= xs) & (xs <= x1) & (y0 <= ys) & (ys <= y1))
            if not len(valid) or not line.get_visible():
                continue
            x, y = self.ax.transData.transform(points[valid]).T
            distance = (x - event.x)**2 + (y - event.y)**2
            i = np.argmin(distance)
            if distance[i] < best:
                match = line, valid[i]
                best = distance[i]
        if match:
            self._display(*match)
            self.canvas.draw_idle()
        elif self.tooltip.get_visible():
            self._hide()
            self.canvas.draw_idle()
