"""Recipe library and inline revision editor in MMC's main workspace."""
from copy import deepcopy

from PyQt5.QtCore import Qt, QSize, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from measurement.method import plan, template
from measurement.filters import segments
from utilities_qt.editor import RecipeEditor
from utilities_qt.widgets import bar, dot, label, highlight_name, search_icon
from utilities_qt.appearance import action_icon


STATUS = {"draft": "草稿", "published": "已发布", "retired": "已停用"}
COLORS = {"draft": "#b96810", "published": "#008875", "retired": "#64748b"}


def button(text, name=""):
    control = QPushButton(text)
    control.setObjectName(name)
    return control


def field(text, widget):
    group = QVBoxLayout()
    group.setSpacing(6)
    group.addWidget(label(text, "hint"))
    group.addWidget(widget)
    widget.setAccessibleName(text)
    return group


def options():
    trigger = QToolButton()
    trigger.setText("•••")
    trigger.setStyleSheet("color:#506784; font-size:11px;")
    trigger.setToolTip("更多操作")
    trigger.setPopupMode(QToolButton.InstantPopup)
    trigger.setMenu(QMenu(trigger))
    return trigger


class Angles(QFrame):
    changed = pyqtSignal()

    def __init__(self, angles):
        super().__init__()
        self.setObjectName("angles")
        self.items = []
        self.row = QHBoxLayout(self)
        self.row.setSpacing(5)
        self.row.setContentsMargins(11, 3, 6, 3)
        self.add = button("＋ 添加角度", "link")
        self.row.addWidget(self.add)
        self.row.addStretch()
        self.add.clicked.connect(self.prompt)
        for value in angles:
            self.append(value)

    def prompt(self):
        value, ok = QInputDialog.getDouble(self, "添加角度", "测试角度 (°)", 0, 0, 90, 5)
        if ok:
            self.append(value)

    def append(self, value):
        chip = button(f"{value:g}°  ×", "angle")
        chip.setToolTip(f"移除 {value:g}°")
        chip.clicked.connect(lambda: self.remove(chip))
        self.row.insertWidget(len(self.items), chip)
        self.items.append((chip, value))
        self.changed.emit()

    def remove(self, chip):
        self.items = [(b, value) for b, value in self.items if b is not chip]
        chip.hide()
        chip.deleteLater()
        self.changed.emit()

    def values(self):
        return [[str(value)] for _, value in self.items]


