"""MMC history, review and export in the main window's shared plot."""
from pathlib import Path

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame,
    QHBoxLayout, QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from measurement.manual_log import read_scan
from measurement.method import ROLES, load, require
from measurement.records import load_import, open_record, report_files, store_import
from measurement.reporting import results
from measurement.quality import boundary_checks
from measurement.uv_compare import compare_csv
from utilities_qt.widgets import ColumnLayout, dot, tint_dot, set_pill, highlight_name, search_icon
from utilities_qt.appearance import action_icon, glyph
from utilities_qt.widgets import ask, bar, fill, label, open_file, table, StatusDelegate
from utilities_qt.result_ui import ScanDialog, display


def _panel():
    panel = QFrame()
    panel.setObjectName("panel")
    box = QVBoxLayout(panel)
    box.setContentsMargins(1, 1, 1, 1)
    box.setSpacing(0)
    return panel, box


def _inset(layout, top=0, bottom=0):
    layout.setContentsMargins(21, top, 21, bottom)
    return layout


def _table(columns):
    view = table(columns)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    view.horizontalHeader().setFixedHeight(39)
    view.verticalHeader().setDefaultSectionSize(47)
    view.setAlternatingRowColors(False)
    return view


class RecordFilter(QComboBox):
    """Keep the full search field and show active filters by name."""

    def paintEvent(self, event):
        if self.currentIndex() != 0:
            super().paintEvent(event)
            return
        from PyQt5.QtGui import QPainter
        from PyQt5.QtWidgets import QStyle, QStyleOptionComboBox
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.subControls = QStyle.SC_ComboBoxFrame
        painter = QPainter(self)
        self.style().drawComplexControl(QStyle.CC_ComboBox, option, painter, self)
        from utilities_qt import theme
        glyph("filter", theme.palette()["icon"]).paint(painter, self.rect().adjusted(11,11,-11,-11))
        painter.end()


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
        self.page = 0
        self._loading = False
        self.exporting = False
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)
        self.sidebar, left = _panel()
        outer.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setSpacing(14)
        outer.addLayout(right, 1)
        self.build_list(left)
        self.build_chart(right)
        self.build_tables(right)
        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon
        def _apply_history_theme():
            p = theme.palette()
            self.setStyleSheet(theme.qss_history())
            if hasattr(self, "_search_action"):
                self._search_action.setIcon(glyph("search", p["icon"]))
            for control, icon, col in (
                (self.import_button, "import", p["icon"]),
                (self.uv, "uv", p["icon"]),
                (self.export, "report", p["icon"]),
                (self.archive, "archive", "#ffffff"),
                (self.location, "folder", p["accent"]),
                (self._folder_button, "folder", p["icon"]),
            ):
                action_icon(control, icon, col)
            self.location.setStyleSheet(f"color:{p['accent']};")
            self.valid.setStyleSheet(f"color:{p['ok']}; font-size:13.5px; font-weight:500;")
            retint_icon(self.valid_icon, p["ok"])
            retint_icon(self.series_icon, p["plot_refl"])
            if self.records.count():
                for i in range(self.records.count()):
                    cell = self.records.itemWidget(self.records.item(i))
                    if cell is not None and hasattr(cell, "_state_label"):
                        color = {"待复核": p["accent"], "已归档": p["ok"], "已保存": p["ok"]}.get(
                            cell._state_label, p["warn"]
                        )
                        tint_dot(cell._state_dot, color)
                        cell._state_tag.setStyleSheet(f"color:{color}; font-size:12.5px; font-weight:600;")
                highlight_name(self.records, self.records.currentRow())
            self._retheme_details()
        self._apply_theme = _apply_history_theme
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))

    def _retheme_details(self):
        from utilities_qt import theme
        p = theme.palette()
        for row in range(self.details.rowCount()):
            status_item = self.details.item(row, 6)
            if status_item is None:
                continue
            color = QColor(p["ok"] if status_item.text() == "有效" else p["warn"])
            for col in (5, 6):
                item = self.details.item(row, col)
                if item is not None:
                    item.setForeground(color)

    def build_list(self, left):
        button = self.recipe.button
        self.import_button = button("导入旧测量", self.import_measurements)
        self.import_button.setFixedWidth(126)
        left.addLayout(_inset(bar(label("测量记录", "heading"), None, self.import_button), 19, 16))
        self.search = QLineEdit()
        self.search.setPlaceholderText("样品、批次、配方或 Run 编号")
        self.search.setClearButtonEnabled(True)
        self._search_action = search_icon(self.search)
        self.filter = RecordFilter()
        self.filter.setAccessibleName("按状态筛选")
        self.filter.setToolTip("按状态筛选")
        self.filter.setFixedWidth(40)
        self.filter.view().setMinimumWidth(130)
        self.filter.currentIndexChanged.connect(lambda i: self.filter.setFixedWidth(110 if i else 40))
        self.filter.setFixedHeight(40)
        self.filter.addItems(["全部", "待复核", "已归档", "未完成", "手动采集", "导入测量"])
        left.addLayout(_inset(bar(self.search, self.filter), 1, 18))
        self.records = QListWidget()
        self.records.setObjectName("runList")
        self.records.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.records.setResizeMode(QListWidget.Adjust)
        self.records.setVerticalScrollMode(self.records.ScrollPerPixel)
        left.addWidget(self.records, 1)
        footer = QFrame()
        footer.setObjectName("historyFooter")
        self.previous = button("‹", lambda: self.turn(-1), "link")
        self.next = button("›", lambda: self.turn(1), "link")
        self.previous.setToolTip("上一页")
        self.next.setToolTip("下一页")
        self.page_number = label("", "hint")
        from utilities_qt import theme
        self._folder_button = button("打开数据目录", lambda: open_file(self.recipe.lib.root), "link")
        action_icon(self._folder_button, "folder", theme.palette()["icon"])
        footer.setLayout(_inset(bar(self._folder_button, None, self.page_number, self.previous, self.next), 19, 19))
        left.addWidget(footer)
        self.search.textChanged.connect(self.filter_records)
        self.filter.currentIndexChanged.connect(self.filter_records)
        self.records.currentRowChanged.connect(self.select_record)

    def build_chart(self, right):
        button = self.recipe.button
        card, self.chart = _panel()
        right.addWidget(card, 472)
        self.title = label("测量记录", "historyTitle")
        self.state = label("", "historyState")
        self.state.setFixedHeight(22)
        self.context = label("", "hint")
        self.context.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.uv = button("UV 对比", self.compare)
        self.export = button("导出 Excel", self.publish)
        self.archive = button("复核归档", self.approve, "primary")
        self.resume = button("查看与恢复", self.resume_record, "primary")
        self.manual = button("参考运算与导出", self.manual_review)
        meta = QVBoxLayout()
        meta.setSpacing(9)
        name = bar(self.title, self.state)
        self.title.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        name.addStretch()
        meta.addLayout(name)
        meta.addWidget(self.context)
        head = bar(self.manual, self.resume, self.uv, self.export, self.archive)
        head.insertLayout(0, meta, 1)
        head.setSpacing(12)
        for control, icon in ((self.import_button, "import"), (self.uv, "uv"),
                              (self.export, "report"), (self.archive, "archive")):
            action_icon(control, icon, "#ffffff" if control is self.archive else None)
        for control, width in ((self.uv, 107), (self.export, 122), (self.archive, 112)):
            control.setFixedWidth(width)
        self.chart.addLayout(_inset(head, 17, 17))
        self.problem = label("", "problemText")
        self.problem.setWordWrap(True)
        self.problem.setAlignment(Qt.AlignCenter)
        self.chart.addWidget(self.problem)
        tools = QFrame()
        tools.setObjectName("historyTools")
        self.key = label("", "hint")
        self.key.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.pick = QComboBox()
        self.pick.setFixedWidth(68)
        self.pick.currentTextChanged.connect(self._size_angle)
        self.pick.setStyleSheet("QComboBox {padding:2px 1px 2px 11px; font-size:14px;} QComboBox::drop-down {width:30px;}")
        self.pick.currentIndexChanged.connect(self.update_result)
        self.metric_group = QButtonGroup(self)
        self.metrics = []
        for index, name in enumerate(("AVE", "S", "P", "叠加")):
            metric = QPushButton(name, checkable=True)
            metric.setObjectName("metric")
            metric.setMinimumWidth(43)
            metric.setToolTip(("平均反射率", "S 偏振", "P 偏振", "叠加 AVE、S 和 P")[index])
            self.metric_group.addButton(metric, index)
            self.metrics.append(metric)
            metric.clicked.connect(self.draw_result)
        self.metrics[0].setChecked(True)
        from utilities_qt import theme
        from utilities_qt.workbench import icon_label
        self.series_icon = icon_label("trace", theme.palette()["plot_refl"], 26)
        from utilities_qt.workbench import frame, separator, highlight_segment
        metrics, row = frame("metrics", True, 3, 1)
        self.metrics_box = metrics
        for item in self.metrics:
            item.setFixedWidth(48)
            item.setCursor(Qt.PointingHandCursor)
            highlight_segment(item)
            row.addWidget(item)
        self.tools_sep = separator(18)
        self.tools = _inset(bar(self.series_icon, self.key, self.pick, metrics, self.tools_sep), 16, 10)
        self.tools.setStretch(1, 1)
        self.tools.setSpacing(12)
        self.tools.insertSpacing(4, 9)
        tools.setLayout(self.tools)
        self.chart.addWidget(tools)

    def _size_angle(self, text):
        # The single-angle control stays compact, repeated sets include a suffix.
        self.pick.setFixedWidth(max(68, self.pick.fontMetrics().horizontalAdvance(text) + 44))

    def build_tables(self, right):
        card, bottom = _panel()
        right.addWidget(card, 332)
        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.setMinimumHeight(150)
        self.tabs.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.details = _table(["角度", "波段 (nm)", "波长 (nm)", "S (%)", "P (%)", "AVE (%)", "状态"])
        self.details.columns = ColumnLayout(self.details, (0, 130, 260, 439, 583, 723, 868))
        self.details.setItemDelegateForColumn(6, StatusDelegate(self.details))
        self.details.setVerticalScrollMode(self.details.ScrollPerPixel)
        self.raw = _table(["序号", "角度", "轮次", "偏振", "波段 (nm)", "光路", "点数", "状态"])
        self.attempts = _table(["序号", "扫描", "采集时间", "记录编号", "状态"])
        self.reports = _table(["版本", "导出时间", "文件名", "校验"])
        for view, title in ((self.details,"反射率明细"), (self.raw,"原始扫描"),
                            (self.attempts,"复测记录"), (self.reports,"导出记录")):
            self.tabs.addTab(view, title)
        bottom.addWidget(self.tabs)
        bar_widget = QWidget()
        from utilities_qt import theme
        p = theme.palette()
        self.valid = label("", "hint")
        self.valid.setStyleSheet(f"color:{p['ok']}; font-size:13.5px; font-weight:500;")
        from utilities_qt.workbench import icon_label, separator
        self.valid_icon = icon_label("check", p["ok"])
        self.valid_rule = separator(16)
        self.chunk = QSpinBox()
        self.chunk.setPrefix("页 ")
        self.chunk.setMinimum(1)
        self.chunk.valueChanged.connect(self.fill_details)
        button = self.recipe.button
        self.retest = button("复测选中项", self.retest_record)
        self.change = button("选用记录", self.change_selection)
        self.open_report = button("查看文件", self.report_location)
        self.location = button("查看原始文件", lambda: open_file(self.path.parent), "link")
        action_icon(self.location, "folder", p["accent"])
        self.location.setStyleSheet(f"color:{p['accent']};")
        actions = bar(self.valid_icon, self.valid, self.chunk, self.retest, self.change,
                      self.open_report, self.valid_rule, self.location)
        actions.setContentsMargins(0, 11, 12, 11)
        bar_widget.setLayout(actions)
        self.tabs.setCornerWidget(bar_widget)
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
        target = r.session.folder/"run.json" if r.session else self.path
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
        self.filter.setFixedWidth(40)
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
            elif status != "全部" and status not in (fields[2], fields[4]):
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
        self.current_list = self.matches[self.page*n:(self.page+1)*n]
        for path, fields, batch in self.current_list:
            stamp, sample, recipe, source, state, _, key = fields
            item = QListWidgetItem(self.records)
            item.setSizeHint(QSize(0, 87))
            item.setToolTip("   ·   ".join((key, batch, source)))
            cell = QWidget()
            box = QVBoxLayout(cell)
            box.setContentsMargins(20, 15, 20, 12)
            box.setSpacing(2)
            name = label(sample, "listName")
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            tag = label(state)
            from utilities_qt import theme
            p = theme.palette()
            color = {"待复核": p["accent"], "已归档": p["ok"], "已保存": p["ok"]}.get(state, p["warn"])
            tag.setStyleSheet(f"color:{color}; font-size:12.5px; font-weight:600;")
            st_dot = dot(color)
            cell._state_label = state
            cell._state_dot = st_dot
            cell._state_tag = tag
            row_layout = bar(name, st_dot, tag)
            row_layout.setSpacing(7)
            row_layout.setStretch(0, 1)
            box.addLayout(row_layout)
            subtitle = label(f"{stamp[5:16]}   ·   {recipe}", "hint")
            subtitle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            box.addWidget(subtitle)
            self.records.setItemWidget(item, cell)
        count = max(1, (len(self.matches) + n - 1)//n)
        self.page_number.setText(f"{self.page+1} / {count}")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < count)
        self.records.setCurrentRow(row if self.current_list else -1)
        self.records.blockSignals(False)
        self.select_record(self.records.currentRow())

    def select_record(self, row):
        highlight_name(self.records, row)
        if not self.active:
            return
        self._loading = True
        try:
            self.clear_record()
            if row < 0:
                return
            path, fields, _ = self.current_list[row]
            self.path = path
            self.title.setText(fields[1])
            self.title.setToolTip(fields[1])
            self.state.setText(fields[4])
            pill_kind = {"待复核": "accent", "已归档": "ok", "已保存": "ok"}.get(fields[4], "warn")
            set_pill(self.state, pill_kind)
            self.state.show()
            self.context.setText(f"{fields[2]}    |    {fields[3]}    |    {fields[5]} 条扫描")
            self.context.setToolTip(str(path.parent.name))
            self.location.setEnabled(True)
            self.open_record()
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            self.clear_record()
            self.problem.setText(f"记录校验失败　{exc}")
            self.problem.show()
            self.display.empty_state.setText("数据不可用")
        finally:
            self._loading = False
            self.tab_changed()

    def clear_record(self):
        self.path = self.session = self.comparison = None
        self.record = {}
        self.series = []
        self.data = []
        self.visible_rows = []
        self.title.setText("测量记录")
        self.state.hide()
        self.problem.hide()
        self.context.clear()
        self.key.clear()
        self.series_icon.hide()
        self.valid.clear()
        self.valid.setProperty("allValid", False)
        self.valid_icon.hide()
        self.valid_rule.hide()
        self.valid.setToolTip("")
        self.uv.setText("UV 对比")
        self.uv.setToolTip("")
        self.files = []
        self.open_report.setEnabled(False)
        self.pick.clear()
        self.chunk.hide()
        self.metrics[0].setChecked(True)
        for button in (self.archive, self.export, self.retest, self.change, self.uv,
                       self.resume, self.manual, self.location):
            button.setEnabled(False)
        for button in (self.resume, self.manual, self.archive):
            button.hide()
        for i in range(self.tabs.count()):
            self.tabs.widget(i).setRowCount(0)
            self.tabs.setTabEnabled(i, False)
        self.display.empty_state.setText("暂无测量记录")
        self.plot.pts = []

    def open_record(self):
        path = self.path
        r = self.recipe
        if path.name == "import.json":
            self.record, self.series = load_import(path)
        elif path.name == "manual.json":
            self.record = load(path)
            self.manual.show()
            self.manual.setEnabled(bool(self.record["scans"]))
        else:
            current = r.session
            self.session = (current if current and current.folder == path.parent
                            else open_record(r.lib, path))
            self.record = self.session.run
            if self.session.state in ("review", "archived"):
                self.series = self.session.series()
            else:
                self.resume.show()
                self.resume.setEnabled(current is None or current is self.session)
        if self.series:
            self.data = results(self.record, self.series)
            for angle, rep in sorted({row[:2] for row in self.data}):
                suffix = f"   第 {rep} 轮" if self.record["recipe"]["repeats"] > 1 else ""
                self.pick.addItem(f"{angle:g}°{suffix}", (angle,rep))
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
                rows.append([i+1, "—", "—", "—", "—", scan["axis"], scan["total"], "已保存"])
        else:
            for i, step in enumerate(record["plan"]):
                a, b = record["recipe"]["bands"][step["band"]][:2]
                chosen = record["selected"][i]
                count = len(self.series[i]) if self.series else step.get("count", "—")
                rows.append([i+1, f"{step['angle']:g}°", step["repeat"], step["pol"],
                             f"{a:g} – {b:g}", ROLES[step["role"]], count if chosen else "—",
                             "已选用" if chosen else "未完成"])
        fill(self.raw, rows)
        if rows:
            self.raw.selectRow(0)
        attempts = []
        for i, item in enumerate(record.get("attempts", [])):
            chosen = record["selected"][item["index"]]
            state = ("已选用" if chosen and item["id"] == chosen["id"] else
                     "可选" if item["state"] == "valid" else "未完成")
            attempts.append([i+1, item["index"]+1, item["started"][:19].replace("T"," "), item["id"][:8], state])
        fill(self.attempts, attempts)
        if attempts:
            self.attempts.selectRow(len(attempts)-1)

    def fill_reports(self):
        self.files = report_files(self.path.parent, load(self.path).get("reports", []))
        fill(self.reports, [[i+1, stamp[:19].replace("T"," "), file.name, status]
                            for i, (stamp,file,status) in enumerate(self.files)])
        if self.files:
            self.reports.selectRow(len(self.files)-1)
        self.open_report.setEnabled(bool(self.files))

    def tab_changed(self):
        if self._loading or not self.active:
            return
        tab = self.tabs.currentIndex()
        show_result = bool(self.data and tab in (0, 3))
        for widget in [self.pick, self.metrics_box, self.tools_sep, *self.metrics]:
            widget.setVisible(show_result)
        self.valid.setVisible(tab == 0)
        self.valid_rule.setVisible(tab == 0 and bool(self.valid.text()))
        self.valid_icon.setVisible(tab == 0 and bool(self.valid.property("allValid")))
        self.chunk.setVisible(tab == 0 and len(self.visible_rows)>1000)
        self.retest.setVisible(tab == 1 and self.retest.isEnabled())
        self.change.setVisible(tab == 2 and self.change.isEnabled())
        self.open_report.setVisible(tab == 3)
        if show_result:
            self.draw_result()
        elif self.path:
            self.draw_raw()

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
        note = " · 交界需复核" if self.warnings else ""
        all_valid = valid > 0 and valid == len(self.visible_rows) and not self.warnings
        self.valid.setProperty("allValid", all_valid)
        self.valid_icon.setVisible(all_valid and self.tabs.currentIndex() == 0)
        self.valid.setText(f"{valid:,} / {len(self.visible_rows):,} 点有效{note}")
        self.valid.setToolTip("\n".join(line for _, _, line in checks))
        self.chunk.setMaximum(max(1, (len(self.visible_rows)+999)//1000))
        self.chunk.setVisible(len(self.visible_rows) > 1000)
        self.chunk.setValue(1)
        self.fill_details()

    def fill_details(self):
        if not self.path:
            return
        page = (self.chunk.value()-1)*1000
        rows = []
        header = ["角度", "波段 (nm)", "波长 (nm)", "S (%)", "P (%)", "AVE (%)", "状态"]
        if self.comparison:
            header.extend(["UV S", "UV P", "UV AVE", "差值"])
        self.details.setColumnCount(len(header))
        self.details.setHorizontalHeaderLabels(header)
        for angle, _, idx, nm, s, p, ave, *uv in self.visible_rows[page:page+1000]:
            a, b = self.record["recipe"]["bands"][idx][:2]
            status = "交界需复核" if nm in self.warnings else "有效"
            rows.append([f"{angle:g}°", f"{a:g} – {b:g}", display(nm), display(s),
                         display(p), display(ave), status if ave is not None else "信号不足",
                         *map(display, uv)])
        fill(self.details, rows)
        from utilities_qt import theme
        p = theme.palette()
        for i, row in enumerate(rows):
            color = QColor(p["ok"] if row[6] == "有效" else p["warn"])
            for col in (5, 6):
                self.details.item(i,col).setForeground(color)
            font = self.details.item(i,5).font()
            font.setBold(True)
            self.details.item(i,5).setFont(font)

    def draw_result(self):
        if not self.active or not self.visible_rows:
            return
        selected = self.metric_group.checkedId()
        metrics = [(6, "AVE"), (4, "S"), (5, "P")]
        indices = metrics if selected == 3 else [metrics[selected]]
        if self.comparison and selected != 3:
            index, name = indices[0]
            if any(row[index+3] is not None for row in self.visible_rows):
                indices.append((index+3, "UV " + name))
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
            lines.append((x,y,name,("result",index)))
        self.series_icon.setVisible(selected == 0 and len(lines) == 1)
        self.key.setText("平均反射率 AVE" if len(lines) == 1 and selected == 0 else
                         "  /  ".join(line[2] for line in lines))
        self.plot.xlabel = "Wavelength (nm)"
        self.plot.ylabel = "Reflectance (%)"
        self.plot.update_plots(lines)
        self.pin_sample()

    def pin_sample(self):
        if self._loading or not self.active or self.tabs.currentIndex() != 0:
            return
        index = self.details.currentRow()
        if index < 0 or not hasattr(self.plot, "spectrum"):
            return
        offset = (self.chunk.value()-1)*1000 + index
        # The plot inserts an empty coordinate at each band boundary.
        breaks = sum(self.visible_rows[i-1][2] != self.visible_rows[i][2]
                     for i in range(1,offset+1))
        self.plot.spectrum.select(offset + breaks)

    def draw_raw(self):
        if not self.active or self._loading or not self.path:
            return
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
            if self.path.name == "manual.json":
                scan, pts = read_scan(self.path,row)
                if scan.get("fixed"):
                    self.plot.xlabel = "Sample index"
                elif scan["axis"] != "wave":
                    self.plot.xlabel = "Angle (deg)"
                self.series_icon.hide()
                self.key.setText(f"手动采集　·　第 {row+1} 条")
            else:
                choice = (self.record["selected"][row] if tab == 1 else
                          self.record["attempts"][row])
                idx = row if tab == 1 else choice["index"]
                step = self.record["plan"][idx]
                self.series_icon.hide()
                self.key.setText(f"第 {idx+1} 条　·　{ROLES[step['role']]}　·　{step['pol']} 偏振")
                if self.session:
                    pts = self.session.read(choice) if choice and choice["state"] == "valid" else []
                else:
                    self.plot.ylabel = "Signal"
                    pts = self.series[idx]
            self.problem.hide()
            self.plot.pts = pts
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            self.plot.pts = []
            self.problem.setText(f"原始扫描校验失败　{exc}")
            self.problem.show()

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
        for button in (self.export, self.archive, self.retest, self.change):
            button.setEnabled(False)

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
        directory = QFileDialog.getExistingDirectory(self, "选择对应的探测器 CSV 目录",
                                                     str(Path(files[0]).parent))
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
        require(r.session in (None,self.session), "请先返回工作台结束当前测量")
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
