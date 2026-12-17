"""Presentation and measurement cursor for the shared MMC spectrum canvas."""
from functools import lru_cache

import numpy as np
from matplotlib import font_manager, patheffects as pe
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.colors import to_rgba
from matplotlib.image import AxesImage
from matplotlib.markers import MarkerStyle
from matplotlib.path import Path
from matplotlib.ticker import MaxNLocator
from matplotlib.offsetbox import AnnotationBbox, TextArea, VPacker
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


class ReadingCard(AnnotationBbox):
    """Keep the coordinate and signal left aligned on either side of the sample."""

    def __init__(self):
        from utilities_qt import theme
        p = theme.palette()
        self.caption = TextArea("", textprops=dict(color=p["plot_tip_cap"], fontsize=9.8))
        self.reading = TextArea("", textprops=dict(color=p["plot_tip_val"], fontsize=11.6, weight="bold"))
        box = VPacker(children=[self.caption, self.reading], align="left", sep=5, pad=0)
        super().__init__(box, (0, 0), boxcoords="offset points", box_alignment=(0, 0),
                         fontsize=10, bboxprops=dict(boxstyle="round,pad=.9,rounding_size=.45",
                                                     fc=p["plot_tip_bg"], ec=p["plot_tip_ec"], lw=1.0), zorder=5)
        self.set_in_layout(False)

    def apply_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        self.caption._text.set_color(p["plot_tip_cap"])
        self.reading._text.set_color(p["plot_tip_val"])
        self.patch.set_facecolor(p["plot_tip_bg"])
        self.patch.set_edgecolor(p["plot_tip_ec"])

    def get_text(self):
        return self.caption.get_text() + "\n" + self.reading.get_text()

    def get_bbox_patch(self):
        return self.patch

    def update_positions(self, renderer):
        scale = renderer.points_to_pixels(1)
        pad = 9.6 * scale
        self.offsetbox.width = max(79 * scale, self.caption.get_window_extent(renderer).width,
                                   self.reading.get_window_extent(renderer).width)
        box = self.offsetbox.get_window_extent(renderer)
        px, py = self.axes.transData.transform(self.xy)
        bounds = self.axes.figure.bbox
        x = px + 11 * scale + pad
        if x + box.width + pad > self.axes.bbox.x1:
            x = px - 11 * scale - pad - box.width
        y = py + 9 * scale + pad
        if y + box.height + pad > bounds.y1:
            y = py - 9 * scale - pad - box.height
        x = max(bounds.x0 + pad, min(x, bounds.x1 - box.width - pad))
        y = max(bounds.y0 + pad, min(y, bounds.y1 - box.height - pad))
        self.xybox = ((x - px) / scale, (y - py) / scale)
        super().update_positions(renderer)


