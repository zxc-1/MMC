import math
from measurement.workspace import Readout
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT

from PyQt5.QtWidgets import QLabel, QSizePolicy, QMenu, QToolButton, QVBoxLayout
from PyQt5.QtCore import Qt, QSize, QRect
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from matplotlib.ticker import MaxNLocator


_EMPTY_HINTS = {
    "等待扫描": "在右侧配置扫描参数后点击「开始扫描」",
    "等待采集": "完成准备并启动配方后，实时绘制 VUV 光谱曲线",
    "未选择记录": "在下方记录表中选择条目查看曲线，勾选可叠加比较",
    "暂无计算结果": "启用参考运算并完成扫描后，在此查看计算曲线",
    "暂无测量记录": "完成一次测量或点击「导入旧测量」查看归档数据",
    "无有效扫描": "当前记录未包含可绘制的有效扫描数据",
    "数据不可用": "请核对原始测量文件完整性或切换其他记录",
    "正在准备校准": "正在定位至 158–162 nm 扫描并校准 160.8 nm 参考峰",
}


def _format_scan_name(name):
    if name.startswith("Scan #"):
        num = name[6:].strip()
        return f"扫描 {int(num):02d}" if num.isdigit() else "扫描 " + num
    if name.startswith("扫描 ") and name[3:].strip().isdigit():
        return f"扫描 {int(name[3:].strip()):02d}"
    return name


class EmptyPlotLabel(QLabel):
    """Refined scientific empty-state overlay that stays 100% API-compatible with QLabel."""

    def paintEvent(self, event):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cy = h // 2
        compact = h < 170
        raw_text = self.text()
        if "\n" in raw_text:
            title, custom_sub = raw_text.split("\n", 1)
            subtitle = "" if compact else custom_sub
        else:
            title = raw_text
            subtitle = "" if compact else _EMPTY_HINTS.get(title, "")

        is_err = ("失败" in title or "不可用" in title)
        badge_size = 44 if compact else 48
        top_offset = -28 if subtitle else -16
        badge_rect = QRect((w - badge_size) // 2, cy + top_offset - badge_size // 2, badge_size, badge_size)
        painter.setPen(QPen(QColor(p["danger_border"] if is_err else p["accent_border"]), 1.0))
        painter.setBrush(QColor(p["danger_soft"] if is_err else p["accent_soft"]))
        painter.drawRoundedRect(badge_rect, 12, 12)
        icon_size = 20 if compact else 22
        pix = glyph("alert" if is_err else "wave", p["danger"] if is_err else p["accent"]).pixmap(icon_size, icon_size)
        painter.drawPixmap(
            badge_rect.center().x() - icon_size // 2 + 1,
            badge_rect.center().y() - icon_size // 2 + 1,
            pix,
        )

        title_font = QFont(self.font())
        title_font.setPixelSize(14 if compact else 15)
        title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(p["text1"]))
        title_y = badge_rect.bottom() + (10 if compact else 13)
        painter.drawText(QRect(24, title_y, max(0, w - 48), 24), Qt.AlignHCenter | Qt.AlignVCenter, title)

        if subtitle:
            sub_font = QFont(self.font())
            sub_font.setPixelSize(12)
            sub_font.setWeight(QFont.Normal)
            painter.setFont(sub_font)
            painter.setPen(QColor(p["text2"]))
            painter.drawText(QRect(32, title_y + 24, max(0, w - 64), 22), Qt.AlignHCenter | Qt.AlignVCenter, subtitle)
        painter.end()


