"""V4 Recipe library and inline 4-tab revision editor (D01–D15)."""
from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt, QRectF, QSize, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
    QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from measurement.method import plan, template
from measurement.filters import segments
from utilities_qt.editor import RecipeEditor
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import (
    EmptyCardState, bar, highlight_name, label, repolish, search_icon, set_pill,
)
from utilities_qt.appearance import action_icon, glyph


STATUS = {"draft": "草稿", "published": "已发布", "retired": "已停用"}
_STATE_PILL = {"draft": "warn", "published": "ok", "retired": "neutral"}


def button(text, name=""):
    control = QPushButton(text)
    control.setObjectName(name)
    control.setCursor(Qt.PointingHandCursor)
    return control


def field(text, widget):
    group = QVBoxLayout()
    group.setContentsMargins(0, 0, 0, 0)
    group.setSpacing(5)
    group.addWidget(label(text, "fieldCaption"))
    group.addWidget(widget)
    widget.setAccessibleName(text)
    return group


def _rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def options(*, bare=False):
    trigger = QToolButton()
    trigger.setObjectName("rowMore")
    if bare:
        trigger.setProperty("bare", True)
    trigger.setCursor(Qt.PointingHandCursor)
    trigger.setToolTip("更多操作")
    trigger.setPopupMode(QToolButton.InstantPopup)
    trigger.setMenu(QMenu(trigger))
    return trigger


class RangePreviewBar(QFrame):
    """Visual 0%–100% AVE acceptance interval card matching D03.png."""

    def __init__(self):
        super().__init__()
        self.setObjectName("rangeCard")
        self._low = None
        self._high = None
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 14, 18, 14)
        col.setSpacing(10)

        self.pill = label("不限")
        self.pill.setFixedHeight(24)
        set_pill(self.pill, "accent")
        col.addLayout(bar(label("判定区间", "subHeading"), None, self.pill))

        self.track = _RangeTrackWidget(self)
        self.track.setFixedHeight(10)
        col.addWidget(self.track)

        ends = bar(label("0%", "hint"), None, label("100%", "hint"))
        col.addLayout(ends)

    def set_bounds(self, low_text, high_text):
        def _parse(txt):
            try:
                val = float(txt.strip())
                return val if val == val else None
            except (ValueError, AttributeError):
                return None

        lo = _parse(low_text)
        hi = _parse(high_text)
        self._low, self._high = lo, hi
        if lo is not None and hi is not None:
            self.pill.setText(f"{lo:.2f}% – {hi:.2f}%")
        elif lo is not None:
            self.pill.setText(f"≥ {lo:.2f}%")
        elif hi is not None:
            self.pill.setText(f"≤ {hi:.2f}%")
        else:
            self.pill.setText("0% – 100%（不限）")
        self.track.set_interval(lo, hi)


class _RangeTrackWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._lo = 0.0
        self._hi = 100.0
        self._active = False

    def set_interval(self, lo, hi):
        self._active = lo is not None or hi is not None
        a = 0.0 if lo is None else max(0.0, min(100.0, lo))
        b = 100.0 if hi is None else max(0.0, min(100.0, hi))
        if a > b:
            a, b = b, a
        self._lo, self._hi = a, b
        self.update()

    def paintEvent(self, event):
        from utilities_qt import theme
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cy = (h - 7.0) / 2.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["sunken"]))
        painter.drawRoundedRect(QRectF(0.0, cy, w, 7.0), 3.5, 3.5)
        if self._active and self._hi > self._lo:
            x0 = w * (self._lo / 100.0)
            x1 = w * (self._hi / 100.0)
            painter.setBrush(QColor(p["accent_solid"]))
            painter.drawRoundedRect(QRectF(x0, cy, max(6.0, x1 - x0), 7.0), 3.5, 3.5)
        painter.end()