class Spectrum:
    def __init__(self, canvas):
        self.canvas = canvas
        self.ax = canvas.axes
        self.style()
        canvas.mpl_connect("motion_notify_event", self._hover)
        canvas.mpl_connect("axes_leave_event", self._leave)

    def style(self):
        """Called once after each axes.clear(). Only actual measurements are lines."""
        from utilities_qt import theme
        p = theme.palette()
        ax = self.ax
        ax.set_facecolor(p["plot_bg"])
        ax.set_axisbelow(True)
        ax.grid(True, axis="y", color=p["plot_grid"], linewidth=.75)
        ax.grid(True, axis="x", color=p["plot_grid_x"], linewidth=.7, linestyle=(0, (3, 3)))
        ax.tick_params(length=3.5, width=.8, pad=6, labelsize=10, color=p["plot_spine"], labelcolor=p["plot_axis"])
        ax.xaxis.set_major_locator(MaxNLocator(nbins=12, steps=(1, 2, 2.5, 5, 10)))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=7))
        ax.margins(x=.015, y=.11)
        for edge, spine in ax.spines.items():
            spine.set_visible(edge in ("left", "bottom"))
            spine.set_color(p["plot_spine"])
        # Preserve the canonical axis labels used by the original data tools.
        font = _chinese_font()
        self._captions = []
        for axis in (ax.xaxis, ax.yaxis):
            label = axis.label
            translated = _LABELS.get(label.get_text())
            if font and translated:
                label.set_alpha(0)
                caption = ax.annotate(translated, (.5, .5), xycoords=label,
                                      ha="center", va="center", rotation=label.get_rotation(),
                                      fontfamily=font, fontsize=10, color=p["plot_axis"])
                caption.set_in_layout(False)
                self._captions.append(caption)
        self.shade = None
        self.selected = None
        self.guide = LineCollection([], transform=ax.get_xaxis_transform(), linewidths=.85,
                                    linestyles=(0, (3, 3)), alpha=.55, zorder=3)
        ax.add_collection(self.guide, autolim=False)
        self.hguide = LineCollection([], transform=ax.get_yaxis_transform(), linewidths=.75,
                                     linestyles=(0, (3, 3)), alpha=.32, zorder=3)
        ax.add_collection(self.hguide, autolim=False)
        marker = MarkerStyle("o")
        self.point = PathCollection([marker.get_path().transformed(marker.get_transform())],
                                    sizes=[190, 48], offset_transform=ax.transData,
                                    transform=IdentityTransform(), linewidths=[0, 1.6],
                                    edgecolors=["none", p["plot_bg"]], zorder=4)
        ax.add_collection(self.point, autolim=False)
        self.tooltip = ReadingCard()
        ax.add_artist(self.tooltip)
        self._hide()

    def _style_legend(self, p):
        leg = self.ax.legend_
        if leg is None:
            return
        for handle, line in zip(leg.get_lines(), self.ax.lines):
            handle.set_color(line.get_color())
        frame = leg.get_frame()
        if frame is not None:
            frame.set_facecolor(p["plot_legend_bg"])
            frame.set_edgecolor(p["plot_legend_ec"])
            frame.set_alpha(0.92)
        for text in leg.get_texts():
            text.set_color(p["text2"])

    def retheme(self):
        from utilities_qt import theme
        p = theme.palette()
        ax = self.ax
        prev_selected = self.selected
        ax.set_facecolor(p["plot_bg"])
        ax.grid(True, axis="y", color=p["plot_grid"], linewidth=.75)
        ax.grid(True, axis="x", color=p["plot_grid_x"], linewidth=.7, linestyle=(0, (3, 3)))
        if ax.get_yscale() != "linear":
            ax.grid(True, which="minor", axis="y", color=p["plot_grid_minor"], linewidth=0.55)
        ax.tick_params(length=3.5, width=.8, pad=6, labelsize=10, color=p["plot_spine"], labelcolor=p["plot_axis"])
        for edge, spine in ax.spines.items():
            spine.set_color(p["plot_spine"])
        for caption in getattr(self, "_captions", ()):
            caption.set_color(p["plot_axis"])
        if hasattr(self, "point"):
            self.point.set_edgecolors(["none", p["plot_bg"]])
        if hasattr(self, "tooltip"):
            self.tooltip.apply_theme()
        if ax.lines:
            self.refresh()
            if prev_selected is not None:
                self.select(prev_selected)
        else:
            self.clear_shade()

    def clear_shade(self):
        # Older Matplotlib versions include AxesImage.extent in relim().
        if self.shade is not None:
            self.shade.remove()
            self.shade = None

    def refresh(self):
        """Refresh the display without touching the arrays or changing the zoom."""
        from utilities_qt import theme
        p = theme.palette()
        ax = self.ax
        self._hide()
        self.selected = None
        self.clear_shade()
        reflectance = ax.get_ylabel() == "Reflectance (%)"
        color = p["plot_refl"] if reflectance else p["plot_curve"]
        for i, line in enumerate(ax.lines):
            if i == 0:
                line.set_color(color)
                if theme.is_dark():
                    line.set_path_effects([
                        pe.Stroke(linewidth=6.0, foreground=color, alpha=0.16),
                        pe.Normal(),
                    ])
                else:
                    line.set_path_effects([])
            else:
                line.set_color(p["plot_colors"][i % len(p["plot_colors"])])
                line.set_path_effects([])
            line.set_linewidth(2.0 if i == 0 else 1.7)
            count = len(line.get_xdata())
            line.set_marker("o" if count == 1 or (count < 100 and not reflectance) else "")
            line.set_markersize(6 if count == 1 else 3.0)
            line.set_markeredgewidth(.7)
            line.set_markeredgecolor(p["plot_bg"])
        if len(ax.lines) != 1:
            self._style_legend(p)
            return
        data = ax.lines[0].get_xydata()
        valid = np.isfinite(data).all(axis=1)
        # Separate closed polygons avoid shading over gaps at band boundaries.
        edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        bottom = ax.get_ylim()[0]
        parts = []
        if ax.get_yscale() == "linear":
            for start, end in edges.reshape(-1, 2):
                if end - start >= 2:
                    part = data[start:end]
                    parts.append(Path(np.vstack(([part[0, 0], bottom], part,
                                                 [part[-1, 0], bottom], [part[0, 0], bottom])),
                                      closed=True))
        if parts:
            gradient = np.tile(to_rgba(color), (128, 1, 1))
            top_alpha = .22 if theme.is_dark() else .14
            gradient[:, 0, 3] = np.linspace(.015, top_alpha, 128)
            self.shade = AxesImage(ax, extent=(0, 1, 0, 1), transform=ax.transAxes,
                                   interpolation="bilinear", origin="lower", zorder=1)
            self.shade.set_data(gradient)
            ax.add_artist(self.shade)
            self.shade.set_clip_path(Path.make_compound_path(*parts), ax.transData)
        if valid.any() and "live" in getattr(self.canvas, "lines", {}):
            self.selected = np.flatnonzero(valid)[-1]
            self._display(ax.lines[0], self.selected)

    def _hide(self):
        for artist in (self.tooltip, self.point, self.guide, self.hguide):
            artist.set_visible(False)

    def _display(self, line, index):
        x, y = line.get_xydata()[index]
        if not (np.isfinite(x) and np.isfinite(y)):
            self._hide()
            return
        color = line.get_color()
        self.guide.set_segments([[(x, 0), (x, 1)]])
        self.guide.set_color(color)
        self.hguide.set_segments([[(0, y), (1, y)]])
        self.hguide.set_color(color)
        self.point.set_offsets([(x, y), (x, y)])
        self.point.set_facecolors([to_rgba(color, .18), color])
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
        caption = f"{position}{xunit}"
        reading = f"{value}{yunit}"
        self.tooltip.caption.set_text(caption)
        self.tooltip.reading.set_text(reading)
        self.tooltip.xy = (x, y)
        for artist in (self.tooltip, self.point, self.guide, self.hguide):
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
