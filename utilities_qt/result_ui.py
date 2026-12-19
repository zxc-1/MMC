"""On-screen review and spreadsheet publication without a browser or Office (E17–E18)."""
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from measurement.calibration_trace import csv_line
from measurement.manual_log import read_scan, reference
from measurement.method import load, require
from measurement.quality import boundary_checks
from measurement.reporting import results
from measurement.scan_output import coordinates
from utilities.scan_files import publish_csv
from utilities_qt.appearance import action_icon
from utilities_qt.plot import MplCanvas
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import bar, fill, label, open_file, set_pill, table


def display(v):
    return "—" if v is None else f"{v:.6g}"


class PlotReview(QDialog):
    """Temporarily move the main canvas and its toolbar into a modal review."""

    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        self.display = host.view.display
        self.plot: MplCanvas = self.display.canvas
        self._apply_theme = self._refresh_dialog_theme
        self._apply_theme()
        theme.bind(self, self._apply_theme)

    def _refresh_dialog_theme(self):
        from utilities_qt import theme
        self.setStyleSheet(font_rule() + theme.qss_dialog())

    def exec(self):
        panel = self.display
        panel.borrow(
            "dialog", self.body_layout, self.tools,
            index=self.plot_index, stretch=getattr(self, "plot_stretch", 5),
        )
        try:
            self.redraw()
            return super().exec()
        finally:
            from utilities_qt import theme
            theme.unsubscribe(self._apply_theme)
            panel.release("dialog")
            self.deleteLater()


