"""Operator acknowledgement at an existing Session confirmation boundary (B12–B13, B16, B20)."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from measurement.method import ROLES
from utilities_qt.appearance import action_icon
from utilities_qt.typography import font_rule
from utilities_qt.widgets import label


def _format_value(key, data):
    if not data or key not in data:
        return ""
    value = data[key]
    if key == "placement":
        role = data.get("role")
        return (ROLES[role] + " · " + str(value)) if role in ROLES else str(value)
    if key == "pol":
        text = str(value) + " 偏振"
        if "polarizer" in data:
            text += f"  {data['polarizer']:g}°"
        return text
    return str(value)


def _guide_text(key, row):
    if key == "filter":
        return f"适用范围 {row['start']:g} – {row['stop']:g} nm"
    if key == "placement":
        role = row.get("role", "F")
        if role == "Z":
            return "入射光 · 光路内不放样品"
        if role == "B":
            return "背景光 · 核对挡光或暗背景光路"
        return f"测试角度 {row['angle']:g}°   ·   {row['pol']} 偏振"
    return "核对偏振方向"


def _caption_text(key, row):
    if key == "filter":
        return "更换滤光片"
    if key == "placement":
        return {"Z": "切换到直通光", "F": "切换光路位置", "B": "核对样品位置"}.get(row.get("role"), "切换光路位置")
    return "调整偏振器"


class SwitchDialog(QDialog):
    fields = (("filter", "滤光片"), ("placement", "光路位置"), ("pol", "偏振器"))
    _row_icons = {"filter": "layers", "placement": "sliders", "pol": "waves"}

    def __init__(self, recipe):
        super().__init__(recipe.view.parent)
        from utilities_qt import theme
        self.recipe = recipe
        self.setWindowTitle("MMC  ·  光路切换确认")
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(544)
        self.token = None
        self._head_shape = "shuffle"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Header Band (B12.png / B13.png) ---
        head = QFrame()
        head.setObjectName("switchHead")
        head_row = QHBoxLayout(head)
        head_row.setContentsMargins(24, 18, 24, 16)
        head_row.setSpacing(13)

        self.head_badge = QFrame()
        self.head_badge.setObjectName("dialogIconBadge")
        self.head_badge.setFixedSize(38, 38)
        hb_lay = QHBoxLayout(self.head_badge)
        hb_lay.setContentsMargins(0, 0, 0, 0)
        self._head_icon = QLabel()
        self._head_icon.setAlignment(Qt.AlignCenter)
        hb_lay.addWidget(self._head_icon)
        head_row.addWidget(self.head_badge, 0, Qt.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        self.banner = label("等待人工切换", "warning")
        self.detail = label("", "hint")
        self.detail.setWordWrap(True)
        title_col.addWidget(self.banner)
        title_col.addWidget(self.detail)
        head_row.addLayout(title_col, 1)
        root.addWidget(head)

        # --- Body Diff Rows ---
        body = QVBoxLayout()
        body.setContentsMargins(24, 8, 24, 18)
        body.setSpacing(12)

        rows_wrap = QVBoxLayout()
        rows_wrap.setContentsMargins(0, 0, 0, 0)
        rows_wrap.setSpacing(0)
        self.cells = {}
        self._guides = {}
        self._row_icon_labels = {}
        for key, name in self.fields:
            card = QFrame()
            card.setObjectName("diffCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(2, 13, 2, 13)
            row.setSpacing(12)

            badge = QFrame()
            badge.setObjectName("dialogIconBadge")
            badge.setProperty("tone", "accent")
            badge.setFixedSize(36, 36)
            bl = QHBoxLayout(badge)
            bl.setContentsMargins(0, 0, 0, 0)
            ic_lbl = QLabel()
            ic_lbl.setAlignment(Qt.AlignCenter)
            bl.addWidget(ic_lbl)
            self._row_icon_labels[key] = ic_lbl
            row.addWidget(badge, 0, Qt.AlignVCenter)

            mid_col = QVBoxLayout()
            mid_col.setContentsMargins(0, 0, 0, 0)
            mid_col.setSpacing(2)
            caption = label(name, "hint")
            guide = label("", "heading")
            guide.setStyleSheet("font-size:14px; font-weight:500;")
            diff_line = QHBoxLayout()
            diff_line.setContentsMargins(0, 0, 0, 0)
            diff_line.setSpacing(6)
            prior = label("", "priorValue")
            arrow = label("→", "arrowGlyph")
            diff_line.addWidget(guide)
            diff_line.addWidget(prior)
            diff_line.addWidget(arrow)
            diff_line.addStretch()
            mid_col.addWidget(caption)
            mid_col.addLayout(diff_line)
            row.addLayout(mid_col, 1)

            target = label("", "action")
            target.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            target.setWordWrap(False)
            target.setTextFormat(Qt.PlainText)
            row.addWidget(target, 0, Qt.AlignVCenter)

            self.cells[key] = (caption, card, (prior, arrow), target)
            self._guides[key] = guide
            rows_wrap.addWidget(card)
        body.addLayout(rows_wrap)

        self.positions = label("", "hint")
        self.positions.setWordWrap(True)
        body.addWidget(self.positions)

        warn_box = QFrame()
        warn_box.setObjectName("warnBanner")
        warn_row = QHBoxLayout(warn_box)
        warn_row.setContentsMargins(14, 10, 14, 10)
        warn_row.setSpacing(9)
        self._warn_icon = QLabel()
        self._warn_icon.setFixedSize(18, 18)
        self._warn_icon.setAlignment(Qt.AlignCenter)
        guard_note = label("现场核对完成后请用鼠标确认。回车键已禁用。")
        guard_note.setWordWrap(True)
        warn_row.addWidget(self._warn_icon, 0, Qt.AlignVCenter)
        warn_row.addWidget(guard_note, 1)
        body.addWidget(warn_box)
        root.addLayout(body)

        # --- Anchored Footer Dock ---
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        foot_row = QHBoxLayout(foot)
        foot_row.setContentsMargins(24, 14, 24, 14)
        foot_row.setSpacing(10)
        self.stop = QPushButton("停止测量")
        self.stop.setObjectName("cancelRun")
        self.stop.clicked.connect(recipe.view.stop_measurement)
        self.later = QPushButton("稍后核对")
        self.later.clicked.connect(self.reject)
        self.confirm = QPushButton("已完成，继续")
        self.confirm.setObjectName("primary")
        self.confirm.clicked.connect(self.acknowledge)
        for b in (self.stop, self.later, self.confirm):
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setCursor(Qt.PointingHandCursor)
        foot_row.addWidget(self.stop)
        foot_row.addStretch()
        foot_row.addWidget(self.later)
        foot_row.addWidget(self.confirm)
        root.addWidget(foot)

        self._apply_theme = self._refresh_theme
        self._refresh_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))

    def _refresh_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._head_icon.setPixmap(theme.vector_pixmap(self._head_shape, p["warn"], 18))
        for key, ic_lbl in self._row_icon_labels.items():
            shape = self._row_icons[key]
            if shape == "layers":
                from utilities_qt.appearance import glyph
                ic_lbl.setPixmap(glyph("layers", p["accent"]).pixmap(17, 17))
            else:
                ic_lbl.setPixmap(theme.vector_pixmap(shape, p["accent"], 17))
        self._warn_icon.setPixmap(theme.vector_pixmap("alert", p["warn"], 16))
        action_icon(self.stop, "stop_outline", p["danger"], 4)
        action_icon(self.confirm, "check", "#FFFFFF", 4)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
        else:
            super().keyPressEvent(event)

    def current_token(self):
        s = self.recipe.session
        if s and s.state == "confirm":
            return s.run["id"], s.run["cursor"], len(s.run["events"])

    def sync(self, reopen=False):
        from utilities_qt import theme
        token = self.current_token()
        if not token:
            self.hide()
            self.token = None
            return
        if self.token == token and not reopen:
            return
        self.token = token
        s = self.recipe.session
        row = s.manual_target
        self.changed = [k for k, _ in self.fields if s.before.get(k) != row[k]]
        if "placement" not in self.changed and s.before.get("role") != row["role"]:
            self.changed.append("placement")
        single = len(self.changed) == 1
        title = {
            "filter": "更换滤光片",
            "pol": "调整偏振器",
            "placement": {"Z": "切换到直通光", "F": "放入样品", "B": "核对样品位置"}[row["role"]],
        }
        self.banner.setText(
            title[self.changed[0]] if single else
            "等待人工切换" if self.changed else "核对下一条扫描"
        )
        if single and self.changed[0] == "placement" and row["role"] == "F":
            self._head_shape = "box"
        elif single and self.changed[0] == "pol":
            self._head_shape = "waves"
        else:
            self._head_shape = "shuffle"
        self._head_icon.setPixmap(theme.vector_pixmap(self._head_shape, theme.palette()["warn"], 18))

        mode = {"sim": "模拟模式", "serial": "仪器模式", "file": "文件模式"}[s.source]
        sample = s.run.get("sample") or ""
        parts = [mode]
        if sample:
            parts.append(sample)
        parts.extend([
            f"第 {s.run['cursor']+1:02d} 条，共 {len(s.run['plan'])} 条",
            ROLES[s.row["role"]],
            f"{row['start']:g} – {row['stop']:g} nm",
        ])
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setText("  /  ".join(parts))

        for key, _ in self.fields:
            caption, card, (prior, arrow), target = self.cells[key]
            visible = key in self.changed
            card.setVisible(visible)
            caption.setText(_caption_text(key, row))
            caption.setVisible(visible)
            target.setVisible(visible)
            self._guides[key].setText(_guide_text(key, row))
            old_text = _format_value(key, s.before)
            new_text = _format_value(key, row)
            show_diff = bool(old_text and old_text != new_text)
            prior.setText(f"({old_text}" if show_diff else "")
            arrow.setText("→)" if show_diff else "")
            prior.setVisible(show_diff)
            arrow.setVisible(show_diff)
            target.setText(new_text)

        self.positions.setText(f"当前样品：{s.run['sample']}")
        self.positions.setTextFormat(Qt.PlainText)
        self.positions.setVisible(not self.changed)
        self.later.setFocus()
        self.adjustSize()
        self.show()

    def acknowledge(self):
        if not self.isVisible() or not self.token or self.token != self.current_token():
            return
        self.hide()
        self.recipe.guard(self.recipe.proceed)