class NavigationToolbar(NavigationToolbar2QT):
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems
                      if item[0] in ("Home", "Back", "Forward", "Pan", "Zoom", "Save", "Subplots", "Customize"))

    def arrange(self):
        from utilities_qt.appearance import glyph
        from utilities_qt import theme
        p = theme.palette()
        actions = {a.text(): a for a in self.actions()}
        self.clear()
        color = p["icon"]
        self.cursor = self.addAction(glyph("target", p["accent"]), "定位读数", self.read)
        self.cursor.setCheckable(True)
        self.cursor.setChecked(True)
        self.pan_tool = actions["Pan"]
        for key in ("Pan", "Zoom"):
            self.addAction(actions[key])
            actions[key].toggled.connect(self.sync_cursor)
        self.shrink = self.addAction(glyph("zoom_out", color), "缩小", self.zoom_out)
        self.addAction(actions["Home"])
        self.divider = self.addSeparator()
        self.log_action = self.addAction("Log", self.toggle_log)
        self.log_action.setCheckable(True)
        self.log_action.setToolTip("切换对数 / 线性 Y 轴")
        self.addAction(actions["Save"])
        self.more_button = QToolButton()
        self.more_button.setIcon(glyph("more", color))
        self.more_button.setToolTip("更多图表操作")
        self.more_button.setPopupMode(QToolButton.InstantPopup)
        self.more_button.setStyleSheet("QToolButton::menu-indicator {image:none;}")
        menu = QMenu(self.more_button)
        self.more_actions = {}
        for key in ("Back", "Forward", "Subplots", "Customize"):
            if key in actions:
                action = actions[key]
                action.setText(action.toolTip())
                menu.addAction(action)
                self.more_actions[key] = action
        self.more_button.setMenu(menu)
        self.more = self.addWidget(self.more_button)

    def toggle_log(self, checked):
        from utilities_qt import theme
        p = theme.palette()
        ax = self.canvas.axes
        if checked:
            ys = [y for line in ax.lines for y in line.get_ydata() if math.isfinite(y)]
            pos = [y for y in ys if y > 0]
            if ys and len(pos) == len(ys):
                ax.set_yscale("log")
            else:
                thresh = max(min(pos) if pos else 1e-3, 1e-6)
                ax.set_yscale("symlog", linthresh=thresh)
            ax.grid(True, which="minor", axis="y", color=p["plot_grid_minor"], linewidth=0.55)
        else:
            ax.set_yscale("linear")
            ax.grid(False, which="minor", axis="y")
        if hasattr(self.canvas, "spectrum"):
            self.canvas.spectrum.refresh()
        self.canvas.draw_idle()

    def compact(self, compact):
        # Keep full chart toolset accessible in History & Workbench; hide secondary tools only if ultra-narrow
        pass

    def sync_cursor(self):
        self.cursor.setChecked(not self.canvas.axes.get_navigate_mode())

    def read(self):
        mode = self.canvas.axes.get_navigate_mode()
        if mode == "PAN":
            self.pan()
        elif mode == "ZOOM":
            self.zoom()
        self.sync_cursor()

    def zoom_out(self):
        self.read()
        self.push_current()
        ax = self.canvas.axes
        for limits, setter in ((ax.get_xlim(), ax.set_xlim), (ax.get_ylim(), ax.set_ylim)):
            a, b = limits
            pad = (b - a) / 4
            setter(a - pad, b + pad)
        self.push_current()
        self.canvas.draw_idle()


