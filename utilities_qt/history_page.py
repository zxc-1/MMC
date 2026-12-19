"""V4 MMC History, Review, UV Comparison & Excel Report Page (E01–E21)."""
from pathlib import Path

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSizePolicy,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from measurement.manual_log import read_scan
from measurement.method import ROLES, load, require
from measurement.records import load_import, open_record, report_files, store_import
from measurement.reporting import results
from measurement.quality import boundary_checks
from measurement.uv_compare import compare_csv
from utilities_qt.appearance import action_icon, glyph
from utilities_qt.result_ui import ScanDialog, display
from utilities_qt.widgets import (
    ColumnLayout, EmptyCardState, StatusDelegate, ask, bar, fill,
    highlight_name, label, open_file, search_icon, set_pill, table,
)


def _panel():
    panel = QFrame()
    panel.setObjectName("panel")
    box = QVBoxLayout(panel)
    box.setContentsMargins(1, 1, 1, 1)
    box.setSpacing(0)
    return panel, box


def _inset(layout, top=0, bottom=0, pad_h=22):
    layout.setContentsMargins(pad_h, top, pad_h, bottom)
    return layout


def _table(columns):
    view = table(columns)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    view.horizontalHeader().setFixedHeight(38)
    view.verticalHeader().setDefaultSectionSize(46)
    view.setAlternatingRowColors(False)
    return view


def _record_pill_kind(state_text, source_text=""):
    if state_text in ("已归档", "已保存"):
        return "ok"
    if state_text == "待复核":
        return "warn"
    if state_text in ("手动采集",) or "手动" in source_text:
        return "accent"
    if state_text in ("导入测量", "只读") or "导入" in source_text:
        return "purple"
    if state_text in ("未完成", "已停止", "故障"):
        return "danger"
    return "warn"


def _record_badge_text(state_text, source_text=""):
    if "手动" in source_text:
        return "手动采集"
    if "导入" in source_text or state_text == "只读":
        return "导入测量"
    return state_text