class Angles(QFrame):
    changed = pyqtSignal()

    def __init__(self, angles):
        super().__init__()
        self.setObjectName("angles")
        self.setMinimumHeight(40)
        self.setMaximumHeight(40)
        self.items = []
        self.row = QHBoxLayout(self)
        self.row.setSpacing(8)
        self.row.setContentsMargins(0, 4, 0, 4)
        self.add = button("添加角度", "link")
        from utilities_qt import theme
        action_icon(self.add, "plus", theme.palette()["accent"], 3)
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
        chip = button(f"{value:g}°", "angle")
        chip.setToolTip(f"点击移除 {value:g}°")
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
        self.inset = 8
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(1, 1, 1, 1)
        self.grid.setSpacing(0)
        for col, name in enumerate(("序号", "起点 (nm)", "终点 (nm)", "步长 (nm)", "滤片", "点数", "操作")):
            self.grid.addWidget(label(name, "bandHead"), 0, col)
            self.grid.setColumnStretch(col, (72, 182, 182, 172, 192, 96, 86)[col])
        self.edits = []
        self.counts = []
        self.menus = []
        for row in rows:
            self.append(row)

    def append(self, row=None):
        from utilities_qt import theme
        p = theme.palette()
        index = len(self.edits)
        self.grid.addWidget(apply_mono(label(f"{index + 1:02d}", "bandCell")), index + 1, 0)
        edits = []
        for col, value in enumerate(row or ("", "", "1", ""), 1):
            text = str(value)
            if col < 4 and isinstance(value, float) and value.is_integer():
                text = str(int(value))
            elif col == 3 and text in ("1", "1.0"):
                text = "1" if row is None else text
            edit = QLineEdit(text)
            edit.setAccessibleName(f"波段 {index + 1} " + ("起点", "终点", "步长", "滤片")[col - 1])
            edit.setMinimumWidth(55)
            edit.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            edit.textChanged.connect(self.changed)
            holder = QHBoxLayout()
            holder.setContentsMargins(8, self.inset, 8, self.inset)
            holder.addWidget(edit)
            self.grid.addLayout(holder, index + 1, col)
            edits.append(edit)
        for fld in edits[:2]:
            fld.editingFinished.connect(lambda e=edits: self.assign_filter(e))
        self.edits.append(edits)
        self.counts.append(label("—", "bandCell"))
        self.grid.addWidget(self.counts[-1], index + 1, 5)

        tools = options(bare=True)
        tools.setIcon(glyph("more", p["icon"]))
        tools.setIconSize(QSize(16, 16))
        up_act = tools.menu().addAction(glyph("arrow_up", p["icon"]), "上移", lambda idx=index: self.move(idx, -1))
        up_act.setEnabled(index > 0)
        dn_act = tools.menu().addAction(glyph("arrow_down", p["icon"]), "下移", lambda idx=index: self.move(idx, 1))
        del_act = tools.menu().addAction(glyph("trash", p["danger"]), "删除波段", lambda idx=index: self.drop(idx))
        self.menus.append((tools, up_act, dn_act, del_act))
        self.grid.addWidget(tools, index + 1, 6, Qt.AlignLeft | Qt.AlignVCenter)
        self._sync_row_menus()
        if row is None:
            edits[0].setFocus()
        self.changed.emit()

    def _sync_row_menus(self):
        total = len(self.menus)
        for i, (_, up_act, dn_act, del_act) in enumerate(self.menus):
            up_act.setEnabled(i > 0)
            dn_act.setEnabled(i < total - 1)
            del_act.setEnabled(total > 0)

    def apply_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        for tools, up_act, dn_act, del_act in self.menus:
            tools.setIcon(glyph("more", p["icon"]))
            up_act.setIcon(glyph("arrow_up", p["icon"]))
            dn_act.setIcon(glyph("arrow_down", p["icon"]))
            del_act.setIcon(glyph("trash", p["danger"]))

    def paintEvent(self, event):
        super().paintEvent(event)
        from utilities_qt import theme
        painter = QPainter(self)
        painter.setPen(QColor(theme.palette()["border_subtle"]))
        for row in range(1, len(self.edits) + 1):
            top = self.grid.cellRect(row, 0).top()
            if top > 0:
                painter.drawLine(1, top, self.width() - 2, top)
        painter.end()

    def assign_filter(self, fields):
        if fields not in self.edits:
            return
        try:
            pieces = segments(float(fields[0].text()), float(fields[1].text()), fields[2].text())
        except ValueError:
            return
        if len(pieces) == 1:
            fields[3].setText(pieces[0][3])
            return
        index = self.edits.index(fields)
        if index + 1 < len(self.edits):
            try:
                following = float(self.edits[index + 1][0].text())
            except ValueError:
                return
            if pieces[-1][1] > following:
                return
        fields[1].setText(f"{pieces[0][1]:g}")
        fields[3].setText(pieces[0][3])
        for offset, piece in enumerate(pieces[1:], 1):
            self.append(piece)
            for i in range(len(self.edits) - 1, index + offset, -1):
                self.move(i, -1)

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
        self.menus.pop()
        for col in range(7):
            item = self.grid.itemAtPosition(last + 1, col)
            widget = item.widget() or item.layout().itemAt(0).widget()
            widget.hide()
            widget.deleteLater()
            self.grid.removeItem(item)
        self._sync_row_menus()
        self.changed.emit()

    def values(self):
        return [[edit.text().strip() for edit in row] for row in self.edits]