class MplCanvas(FigureCanvasQTAgg):
    """Single trace by default. Multi-series overlays are explicit comparisons."""

    def __init__(self, parent=None, width=5, height=4, dpi=100, xlabel="Wavelength (nm)", ylabel="Signal (pA)"):
        from utilities_qt import theme
        p = theme.palette()
        fig = Figure(figsize=(width, height), dpi=dpi, facecolor=p["plot_bg"],
                     tight_layout={"pad": .65, "rect": (0, 0, .975, .976)})
        super().__init__(fig)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(235, 145)
        self.axes = fig.add_subplot(111)
        self.axes.set_facecolor(p["plot_bg"])
        self.xlabel, self.ylabel = xlabel, ylabel
        self.colors = p["plot_colors"]
        self.lines = {}
        self._points = []
        self._empty = None
        self.toolbar = NavigationToolbar(self, parent, coordinates=False)
        from utilities_qt.appearance import glyph
        icons = {"Home": "fit", "Back": "back", "Forward": "forward", "Pan": "pan",
                 "Zoom": "zoom_in", "Save": "download", "Subplots": "config", "Customize": "wave"}
        self.toolbar.setIconSize(QSize(17, 17))
        self.toolbar.setMovable(False)
        for action in self.toolbar.actions():
            tip = {"Home": "还原视图", "Back": "后退", "Forward": "前进", "Pan": "平移",
                   "Zoom": "框选缩放", "Save": "保存图片", "Subplots": "图表布局", "Customize": "曲线样式"}
            if action.text() in tip:
                action.setToolTip(tip[action.text()])
                action.setIcon(glyph(icons[action.text()], p["icon"]))
        self.toolbar.arrange()
        self.reset_axes()
        from utilities_qt.spectrum import Spectrum
        self.spectrum = Spectrum(self)

    def apply_theme(self):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        self.colors = p["plot_colors"]
        self.figure.set_facecolor(p["plot_bg"])
        self.axes.set_facecolor(p["plot_bg"])
        for i, line in enumerate(self.axes.lines):
            line.set_color(self.colors[i % len(self.colors)])
        if hasattr(self, "spectrum"):
            self.spectrum.retheme()
        icons = {"Home": "fit", "Back": "back", "Forward": "forward", "Pan": "pan",
                 "Zoom": "zoom_in", "Save": "download", "Subplots": "config", "Customize": "wave"}
        for action in self.toolbar.actions():
            if action is self.toolbar.cursor:
                action.setIcon(glyph("target", p["accent"]))
            elif action is self.toolbar.shrink:
                action.setIcon(glyph("zoom_out", p["icon"]))
            elif action.text() in icons:
                action.setIcon(glyph(icons[action.text()], p["icon"]))
        if hasattr(self.toolbar, "more_button"):
            self.toolbar.more_button.setIcon(glyph("more", p["icon"]))
        for key, action in getattr(self.toolbar, "more_actions", {}).items():
            if key in icons:
                action.setIcon(glyph(icons[key], p["icon"]))
        if self._empty is not None:
            self._empty.update()
        self.draw_idle()

    def reset_axes(self):
        from utilities_qt import theme
        p = theme.palette()
        self.lines.clear()
        self._points = []
        ax = self.axes
        ax.clear()
        self.figure.set_facecolor(p["plot_bg"])
        ax.set_facecolor(p["plot_bg"])
        ax.set_axisbelow(True)
        ax.grid(visible=True, color=p["plot_grid"], linewidth=.75)
        ax.tick_params(axis="both", length=0, pad=7, labelsize=9.5, colors=p["plot_axis"])
        for key, spine in ax.spines.items():
            spine.set_color(p["plot_spine"])
            spine.set_visible(key in ("left", "bottom"))
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
        ax.set_xlabel(self.xlabel, color=p["plot_axis"], fontsize=9.5, labelpad=10)
        ax.set_ylabel(self.ylabel, color=p["plot_axis"], fontsize=9.5, labelpad=10)
        ax.margins(x=.02, y=.12)
        if hasattr(self.toolbar, "log_action"):
            self.toolbar.log_action.setChecked(False)
        self.toolbar.update()
        self.axes.set_axis_off()
        if hasattr(self, "spectrum"):
            self.spectrum.style()

    def rescale_trace(self):
        self.spectrum.clear_shade()
        self.axes.relim()
        self.axes.autoscale()

    @property
    def pts(self):
        return self._points

    @pts.setter
    def pts(self, points):
        if (not points and not self._points and not self.lines
                and self.axes.get_xlabel() == self.xlabel
                and self.axes.get_ylabel() == self.ylabel):
            self.toolbar.setVisible(False)
            if self._empty:
                self._empty.setVisible(True)
            return
        if (not points or list(self.lines) != ["live"] or self.axes.get_xlabel() != self.xlabel
                or self.axes.get_ylabel() != self.ylabel):
            self.reset_axes()
        self._points = points
        self.toolbar.setVisible(bool(points))
        if self._empty:
            self._empty.setVisible(not points)
        if points:
            self.axes.set_axis_on()
            if "live" not in self.lines:
                self.lines["live"], = self.axes.plot([], [], color=self.colors[0], linewidth=2.0)
            line = self.lines["live"]
            line.set_data(*zip(*points))
            line.set_marker("o" if len(points) == 1 else "")
            self.rescale_trace()
        self.spectrum.refresh()
        self.draw_idle()

    def update_plots(self, data):
        data = [row for row in data if len(row[0])]
        self.toolbar.setVisible(bool(data))
        if self._empty:
            self._empty.setVisible(not data)
        if (data and [row[3] for row in data] == list(self.lines)
                and self.axes.get_xlabel() == self.xlabel
                and self.axes.get_ylabel() == self.ylabel
                and all(len(xs) == len(ys) for xs, ys, _, _ in data)):
            for xs, ys, title, key in data:
                line = self.lines[key]
                line.set_data(xs, ys)
                line.set_label(_format_scan_name(title))
                line.set_marker("o" if len(xs) == 1 else "")
            if len(data) > 1 and getattr(self, "show_in_axes_legend", False):
                from utilities_qt import theme
                p = theme.palette()
                leg = self.axes.legend(
                    frameon=True, fontsize=8.5, ncol=min(3, len(data)),
                    facecolor=p["plot_legend_bg"], edgecolor=p["plot_legend_ec"],
                    framealpha=0.92, borderpad=0.5, labelspacing=0.35,
                )
                for text in leg.get_texts():
                    text.set_color(p["text2"])
            self.rescale_trace()
            self.spectrum.refresh()
            self.draw_idle()
            return
        self.reset_axes()
        if data:
            self.axes.set_axis_on()
        for index, (xs, ys, title, key) in enumerate(data):
            if len(xs) != len(ys):
                raise ValueError("曲线的横纵坐标数量不一致")
            disp_title = _format_scan_name(title)
            self.lines[key], = self.axes.plot(
                xs, ys, label=disp_title, linewidth=1.9,
                marker="o" if len(xs) == 1 else "",
                color=self.colors[index % len(self.colors)],
            )
        if len(data) > 1 and getattr(self, "show_in_axes_legend", False):
            from utilities_qt import theme
            p = theme.palette()
            leg = self.axes.legend(
                frameon=True, fontsize=8.5, ncol=min(3, len(data)),
                facecolor=p["plot_legend_bg"], edgecolor=p["plot_legend_ec"],
                framealpha=0.92, borderpad=0.5, labelspacing=0.35,
            )
            for text in leg.get_texts():
                text.set_color(p["text2"])
        self.spectrum.refresh()
        self.draw_idle()