class Bands(QFrame):
    changed = pyqtSignal()

    def __init__(self, rows):
        super().__init__()
        self.setObjectName("bandTable")
        self.inset = 10
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(1, 1, 1, 1)
        self.grid.setSpacing(0)
        for col, name in enumerate(("序号", "起点 (nm)", "终点 (nm)", "步长 (nm)", "滤片", "点数", "")):
            self.grid.addWidget(label(name, "bandHead"), 0, col)
            self.grid.setColumnStretch(col, (78, 177, 177, 168, 186, 100, 124)[col])
        self.edits = []
        self.counts = []
        for row in rows:
            self.append(row)

    def append(self, row=None):
        index = len(self.edits)
        self.grid.addWidget(label(f"{index+1:02}", "bandCell"), index+1, 0)
        edits = []
        for col, value in enumerate(row or ("", "", "1", ""), 1):
            text = str(value)
            if col < 4 and isinstance(value, float) and value.is_integer():
                text = str(int(value))
            edit = QLineEdit(text)
            edit.setAccessibleName(f"波段 {index+1} " + ("起点","终点","步长","滤片")[col-1])
            edit.setMinimumWidth(55)
            edit.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            edit.textChanged.connect(self.changed)
            holder = QHBoxLayout()
            holder.setContentsMargins(10, self.inset, 10, self.inset)
            holder.addWidget(edit)
            self.grid.addLayout(holder, index+1, col)
            edits.append(edit)
        for field in edits[:2]:
            field.editingFinished.connect(lambda: self.assign_filter(edits))
        self.edits.append(edits)
        self.counts.append(label("—", "bandCell"))
        self.grid.addWidget(self.counts[-1], index+1, 5)
        tools = options()
        tools.menu().addAction("上移", lambda: self.move(index, -1)).setEnabled(index > 0)
        tools.menu().addAction("下移", lambda: self.move(index, 1))
        tools.menu().addAction("删除波段", lambda: self.drop(index))
        self.grid.addWidget(tools, index+1, 6, Qt.AlignLeft | Qt.AlignVCenter)
        if row is None:
            edits[0].setFocus()
        self.changed.emit()

    def paintEvent(self, event):
        super().paintEvent(event)
        from PyQt5.QtGui import QPainter, QColor
        from utilities_qt import theme
        painter = QPainter(self)
        painter.setPen(QColor(theme.palette()["border"]))
        for row in range(1, len(self.edits)+1):
            top = self.grid.cellRect(row, 0).top()
            painter.drawLine(1, top, self.width()-2, top)
        painter.end()

    def assign_filter(self, fields):
        if fields not in self.edits:
            return
        try:
            pieces = segments(float(fields[0].text()), float(fields[1].text()),fields[2].text())
        except ValueError:
            return  # Keep partial edits visible for the editor's validation message.
        if len(pieces)==1:
            fields[3].setText(pieces[0][3])
            return
        index = self.edits.index(fields)
        if index+1 < len(self.edits):
            try:
                following = float(self.edits[index+1][0].text())
            except ValueError:
                return
            if pieces[-1][1] > following:
                return
        fields[1].setText(f"{pieces[0][1]:g}")
        fields[3].setText(pieces[0][3])
        for offset, piece in enumerate(pieces[1:],1):
            self.append(piece)
            for i in range(len(self.edits)-1, index+offset, -1):
                self.move(i,-1)

    def move(self, index, direction):
        other = index + direction
        if 0 <= other < len(self.edits):
            for a, b in zip(self.edits[index], self.edits[other]):
                first, second = a.text(), b.text()
                a.setText(second)
                b.setText(first)

    def drop(self, index):
        last = len(self.edits) - 1
        for i in range(index, last):
            self.move(i, 1)
        self.edits.pop()
        self.counts.pop()
        for col in range(7):
            item = self.grid.itemAtPosition(last+1, col)
            widget = item.widget() or item.layout().itemAt(0).widget()
            widget.hide()
            widget.deleteLater()
            self.grid.removeItem(item)
        self.changed.emit()

    def values(self):
        return [[edit.text().strip() for edit in row] for row in self.edits]


class InlineEditor(RecipeEditor):
    """Share the original editor's validation and preview in a four-tab layout."""

    def keyPressEvent(self, event):
        # QDialog treats Escape as reject, which hides an embedded editor.
        QWidget.keyPressEvent(self, event)

    def _projects(self, recipe):
        self.basic = self._page("基础参数")
        page = self.basic
        page.setVerticalSpacing(19)
        page.setContentsMargins(24, 20, 24, 12)
        for col in range(6):
            page.setColumnStretch(col, 1)
        self.fields["name"] = QLineEdit(recipe["name"])
        self.fields["product"] = QLineEdit(recipe["product"])
        self.angles = Angles(recipe["angles"])
        page.addLayout(field("测试角度 (°)", self.angles), 1, 0, 1, 2)
        self.add_band = button("＋ 添加波段", "link")
        page.addLayout(bar(label("波段与滤片", "heading"), None, self.add_band), 2, 0, 1, 6)
        self.bands = Bands(recipe["bands"])
        self.add_band.clicked.connect(lambda: self.bands.append())
        page.addWidget(self.bands, 3, 0, 1, 6)
        notes = self.fields["notes"] = QPlainTextEdit(recipe["notes"])
        notes.setFixedHeight(42)
        page.addLayout(field("修订说明", notes), 4, 0, 1, 6)
        page.setRowStretch(5, 1)

    def _options(self, recipe):
        super()._options(recipe)
        repeats = self.fields["repeats"] = QSpinBox()
        repeats.setRange(1, 1000)
        repeats.setValue(recipe["repeats"])
        basics = bar()
        basics.setSpacing(20)
        self.basic.setHorizontalSpacing(20)
        for text, key, width in (("配方名称", "name", 2), ("适用产品", "product", 2),
                                 ("完整测量轮数", "repeats", 1)):
            basics.addLayout(field(text, self.fields[key]), width)
        self.basic.addLayout(basics, 0, 0, 1, 6)
        self.basic.addLayout(field("偏振顺序", self.pols), 1, 2, 1, 2)
        self.basic.addLayout(field("光路顺序", self.roles), 1, 4, 1, 2)
        limits = self._page("判定范围")
        limits.addWidget(label("逐点平均反射率 AVE", "heading"), 0, 0, 1, 4)
        self._field(limits, recipe, "low", "下限 (%)", 1).setPlaceholderText("不限")
        self._field(limits, recipe, "high", "上限 (%)", 1, 2).setPlaceholderText("不限")
        limits.setRowStretch(2, 1)

    def watch(self, callback):
        for edit in [*self.fields.values(), *self.placements.values()]:
            edit.textChanged.connect(callback)
        for combo in (self.roles, self.pols, self.order):
            combo.currentIndexChanged.connect(callback)
        self.angles.changed.connect(callback)
        self.bands.changed.connect(callback)
        if self.record:
            self.verified.toggled.connect(callback)


