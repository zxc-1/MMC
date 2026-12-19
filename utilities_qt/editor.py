"""Recipe draft editor. Publishing and run creation live outside this dialog."""
from copy import deepcopy
from itertools import permutations
from math import isfinite

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHeaderView,
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
    QTabWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from measurement.method import plan


ROLES = {"Z": "入射光", "F": "反射光", "B": "背景光"}
ORDER = {"angle": "角度", "pol": "偏振", "band": "波段", "role": "光路"}
ORDER_EMBEDDED = {"angle": "测试角度", "pol": "偏振", "band": "波段", "role": "光路"}


def _numeric(text, label, *, integer=False):
    try:
        value = int(text) if integer else float(text)
    except ValueError:
        value = None
    if integer:
        if value is None or value < 1:
            raise ValueError(f"{label}须为正整数")
    elif value is None or not isfinite(value):
        raise ValueError(f"{label}须为有限数值")
    return value


def _sequence(labels, selected):
    combo = QComboBox()
    for keys in permutations(labels):
        combo.addItem("  →  ".join(labels[k] for k in keys), list(keys))
        if list(keys) == selected:
            combo.setCurrentIndex(combo.count() - 1)
    return combo


def _heading(text):
    label = QLabel(text)
    label.setObjectName("sectionHeading")
    return label


class Rows(QWidget):
    """Editable numeric/text rows, in the order entered by the operator."""
    def __init__(self, title, headers, initial, *, unit_hint="", dark_heading=False):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        if dark_heading:
            h_lbl = QLabel(title)
            h_lbl.setObjectName("heading")
            actions.addWidget(h_lbl)
        else:
            actions.addWidget(_heading(title))
        actions.addStretch()
        if unit_hint:
            u_lbl = QLabel(unit_hint)
            u_lbl.setObjectName("hint")
            actions.addWidget(u_lbl)
            actions.addSpacing(8)
        layout.addLayout(actions)
        self.table = QTableWidget(0, len(headers))
        self.table.setWordWrap(False)
        self.table.setAccessibleName(title)
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(33)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(180)
        layout.addWidget(self.table)
        from PyQt5.QtCore import QSize
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        self.add, self.drop, self.up, self.down = (QToolButton() for _ in range(4))
        self._row_btns = (
            (self.add, "plus", "新增", self._add),
            (self.drop, "minus", "删除", self._drop),
            (self.up, "arrow_up", "上移", lambda: self._move(-1)),
            (self.down, "arrow_down", "下移", lambda: self._move(1)),
        )
        for button, shape, tip, handler in self._row_btns:
            button.setProperty("iconRowBtn", True)
            button.setToolTip(tip + title)
            button.setAccessibleName(button.toolTip())
            button.setFixedSize(30, 30)
            button.setIconSize(QSize(15, 15))
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(handler)
            actions.addWidget(button)
        self.apply_theme()
        theme.bind(self, self.apply_theme)
        for row in initial:
            self._append(row)
        self.table.currentCellChanged.connect(self._refresh)
        if initial:
            self.table.setCurrentCell(0, 0)
        self._refresh()

    def apply_theme(self):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        for button, shape, _, _ in getattr(self, "_row_btns", ()):
            button.setIcon(glyph(shape, p["text1"]))

    def _refresh(self):
        row = self.table.currentRow()
        self.drop.setEnabled(row >= 0)
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.table.rowCount() - 1)

    def _append(self, values):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, col, item)

    def _add(self):
        self._append([""] * self.table.columnCount())
        self.table.setCurrentCell(self.table.rowCount() - 1, 0)
        self.table.setFocus()
        self._refresh()

    def _drop(self):
        row = self.table.currentRow()
        self.table.removeRow(row)
        if self.table.rowCount():
            self.table.setCurrentCell(min(row, self.table.rowCount() - 1), 0)
        self._refresh()

    def _move(self, offset):
        table = self.table
        src = table.currentRow()
        dst = src + offset
        for col in range(table.columnCount()):
            a, b = table.item(src, col), table.item(dst, col)
            a_text, b_text = a.text(), b.text()
            a.setText(b_text)
            b.setText(a_text)
        table.setCurrentCell(dst, table.currentColumn())
        self._refresh()

    def values(self):
        for row in range(self.table.rowCount()):
            yield [self.table.item(row, col).text().strip()
                   for col in range(self.table.columnCount())]