class MeasurementPlot:
    """The selected data table owns the graph until a Run or report takes it."""

    def __init__(self, *, state, title, clear, layout, header, tabs, tables, units, busy):
        self.state = state
        self.title, self.clear_button = title, clear
        self.plot_layout, self.header = layout, header
        self.tables, self.units = tables, units
        self.busy = busy
        self.restore_run = None
        self.changed = None
        self.series_items = []
        self.canvas = MplCanvas(tabs)
        self.empty_state = EmptyPlotLabel("等待扫描", self.canvas)
        self.empty_state.setObjectName("emptyPlot")
        self.empty_state.setAlignment(Qt.AlignCenter)
        self.empty_state.setAttribute(Qt.WA_TransparentForMouseEvents)
        QVBoxLayout(self.canvas).addWidget(self.empty_state)
        self.canvas._empty = self.empty_state
        self.readout = QLabel()
        self.readout.setObjectName("plotReadout")
        self.readout.setWordWrap(True)
        self.readout.setTextFormat(Qt.PlainText)
        header.addStretch()
        header.addWidget(self.canvas.toolbar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.readout)
        self.state.set_table(tabs.currentIndex())
        tabs.currentChanged.connect(self.select_table)

    @property
    def reviewing(self):
        return self.state.borrower is not None

    @property
    def run_mode(self):
        return self.state.recipe

    def select_table(self, index):
        self.state.set_table(index)
        self.restore()

    def set_mode(self, run_mode):
        self.state.set_recipe(run_mode)
        self.clear_button.setVisible(not run_mode)
        self.restore()

    def borrow(self, owner, layout, tools, *, index=None, stretch=5):
        if self.busy():
            raise ValueError("请等待当前扫描或移动结束")
        self.state.borrow(owner)
        self.canvas.toolbar.compact(owner == "history")
        self._empty_text = self.empty_state.text()
        if index is None:
            layout.addWidget(self.canvas, 1)
            tools.addWidget(self.canvas.toolbar)
        else:
            layout.insertWidget(index, self.canvas, stretch)
            tools.addWidget(self.canvas.toolbar)
        self.canvas.show()
        self.canvas.toolbar.setEnabled(True)
        self.canvas.toolbar.show()

    def release(self, owner):
        self.state.release(owner)
        self.canvas.toolbar.compact(False)
        header_index = next(
            (i for i in range(self.plot_layout.count())
             if self.plot_layout.itemAt(i).layout() is self.header),
            0,
        )
        self.plot_layout.insertWidget(header_index + 1, self.canvas, 1)
        self.header.addWidget(self.canvas.toolbar)
        self.canvas.show()
        self.empty_state.setText(self._empty_text)
        self.restore()

    def restore(self):
        if self.reviewing:
            return
        self.canvas.toolbar.setEnabled(True)
        if self.run_mode:
            self.canvas.xlabel, self.canvas.ylabel = "Wavelength (nm)", "Signal (pA)"
            self.title.setText("实时光谱")
            self.empty_state.setText("等待采集")
            self.series_items = []
            self.canvas.pts = []
            self.readout.hide()
            if self.restore_run:
                self.restore_run()
            return
        index = self.state.table
        if 0 <= index < len(self.tables):
            self.tables[index].updatePlots(index - 1)

    def draw_table(self, detector, data, result):
        if not result and (detector < 0 or detector >= len(self.units) or detector + 1 >= len(self.tables)):
            return
        if not self.state.can_plot(0 if result else detector + 1):
            return
        if result:
            unit = "Result"
        else:
            unit = self.units[detector]
        self.title.setText("计算曲线" if result else "扫描曲线")
        self.empty_state.setText("暂无计算结果" if result else
                                 ("未选择记录" if self.tables[detector + 1].rowCount() else "等待扫描"))
        table = self.tables[0 if result else detector + 1]
        units = {table.store.metadata[key].get("x_unit", "nm") for _, _, _, key in data}
        unit_x = next(iter(units)) if len(units) == 1 else ""
        self.canvas.xlabel = {"nm": "Wavelength (nm)", "deg": "Angle (deg)", "mm": "Position (mm)",
                              "index": "Sample index"}.get(unit_x, "Position")
        self.readout.setVisible(bool(data))
        self.clear_button.setVisible(bool(data))
        self.clear_button.setEnabled(not self.busy())
        self.canvas.ylabel = "Result" if result else f"Signal ({unit})"
        # Display latest trace first in multi-overlay color assignment so newest scan is primary blue
        ordered = list(reversed(data)) if len(data) > 1 else list(data)
        self.canvas.update_plots(ordered)
        from utilities_qt import theme
        colors = theme.palette()["plot_colors"]
        self.series_items = [
            (colors[i % len(colors)], _format_scan_name(item[2]))
            for i, item in enumerate(ordered)
        ]
        if data and len(data[-1][0]):
            xs, ys, name, _ = data[-1]
            name = _format_scan_name(name)
            label_text = name if len(data) == 1 else "   ".join(n for _, n in self.series_items)
            self.state.readout = Readout(label_text, len(xs), ys[-1], unit)
            self.readout.setText(f"{label_text}    ·    {len(xs)} 点    ·    {xs[-1]:g} {unit_x}    /    {ys[-1]:.7g} {unit}")
        else:
            self.series_items = []
            self.state.readout = Readout()
            self.readout.setText("选择记录查看曲线，勾选多条可叠加比较" if not result else "选择计算结果查看曲线")
        if self.changed:
            self.readout.hide()
            self.clear_button.hide()
            self.changed()

    def clear_current(self):
        index = self.state.table
        if not self.state.can_plot(index) or self.busy() or index >= len(self.tables):
            return
        table = self.tables[index]
        table.clearSelection()
        table.focus_trace(None)
        self.restore()