STYLE = """
QDialog {background:white;}
QTabBar::tab:selected {background:white;}
QFrame#panel {background:white; border:1px solid #d8e1ef; border-radius:7px;}
QFrame#libraryFooter {border-bottom-left-radius:7px; border-bottom-right-radius:7px; background:#f8fafd; border-top:1px solid #e2e8f1;}
QListWidget {background:white; border:0; border-top:1px solid #e2e8f1; outline:none;}
QListWidget::item {border:0; border-bottom:1px solid #e5eaf1;}
QListWidget::item:selected {background:#eaf3ff; border-left:3px solid #2563eb;}
QListWidget::item:hover:!selected {background:#f7faff;}
QLabel#recipeName {color:#15243a; font-size:22px; font-weight:600;}
QLabel#version {font-size:13px;color:#1d62ed; background:#edf4ff; border-radius:4px; padding:3px 7px;}
QLabel#bandHead {color:#526989; background:#f6f8fb; padding:9px; font-size:14px;}
QLabel#bandCell {padding:9px; color:#213858;}
QFrame#bandTable, QFrame#angles {background:white; border:1px solid #d6e0ef; border-radius:5px;}
QPushButton#angle, QPushButton#link {
    background:transparent; color:#205fe5; border:0; padding:3px; min-height:20px;
}
QPushButton#angle {background:#edf4ff; padding:2px 6px; font-size:13px;}
QPushButton#link:hover {background:#e7f1ff;}
QPushButton#link:disabled {color:#8d9bab;}
QToolButton::menu-indicator {image:none;}
QPlainTextEdit {font-size:15px; background:white; color:#193350; border:1px solid #d6e0ef; padding:5px;}
QTabBar::tab {background:white; color:#536786; padding:17px 0; border-bottom:3px solid transparent;}
QTabBar::tab:selected {color:#1d62ed; border-bottom:3px solid #1d62ed; font-weight:475;}
"""


def footer(*widgets):
    frame = QFrame()
    frame.setObjectName("libraryFooter")
    row = bar(*widgets)
    row.setContentsMargins(26, 20, 26, 20)
    frame.setLayout(row)
    return frame