class InlineEditor(RecipeEditor):
    """Four-tab embedded recipe editor matching D01–D08 and D14."""

    def keyPressEvent(self, event):
        QWidget.keyPressEvent(self, event)

    def _projects(self, recipe):
        from utilities_qt import theme
        p = theme.palette()
        self.basic = self._page("基础参数")
        page = self.basic
        page.setVerticalSpacing(14)
        page.setContentsMargins(24, 18, 24, 14)
        for col in range(6):
            page.setColumnStretch(col, 1)

        self.fields["name"] = QLineEdit(recipe["name"])
        self.fields["name"].setPlaceholderText("输入配方名称")
        self.fields["product"] = QLineEdit(recipe["product"])
        self.fields["product"].setPlaceholderText("输入产品名称")

        self.angles = Angles(recipe["angles"])
        page.addLayout(field("测试角度", self.angles), 1, 0, 1, 2)

        page.addWidget(_rule(), 2, 0, 1, 6)

        self.add_band = button("添加波段", "addBandBtn")
        action_icon(self.add_band, "plus", p["text1"], 3)
        page.addLayout(bar(label("波段与滤片", "heading"), None, self.add_band), 3, 0, 1, 6)

        self.bands = Bands(recipe["bands"])
        self.bands.setMinimumHeight(214)
        self.add_band.clicked.connect(lambda: self.bands.append())
        page.addWidget(self.bands, 4, 0, 1, 6)

        notes = self.fields["notes"] = QPlainTextEdit(recipe["notes"])
        notes.setPlaceholderText("填写本次修订内容")
        notes.document().setDocumentMargin(2)
        notes.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        notes.setFixedHeight(42)
        page.addLayout(field("修订说明", notes), 5, 0, 1, 6)
        page.setRowStretch(7, 1)

    def _options(self, recipe):
        from utilities_qt import theme
        from utilities_qt.workbench import frame, icon_label
        from utilities_qt.editor import ORDER_EMBEDDED, ROLES, _sequence
        p = theme.palette()

        # Tab 1: 顺序与采集 (D02.png)
        seq_grid = self._page("顺序与采集")
        seq_grid.setContentsMargins(24, 20, 24, 16)
        seq_grid.setVerticalSpacing(16)
        for c in range(12):
            seq_grid.setColumnStretch(c, 1)

        self.order = _sequence(ORDER_EMBEDDED, recipe["order"])
        self.pols = _sequence({"S": "S", "P": "P"}, recipe["pols"])
        self.roles = _sequence(ROLES, recipe["roles"])

        seq_grid.addWidget(label("测量顺序", "heading"), 0, 0, 1, 12)
        seq_grid.addLayout(field("从外层到内层", self.order), 1, 0, 1, 12)
        seq_grid.addWidget(_rule(), 2, 0, 1, 12)

        seq_grid.addWidget(label("人工取放提示", "heading"), 3, 0, 1, 12)
        self.placements = {}
        for idx_r, (role_k, role_name) in enumerate(ROLES.items()):
            ed = QLineEdit(recipe["placements"][role_k])
            ed.setAccessibleName(role_name + "取放提示")
            self.placements[role_k] = ed
            seq_grid.addLayout(field(role_name, ed), 4, idx_r * 4, 1, 4)
        seq_grid.addWidget(_rule(), 5, 0, 1, 12)

        seq_grid.addWidget(label("采集条件", "heading"), 6, 0, 1, 12)
        cond_defs = (
            ("settle", "扫描前等待 (s)"),
            ("delay", "每点延时 (s)"),
            ("avg", "软件平均次数"),
            ("instrument_avg", "仪表平均次数"),
        )
        for idx_c, (key_c, cap_c) in enumerate(cond_defs):
            val_c = recipe[key_c]
            txt_c = "" if val_c is None else (f"{val_c:.2f}" if key_c in ("settle", "delay") and isinstance(val_c, (int, float)) else str(val_c))
            # Preserve exact lossless string roundtrip when non-2dp
            if isinstance(val_c, (int, float)) and key_c in ("settle", "delay") and float(txt_c) != float(val_c):
                txt_c = str(val_c)
            ed_c = QLineEdit(txt_c)
            ed_c.setAccessibleName(cap_c)
            ed_c.setObjectName(key_c)
            self.fields[key_c] = ed_c
            seq_grid.addLayout(field(cap_c, ed_c), 7, idx_c * 3, 1, 3)

        seq_banner, sb_row = frame("infoBanner", True, (14, 11, 14, 11), 9)
        self._seq_info_icon = icon_label("info", p["accent"], 16)
        self._seq_info_text = label("")
        self._seq_info_text.setWordWrap(True)
        sb_row.addWidget(self._seq_info_icon, 0, Qt.AlignVCenter)
        sb_row.addWidget(self._seq_info_text, 1)
        seq_grid.addWidget(seq_banner, 8, 0, 1, 12)
        seq_grid.setRowStretch(9, 1)

        def _sync_seq_hint():
            s_val = self.fields["settle"].text().strip() or "0"
            d_val = self.fields["delay"].text().strip() or "0"
            self._seq_info_text.setText(f"每条扫描开始前等待 {s_val} 秒，每点延时 {d_val} 秒。完整轮数在「基础参数」中设置。")

        self.fields["settle"].textChanged.connect(_sync_seq_hint)
        self.fields["delay"].textChanged.connect(_sync_seq_hint)
        _sync_seq_hint()

        # Wire Tab 0 top rows (配方名称 / 适用产品 / 完整测量轮数, 偏振顺序 / 光路顺序)
        repeats = self.fields["repeats"] = QSpinBox()
        repeats.setRange(1, 1000)
        repeats.setValue(recipe["repeats"])
        basics = bar()
        basics.setSpacing(18)
        self.basic.setHorizontalSpacing(18)
        for text, key, width in (("配方名称", "name", 2), ("适用产品", "product", 2), ("完整测量轮数", "repeats", 1)):
            basics.addLayout(field(text, self.fields[key]), width)
        self.basic.addLayout(basics, 0, 0, 1, 6)
        self.basic.addLayout(field("偏振顺序", self.pols), 1, 2, 1, 2)
        self.basic.addLayout(field("光路顺序", self.roles), 1, 4, 1, 2)

        # Tab 2: 判定范围 (D03.png)
        limits = self._page("判定范围")
        limits.setContentsMargins(24, 20, 24, 16)
        limits.setVerticalSpacing(14)
        limits.setHorizontalSpacing(18)
        limits.setColumnStretch(0, 1)
        limits.setColumnStretch(1, 1)
        limits.setColumnStretch(2, 0)
        limits.setColumnStretch(3, 0)

        limits.addWidget(label("逐点平均反射率 AVE", "heading"), 0, 0, 1, 2)
        limits.addWidget(label("可单独设置上限或下限，留空表示该侧不限。", "hint"), 1, 0, 1, 2)

        low_ed = QLineEdit("" if recipe["low"] is None else str(recipe["low"]))
        low_ed.setPlaceholderText("不限")
        low_ed.setObjectName("low")
        self.fields["low"] = low_ed
        high_ed = QLineEdit("" if recipe["high"] is None else str(recipe["high"]))
        high_ed.setPlaceholderText("不限")
        high_ed.setObjectName("high")
        self.fields["high"] = high_ed
        limits.addLayout(field("下限 (%)", low_ed), 2, 0)
        limits.addLayout(field("上限 (%)", high_ed), 2, 1)

        self.range_bar = RangePreviewBar()
        limits.addWidget(self.range_bar, 3, 0, 1, 2)

        lim_banner, lb_row = frame("infoBanner", True, (14, 11, 14, 11), 9)
        self._lim_info_icon = icon_label("info", p["accent"], 16)
        lim_txt = label("仅对有有效 S、P 读数的波长计算 AVE。信号不足时保留原始数据，AVE 留空。")
        lim_txt.setWordWrap(True)
        lb_row.addWidget(self._lim_info_icon, 0, Qt.AlignVCenter)
        lb_row.addWidget(lim_txt, 1)
        limits.addWidget(lim_banner, 4, 0, 1, 2)
        limits.setRowStretch(5, 1)

        sync_range = lambda: self.range_bar.set_bounds(low_ed.text(), high_ed.text())
        low_ed.textChanged.connect(sync_range)
        high_ed.textChanged.connect(sync_range)
        sync_range()

    def apply_theme(self):
        from utilities_qt import theme
        from utilities_qt.workbench import retint_icon
        p = theme.palette()
        action_icon(self.angles.add, "plus", p["accent"], 3)
        action_icon(self.add_band, "plus", p["text1"], 3)
        self.bands.apply_theme()
        retint_icon(getattr(self, "_seq_info_icon", None), p["accent"])
        retint_icon(getattr(self, "_lim_info_icon", None), p["accent"])
        if hasattr(self, "range_bar"):
            self.range_bar.track.update()

    def watch(self, callback):
        for edit in [*self.fields.values(), *self.placements.values()]:
            edit.textChanged.connect(callback)
        for combo in (self.roles, self.pols, self.order):
            combo.currentIndexChanged.connect(callback)
        self.angles.changed.connect(callback)
        self.bands.changed.connect(callback)
        if self.record:
            self.verified.toggled.connect(callback)


