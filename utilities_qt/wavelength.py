"""V4 Inline 160.8 nm Wavelength Calibration View (F06–F09)."""
from matplotlib.collections import LineCollection
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QFrame, QHBoxLayout, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from measurement.tasks import StationTasks
from measurement.wavelength import GRID, REFERENCE
from utilities_qt.appearance import action_icon, glyph
from utilities_qt.typography import apply_mono
from utilities_qt.widgets import bar, label, repolish, set_pill


class WavelengthPanel(QFrame):
    def __init__(self, page, recipe):
        super().__init__(page)
        from utilities_qt import theme
        from utilities_qt.workbench import frame, icon_label
        p = theme.palette()

        self.page, self.recipe = page, recipe
        self.active = False
        self.jobs = None
        self._ref_line = None
        self._ref_text = None
        self._banner_tone = "accent"
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)

        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(0)

        # 1. Top Header Bar (F06–F09: 40x40 target badge + "波长校准" + status pill + "17 / 21 点")
        header_f, h_row = frame("deviceHeader", True, (24, 0, 24, 0), 10)
        header_f.setFixedHeight(66)
        badge_f, badge_lay = frame("iconBadge", True, 0, 0)
        badge_f.setFixedSize(38, 38)
        self._target_icon = icon_label("target", p["accent"], 19)
        badge_lay.addStretch()
        badge_lay.addWidget(self._target_icon, 0, Qt.AlignCenter)
        badge_lay.addStretch()

        self.stage = label("波长校准", "heading")
        self.stage.setStyleSheet("font-size:18px; font-weight:500;")
        self.status_pill = label("● 校准中")
        self.status_pill.setFixedHeight(23)
        set_pill(self.status_pill, "accent")

        self.points_counter = label("0 / 21 点", "hint")
        apply_mono(self.points_counter)

        h_row.addWidget(badge_f, 0, Qt.AlignVCenter)
        h_row.addWidget(self.stage, 0, Qt.AlignVCenter)
        h_row.addWidget(self.status_pill, 0, Qt.AlignVCenter)
        h_row.addStretch()
        h_row.addWidget(self.points_counter, 0, Qt.AlignVCenter)
        self.layout_box.addWidget(header_f)

        # 2. Slim Full-Width Progress Bar (F06–F09)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(GRID))
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setStyleSheet("border-radius:0px;")
        self.layout_box.addWidget(self.progress_bar)

        # 3. Chart Toolbar & Canvas Container
        body_w = QWidget()
        body_col = QVBoxLayout(body_w)
        body_col.setContentsMargins(24, 10, 24, 14)
        body_col.setSpacing(12)

        self._legend_swatch = QFrame()
        self._legend_swatch.setFixedSize(16, 3)
        self._legend_swatch.setStyleSheet(f"background:{p['plot_curve']}; border-radius:1.5px;")
        self._legend_lbl = label("光电流", "hint")
        self.tools = bar(self._legend_swatch, self._legend_lbl, None)
        self.tools.setSpacing(8)
        body_col.addLayout(self.tools)

        self.chart = QVBoxLayout()
        self.chart.setContentsMargins(0, 0, 0, 0)
        body_col.addLayout(self.chart, 1)

        # 4. Four Summary Stat Cards (扫描范围, 步长, 样品台角度, 探测器角度)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        for cap_s, val_s in (
            ("扫描范围", "158 – 162 nm"),
            ("步长", "0.20 nm"),
            ("样品台角度", "0.00°"),
            ("探测器角度", "180.00°"),
        ):
            sc, sc_col = frame("calStatCard", False, (16, 11, 16, 11), 4)
            sc_col.addWidget(label(cap_s, "deviceCaption"))
            v_lbl = label(val_s, "deviceStrong")
            apply_mono(v_lbl)
            sc_col.addWidget(v_lbl)
            stats_row.addWidget(sc, 1)
        body_col.addLayout(stats_row)

        # 5. Semantic Status Info/Result Banner
        self.banner, b_row = frame("infoBanner", True, (14, 11, 14, 11), 9)
        self._banner_icon = icon_label("info", p["accent"], 16)
        self.detail = label("")
        self.detail.setWordWrap(True)
        b_row.addWidget(self._banner_icon, 0, Qt.AlignVCenter)
        b_row.addWidget(self.detail, 1)
        body_col.addWidget(self.banner)
        self.layout_box.addWidget(body_w, 1)

        # 6. Bottom Footer Bar ("仪表平均 3 次 · 每点软件读取 1 次" + [停止校准] / [返回档案])
        foot_f, f_row = frame("deviceFooter", True, (24, 0, 24, 0), 12)
        foot_f.setFixedHeight(58)
        self.meta_hint = label("仪表平均 3 次   ·   每点软件读取 1 次", "hint")
        self.stop = QPushButton("停止校准")
        self.stop.setObjectName("cancelRun")
        self.stop.setFixedHeight(38)
        self.stop.setMinimumWidth(116)
        self.stop.clicked.connect(self.cancel)

        self.back = QPushButton("返回档案")
        self.back.setFixedHeight(38)
        self.back.setMinimumWidth(116)
        self.back.clicked.connect(self.leave)

        action_icon(self.stop, "stop_square", p["danger"], 4)
        action_icon(self.back, "back", p["text1"], 4)
        f_row.addWidget(self.meta_hint)
        f_row.addStretch()
        f_row.addWidget(self.stop)
        f_row.addWidget(self.back)
        self.layout_box.addWidget(foot_f)
        self.hide()

    def apply_theme(self):
        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon
        p = theme.palette()
        retint_icon(self._target_icon, p["accent"])
        self._legend_swatch.setStyleSheet(f"background:{p['plot_curve']}; border-radius:1.5px;")
        action_icon(self.stop, "stop_square", p["danger"], 4)
        action_icon(self.back, "back", p["text1"], 4)
        col_map = {"accent": p["accent"], "ok": p["ok"], "warn": p["warn"], "danger": p["danger"]}
        retint_icon(self._banner_icon, col_map.get(self._banner_tone, p["accent"]))
        if self.active and hasattr(self, "canvas") and self.points:
            for line in self.canvas.axes.lines:
                line.set_marker("o")
                line.set_markersize(4.4)
            self._draw_reference_marker()

    def _set_banner(self, tone, icon_name, message):
        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon
        p = theme.palette()
        self._banner_tone = tone
        if self.banner.property("tone") != tone:
            self.banner.setProperty("tone", tone)
            repolish(self.banner)
        self._banner_icon._glyph_name = icon_name
        col_map = {"accent": p["accent"], "ok": p["ok"], "warn": p["warn"], "danger": p["danger"]}
        retint_icon(self._banner_icon, col_map.get(tone, p["accent"]))
        self.detail.setText(message)

    def _apply_peak_headroom(self):
        if not hasattr(self, "canvas") or not self.points:
            return
        ys = [v for _, v in self.points if v == v]
        if not ys:
            return
        ymin, ymax = min(ys), max(ys)
        span = max(abs(ymax - ymin), abs(ymax) * 0.1, 1e-6)
        lo = min(0.0, ymin - span * 0.04) if ymin >= 0 else ymin - span * 0.06
        self.canvas.axes.set_ylim(lo, ymax + span * 0.16)

    def _draw_reference_marker(self):
        """Overlay vertical dashed 160.8 nm reference peak guide without polluting ax.lines."""
        from utilities_qt import theme
        from utilities_qt.spectrum import _chinese_font
        if not hasattr(self, "canvas") or not self.canvas.axes.lines:
            return
        p = theme.palette()
        ax = self.canvas.axes
        self._clear_reference_marker()
        self._ref_line = LineCollection(
            [[(REFERENCE, 0.0), (REFERENCE, 1.0)]],
            transform=ax.get_xaxis_transform(),
            colors=[p["ok"]],
            linewidths=1.1,
            linestyles=(0, (3, 3)),
            alpha=0.85,
            zorder=3,
        )
        ax.add_collection(self._ref_line, autolim=False)
        font = _chinese_font()
        kw = dict(fontfamily=font) if font else {}
        self._ref_text = ax.annotate(
            f"参考峰 {REFERENCE:g} nm",
            xy=(REFERENCE, 0.94),
            xycoords=ax.get_xaxis_transform(),
            xytext=(6, 0),
            textcoords="offset points",
            fontsize=9.5,
            color=p["ok"],
            weight="bold",
            va="top",
            ha="left",
            **kw,
        )
        self._ref_text.set_in_layout(False)
        self.canvas.draw_idle()

    def _clear_reference_marker(self):
        for artist_attr in ("_ref_line", "_ref_text"):
            artist = getattr(self, artist_attr, None)
            if artist is not None:
                try:
                    artist.remove()
                except Exception:
                    pass
                setattr(self, artist_attr, None)

    def start(self):
        if self.timer.isActive():
            return
        r = self.recipe
        if r.busy() or r.session:
            self.page.wave_status.setText("请先结束当前任务")
            return
        if not self.active:
            r.view.display.borrow("wavelength", self.chart, self.tools)
            self.active = True
        if hasattr(self.page, "right_header"):
            self.page.right_header.hide()
        self.page.editor.tabs.hide()
        self.page.footer.hide()
        self.page.load_button.setEnabled(False)
        self.page.system_ports.setEnabled(False)
        self.show()
        self.stop.show()
        self.stop.setEnabled(True)
        self.back.hide()
        self.page.calibrate_button.setEnabled(False)
        self.page.wave_status.setText("● 校准中")
        set_pill(self.page.wave_status, "accent")

        self.stage.setText("波长校准")
        self.status_pill.setText("● 校准中")
        set_pill(self.status_pill, "accent")
        self.points_counter.setText(f"0 / {len(GRID)} 点")
        self.progress_bar.setValue(0)
        self._set_banner("accent", "info", "扫描完成后自动判定峰值位置，偏移超过允许范围时不会自动启用。")

        self.canvas = r.view.display.canvas
        self.canvas.xlabel, self.canvas.ylabel = "Wavelength (nm)", "Signal (pA)"
        self.canvas.pts = []
        r.view.display.empty_state.setText("正在准备校准")
        self.canvas.toolbar.setEnabled(False)
        self.points, self.current, self.cancelled = [], 0, False
        self._sync_workspace_header()

        flow = r.workflow
        self.jobs = StationTasks(
            r.station, r.lib.root, heartbeat=flow.heartbeat, operations=flow.operations
        )
        try:
            self.jobs.calibrate(simulated=r.view.simulated, operator=r.operator.text().strip())
        except Exception as exc:
            self.finish(str(exc))
            return
        self.timer.start(45)

    def _sync_workspace_header(self):
        ws = getattr(self.recipe, "workspace", None)
        if ws is not None and hasattr(ws, "_sync_breadcrumb"):
            ws._sync_breadcrumb()

    def cancel(self):
        if not self.jobs or not self.jobs.cancel():
            return
        self.cancelled = True
        self.stop.setEnabled(False)
        self.status_pill.setText("● 正在停止")
        set_pill(self.status_pill, "warn")

    def receive(self, event):
        sweep, nm, value = event
        if sweep != self.current:
            self.points = []
            self.current = sweep
        self.points.append((nm, value))

    def poll(self):
        previous = self.current, len(self.points)
        done = self.jobs.poll(self.receive)
        if self.points and previous != (self.current, len(self.points)):
            self.canvas.pts = list(self.points)
            for line in self.canvas.axes.lines:
                line.set_marker("o")
                line.set_markersize(4.4)
            self._apply_peak_headroom()
            self._draw_reference_marker()
            n_pts = len(self.points)
            self.points_counter.setText(f"{n_pts} / {len(GRID)} 点")
            self.progress_bar.setValue(n_pts)
        if done:
            self.timer.stop()
            error = self.jobs.error
            stopped = self.cancelled or self.recipe.station.cancel.is_set()
            self.finish(str(error) if error else "已停止校准，核实现场位置后再操作。" if stopped else "")

    def finish(self, error):
        self.stop.hide()
        self.back.show()
        self.canvas.toolbar.setEnabled(True)
        if self.recipe.view.refresh_positions:
            self.recipe.view.refresh_positions()
        self.page.refresh()
        self.recipe.ready()
        self._sync_workspace_header()
        if error:
            stopped = "已停止" in error
            self.stage.setText("波长校准")
            self.status_pill.setText("● 已停止" if stopped else "● 校准失败")
            set_pill(self.status_pill, "warn" if stopped else "danger")
            self.page.wave_status.setText("● 已停止" if stopped else "● 校准失败")
            set_pill(self.page.wave_status, "warn" if stopped else "danger")
            self._set_banner("warn" if stopped else "danger", "alert", error)
            return
        self.stage.setText("波长校准")
        self.status_pill.setText("● 已校准")
        set_pill(self.status_pill, "ok")
        self.points_counter.setText(f"{len(GRID)} / {len(GRID)} 点")
        self.progress_bar.setValue(len(GRID))
        for line in self.canvas.axes.lines:
            line.set_marker("o")
            line.set_markersize(4.4)
        self._apply_peak_headroom()
        self._draw_reference_marker()
        self.canvas.spectrum.select(GRID.index(REFERENCE))
        self._set_banner("ok", "check_circle", f"峰位 {REFERENCE:g} nm，已通过本次连接的波长校准。")
        QMessageBox.information(self, "MMC", "校准完成")

    def leave(self):
        if self.active and not self.timer.isActive():
            self._clear_reference_marker()
            self.recipe.view.display.release("wavelength")
            self.active = False
            self.hide()
            if hasattr(self.page, "right_header"):
                self.page.right_header.show()
            self.page.editor.tabs.show()
            self.page.footer.show()
            self.page.load_button.setEnabled(True)
            self.page.system_ports.setEnabled(True)
            self._sync_workspace_header()