class LibraryPage(QWidget):
    def __init__(self, recipe):
        super().__init__()
        from utilities_qt import theme
        self.recipe = recipe
        self.index = None
        self.editor = None
        self.dirty = False
        self.compact = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.left, self.right = QFrame(), QFrame()
        for panel, stretch in ((self.left, 28), (self.right, 72)):
            panel.setObjectName("panel")
            layout.addWidget(panel, stretch)
        self.left.setMinimumWidth(295)
        self.left.setMaximumWidth(410)
        self.setup_list()
        self.setup_editor()
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.refresh()

    def _apply_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        extra = ("""
            QLineEdit, QComboBox, QSpinBox { min-height:22px; padding:2px 6px; }
            QPushButton { min-height:20px; }
            QTabBar::tab { padding:7px 12px; }
        """ if self.compact else """
            QLineEdit, QComboBox, QSpinBox { min-height:30px; }
            QPushButton { min-height:28px; }
        """)
        self.setStyleSheet(theme.qss_library() + extra)
        if hasattr(self, "save_button"):
            for control, icon, col in (
                (self.save_button, "save", p["icon"]),
                (self.copy_button, "copy", p["icon"]),
                (self.trial_button, "start", p["accent"]),
                (self.publish_button, "send", "#ffffff"),
                (self.compare, "compare", p["accent"]),
            ):
                action_icon(control, icon, col)
        if hasattr(self, "list") and self.list.count():
            highlight_name(self.list, self.list.currentRow())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.height() < 750
        if compact != self.compact:
            self.compact = compact
            self._apply_theme()
            self._fit_editor()

    def _fit_editor(self):
        if self.editor:
            grid = self.editor.basic
            grid.setVerticalSpacing(7 if self.compact else 20)
            self.editor.angles.setFixedHeight(34 if self.compact else 40)
            inset = 6 if self.compact else 26
            grid.setContentsMargins(26, inset if self.compact else inset - 1, 26, inset)
            bands = self.editor.bands
            bands.inset = 4 if self.compact else 10
            for row in range(1, len(bands.edits)+1):
                for col in range(1,5):
                    bands.grid.itemAtPosition(row,col).layout().setContentsMargins(
                        10, bands.inset, 10, bands.inset)

    def setup_list(self):
        box = QVBoxLayout(self.left)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.new_button = button("新建配方", "primary")
        action_icon(self.new_button, "plus", "#ffffff")
        self.new_button.setFixedWidth(112)
        self.new_button.clicked.connect(lambda: self.create(True))
        self.import_button = button("导入记录", "link")
        self.import_button.setToolTip("从 TXTC / TXT 测试记录创建配方草稿")
        self.import_button.clicked.connect(self.import_record)
        head = bar(label("配方库", "heading"), None, self.import_button, self.new_button)
        head.setContentsMargins(21, 21, 21, 16)
        box.addLayout(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索配方或适用产品")
        self.search.setClearButtonEnabled(True)
        search_icon(self.search)
        self.status = QComboBox()
        self.status.setFixedWidth(110)
        self.status.setStyleSheet("QComboBox {padding:3px 1px 3px 13px; font-size:14px;}"
                                  "QComboBox::drop-down {width:30px;}")
        self.status.addItem("全部状态", None)
        for state, text in STATUS.items():
            self.status.addItem(text, state)
        self.search.textChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        controls = bar(self.search, self.status)
        controls.setContentsMargins(21, 0, 21, 18)
        box.addLayout(controls)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.currentRowChanged.connect(self.selected)
        box.addWidget(self.list, 1)
        self.total = label("", "hint")
        self.compare = button("版本对比", "link")
        action_icon(self.compare, "compare", "#1d62ed")
        self.compare.clicked.connect(lambda: self.perform(self.recipe.compare_versions))
        from utilities_qt.workbench import icon_label
        box.addWidget(footer(icon_label("layers", "#38506c"), self.total, None, self.compare))

    def setup_editor(self):
        self.box = QVBoxLayout(self.right)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        self.title = label("", "recipeName")
        self.title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.title.setMinimumWidth(45)
        self.version = label("", "version")
        self.state = label()
        for badge in (self.version, self.state):
            badge.setFixedHeight(22)
            badge.setAlignment(Qt.AlignCenter)
        self.copy_button = button("复制修订")
        self.copy_button.clicked.connect(lambda: self.create(False))
        more = options()
        self.retire_action = more.menu().addAction("停用配方", lambda: self.perform(self.recipe.retire))
        self.cancel_action = more.menu().addAction("取消编辑", self.cancel)
        head = bar(self.title, self.version, self.state, None, self.copy_button, more)
        head.setContentsMargins(25, 19, 21, 19)
        self.box.addLayout(head)
        self.empty = label("暂无匹配的配方", "hint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.box.addWidget(self.empty, 1)
        self.summary = label("", "hint")
        self.summary.setWordWrap(True)
        self.summary.setMinimumWidth(50)
        self.save_button = button("保存草稿")
        self.save_button.clicked.connect(self.save)
        self.trial_button = button("模拟试测")
        self.trial_button.clicked.connect(self.trial)
        self.publish_button = button("发布配方", "primary")
        self.publish_button.clicked.connect(lambda: self.perform(self.recipe.publish))
        for control, icon in ((self.save_button,"save"), (self.copy_button,"copy"),
                              (self.trial_button,"start"), (self.publish_button,"send")):
            action_icon(control, icon, "#ffffff" if control is self.publish_button else "#2c405b")
        from utilities_qt.workbench import icon_label
        buttons = footer(icon_label("summary", "#38506c", 18), self.summary, self.save_button, self.trial_button, self.publish_button)
        buttons.layout().setStretch(1, 1)
        buttons.layout().setSpacing(12)
        self.trial_button.setObjectName("softPrimary")
        action_icon(self.trial_button, "start")
        for action in (self.save_button, self.trial_button, self.publish_button, self.copy_button):
            action.setFixedWidth(112)
        self.box.addWidget(buttons)

    def refresh(self):
        if self.dirty:
            return
        key = self.search.text().strip().casefold()
        status = self.status.currentData()
        self.list.blockSignals(True)
        self.list.clear()
        entries = self.recipe.lib.items
        active = 0
        for index in reversed(range(len(entries))):
            entry = entries[index]
            r = entry["recipe"]
            if status and entry["status"] != status:
                continue
            if key not in f"{r['name']} {r['product']} v{r['version']}".casefold():
                continue
            if index == self.index:
                active = self.list.count()
            item = QListWidgetItem()
            item.setData(Qt.UserRole, index)
            item.setSizeHint(QSize(0, 87))
            self.list.addItem(item)
            card = QWidget()
            card.setAttribute(Qt.WA_TransparentForMouseEvents)
            lines = QVBoxLayout(card)
            lines.setContentsMargins(21, 13, 21, 12)
            lines.setSpacing(1)
            name = label(r["name"], "listName")
            name.setToolTip(r["name"])
            name.setMinimumWidth(40)
            from utilities_qt import theme
            p = theme.palette()
            state = entry["status"]
            st_color = {"draft": p["warn"], "published": p["ok"], "retired": p["text3"]}[state]
            badge = label(STATUS[state])
            badge.setStyleSheet(f"font-size:13px; color:{st_color}; font-weight:500;")
            lines.addLayout(bar(name, label(f"v{r['version']}", "hint"), None, dot(st_color), badge))
            angles = "、".join(f"{a:g}°" for a in r["angles"])
            try:
                count = f"{len(plan(r))} 条扫描"
            except ValueError as exc:
                count = f"请修订 · {exc}"
            detail = label(f"{angles}    ·    {count}", "hint")
            detail.setMinimumWidth(40)
            lines.addWidget(detail)
            self.list.setItemWidget(item, card)
        self.total.setText(f"共 {self.list.count()} 个版本")
        self.list.setCurrentRow(active)
        self.list.blockSignals(False)
        self.selected(self.list.currentRow())

    def selected(self, row):
        highlight_name(self.list, row)
        if self.dirty:
            return
        self.index = self.list.item(row).data(Qt.UserRole) if row >= 0 else None
        if self.index is None:
            self.load(None)
            return
        self.recipe.recipes.selectRow(self.index)
        entry = self.recipe.lib.items[self.index]
        self.load(entry["recipe"], entry["status"], bool(entry.get("tested")))

    def load(self, data, state=None, tested=False):
        if self.editor:
            self.box.removeWidget(self.editor)
            self.editor.hide()
            self.editor.deleteLater()
            self.editor = None
        self.empty.setVisible(data is None)
        self.title.setText((data["name"] or "新建配方") if data else "配方详情")
        self.title.setToolTip(self.title.text())
        self.version.setVisible(data is not None)
        self.state.setVisible(data is not None)
        self.save_button.setEnabled(False)
        self.copy_button.setEnabled(bool(data) and not self.dirty)
        self.compare.setEnabled(bool(data and data["version"] > 1) and not self.dirty)
        self.retire_action.setEnabled(state in ("published", "draft") and not self.dirty)
        self.cancel_action.setEnabled(self.dirty)
        verified = not data or "record" not in data or data.get("record_verified") is True
        self.publish_button.setEnabled(state == "draft" and tested and not self.dirty and verified)
        self.publish_button.setToolTip("" if tested else "请先完成模拟试测和复核归档")
        if not verified:
            self.publish_button.setToolTip("复制修订，核对步长、滤片与狭缝后重新试测")
        self.trial_button.setEnabled(state == "draft" and not self.dirty and not self.recipe.session
                                     and self.recipe.view.simulated and not self.recipe.station.bench)
        self.trial_button.setToolTip("仅模拟模式可试测")
        self.summary.clear()
        if data is None:
            return
        self.version.setText(f"v{data['version']}")
        self.state.setText("编辑中" if self.dirty else STATUS[state])
        from utilities_qt import theme
        p = theme.palette()
        bg_map = {"draft": p["warn_soft"], "published": p["ok_soft"], "retired": p["elevated"]}
        fg_map = {"draft": p["warn"], "published": p["ok"], "retired": p["text3"]}
        self.state.setStyleSheet(f"font-size:12.5px; color:{fg_map[state]}; background:{bg_map[state]}; padding:2px 8px; border-radius:5px; font-weight:500;")
        self.editor = InlineEditor(data, self.right, embedded=True)
        self._fit_editor()
        editable = state == "draft" and not tested
        for i in range(3):
            self.editor.tabs.widget(i).widget().setEnabled(editable)
        self.box.insertWidget(1, self.editor, 1)
        self.editor.watch(self.modified)
        self.validate()

    def modified(self):
        if not self.dirty:
            self.editing(True)
            self.trial_button.setDisabled(True)
            self.publish_button.setDisabled(True)
            self.retire_action.setDisabled(True)
            self.compare.setDisabled(True)
            self.copy_button.setDisabled(True)
            self.cancel_action.setEnabled(True)
            self.state.setText("编辑中")
        self.validate()

    def validate(self):
        try:
            value, scans = self.editor._read()
        except ValueError as error:
            from utilities_qt import theme
            self.summary.setStyleSheet(f"color:{theme.palette()['danger']};")
            self.summary.setText(str(error))
            self.save_button.setEnabled(False)
            for count in self.editor.bands.counts:
                count.setText("—")
            return
        for band, count in {s["band"]: s["count"] for s in scans}.items():
            self.editor.bands.counts[band].setText(str(count))
        points = sum(scan["count"] for scan in scans)
        from utilities_qt import theme
        self.summary.setStyleSheet(f"color:{theme.palette()['text2']};")
        text = f"{len(scans):,} 条扫描    ·    {points:,} 个采集点"
        if value.get("record") and not value["record_verified"]:
            text += "    ·    待核对，仅供模拟"
        self.summary.setText(text)
        self.save_button.setEnabled(self.dirty)
        if self.dirty:
            self.title.setText(value["name"])
            current = (entry["recipe"]["version"] for entry in self.recipe.lib.items
                       if entry["recipe"]["name"] == value["name"])
            self.version.setText(f"v{max(current, default=0)+1}")

    def editing(self, editing):
        self.dirty = editing
        for control in (self.list, self.status, self.search, self.new_button, self.import_button):
            control.setEnabled(not editing)

    def import_record(self):
        from measurement.record_recipe import read_recipe
        path, _ = QFileDialog.getOpenFileName(self, "从测试记录创建配方", "",
                                               "测试记录 (*.txtc *.txt *.TXTC *.TXT)")
        if not path:
            return
        try:
            data = read_recipe(path)
        except (OSError, ValueError, OverflowError) as error:
            QMessageBox.warning(self, "无法导入测试记录", str(error))
            return
        self.editing(True)
        self.load(data, "draft")

    def create(self, new):
        if new:
            data = dict(template(), name="", product="", notes="")
        else:
            data = deepcopy(self.recipe.lib.items[self.index]["recipe"])
        self.editing(True)
        self.load(data, "draft")
        self.editor.fields["name"].setFocus()

    def cancel(self):
        if QMessageBox.question(self, "取消编辑", "放弃未保存的配方修改？",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.editing(False)
            self.refresh()

    def save(self):
        try:
            value, _ = self.editor._read()
            self.index = self.recipe.lib.draft(value)
        except (OSError, ValueError) as error:
            self.summary.setText(str(error))
            return
        self.recipe.reload()
        self.search.clear()
        self.status.setCurrentIndex(0)
        self.editing(False)
        self.refresh()

    def perform(self, action):
        self.recipe.recipes.selectRow(self.index)
        try:
            action()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "配方库", str(error))
        self.refresh()

    def trial(self):
        if self.recipe.session or not self.recipe.view.simulated or self.recipe.station.bench:
            return
        self.recipe.workspace.show_page(0)
        self.perform(self.recipe.trial)