def footer(*widgets, height=62, pad_h=24):
    frame = QFrame()
    frame.setObjectName("libraryFooter")
    frame.setFixedHeight(height)
    row = bar(*widgets)
    row.setContentsMargins(pad_h, 0, pad_h, 0)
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
        layout.setSpacing(18)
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
        from utilities_qt.workbench import retint_icon
        p = theme.palette()
        extra = ("""
            QLineEdit, QComboBox, QSpinBox { min-height:28px; max-height:30px; padding:0 8px; }
            QPushButton { min-height:28px; }
            QTabBar::tab { padding:8px 0; margin:0 12px; }
            QTabBar::tab:first { margin-left:20px; }
        """ if self.compact else """
            QLineEdit, QComboBox, QSpinBox { min-height:38px; max-height:40px; }
            QPushButton { min-height:36px; }
        """)
        base = "" if self.parent() is not None else (font_rule() + theme.qss_main())
        self.setStyleSheet(base + theme.qss_library() + extra)
        if hasattr(self, "_search_action"):
            self._search_action.setIcon(glyph("search", p["icon"]))
        if hasattr(self, "_badge_icon"):
            retint_icon(self._badge_icon, p["accent"])
        if hasattr(self, "more_button"):
            self.more_button.setIcon(glyph("more", p["icon"]))
        if hasattr(self, "save_button"):
            save_primary = self.save_button.objectName() == "primary"
            action_icon(self.save_button, "save", "#FFFFFF" if save_primary else p["icon"])
            action_icon(self.copy_button, "copy", p["icon"])
            action_icon(self.trial_button, "flask", p["text1"])
            action_icon(self.publish_button, "send", "#FFFFFF")
            action_icon(self.compare, "git_compare", p["text1"])
        if self.editor is not None:
            self.editor.apply_theme()
        if hasattr(self, "list") and self.list.count():
            highlight_name(self.list, self.list.currentRow())
        if hasattr(self, "empty_card"):
            self.empty_card.update()
        if hasattr(self, "summary"):
            is_err = self.summary.property("error") is True
            self.summary.setStyleSheet(f"color:{p['danger'] if is_err else p['text2']}; font-size:13px;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.height() < 730
        if compact != self.compact:
            self.compact = compact
            self._apply_theme()
            self._fit_editor()

    def _fit_editor(self):
        if hasattr(self, "right_header"):
            self.right_header.setFixedHeight(58 if self.compact else 74)
        if hasattr(self, "right_footer"):
            self.right_footer.setFixedHeight(52 if self.compact else 62)
        if self.editor:
            grid = self.editor.basic
            grid.setVerticalSpacing(6 if self.compact else 13)
            self.editor.angles.setFixedHeight(32 if self.compact else 40)
            pad_v = 8 if self.compact else 16
            pad_h = 20 if self.compact else 24
            grid.setContentsMargins(pad_h, pad_v, pad_h, pad_v - 2)
            bands = self.editor.bands
            bands.setMinimumHeight(136 if self.compact else 214)
            bands.inset = 4 if self.compact else 8
            for row in range(1, len(bands.edits) + 1):
                for col in range(1, 5):
                    bands.grid.itemAtPosition(row, col).layout().setContentsMargins(
                        8, bands.inset, 8, bands.inset
                    )

    def setup_list(self):
        box = QVBoxLayout(self.left)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        # Keep programmatic action buttons accessible for standalone tests; pageHeader renders them in MMC_Main
        self._hidden_actions = QWidget(self.left)
        self._hidden_actions.hide()
        self.new_button = button("新建配方", "primary")
        self.new_button.setParent(self._hidden_actions)
        self.new_button.clicked.connect(lambda: self.create(True))
        self.import_button = button("导入记录", "link")
        self.import_button.setParent(self._hidden_actions)
        self.import_button.setToolTip("从 TXTC / TXT 测试记录创建配方草稿")
        self.import_button.clicked.connect(self.import_record)

        filters_col = QVBoxLayout()
        filters_col.setContentsMargins(16, 16, 16, 14)
        filters_col.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索配方或适用产品")
        self.search.setClearButtonEnabled(True)
        self._search_action = search_icon(self.search)
        self.status = QComboBox()
        self.status.addItem("全部状态", None)
        for state, text in STATUS.items():
            self.status.addItem(text, state)
        self.search.textChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        filters_col.addWidget(self.search)
        filters_col.addWidget(self.status)
        box.addLayout(filters_col)

        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.currentRowChanged.connect(self.selected)
        box.addWidget(self.list, 1)

        self.left_empty = label("暂无匹配的配方", "hint")
        self.left_empty.setAlignment(Qt.AlignCenter)
        self.left_empty.setStyleSheet("border-top:1px solid rgba(150,165,185,0.25); padding:28px 12px;")
        self.left_empty.hide()
        box.addWidget(self.left_empty, 1)

        self.total = label("", "hint")
        self.left_footer = footer(self.total, None, height=46, pad_h=18)
        box.addWidget(self.left_footer)

    def setup_editor(self):
        from utilities_qt import theme
        from utilities_qt.workbench import frame, icon_label
        p = theme.palette()

        self.box = QVBoxLayout(self.right)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)

        # Header Bar (D01.png: 40x40 blue icon badge + Name/vN/Status/Subtitle + [版本对比] [复制修订] [•••])
        self.right_header, head = frame("libraryHeader", True, (24, 0, 22, 0), 12)
        self.right_header.setFixedHeight(74)

        badge_frame, badge_lay = frame("iconBadge", True, 0, 0)
        badge_frame.setFixedSize(42, 42)
        self._badge_icon = icon_label("layers", p["accent"], 20)
        badge_lay.addStretch()
        badge_lay.addWidget(self._badge_icon, 0, Qt.AlignCenter)
        badge_lay.addStretch()

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(3)
        self.title = label("", "recipeName")
        self.title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.title.setMinimumWidth(45)
        self.version = label("", "version")
        self.state = label()
        for b_lbl in (self.version, self.state):
            b_lbl.setFixedHeight(22)
            b_lbl.setAlignment(Qt.AlignCenter)
        top_title_row = bar(self.title, self.version, self.state, None)
        top_title_row.setSpacing(8)
        self.subtitle = label("", "hint")
        title_col.addLayout(top_title_row)
        title_col.addWidget(self.subtitle)

        self.compare = button("版本对比")
        self.compare.setMinimumWidth(110)
        self.compare.clicked.connect(lambda: self.perform(self.recipe.compare_versions))
        self.copy_button = button("复制修订")
        self.copy_button.setMinimumWidth(110)
        self.copy_button.clicked.connect(lambda: self.create(False))
        self.more_button = options()
        self.more_button.setIcon(glyph("more", p["icon"]))
        self.more_button.setIconSize(QSize(16, 16))
        self.retire_action = self.more_button.menu().addAction("停用配方", lambda: self.perform(self.recipe.retire))
        self.cancel_action = self.more_button.menu().addAction("取消编辑", self.cancel)

        head.addWidget(badge_frame, 0, Qt.AlignVCenter)
        head.addLayout(title_col, 1)
        head.addWidget(self.compare, 0, Qt.AlignVCenter)
        head.addWidget(self.copy_button, 0, Qt.AlignVCenter)
        head.addWidget(self.more_button, 0, Qt.AlignVCenter)
        self.box.addWidget(self.right_header)

        # Empty Search State (D15.png)
        self.empty = EmptyCardState(
            "search",
            "暂无匹配的配方",
            "可以更换关键词、调整状态筛选或新建配方。",
        )
        self.empty_card = self.empty
        self.box.addWidget(self.empty, 1)

        # Footer Bar (D01, D05, D06, D07, D08)
        self.unverified_pill = label("待核对，仅供模拟")
        self.unverified_pill.setFixedHeight(24)
        set_pill(self.unverified_pill, "warn")
        self.unverified_pill.hide()

        self.summary = label("", "hint")
        self.summary.setWordWrap(True)
        self.summary.setMinimumWidth(50)

        self.retire_btn = button("停用配方", "mutedLink")
        self.retire_btn.clicked.connect(self.retire_action.trigger)
        self.cancel_btn = button("取消编辑")
        self.cancel_btn.setMinimumWidth(98)
        self.cancel_btn.clicked.connect(self.cancel_action.trigger)
        self.cancel_btn.hide()

        self.save_button = button("保存草稿")
        self.save_button.clicked.connect(self.save)
        self.trial_button = button("模拟试测")
        self.trial_button.clicked.connect(self.trial)
        self.publish_button = button("发布配方", "primary")
        self.publish_button.clicked.connect(lambda: self.perform(self.recipe.publish))

        action_icon(self.compare, "git_compare", p["text1"])
        action_icon(self.copy_button, "copy", p["icon"])
        action_icon(self.save_button, "save", p["icon"])
        action_icon(self.trial_button, "flask", p["text1"])
        action_icon(self.publish_button, "send", "#FFFFFF")

        for act_btn in (self.save_button, self.trial_button, self.publish_button):
            act_btn.setMinimumWidth(112)

        self.right_footer = footer(
            self.unverified_pill, self.summary,
            self.retire_btn, self.cancel_btn,
            self.save_button, self.trial_button, self.publish_button,
            height=62, pad_h=24,
        )
        self.right_footer.layout().setStretch(1, 1)
        self.right_footer.layout().setSpacing(10)
        self.box.addWidget(self.right_footer)

    def _sync_workspace_header(self):
        ws = getattr(self.recipe, "workspace", None)
        if ws is not None and hasattr(ws, "_sync_breadcrumb"):
            ws._sync_breadcrumb()

    def refresh(self):
        if self.dirty:
            return
        key = self.search.text().strip()
        key_cf = key.casefold()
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
            if key_cf not in f"{r['name']} {r['product']} v{r['version']}".casefold():
                continue
            if index == self.index:
                active = self.list.count()
            item = QListWidgetItem()
            item.setData(Qt.UserRole, index)
            item.setSizeHint(QSize(0, 85))
            self.list.addItem(item)
            card = QWidget()
            card.setAttribute(Qt.WA_TransparentForMouseEvents)
            lines = QVBoxLayout(card)
            lines.setContentsMargins(18, 13, 18, 12)
            lines.setSpacing(6)

            name = label(r["name"], "listName")
            name.setToolTip(r["name"])
            name.setMinimumWidth(40)

            state = entry["status"]
            badge = label(STATUS[state])
            badge.setFixedHeight(22)
            set_pill(badge, _STATE_PILL[state])
            lines.addLayout(bar(name, None, badge))

            prod = (r.get("product") or "").strip() or "、".join(f"{a:g}°" for a in r["angles"])
            left_meta = label(f"v{r['version']}   ·   {prod}", "hint")
            left_meta.setMinimumWidth(40)
            try:
                count_txt = f"{len(plan(r))} 条扫描"
            except ValueError:
                count_txt = "待修订"
            right_meta = label(count_txt, "hint")
            lines.addLayout(bar(left_meta, None, right_meta))
            self.list.setItemWidget(item, card)

        has_items = self.list.count() > 0
        self.list.setVisible(has_items)
        self.left_empty.setVisible(not has_items)
        self.left_footer.setVisible(has_items)
        if not has_items:
            self.empty.set_message(
                f"没有找到「{key}」" if key else "暂无匹配的配方",
                "可以更换关键词、调整状态筛选或新建配方。",
            )
        self.total.setText(f"共 {self.list.count()} 个版本")
        if has_items:
            self.list.setCurrentRow(active)
        self.list.blockSignals(False)
        self.selected(self.list.currentRow() if has_items else -1)
        self._sync_workspace_header()

    def _update_save_appearance(self):
        from utilities_qt import theme
        p = theme.palette()
        want = "primary" if self.dirty else ""
        if self.save_button.objectName() != want:
            self.save_button.setObjectName(want)
            repolish(self.save_button)
        action_icon(self.save_button, "save", "#FFFFFF" if self.dirty else p["icon"])

    def _update_subtitle(self, data, state, tested):
        if not data:
            self.subtitle.clear()
            return
        if self.dirty:
            rec = data.get("record")
            raw_src = (rec.get("source") or rec.get("file")) if isinstance(rec, dict) else ""
            src = Path(raw_src).name if raw_src else ""
            self.subtitle.setText(f"来源文件   {src}" if src else "尚未保存本次修改")
        elif state == "published":
            self.subtitle.setText("当前版本只读，可复制后修订。")
        elif state == "retired":
            self.subtitle.setText("当前版本已停用，仅保留历史追溯。")
        elif tested:
            self.subtitle.setText("已完成模拟试测与复核归档")
        else:
            self.subtitle.setText("草稿已保存，请完成模拟试测与复核归档后发布")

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
        has_data = data is not None
        self.empty.setVisible(not has_data)
        self.right_header.setVisible(has_data)
        self.right_footer.setVisible(has_data)
        self.title.setText((data["name"] or "新建配方") if data else "配方详情")
        self.title.setToolTip(self.title.text())
        self.version.setVisible(has_data)
        self.state.setVisible(has_data)
        self.save_button.setEnabled(False)
        self._update_save_appearance()
        self.copy_button.setEnabled(bool(data) and not self.dirty)
        self.compare.setEnabled(bool(data and data["version"] > 1) and not self.dirty)
        can_retire = state in ("published", "draft") and not self.dirty
        self.retire_action.setEnabled(can_retire)
        self.retire_btn.setEnabled(can_retire)
        self.retire_btn.setVisible(not self.dirty)
        self.cancel_action.setEnabled(self.dirty)
        self.cancel_btn.setVisible(self.dirty)
        self.unverified_pill.hide()
        verified = not data or "record" not in data or data.get("record_verified") is True
        self.publish_button.setEnabled(state == "draft" and tested and not self.dirty and verified)
        self.publish_button.setToolTip("" if tested else "请先完成模拟试测和复核归档")
        if not verified:
            self.publish_button.setToolTip("复制修订，核对步长、滤片与狭缝后重新试测")
        self.trial_button.setEnabled(
            state == "draft" and not self.dirty and not self.recipe.session
            and self.recipe.view.simulated and not self.recipe.station.bench
        )
        self.trial_button.setToolTip("仅模拟模式可试测")
        self.summary.clear()
        if not has_data:
            return
        self.version.setText(f"v{data['version']}")
        self.state.setText("编辑中" if self.dirty else STATUS[state])
        set_pill(self.state, "warn" if self.dirty else _STATE_PILL[state])
        self._update_subtitle(data, state, tested)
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
            self.retire_btn.setDisabled(True)
            self.retire_btn.hide()
            self.cancel_action.setEnabled(True)
            self.cancel_btn.show()
            self.compare.setDisabled(True)
            self.copy_button.setDisabled(True)
            self.state.setText("编辑中")
            set_pill(self.state, "warn")
            self.subtitle.setText("尚未保存本次修改")
            self._update_save_appearance()
        self.validate()

    def validate(self):
        from utilities_qt import theme
        p = theme.palette()
        try:
            value, scans = self.editor._read()
        except ValueError as error:
            self.unverified_pill.hide()
            self.summary.setProperty("error", True)
            self.summary.setStyleSheet(f"color:{p['danger']}; font-size:13px;")
            self.summary.setText(str(error))
            self.save_button.setEnabled(False)
            for count in self.editor.bands.counts:
                count.setText("—")
            return
        for band, count in {s["band"]: s["count"] for s in scans}.items():
            self.editor.bands.counts[band].setText(str(count))
        points = sum(scan["count"] for scan in scans)
        self.summary.setProperty("error", False)
        self.summary.setStyleSheet(f"color:{p['text2']}; font-size:13px;")
        unverified_rec = bool(value.get("record") and not value["record_verified"])
        self.unverified_pill.setVisible(self.dirty and unverified_rec)
        text = f"{len(scans):,} 条扫描   ·   {points:,} 个原始点"
        if unverified_rec and not self.dirty:
            text += "   ·   待核对，仅供模拟"
        self.summary.setText(text)
        self.save_button.setEnabled(self.dirty)
        if self.dirty:
            self.title.setText(value["name"] or "新建配方")
            current = (
                entry["recipe"]["version"] for entry in self.recipe.lib.items
                if entry["recipe"]["name"] == value["name"]
            )
            self.version.setText(f"v{max(current, default=0) + 1}")

    def editing(self, editing):
        self.dirty = editing
        for control in (self.list, self.status, self.search, self.new_button, self.import_button):
            control.setEnabled(not editing)
        self._sync_workspace_header()

    def import_record(self):
        from measurement.record_recipe import read_recipe
        path, _ = QFileDialog.getOpenFileName(
            self, "从测试记录创建配方", "", "测试记录 (*.txtc *.txt *.TXTC *.TXT)"
        )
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
        if QMessageBox.question(
            self, "取消编辑", "放弃未保存的配方修改？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        ) == QMessageBox.Yes:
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
        self.recipe.recipes.selectRow(self.index)
        try:
            self.recipe.trial()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "配方库", str(error))
            return
        self.recipe.workspace.show_page(0)