class ResultDialog(PlotReview):
    def __init__(self, host, run, series, publish):
        self.host, self.run, self.series, self.publish = host, run, series, publish
        self.comparison = None
        self.data = results(run, series)
        super().__init__(host)
        self.setWindowTitle("MMC   /   结果复核")
        self.setMinimumSize(1020, 680)
        self.resize(1080, 720)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Header Band (E17.png) ---
        head = QFrame()
        head.setObjectName("switchHead")
        h_row = QHBoxLayout(head)
        h_row.setContentsMargins(24, 16, 24, 14)
        h_row.setSpacing(13)
        badge = QFrame()
        badge.setObjectName("dialogIconBadge")
        badge.setProperty("tone", "accent")
        badge.setFixedSize(38, 38)
        bl = QHBoxLayout(badge)
        bl.setContentsMargins(0, 0, 0, 0)
        self._head_icon = QLabel()
        self._head_icon.setAlignment(Qt.AlignCenter)
        bl.addWidget(self._head_icon)
        h_row.addWidget(badge, 0, Qt.AlignVCenter)
        h_row.addWidget(label("结果复核", "title"), 1, Qt.AlignVCenter)
        root.addWidget(head)

        # --- Body ---
        body_widget = QWidget()
        self.body_layout = QVBoxLayout(body_widget)
        self.body_layout.setContentsMargins(24, 16, 24, 14)
        self.body_layout.setSpacing(12)
        root.addWidget(body_widget, 1)

        button = host.button
        self.pick = QComboBox()
        for angle, rep in sorted(set((v[0], v[1]) for v in self.data)):
            self.pick.addItem(f"{angle:g}°   ·   第 {rep} 轮", (angle, rep))
        origin = "模拟" if run["mode"] == "SIM" else ("只读" if run.get("source") == "file" else "仪器")
        self.origin_pill = set_pill(label(origin), "accent" if origin == "模拟" else "neutral")

        self.metric = QComboBox()
        self.metric.addItems(["平均反射率 AVE", "S 偏振", "P 偏振", "叠加 AVE / S / P"])
        self.metric.hide()

        strip = QFrame()
        strip.setObjectName("modeStrip")
        st_row = QHBoxLayout(strip)
        st_row.setContentsMargins(3, 2, 3, 2)
        st_row.setSpacing(2)
        self._metric_group = QButtonGroup(strip)
        self._metric_group.setExclusive(True)
        self._metric_btns = []
        for idx, cap in enumerate(("AVE", "S", "P", "叠加")):
            mb = QPushButton(cap)
            mb.setCheckable(True)
            mb.setCursor(Qt.PointingHandCursor)
            mb.setChecked(idx == 0)
            self._metric_group.addButton(mb, idx)
            mb.clicked.connect(lambda _, i=idx: self.metric.setCurrentIndex(i))
            st_row.addWidget(mb)
            self._metric_btns.append(mb)

        def _sync_metric_strip(idx):
            for i, mb in enumerate(self._metric_btns):
                mb.blockSignals(True)
                mb.setChecked(i == idx)
                mb.blockSignals(False)
            self.refresh()

        self.metric.currentIndexChanged.connect(_sync_metric_strip)

        self.uv_button = button("对比 UV", self.load_uv)
        top_bar = bar(
            label(f"{run['sample']}", "heading"),
            self.origin_pill,
            None,
            self.pick,
            strip,
            self.uv_button,
        )
        top_bar.setSpacing(10)
        self.body_layout.addLayout(top_bar)

        self.plot_stretch = 3
        self._legend_swatch = QFrame()
        self._legend_swatch.setFixedSize(16, 3)
        self._legend_lbl = label("AVE", "hint")
        self.tools = bar(self._legend_swatch, self._legend_lbl, None)
        self.tools.setSpacing(8)
        self.body_layout.addLayout(self.tools)
        self.plot_index = self.body_layout.count()

        self.summary = label("", "hint")
        self.valid_pill = set_pill(label(""), "ok")
        self.page = QSpinBox()
        self.page.setPrefix("页 ")
        self.page.setMinimum(1)
        self.page.valueChanged.connect(self.fill_page)
        tbl_hdr = bar(label("反射率明细", "heading"), self.summary, None, self.page, self.valid_pill)
        tbl_hdr.setSpacing(10)
        self.body_layout.addLayout(tbl_hdr)

        self.rows = table(["角度 °", "轮次", "波段", "波长 nm", "S %", "P %", "AVE %"], 3)
        self.rows.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.rows.setMinimumHeight(206)
        self.body_layout.addWidget(self.rows, 4)

        # --- Footer ---
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        f_row = QHBoxLayout(foot)
        f_row.setContentsMargins(24, 14, 24, 14)
        f_row.setSpacing(10)
        self.location = label("", "hint")
        self.location.setWordWrap(True)
        self.folder = button("查看文件", lambda: open_file(self.saved.parent))
        self.folder.setObjectName("mutedLink")
        self.folder.hide()
        self.close_button = button("关闭", self.accept)
        self.export_button = button("导出 Excel", self.save, "primary")
        self.exporting = False
        f_row.addWidget(self.folder)
        f_row.addWidget(self.location, 1)
        f_row.addStretch()
        f_row.addWidget(self.close_button)
        f_row.addWidget(self.export_button)
        root.addWidget(foot)

        self.pick.currentIndexChanged.connect(self.refresh)
        self._refresh_dialog_theme()
        self.refresh()

    def _refresh_dialog_theme(self):
        from utilities_qt import theme
        super()._refresh_dialog_theme()
        p = theme.palette()
        if hasattr(self, "_head_icon"):
            self._head_icon.setPixmap(theme.vector_pixmap("chart_line", p["accent"], 18))
            self._legend_swatch.setStyleSheet(f"background:{p['plot_curve']}; border-radius:1.5px;")
            action_icon(self.uv_button, "git_compare", p["icon"], 4)
            action_icon(self.folder, "folder", p["text2"], 4)
            action_icon(self.export_button, "report", "#FFFFFF", 4)

    def redraw(self):
        self.refresh()

    def load_uv(self):
        from measurement.uv_compare import compare_csv
        path, _ = QFileDialog.getOpenFileName(self, "选择 UV 光谱", "", "光谱文件 (*.csv)")
        if path:
            self.comparison = compare_csv(self.run, self.series, Path(path))
            if self.metric.currentIndex() == 3:
                self.metric.blockSignals(True)
                self.metric.setCurrentIndex(0)
                self.metric.blockSignals(False)
            self.rows.setColumnCount(11)
            self.rows.setHorizontalHeaderLabels([
                "角度 °", "轮次", "波段", "波长 nm", "S %", "P %", "AVE %",
                "UV S", "UV P", "UV AVE", "差值 / 百分点",
            ])
            self.location.setText(Path(path).name)
            self.folder.hide()
            self.refresh()

    def refresh(self):
        key = self.pick.currentData()
        data = self.comparison or self.data
        self.visible_rows = [r for r in data if tuple(r[:2]) == key]
        traces = []
        metrics = [(6, "AVE"), (4, "S"), (5, "P")]
        choice = self.metric.currentIndex()
        selected = metrics if choice == 3 else [metrics[choice]]
        if self.comparison and choice != 3:
            idx, title = selected[0]
            if any(row[idx + 3] is not None for row in self.visible_rows):
                selected.append((idx + 3, "UV " + title))
        for idx, title in selected:
            x, y = [], []
            last = None
            for row in self.visible_rows:
                if last is not None and row[2] != last:
                    x.append(float("nan"))
                    y.append(float("nan"))
                x.append(row[3])
                y.append(row[idx] if row[idx] is not None else float("nan"))
                last = row[2]
            traces.append((x, y, title, ("result", idx)))
        if self.display.reviewing:
            self.plot.xlabel = "Wavelength (nm)"
            self.plot.ylabel = "Reflectance (%)"
            self.plot.update_plots(traces)
        self._legend_lbl.setText("  ·  ".join(t[2] for t in traces))
        valid = sum(r[6] is not None for r in self.visible_rows)
        self.valid_pill.setText(f"✓ {valid} / {len(self.visible_rows)} 点有效")
        summary = f"有效 AVE   {valid} / {len(self.visible_rows)} 点   ·   共用边界按波段保留"
        if self.comparison:
            summary += f"   ·   UV 对齐 {sum(r[10] is not None for r in self.visible_rows)} 点   ·   差值为 VUV − UV"
        checks = list(boundary_checks(self.visible_rows))
        if any(review for _, review, _ in checks):
            summary += "   ·   交界需复核"
        self.summary.setToolTip("\n".join(line for _, _, line in checks))
        self.summary.setText(summary)
        self.page.blockSignals(True)
        self.page.setMaximum(max(1, (len(self.visible_rows) + 999) // 1000))
        self.page.setVisible(self.page.maximum() > 1)
        self.page.setValue(1)
        self.page.blockSignals(False)
        self.fill_page()

    def fill_page(self):
        start = (self.page.value() - 1) * 1000
        fill(
            self.rows,
            [[display(a), rep, band + 1, *map(display, values)]
             for a, rep, band, *values in self.visible_rows[start:start + 1000]],
        )
        for row_i in range(self.rows.rowCount()):
            ave_cell = self.rows.item(row_i, 6)
            if ave_cell is not None:
                f = ave_cell.font()
                f.setWeight(QFont.DemiBold)
                ave_cell.setFont(f)

    def save(self):
        self.publish(False, comparison=self.comparison, finished=self.export_done)
        self.export_button.setEnabled(False)
        self.folder.hide()
        self.exporting = True
        self.location.setText("正在导出 Excel…")

    def done(self, result):
        if not self.exporting:
            super().done(result)

    def export_done(self, job):
        self.export_button.setEnabled(True)
        self.exporting = False
        if job.error:
            self.location.setText("未能导出，请检查后重试")
            return
        self.saved = job.saved
        self.folder.show()
        self.location.setText(f"已保存   {self.saved}")


class ScanDialog(PlotReview):
    def __init__(self, host, path):
        self.path = path
        self.record = load(path)
        super().__init__(host)
        self.setWindowTitle("手动采集   /   " + path.parent.name)
        self.setMinimumSize(900, 600)
        self.resize(940, 640)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QFrame()
        head.setObjectName("switchHead")
        h_row = QHBoxLayout(head)
        h_row.setContentsMargins(24, 16, 24, 14)
        h_row.setSpacing(13)
        badge = QFrame()
        badge.setObjectName("dialogIconBadge")
        badge.setProperty("tone", "accent")
        badge.setFixedSize(38, 38)
        bl = QHBoxLayout(badge)
        bl.setContentsMargins(0, 0, 0, 0)
        self._head_icon = QLabel()
        self._head_icon.setAlignment(Qt.AlignCenter)
        bl.addWidget(self._head_icon)
        h_row.addWidget(badge, 0, Qt.AlignVCenter)
        h_row.addWidget(label("手动采集 · 参考运算与导出", "title"), 1, Qt.AlignVCenter)
        root.addWidget(head)

        body_widget = QWidget()
        self.body_layout = QVBoxLayout(body_widget)
        self.body_layout.setContentsMargins(24, 16, 24, 14)
        self.body_layout.setSpacing(12)
        root.addWidget(body_widget, 1)

        self.curves, self.reference, self.op = QComboBox(), QComboBox(), QComboBox()
        self.reference.addItem("无参考", None)
        self.op.addItems(["/", "*", "+", "-"])
        axis_names = {"wave": "单色仪", "sample": "样品台", "detector": "探测器"}
        for i, scan in enumerate(self.record["scans"]):
            ax_lbl = axis_names.get(scan["axis"], scan["axis"])
            name = f"{i+1:02d}   {ax_lbl} · {scan['total']} 点"
            self.curves.addItem(name, i)
            self.reference.addItem(name, i)
        self.other = host.button("选择参考记录", self.load_reference)
        self.calc_button = host.button("计算", self.show_curve, "primary")
        self.external = None
        ctrl_row = bar(
            label("当前曲线", "note"), self.curves, self.op,
            self.reference, self.other, None, self.calc_button,
        )
        ctrl_row.setSpacing(8)
        self.body_layout.addLayout(ctrl_row)

        self._scan_swatch = QFrame()
        self._scan_swatch.setFixedSize(16, 3)
        self._scan_lbl = label("当前曲线", "hint")
        self.tools = bar(self._scan_swatch, self._scan_lbl, None)
        self.tools.setSpacing(8)
        self.body_layout.addLayout(self.tools)
        self.plot_index = self.body_layout.count()

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(112)
        apply_mono(self.log)
        self.log.setPlainText(
            self.record["started"] + "   " + self.record["mode"] + "   " + self.record.get("message", "")
            + "\n" + "\n".join(map(str, self.record["commands"] + self.record["events"]))
        )
        self.body_layout.addWidget(self.log)

        self.output = []
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        f_row = QHBoxLayout(foot)
        f_row.setContentsMargins(24, 14, 24, 14)
        f_row.setSpacing(10)
        f_row.addStretch()
        self.close_button = host.button("关闭", self.accept)
        self.export_button = host.button("导出当前曲线", self.export, "primary")
        f_row.addWidget(self.close_button)
        f_row.addWidget(self.export_button)
        root.addWidget(foot)

        self.curves.currentIndexChanged.connect(lambda: host.guard(self.show_curve))
        self._refresh_dialog_theme()

    def _refresh_dialog_theme(self):
        from utilities_qt import theme
        super()._refresh_dialog_theme()
        p = theme.palette()
        if hasattr(self, "_head_icon"):
            self._head_icon.setPixmap(theme.vector_pixmap("calculator", p["accent"], 18))
            self._scan_swatch.setStyleSheet(f"background:{p['plot_curve']}; border-radius:1.5px;")
            action_icon(self.other, "folder", p["icon"], 4)
            action_icon(self.calc_button, "calculator", "#FFFFFF", 4)
            action_icon(self.export_button, "download", "#FFFFFF", 4)

    def redraw(self):
        if self.curves.count():
            self.show_curve()
        else:
            self.plot.pts = []

    def load_reference(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择手动扫描记录", str(self.path.parent.parent), "扫描记录 (manual.json)"
        )
        if not path:
            return
        self.external = Path(path)
        self.reference.clear()
        self.reference.addItem("无参考", None)
        for i, scan in enumerate(load(self.external)["scans"]):
            self.reference.addItem(f"参考 {i+1:02d} · {scan['axis']}", i)
        self.reference.setCurrentIndex(1)

    def show_curve(self):
        i = self.curves.currentData()
        require(i is not None, "记录中没有完整扫描")
        scan, pts = read_scan(self.path, i)
        idx = self.reference.currentData()
        if idx is not None:
            src = self.external or self.path
            require(load(src)["mode"] == self.record["mode"], "模拟曲线和实测曲线不可混用")
            base, points = read_scan(src, idx)
            require(base["axis"] == scan["axis"] and base.get("fixed") == scan.get("fixed"), "参考轴不一致")
            if scan.get("fixed"):
                require(base["positions"] == scan["positions"], "参考曲线定点位置不一致")
            pts = reference(pts, points, self.op.currentText())
        self.plot.xlabel = (
            "Sample index" if scan.get("fixed")
            else ("Wavelength (nm)" if scan["axis"] == "wave" else "Angle (deg)")
        )
        self.plot.ylabel = "Signal (pA)" if idx is None else "Result"
        self.plot.pts = self.output = pts
        self._scan_lbl.setText(self.curves.currentText() if idx is None else f"{self.curves.currentText()}  {self.op.currentText()}  {self.reference.currentText()}")

    def export(self):
        self.show_curve()
        dest, _ = QFileDialog.getSaveFileName(
            self, "导出当前曲线", str(self.path.parent / "curve.csv"), "CSV (*.csv)"
        )
        if dest:
            header = f"# MMC {self.record['mode']} {self.record['id']}\n"
            scan = self.record["scans"][self.curves.currentData()]
            unit = coordinates(scan["axis"], scan.get("fixed", False))["x_unit"]
            y_label = "Signal (pA)" if self.reference.currentData() is None else "Result"
            header += f"# {scan['axis']} ({unit}),{y_label}\n"
            publish_csv(
                Path(dest),
                header + csv_line(self.record.get("wavelength_calibration")),
                self.output,
            )