class RecipeEditor(QDialog):
    def __init__(self, recipe, parent=None, *, embedded=False):
        super().__init__(parent)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.Widget)
        self.value = None
        self.version = recipe["version"]
        self.setWindowTitle("编辑配方")
        self.resize(885, 650)
        self.setSizeGripEnabled(not embedded)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(12)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.fields = {}
        self.record = deepcopy(recipe.get("record"))
        self._projects(recipe)
        self._options(recipe)
        if self.record:
            self.verified = QCheckBox("已核对步长、滤片及狭缝，可用于实机")
            self.verified.setChecked(recipe.get("record_verified") is True)
            self.verified.setToolTip("未注明步长时默认 1 nm，滤光片按波段匹配。请按现场条件核对。")
            if embedded:
                self.basic.addWidget(self.verified, 6, 0, 1, 6)
                self.bands.changed.connect(lambda: self.verified.setChecked(False))
            else:
                layout.addWidget(self.verified)
                self.bands.table.itemChanged.connect(lambda: self.verified.setChecked(False))

        review = QWidget()
        content = QVBoxLayout(review)
        if embedded:
            content.setContentsMargins(0, 0, 0, 0)
            content.setSpacing(0)
            head_wrap = QHBoxLayout()
            head_wrap.setContentsMargins(24, 14, 24, 12)
            self.summary = QLabel("")
            self.summary.setObjectName("datum")
            hint_order = QLabel("按实际执行顺序排列")
            hint_order.setObjectName("hint")
            head_wrap.addWidget(self.summary)
            head_wrap.addStretch()
            head_wrap.addWidget(hint_order)
            content.addLayout(head_wrap)
        else:
            self.summary = _heading("")
            content.addWidget(self.summary)
        self.preview = QTableWidget(0, 8)
        self.preview.setWordWrap(False)
        self.preview.setHorizontalHeaderLabels([
            "轮次", "角度", "偏振", "波段 (nm)", "光路", "点数", "滤片", "装样状态"])
        self.preview.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.preview.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.preview.setShowGrid(False)
        self.preview.verticalHeader().setVisible(False)
        self.preview.verticalHeader().setDefaultSectionSize(42)
        if embedded:
            from utilities_qt.widgets import ColumnLayout
            ColumnLayout(self.preview, (0, 100, 210, 305, 470, 610, 725, 860))
        else:
            self.preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            self.preview.horizontalHeader().setStretchLastSection(True)
        content.addWidget(self.preview, 1)
        self.tabs.addTab(review, "扫描预览")
        self.tabs.currentChanged.connect(self._preview)

        self.error = QLabel(self)
        self.error.setObjectName("errorText")
        self.error.setTextFormat(Qt.PlainText)
        self.error.setWordWrap(True)
        if embedded:
            self.error.hide()
            layout.setContentsMargins(0, 0, 0, 0)
            return
        footer = QHBoxLayout()
        footer.addWidget(self.error, 1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.save = QPushButton("保存草稿")
        self.save.setObjectName("primary")
        self.save.clicked.connect(self._save)
        for button in (cancel, self.save):
            button.setAutoDefault(False)
            footer.addWidget(button)
        layout.addLayout(footer)

    def _page(self, title):
        page = QScrollArea()
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.NoFrame)
        widget = QWidget()
        page.setWidget(widget)
        self.tabs.addTab(page, title)
        layout = QGridLayout(widget)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setHorizontalSpacing(16)
        layout.setVerticalSpacing(12)
        layout.setColumnStretch(1, 1)
        layout.setColumnStretch(3, 1)
        return layout

    def _field(self, grid, recipe, key, label, row, col=0):
        edit = QLineEdit("" if recipe[key] is None else str(recipe[key]))
        edit.setAccessibleName(label)
        edit.setObjectName(key)
        self.fields[key] = edit
        grid.addWidget(QLabel(label), row, col)
        grid.addWidget(edit, row, col + 1)
        return edit

    def _projects(self, recipe):
        page = self._page("测试项目")
        self._field(page, recipe, "name", "配方名称", 0)
        self._field(page, recipe, "product", "适用产品", 0, 2)
        self.fields["notes"] = QPlainTextEdit(recipe["notes"])
        self.fields["notes"].setMaximumHeight(70)
        page.addWidget(QLabel("修订说明"), 1, 0)
        page.addWidget(self.fields["notes"], 1, 1, 1, 3)
        self.angles = Rows("测试角度", ["角度 (°)"], [[a] for a in recipe["angles"]])
        self.bands = Rows("波段", ["起点 (nm)", "终点 (nm)", "步长 (nm)", "滤片"],
                          recipe["bands"])
        tables = QHBoxLayout()
        tables.setSpacing(18)
        tables.addWidget(self.angles, 1)
        tables.addWidget(self.bands, 2)
        page.addLayout(tables, 2, 0, 1, 4)
        page.setRowStretch(2, 1)
        page.addWidget(_heading("逐点 AVE 规格   ·   可选"), 3, 0, 1, 4)
        self._field(page, recipe, "low", "下限 (%)", 4).setPlaceholderText("不限")
        self._field(page, recipe, "high", "上限 (%)", 4, 2).setPlaceholderText("不限")

    def _options(self, recipe):
        page = self._page("顺序与采集")
        page.addWidget(_heading("测量顺序"), 0, 0, 1, 4)
        self.order = _sequence(ORDER_EMBEDDED if self.embedded else ORDER, recipe["order"])
        self.pols = _sequence({"S": "S", "P": "P"}, recipe["pols"])
        self.roles = _sequence(ROLES, recipe["roles"])
        page.addWidget(QLabel("外层至内层"), 1, 0)
        page.addWidget(self.order, 1, 1, 1, 3)
        if not self.embedded:
            page.addWidget(QLabel("偏振顺序"), 2, 0)
            page.addWidget(self.pols, 2, 1)
            page.addWidget(QLabel("光路顺序"), 2, 2)
            page.addWidget(self.roles, 2, 3)
        page.addWidget(_heading("人工取放提示"), 3, 0, 1, 4)
        self.placements = {}
        for row, (role, name) in enumerate(ROLES.items(), 4):
            edit = QLineEdit(recipe["placements"][role])
            edit.setAccessibleName(name + "取放提示")
            page.addWidget(QLabel(name), row, 0)
            page.addWidget(edit, row, 1, 1, 3)
            self.placements[role] = edit
        page.addWidget(_heading("采集条件"), 7, 0, 1, 4)
        self._field(page, recipe, "settle", "扫描前等待 (s)", 8)
        self._field(page, recipe, "delay", "每点延时 (s)", 8, 2)
        self._field(page, recipe, "avg", "软件平均次数", 9)
        self._field(page, recipe, "instrument_avg", "仪表平均次数", 9, 2)
        if not self.embedded:
            self._field(page, recipe, "repeats", "完整测量轮数", 10)
        page.setRowStretch(11, 1)

    def _read(self):
        value = {"version": self.version, "notes": self.fields["notes"].toPlainText().strip()}
        for key in ("name", "product"):
            value[key] = self.fields[key].text().strip()
        if not value["name"]:
            raise ValueError("请填写配方名称")
        value["angles"] = [_numeric(a, f"第 {i} 行角度")
                           for i, (a,) in enumerate(self.angles.values(), 1)]
        value["bands"] = []
        for i, row in enumerate(self.bands.values(), 1):
            numbers = [_numeric(v, f"第 {i} 段{label}")
                       for v, label in zip(row[:3], ("起点", "终点", "步长"))]
            value["bands"].append([*numbers, row[3]])
        for key, label in (("settle", "扫描前等待"), ("delay", "每点延时")):
            value[key] = _numeric(self.fields[key].text(), label)
            if value[key] < 0:
                raise ValueError(f"{label}不能为负数")
        for key, label in (("avg", "软件平均次数"), ("instrument_avg", "仪表平均次数"),
                           ("repeats", "测量轮数")):
            value[key] = _numeric(self.fields[key].text(), label, integer=True)
        for key, label in (("low", "AVE 下限"), ("high", "AVE 上限")):
            text = self.fields[key].text().strip()
            value[key] = _numeric(text, label) if text else None
        if None not in (value["low"], value["high"]) and value["low"] > value["high"]:
            raise ValueError("AVE 下限不能高于上限")
        value.update(pols=self.pols.currentData(), roles=self.roles.currentData(),
                     order=self.order.currentData(),
                     placements={k: edit.text().strip() for k, edit in self.placements.items()})
        if self.record:
            value.update(record=deepcopy(self.record), record_verified=self.verified.isChecked())
        return value, plan(value)

    def _save(self):
        try:
            self.value, _ = self._read()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.error.clear()
        self.accept()

    def _preview(self, index):
        if index != self.tabs.count() - 1:
            return
        self.preview.setRowCount(0)
        self.summary.clear()
        try:
            _, scans = self._read()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.error.clear()
        points = sum(item["count"] for item in scans)
        sep = "   ·   " if self.embedded else "     /     "
        self.summary.setText(f"{len(scans):,} 条扫描{sep}{points:,} 个原始点")
        self.preview.horizontalHeaderItem(0).setText("轮次 / 来源" if self.record else "轮次")
        self.preview.setRowCount(len(scans))
        for row, item in enumerate(scans):
            rep_s = f"{item['repeat']:02d}" if self.embedded else str(item["repeat"])
            ang_s = f"{item['angle']:.1f}°" if (self.embedded and isinstance(item["angle"], (int, float))) else f'{item["angle"]:g}°'
            cells = (rep_s, ang_s, item["pol"],
                     f'{item["start"]:g} – {item["stop"]:g}', ROLES[item["role"]],
                     str(item["count"]), item["filter"], item["placement"])
            if self.record:
                x, y = item["axes_deg"]
                cells = (f"{item['repeat']} / Scan{item['source_scan']}", cells[1],
                         f"{item['pol']} · {item['polarizer']:g}°", *cells[3:7],
                         f"样品 {x:g}°　探测器 {y:g}°")
            for col, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                cell.setTextAlignment((Qt.AlignLeft if self.embedded else Qt.AlignHCenter) | Qt.AlignVCenter)
                self.preview.setItem(row, col, cell)
        self.preview.scrollToTop()