class HistoryPage(QWidget):
    page_size = 7

    def __init__(self, recipe):
        super().__init__(recipe.view.parent)
        self.recipe = recipe
        self.display = recipe.view.display
        self.busy = recipe.busy
        self.message = recipe.view.message
        self.plot = self.display.canvas
        self.path = self.session = self.comparison = None
        self.record = {}
        self.series = []
        self.entries = []
        self.matches = []
        self.current_list = []
        self.boundary_notes = []
        self.page = 0
        self._loading = False
        self.exporting = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(18)

        self.sidebar, left = _panel()
        outer.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(18)
        outer.addLayout(right, 1)

        self.build_list(left)
        self.build_chart(right)
        self.build_tables(right)
        self._build_empty_overlay()

        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon

        def _apply_history_theme():
            p = theme.palette()
            self.setStyleSheet(theme.qss_history())
            if hasattr(self, "_search_action"):
                self._search_action.setIcon(glyph("search", p["icon"]))
            for control, icon, col in (
                (self.import_button, "import", p["icon"]),
                (self.empty_import_btn, "import", p["icon"]),
                (self.uv, "git_compare", p["text1"]),
                (self.export, "report", p["text1"]),
                (self.archive, "archive", "#FFFFFF"),
                (self.resume, "refresh", "#FFFFFF"),
                (self.manual, "calc", "#FFFFFF"),
                (self.retest, "refresh", p["icon"]),
                (self.change, "check", p["icon"]),
                (self.open_report, "folder", p["icon"]),
                (self.location, "folder", p["accent"]),
                (self._folder_button, "folder", p["icon"]),
                (self.previous, "chevron_left", p["text1"]),
                (self.next, "chevron_right", p["text1"]),
            ):
                action_icon(control, icon, col)
            self.previous.setIconSize(QSize(14, 14))
            self.next.setIconSize(QSize(14, 14))
            self.location.setStyleSheet(f"color:{p['accent']};")
            retint_icon(self.footer_info_icon, p["warn"] if self._footer_warn else p["icon"])
            if self.records.count():
                highlight_name(self.records, self.records.currentRow())
            if hasattr(self, "empty_card"):
                self.empty_card.update()
            self._update_footer_note()
            if self.active and not self._loading:
                if self.data and self.tabs.currentIndex() in (0, 3):
                    for idx_l, (col_hex, name_l, is_uv) in enumerate(list(self._inline_series)):
                        ax_line = self.plot.axes.lines[idx_l] if idx_l < len(self.plot.axes.lines) else None
                        if is_uv:
                            if ax_line is not None:
                                ax_line.set_color("#D97706")
                                ax_line.set_linestyle((0, (4, 2.5)))
                            self._inline_series[idx_l] = ("#D97706", name_l, True)
                        else:
                            new_c = p["plot_colors"][idx_l % len(p["plot_colors"])]
                            if ax_line is not None:
                                ax_line.set_color(new_c)
                            self._inline_series[idx_l] = (new_c, name_l, False)
                    self.plot.draw_idle()
                elif self._inline_series:
                    self._inline_series = [(p["plot_curve"], name_l, dashed) for _, name_l, dashed in self._inline_series]
            self._refresh_inline_legend()
            self._retheme_details()
            if hasattr(self, "pick"):
                self._size_angle(self.pick.currentText())
            if hasattr(self, "_corner_bar"):
                self._corner_bar.adjustSize()
                self.tabs.updateGeometry()

        self._apply_theme = _apply_history_theme
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))

    def _build_empty_overlay(self):
        """Full-height right-column empty card matching E20.png while preserving child geometries underneath."""
        self.empty_overlay = QFrame(self)
        self.empty_overlay.setObjectName("emptyHistoryPanel")
        col = QVBoxLayout(self.empty_overlay)
        col.setContentsMargins(32, 32, 32, 32)
        col.setSpacing(14)
        col.addStretch(1)
        self.empty_card = EmptyCardState(
            "history",
            "暂无测量记录",
            "测量完成后在这里查看记录，也可导入旧测量。",
        )
        self.empty_card.setFixedHeight(145)
        col.addWidget(self.empty_card)
        self.empty_import_btn = self.recipe.button("导入旧测量", self.import_measurements)
        self.empty_import_btn.setMinimumSize(136, 38)
        btn_row = bar(None, self.empty_import_btn, None)
        col.addLayout(btn_row)
        col.addStretch(1)
        self.empty_overlay.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_empty_overlay()

    def _position_empty_overlay(self):
        if hasattr(self, "empty_overlay") and hasattr(self, "top_card") and hasattr(self, "bottom_card"):
            rect = self.top_card.geometry().united(self.bottom_card.geometry())
            if rect.width() > 20 and rect.height() > 20:
                self.empty_overlay.setGeometry(rect)
                self.empty_overlay.raise_()

    def _retheme_details(self):
        from utilities_qt import theme
        p = theme.palette()
        is_uv = self.details.columnCount() >= 11
        for row in range(self.details.rowCount()):
            ave_item = self.details.item(row, 5)
            if ave_item is not None:
                ave_item.setForeground(QColor(p["text1"]))
            if is_uv:
                diff_item = self.details.item(row, 9)
                if diff_item is not None:
                    diff_item.setForeground(QColor(p["purple"]))

    def build_list(self, left):
        button = self.recipe.button
        # Keep programmatic action buttons alive; pageHeader displays [打开数据目录] and [导入旧测量]
        self._hidden_actions = QWidget(self.sidebar)
        self._hidden_actions.hide()
        self.import_button = button("导入旧测量", self.import_measurements)
        self.import_button.setParent(self._hidden_actions)
        self._folder_button = button("打开数据目录", lambda: open_file(self.recipe.lib.root), "link")
        self._folder_button.setParent(self._hidden_actions)

        filter_col = QVBoxLayout()
        filter_col.setContentsMargins(16, 16, 16, 14)
        filter_col.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("样品、批次、配方或 Run 编号")
        self.search.setClearButtonEnabled(True)
        self._search_action = search_icon(self.search)

        self.filter = QComboBox()
        self.filter.setAccessibleName("按状态筛选")
        self.filter.setToolTip("按状态筛选")
        self.filter.addItems(["全部状态", "待复核", "已归档", "未完成", "手动采集", "导入测量"])
        filter_col.addWidget(self.search)
        filter_col.addWidget(self.filter)
        left.addLayout(filter_col)

        self.records = QListWidget()
        self.records.setObjectName("runList")
        self.records.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.records.setResizeMode(QListWidget.Adjust)
        self.records.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        left.addWidget(self.records, 1)

        footer = QFrame()
        footer.setObjectName("historyFooter")
        footer.setFixedHeight(46)
        self.previous = button("", lambda: self.turn(-1), "pageNavBtn")
        self.next = button("", lambda: self.turn(1), "pageNavBtn")
        self.previous.setAccessibleName("上一页")
        self.next.setAccessibleName("下一页")
        self.previous.setToolTip("上一页")
        self.next.setToolTip("下一页")
        self.page_number = label("第 1 / 1 页", "hint")
        f_row = bar(self.page_number, None, self.previous, self.next)
        f_row.setSpacing(6)
        footer.setLayout(_inset(f_row, 0, 0, pad_h=18))
        left.addWidget(footer)

        self.search.textChanged.connect(self.filter_records)
        self.filter.currentIndexChanged.connect(self.filter_records)
        self.records.currentRowChanged.connect(self.select_record)

    def build_chart(self, right):
        from utilities_qt import theme
        from utilities_qt.workbench import frame, highlight_segment, icon_label, separator
        p = theme.palette()
        button = self.recipe.button

        self.top_card, self.chart = _panel()
        right.addWidget(self.top_card, 410)

        self.title = label("测量记录", "historyTitle")
        self.state = label("", "historyState")
        self.state.setFixedHeight(22)
        self.origin_pill = label("", "originPill")
        self.origin_pill.setFixedHeight(22)
        self.origin_pill.hide()
        self.context = label("", "hint")
        self.context.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self.uv = button("UV 对比", self.compare)
        self.export = button("导出 Excel", self.publish)
        self.archive = button("复核归档", self.approve, "primary")
        self.resume = button("查看与恢复", self.resume_record, "primary")
        self.manual = button("参考运算与导出", self.manual_review, "primary")

        meta = QVBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(5)
        name = bar(self.title, self.state, self.origin_pill)
        name.setSpacing(8)
        self.title.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        name.addStretch()
        meta.addLayout(name)
        meta.addWidget(self.context)

        head = bar(self.manual, self.resume, self.uv, self.export, self.archive)
        head.insertLayout(0, meta, 1)
        head.setSpacing(10)

        for control, width in ((self.uv, 109), (self.export, 124), (self.archive, 114)):
            control.setMinimumWidth(width)
        self.resume.setMinimumWidth(122)
        self.manual.setMinimumWidth(138)
        self.chart.addLayout(_inset(head, 15, 13))

        self.problem = label("", "problemText")
        self.problem.setWordWrap(True)
        self.problem.setAlignment(Qt.AlignCenter)
        self.problem.hide()
        self.chart.addWidget(self.problem)

        tools = QFrame()
        tools.setObjectName("historyTools")

        self.raw_heading = label("原始光谱", "rawPlotHeading")
        self.raw_heading.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.raw_heading.hide()
        self.raw_sep = separator(16)
        self.raw_sep.hide()

        self.pick = QComboBox()
        self.pick.setProperty("compact", True)
        self.pick.setFixedWidth(68)
        self.pick.currentTextChanged.connect(self._size_angle)
        self.pick.currentIndexChanged.connect(self.update_result)

        self.metric_group = QButtonGroup(self)
        self.metrics = []
        for index, name_m in enumerate(("AVE", "S", "P", "叠加")):
            metric = QPushButton(name_m, checkable=True)
            metric.setObjectName("metric")
            metric.setMinimumWidth(38 if name_m in ("S", "P") else 54)
            metric.setToolTip(("平均反射率", "S 偏振", "P 偏振", "叠加 AVE、S 和 P")[index])
            self.metric_group.addButton(metric, index)
            self.metrics.append(metric)
            metric.clicked.connect(self.draw_result)
        self.metrics[0].setChecked(True)

        metrics, row = frame("metrics", True, 2, 2)
        metrics.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.metrics_box = metrics
        for item in self.metrics:
            item.setCursor(Qt.PointingHandCursor)
            highlight_segment(item)
            row.addWidget(item)

        self._legend_trash = QWidget(self)
        self._legend_trash.hide()
        self.tools_sep = separator(16)
        self.series_legend_wrap, self.series_legend_row = frame("seriesLegend", True, 0, 14)
        self.series_legend_wrap.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.series_icon = icon_label("trace", p["plot_refl"], 18)
        self.series_icon.hide()
        self.key = label("", "hint")
        self.key.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._inline_series = []

        self.tools = _inset(
            bar(
                self.raw_heading, self.raw_sep,
                self.pick, metrics, self.tools_sep,
                self.series_legend_wrap, self.series_icon, self.key, None,
            ),
            8, 6,
        )
        self.tools.setStretch(7, 1)
        self.tools.setSpacing(10)
        tools.setLayout(self.tools)
        self.chart.addWidget(tools)

    def _refresh_inline_legend(self):
        from utilities_qt import theme
        p = theme.palette()
        while self.series_legend_row.count():
            it = self.series_legend_row.takeAt(0)
            w_child = it.widget()
            if w_child is not None:
                w_child.hide()
                w_child.setParent(self._legend_trash)
                w_child.deleteLater()
        if not self._inline_series:
            self.series_legend_wrap.hide()
            return
        for col_hex, label_txt, dashed in self._inline_series:
            chip = QWidget()
            c_row = QHBoxLayout(chip)
            c_row.setContentsMargins(0, 0, 0, 0)
            c_row.setSpacing(6)
            sw = QFrame()
            sw.setFixedSize(16, 3)
            if dashed:
                sw.setStyleSheet(f"background:transparent; border-top:2.5px dashed {col_hex};")
            else:
                sw.setStyleSheet(f"background:{col_hex}; border-radius:1.5px;")
            cap = label(label_txt, "hint")
            cap.setStyleSheet(f"font-size:12.5px; font-weight:400; color:{p['text2']};")
            c_row.addWidget(sw, 0, Qt.AlignVCenter)
            c_row.addWidget(cap, 0, Qt.AlignVCenter)
            self.series_legend_row.addWidget(chip)
        self.series_legend_wrap.show()
        self.key.hide()

    def _size_angle(self, text):
        clean = text.strip()
        self.pick.ensurePolished()
        fm_w = self.pick.fontMetrics().horizontalAdvance(clean)
        if len(clean) <= 4:
            width = max(68, fm_w + 38)
        else:
            width = max(128, fm_w + 54)
        self.pick.setFixedWidth(width)

    def build_tables(self, right):
        from utilities_qt import theme
        from utilities_qt.workbench import icon_label
        p = theme.palette()

        self.bottom_card, bottom = _panel()
        right.addWidget(self.bottom_card, 342)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.setMinimumHeight(150)
        self.tabs.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

        self.details = _table(["角度", "波段 (nm)", "波长 (nm)", "S (%)", "P (%)", "AVE (%)", "状态"])
        self.details.columns = ColumnLayout(self.details, (0, 130, 260, 439, 583, 723, 868))
        self._details_status_delegate = StatusDelegate(self.details)
        self.details.setItemDelegateForColumn(6, self._details_status_delegate)
        self.details.setVerticalScrollMode(self.details.ScrollPerPixel)

        self.raw = _table(["序号", "角度", "轮次", "偏振", "波段 (nm)", "光路", "点数", "状态"])
        ColumnLayout(self.raw, (0, 88, 198, 298, 396, 566, 718, 840))
        self.raw.setItemDelegateForColumn(7, StatusDelegate(self.raw))

        self.attempts = _table(["序号", "扫描", "采集时间", "记录编号", "状态"])
        ColumnLayout(self.attempts, (0, 110, 340, 610, 830))
        self.attempts.setItemDelegateForColumn(4, StatusDelegate(self.attempts))

        self.reports = _table(["版本", "导出时间", "文件名", "校验"])
        ColumnLayout(self.reports, (0, 140, 390, 830))
        self.reports.setItemDelegateForColumn(3, StatusDelegate(self.reports))

        for view, title in (
            (self.details, "反射率明细"),
            (self.raw, "原始扫描"),
            (self.attempts, "复测记录"),
            (self.reports, "导出记录"),
        ):
            self.tabs.addTab(view, title)
        bottom.addWidget(self.tabs, 1)

        # Tab bar corner widget (per-tab contextual pill/button)
        bar_widget = QWidget()
        self._corner_bar = bar_widget
        self.valid = label("", "validPill")
        self.valid.setFixedHeight(25)
        set_pill(self.valid, "ok")
        self.chunk = QSpinBox()
        self.chunk.setPrefix("页 ")
        self.chunk.setMinimum(1)
        self.chunk.valueChanged.connect(self.fill_details)

        button = self.recipe.button
        self.retest = button("复测选中项", self.retest_record, "cornerAction")
        self.change = button("选用记录", self.change_selection, "cornerAction")
        self.open_report = button("查看文件", self.report_location, "cornerAction")
        for c_btn in (self.retest, self.change, self.open_report):
            c_btn.hide()

        actions = bar(self.valid, self.chunk, self.retest, self.change, self.open_report)
        actions.setContentsMargins(0, 8, 18, 8)
        actions.setSpacing(8)
        bar_widget.setLayout(actions)
        self.tabs.setCornerWidget(bar_widget)

        # Bottom Card Footer Bar (E01–E12: (i) Run ID / contextual note on left, [查看原始文件] on right)
        self.details_footer = QFrame()
        self.details_footer.setObjectName("detailsFooter")
        self.details_footer.setFixedHeight(42)
        self._footer_warn = False
        self.footer_info_icon = icon_label("info", p["icon"], 15)
        self.footer_note = label("—", "hint")
        self.location = button("查看原始文件", lambda: open_file(self.path.parent), "link")
        df_row = bar(self.footer_info_icon, self.footer_note, None, self.location)
        df_row.setSpacing(8)
        self.details_footer.setLayout(_inset(df_row, 0, 0, pad_h=22))
        bottom.addWidget(self.details_footer)

        self.tabs.currentChanged.connect(self.tab_changed)
        self.details.itemSelectionChanged.connect(self.pin_sample)
        self.raw.itemSelectionChanged.connect(self.draw_raw)
        self.attempts.itemSelectionChanged.connect(self.draw_raw)
        self.reports.doubleClicked.connect(lambda: self.recipe.guard(self.report_location))

    @property
    def active(self):
        return self.display.state.borrower == "history"

    def enter(self):
        r = self.recipe
        require(not self.busy(), "请等待当前扫描或移动结束")
        require(not r.session or r.session.state in ("review", "archived", "locked", "stopped"),
                "测量中不能切换记录")
        if not self.active:
            self.display.borrow("history", self.chart, self.tools)
        target = r.session.folder / "run.json" if r.session else self.path
        self.refresh(target)

    def leave(self):
        if not self.active:
            return
        self.display.release("history")

    def refresh(self, target=None):
        r = self.recipe
        self.search.blockSignals(True)
        self.filter.blockSignals(True)
        self.search.clear()
        self.filter.setCurrentIndex(0)
        self.search.blockSignals(False)
        self.filter.blockSignals(False)
        r.query.clear()
        r.history_filter()
        self.entries = list(r.entries)
        self.entries.sort(key=lambda entry: entry[1][0], reverse=True)
        self.filter_records(target=target)

    def filter_records(self, *_, target=None):
        if not self.active:
            return
        key = self.search.text().casefold().strip()
        status = self.filter.currentText()
        self.matches = []
        for entry in self.entries:
            path, fields, batch = entry
            if key not in " ".join(fields + [batch]).casefold():
                continue
            if status == "未完成":
                if fields[4] in ("已归档", "已保存", "只读", "待复核"):
                    continue
            elif status not in ("全部", "全部状态") and status not in (fields[2], fields[3], fields[4]):
                continue
            self.matches.append(entry)
        index = next((i for i, item in enumerate(self.matches) if item[0] == target), 0)
        self.page, row = divmod(index, self.page_size)
        self.show_list(row)

    def turn(self, delta):
        self.page += delta
        self.show_list(0)

    def show_list(self, row):
        n = self.page_size
        self.records.blockSignals(True)
        self.records.clear()
        self.current_list = self.matches[self.page * n : (self.page + 1) * n]
        for path, fields, batch in self.current_list:
            stamp, sample, recipe_txt, source, state, scan_cnt, key = fields
            item = QListWidgetItem(self.records)
            item.setSizeHint(QSize(0, 84))
            item.setToolTip("   ·   ".join((key, batch, source)))
            cell = QWidget()
            box = QVBoxLayout(cell)
            box.setContentsMargins(18, 13, 18, 12)
            box.setSpacing(5)

            name = label(sample, "listName")
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            badge_txt = _record_badge_text(state, source)
            tag = label(badge_txt)
            tag.setFixedHeight(22)
            set_pill(tag, _record_pill_kind(badge_txt, source))

            row_layout = bar(name, tag)
            row_layout.setSpacing(8)
            row_layout.setStretch(0, 1)
            box.addLayout(row_layout)

            time_str = stamp[5:16].replace("T", " ")
            cnt_str = f"{scan_cnt} 条扫描" if str(scan_cnt).isdigit() else str(scan_cnt)
            meta_row = bar(label(time_str, "hint"), None, label(cnt_str, "hint"))
            box.addLayout(meta_row)
            self.records.setItemWidget(item, cell)

        count = max(1, (len(self.matches) + n - 1) // n)
        self.page_number.setText(f"第 {self.page + 1} / {count} 页")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < count)

        show_empty = len(self.entries) == 0
        if hasattr(self, "empty_overlay"):
            self.empty_overlay.setVisible(show_empty)
            if show_empty:
                self._position_empty_overlay()

        self.records.setCurrentRow(row if self.current_list else -1)
        self.records.blockSignals(False)
        self.select_record(self.records.currentRow())

    def _update_footer_note(self):
        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon
        p = theme.palette()
        self._footer_warn = False
        if not self.path:
            self.footer_note.setText("尚未选择测量记录")
        elif self.exporting:
            self.footer_note.setText(f"正在导出 {self.title.text()}，完成后可关闭窗口。")
        elif self.tabs.currentIndex() == 0 and self.comparison:
            self.footer_note.setText("差值为 VUV − UV，单位为百分点")
        elif self.tabs.currentIndex() == 0 and self.boundary_notes:
            self._footer_warn = True
            self.footer_note.setText(self.boundary_notes[0])
        elif self.path.name == "manual.json":
            self.footer_note.setText("单独打开参考运算，选择扫描记录后导出 CSV。")
        elif self.path.name == "import.json":
            self.footer_note.setText("导入记录只读，可导出 Excel。")
        elif self.session and self.session.state not in ("review", "archived"):
            cur = self.record.get("cursor", 0) + 1
            self.footer_note.setText(f"重新核对后从第 {cur:02d} 条的起点恢复。")
        elif self.session and self.session.state == "archived":
            self.footer_note.setText("已归档，选用记录已锁定。")
        else:
            run_id = self.record.get("id") or self.path.parent.name
            self.footer_note.setText(f"Run   {run_id}")

        self.footer_info_icon._glyph_name = "alert" if self._footer_warn else "info"
        retint_icon(self.footer_info_icon, p["warn"] if self._footer_warn else p["icon"])
        self.footer_note.setStyleSheet(f"color:{p['warn'] if self._footer_warn else p['text2']}; font-size:13px;")

    def select_record(self, row):
        highlight_name(self.records, row)
        if not self.active:
            return
        self._loading = True
        try:
            self.clear_record()
            if row < 0:
                return
            path, fields, batch = self.current_list[row]
            self.path = path
            self.title.setText(fields[1])
            self.title.setToolTip(fields[1])

            badge_txt = _record_badge_text(fields[4], fields[3])
            self.state.setText(badge_txt)
            set_pill(self.state, _record_pill_kind(badge_txt, fields[3]))
            self.state.show()

            origin_txt = "只读" if path.name == "import.json" else ("模拟" if "模拟" in fields[3] else "仪器")
            self.origin_pill.setText(origin_txt)
            set_pill(self.origin_pill, "accent")
            self.origin_pill.show()

            self.context.setText(f"{fields[2]}   /   {fields[3]}   /   {fields[5]} 条扫描")
            self.context.setToolTip(str(path.parent.name))
            self.location.setEnabled(True)
            self.open_record()
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            self.clear_record()
            self.problem.setText(f"记录校验失败　{exc}")
            self.problem.show()
            self.display.empty_state.setText("原始扫描校验失败\n所选记录缺少有效的原始数据，请检查对应文件。")
        finally:
            self._loading = False
            self.tab_changed()

    def clear_record(self):
        self.path = self.session = self.comparison = None
        self.record = {}
        self.series = []
        self.data = []
        self.visible_rows = []
        self.boundary_notes = []
        self._inline_series = []
        self.title.setText("测量记录")
        self.state.hide()
        self.origin_pill.hide()
        self.problem.clear()
        self.problem.hide()
        self.context.clear()
        self.key.clear()
        self.series_icon.hide()
        self._refresh_inline_legend()
        self.valid.clear()
        self.valid.hide()
        self.valid.setProperty("allValid", False)
        self.valid.setToolTip("")
        self.uv.setText("UV 对比")
        self.uv.setToolTip("")
        self.files = []
        self.open_report.setEnabled(False)
        self.pick.clear()
        self.chunk.hide()
        self.metrics[0].setChecked(True)
        for btn in (self.archive, self.export, self.retest, self.change, self.uv,
                    self.resume, self.manual, self.location):
            btn.setEnabled(False)
        for btn in (self.resume, self.manual, self.archive, self.retest, self.change, self.open_report):
            btn.hide()
        if hasattr(self, "_corner_bar"):
            self._corner_bar.adjustSize()
            self.tabs.updateGeometry()
        self.uv.show()
        self.export.show()
        for i in range(self.tabs.count()):
            self.tabs.widget(i).setRowCount(0)
            self.tabs.setTabEnabled(i, False)
        self.display.empty_state.setText("暂无测量记录")
        self.plot.pts = []
        self._update_footer_note()

    def open_record(self):
        path = self.path
        r = self.recipe
        if path.name == "import.json":
            self.record, self.series = load_import(path)
            self.context.setText(f"旧测量导入   /   {len(self.series)} 条扫描")
        elif path.name == "manual.json":
            self.record = load(path)
            self.manual.show()
            self.manual.setEnabled(bool(self.record["scans"]))
            self.uv.hide()
            self.export.hide()
            scans = self.record.get("scans", [])
            ax_name = "单色仪" if (scans and scans[0].get("axis") == "wave") else "手动轴"
            self.context.setText(f"{ax_name}   /   {len(scans)} 条扫描")
        else:
            current = r.session
            self.session = (
                current if current and current.folder == path.parent
                else open_record(r.lib, path)
            )
            self.record = self.session.run
            rec_info = self.record.get("recipe", {})
            rec_ver = f"{rec_info.get('name', '')} v{rec_info.get('version', 1)}".strip()
            parts = [p_s for p_s in (rec_ver, self.record.get("batch", ""), self.record.get("operator", "")) if p_s]
            if parts:
                self.context.setText("   /   ".join(parts))
            if self.session.state in ("review", "archived"):
                self.series = self.session.series()
            else:
                self.resume.show()
                self.resume.setEnabled(current is None or current is self.session)
                self.uv.hide()
                self.export.hide()

        if self.series:
            self.data = results(self.record, self.series)
            for angle, rep in sorted({row[:2] for row in self.data}):
                suffix = f"   第 {rep} 轮" if self.record["recipe"]["repeats"] > 1 else "   第 1 轮"
                self.pick.addItem(f"{angle:g}°{suffix}", (angle, rep))
            self.tabs.setTabEnabled(0, True)
            self.export.setEnabled(not self.exporting)
            self.uv.setEnabled(True)

        self.fill_raw()
        self.fill_reports()
        self.tabs.setTabEnabled(1, True)
        self.tabs.setTabEnabled(2, bool(self.record.get("attempts")))
        self.tabs.setTabEnabled(3, True)
        review = bool(self.session and self.session.state == "review")
        self.archive.setVisible(review)
        self.archive.setEnabled(review and not self.exporting)
        self.change.setEnabled(review and not self.exporting and r.session in (None, self.session))
        self.retest.setEnabled(self.change.isEnabled() and r.workflow.can_retest(self.session))
        self.tabs.setCurrentIndex(0 if self.series else 1)
        self.display.empty_state.setText("无有效扫描")
        if self.series:
            self.update_result_page()

    def fill_raw(self):
        record = self.record
        rows = []
        if self.path.name == "manual.json":
            for i, scan in enumerate(record["scans"]):
                rows.append([f"{i + 1:02d}", "—", "—", "—", "—", "手动" if scan["axis"] == "wave" else scan["axis"], scan["total"], "已保存"])
        else:
            for i, step in enumerate(record["plan"]):
                a, b = record["recipe"]["bands"][step["band"]][:2]
                chosen = record["selected"][i]
                count = len(self.series[i]) if self.series else step.get("count", "—")
                ang_txt = f"{step['angle']:.1f}°" if isinstance(step["angle"], (int, float)) else f"{step['angle']}°"
                rows.append([
                    f"{i + 1:02d}", ang_txt, f"{step['repeat']:02d}", step["pol"],
                    f"{a:g} – {b:g}", ROLES[step["role"]], count if chosen else "—",
                    "已选用" if chosen else "未完成",
                ])
        fill(self.raw, rows)
        if rows:
            self.raw.selectRow(0)

        attempts = []
        for i, item in enumerate(record.get("attempts", [])):
            chosen = record["selected"][item["index"]]
            state = (
                "已选用" if chosen and item["id"] == chosen["id"] else
                "可选" if item["state"] == "valid" else "未完成"
            )
            step = record["plan"][item["index"]]
            scan_desc = f"第 {item['index'] + 1:02d} 条   ·   {ROLES[step['role']]}"
            attempts.append([
                f"{i + 1:02d}", scan_desc,
                item["started"][:19].replace("T", " "), item["id"][:8], state,
            ])
        fill(self.attempts, attempts)
        if attempts:
            self.attempts.selectRow(len(attempts) - 1)

    def fill_reports(self):
        self.files = report_files(self.path.parent, load(self.path).get("reports", []))
        rows = []
        for i, (stamp, file, status) in enumerate(self.files):
            st_disp = "通过" if status in ("校验通过", "有效", "已保存", "OK", "ok") or "通过" in str(status) else status
            rows.append([f"v{i + 1}", stamp[:19].replace("T", " "), file.name, st_disp])
        fill(self.reports, rows)
        if self.files:
            self.reports.selectRow(len(self.files) - 1)
        self.open_report.setEnabled(bool(self.files))

    def tab_changed(self):
        if self._loading or not self.active:
            return
        tab = self.tabs.currentIndex()
        show_result = bool(self.data and tab in (0, 3))
        for widget in [self.pick, self.metrics_box, self.tools_sep, *self.metrics]:
            widget.setVisible(show_result)
        self.raw_heading.setVisible(not show_result and bool(self.path))
        self.raw_sep.setVisible(not show_result and bool(self.path))
        if self.path:
            self.raw_heading.setText("手动采集" if self.path.name == "manual.json" else "原始光谱")

        self.valid.setVisible(tab == 0 and bool(self.valid.text()))
        self.chunk.setVisible(tab == 0 and len(self.visible_rows) > 1000)
        self.retest.setVisible(tab == 1)
        self.change.setVisible(tab == 2)
        self.open_report.setVisible(tab == 3)
        if hasattr(self, "_corner_bar"):
            self._corner_bar.adjustSize()
            self.tabs.updateGeometry()

        if show_result:
            self.draw_result()
        elif self.path:
            self.draw_raw()
        self._update_footer_note()

    def update_result(self):
        if self.active and not self._loading and self.data:
            self.update_result_page()
            self.draw_result()

    def update_result_page(self):
        key = self.pick.currentData()
        data = self.comparison or self.data
        self.visible_rows = [row for row in data if tuple(row[:2]) == key]
        valid = sum(row[6] is not None for row in self.visible_rows)
        checks = list(boundary_checks(self.visible_rows))
        self.warnings = {nm for nm, review, _ in checks if review}
        self.boundary_notes = [line for _, review, line in checks if review]
        all_valid = valid > 0 and valid == len(self.visible_rows) and not self.warnings
        self.valid.setProperty("allValid", all_valid)
        prefix = "✓ " if all_valid else "● "
        self.valid.setText(f"{prefix}{valid:,} / {len(self.visible_rows):,} 点有效")
        set_pill(self.valid, "ok" if all_valid else "warn")
        self.valid.setVisible(self.tabs.currentIndex() == 0)
        self.valid.setToolTip("\n".join(line for _, _, line in checks))
        self.chunk.blockSignals(True)
        self.chunk.setMaximum(max(1, (len(self.visible_rows) + 999) // 1000))
        self.chunk.setVisible(len(self.visible_rows) > 1000)
        self.chunk.setValue(1)
        self.chunk.blockSignals(False)
        self.fill_details()
        self._update_footer_note()

    def fill_details(self):
        if not self.path:
            return
        page = (self.chunk.value() - 1) * 1000
        rows = []
        if self.comparison:
            header = ["角度", "波段 (nm)", "波长 (nm)", "S (%)", "P (%)", "AVE (%)", "UV S", "UV P", "UV AVE", "差值", "状态"]
            self.details.setColumnCount(len(header))
            self.details.setHorizontalHeaderLabels(header)
            self.details.columns.set_starts((0, 72, 198, 298, 390, 482, 580, 672, 760, 862, 950))
            self.details.setItemDelegateForColumn(6, None)
            self.details.setItemDelegateForColumn(10, self._details_status_delegate)
        else:
            header = ["角度", "波段 (nm)", "波长 (nm)", "S (%)", "P (%)", "AVE (%)", "状态"]
            self.details.setColumnCount(len(header))
            self.details.setHorizontalHeaderLabels(header)
            self.details.columns.set_starts((0, 130, 260, 439, 583, 723, 868))
            if self.details.itemDelegateForColumn(10) is not None:
                self.details.setItemDelegateForColumn(10, None)
            self.details.setItemDelegateForColumn(6, self._details_status_delegate)
        for angle, _, idx, nm, s, p_val, ave, *uv in self.visible_rows[page : page + 1000]:
            a, b = self.record["recipe"]["bands"][idx][:2]
            status = "交界需复核" if nm in self.warnings else "有效"
            status_cell = status if ave is not None else "信号不足"
            ang_s = f"{angle:.1f}°" if isinstance(angle, (int, float)) else f"{angle}°"
            if self.comparison:
                rows.append([
                    ang_s, f"{a:g} – {b:g}", display(nm), display(s),
                    display(p_val), display(ave), *map(display, uv), status_cell,
                ])
            else:
                rows.append([
                    ang_s, f"{a:g} – {b:g}", display(nm), display(s),
                    display(p_val), display(ave), status_cell,
                ])
        fill(self.details, rows)
        from utilities_qt import theme
        p = theme.palette()
        for i, row_vals in enumerate(rows):
            ave_item = self.details.item(i, 5)
            if ave_item is not None:
                font = ave_item.font()
                font.setWeight(QFont.DemiBold)
                ave_item.setFont(font)
            if len(row_vals) >= 11:
                diff_item = self.details.item(i, 9)
                if diff_item is not None:
                    diff_item.setForeground(QColor(p["purple"]))
                    df_font = diff_item.font()
                    df_font.setWeight(QFont.DemiBold)
                    diff_item.setFont(df_font)

    def draw_result(self):
        if not self.active or not self.visible_rows:
            return
        from utilities_qt import theme
        p = theme.palette()
        selected = self.metric_group.checkedId()
        metrics = [(6, "AVE"), (4, "S"), (5, "P")]
        indices = metrics if selected == 3 else [metrics[selected]]
        if self.comparison and selected != 3:
            index, name = indices[0]
            if any(row[index + 3] is not None for row in self.visible_rows):
                indices.append((index + 3, "UV " + name))
        lines = []
        for index, name in indices:
            x, y = [], []
            last = None
            for row in self.visible_rows:
                if last is not None and last != row[2]:
                    x.append(float("nan"))
                    y.append(float("nan"))
                last = row[2]
                x.append(row[3])
                y.append(row[index] if row[index] is not None else float("nan"))
            lines.append((x, y, name, ("result", index)))

        self.plot.xlabel = "Wavelength (nm)"
        self.plot.ylabel = "Reflectance (%)"
        self.plot.update_plots(lines)

        # Style UV comparison trace as dashed amber (#D97706) matching E03.png
        legend_entries = []
        for idx_l, (_, _, name_l, _) in enumerate(lines):
            ax_line = self.plot.axes.lines[idx_l] if idx_l < len(self.plot.axes.lines) else None
            is_uv = name_l.startswith("UV ")
            if is_uv and ax_line is not None:
                ax_line.set_color("#D97706")
                ax_line.set_linestyle((0, (4, 2.5)))
                col_hex = "#D97706"
            else:
                col_hex = ax_line.get_color() if ax_line is not None else p["plot_colors"][idx_l % len(p["plot_colors"])]
            legend_entries.append((col_hex, name_l, is_uv))
        self.plot.draw_idle()

        self._inline_series = legend_entries
        self._refresh_inline_legend()
        self.pin_sample()

    def pin_sample(self):
        if self._loading or not self.active or self.tabs.currentIndex() != 0:
            return
        index = self.details.currentRow()
        if index < 0 or not hasattr(self.plot, "spectrum"):
            return
        offset = (self.chunk.value() - 1) * 1000 + index
        breaks = sum(
            self.visible_rows[i - 1][2] != self.visible_rows[i][2]
            for i in range(1, offset + 1)
        )
        self.plot.spectrum.select(offset + breaks)

    def draw_raw(self):
        if not self.active or self._loading or not self.path:
            return
        from utilities_qt import theme
        p = theme.palette()
        tab = self.tabs.currentIndex()
        if tab not in (1, 2):
            return
        try:
            row = self.tabs.currentWidget().currentRow()
            if row < 0:
                self.plot.pts = []
                return
            self.plot.ylabel = "Signal (pA)"
            self.plot.xlabel = "Wavelength (nm)"
            raw_label = f"扫描 {row + 1:02d}"
            if self.path.name != "manual.json":
                choice_pre = (
                    self.record["selected"][row] if tab == 1
                    else self.record["attempts"][row]
                )
                idx_pre = row if tab == 1 else choice_pre["index"]
                step_pre = self.record["plan"][idx_pre]
                raw_label = f"第 {idx_pre + 1:02d} 条 · {ROLES[step_pre['role']]}"
            self._inline_series = [(p["plot_curve"], raw_label, False)]
            self._refresh_inline_legend()
            if self.path.name == "manual.json":
                scan, pts = read_scan(self.path, row)
                if scan.get("fixed"):
                    self.plot.xlabel = "Sample index"
                elif scan["axis"] != "wave":
                    self.plot.xlabel = "Angle (deg)"
            else:
                choice = (
                    self.record["selected"][row] if tab == 1
                    else self.record["attempts"][row]
                )
                idx = row if tab == 1 else choice["index"]
                if self.session:
                    pts = self.session.read(choice) if choice and choice["state"] == "valid" else []
                else:
                    self.plot.ylabel = "Signal"
                    pts = self.series[idx]
            self.problem.clear()
            self.problem.hide()
            self.plot.pts = pts
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            self.plot.pts = []
            self.problem.setText(f"原始扫描校验失败　{exc}")
            self.problem.show()
            self.display.empty_state.setText("原始扫描校验失败\n所选记录缺少有效的原始数据，请检查对应文件。")

    def compare(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择 UV 光谱", "", "光谱文件 (*.csv)")
        if not path:
            return
        self.comparison = compare_csv(self.record, self.series, Path(path))
        self.metrics[0].setChecked(True)
        self.tabs.setCurrentIndex(0)
        self.update_result()
        self.uv.setText("更换 UV")
        self.uv.setToolTip(str(path))

    def publish(self):
        self.recipe.exports.start(self.path, self.session, self.comparison, self.export_done)
        self.exporting = True
        self.export.setText("正在导出…")
        for btn in (self.export, self.archive, self.retest, self.change):
            btn.setEnabled(False)
        self._update_footer_note()

    def export_done(self, job):
        self.exporting = False
        self.export.setText("导出 Excel")
        self.export.setEnabled(bool(self.series))
        review = bool(self.session and self.session.state == "review")
        self.archive.setEnabled(review)
        self.change.setEnabled(review and self.recipe.session in (None, self.session))
        self.retest.setEnabled(self.change.isEnabled() and self.recipe.workflow.can_retest(self.session))
        if self.path == job.path:
            job.sync(self.session)
            if self.active and job.saved:
                self.fill_reports()
                self.tabs.setCurrentIndex(3)
            self.tab_changed()
        self._update_footer_note()
        if job.saved:
            self.message(f"已保存 {job.saved}", 10000)

    def approve(self):
        self.recipe.exports.check(self.path)
        if ask("已复核采集结果并完成归档？归档后不能修改所选记录。"):
            if self.session is self.recipe.session:
                self.recipe.archive()
            else:
                self.session.archive()
            self.refresh(self.path)

    def import_measurements(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择同一样品的测量记录", "", "记录文件 (*.txt)")
        if not files:
            return
        directory = QFileDialog.getExistingDirectory(
            self, "选择对应的探测器 CSV 目录", str(Path(files[0]).parent)
        )
        if directory:
            self.refresh(store_import(self.recipe.lib.root, files, Path(directory)))

    def report_location(self):
        row = self.reports.currentRow()
        require(0 <= row < len(self.files), "请选择导出记录")
        open_file(self.files[row][1].parent)

    def manual_review(self):
        path = self.path
        self.leave()
        try:
            ScanDialog(self.recipe, path).exec()
        finally:
            self.enter()

    def resume_record(self):
        r = self.recipe
        require(r.session in (None, self.session), "请先返回工作台结束当前测量")
        index = r.paths.index(self.path)
        self.recipe.workspace.show_page(0)
        if r.session is None:
            r.history.selectRow(index)
            r.reopen()

    def retest_record(self):
        index = self.raw.currentRow()
        require(index >= 0, "请选择一条扫描")
        require(self.recipe.workflow.can_retest(self.session), "请先连接设备并核对机台与波长校准")
        self.resume_record()
        self.recipe.steps.selectRow(index)
        self.recipe.repeat()

    def change_selection(self):
        index = self.attempts.currentRow()
        require(index >= 0, "请选择一次复测")
        step = self.record["attempts"][index]["index"]
        self.resume_record()
        self.recipe.steps.selectRow(step)
        self.recipe.select()
