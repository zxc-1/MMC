"""Operator acknowledgement at an existing Session confirmation boundary."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout
from utilities_qt.widgets import label, bar, dot, tint_dot
from measurement.method import ROLES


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


class SwitchDialog(QDialog):
    fields = (("filter", "滤光片"), ("placement", "光路位置"), ("pol", "偏振器"))

    def __init__(self, recipe):
        super().__init__(recipe.view.parent)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self.recipe = recipe
        self.setWindowTitle("MMC  ·  光路切换确认")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(496)
        self.warn_dot = dot(theme.palette()["warn"])
        def _apply_switch_theme():
            self.setStyleSheet(font_rule() + theme.qss_dialog())
            tint_dot(self.warn_dot, theme.palette()["warn"])
        self._apply_theme = _apply_switch_theme
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.token = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header band
        head = QFrame()
        head.setObjectName("switchHead")
        head_box = QVBoxLayout(head)
        head_box.setContentsMargins(24, 18, 24, 16)
        head_box.setSpacing(6)
        self.banner = label("等待人工切换", "warning")
        title_row = bar(self.warn_dot, self.banner, None)
        title_row.setSpacing(9)
        head_box.addLayout(title_row)
        self.detail = label("", "hint")
        self.detail.setWordWrap(True)
        head_box.addWidget(self.detail)
        root.addWidget(head)

        # Body diff cards
        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 18)
        body.setSpacing(10)
        self.cells = {}
        for key, name in self.fields:
            card = QFrame()
            card.setObjectName("diffCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 11, 14, 11)
            row.setSpacing(10)
            caption = label(name, "hint")
            caption.setFixedWidth(68)
            prior = label("", "priorValue")
            arrow = label("→", "arrowGlyph")
            target = label("", "action")
            target.setWordWrap(True)
            target.setTextFormat(Qt.PlainText)
            row.addWidget(caption)
            row.addStretch()
            row.addWidget(prior)
            row.addWidget(arrow)
            row.addWidget(target)
            self.cells[key] = (caption, card, (prior, arrow), target)
            body.addWidget(card)

        self.positions = label("", "hint")
        self.positions.setWordWrap(True)
        body.addWidget(self.positions)
        guard_note = label("请核对现场光学部件已到位；为防止误触，已禁用回车键确认。", "note")
        guard_note.setWordWrap(True)
        body.addSpacing(2)
        body.addWidget(guard_note)
        root.addLayout(body)

        # Anchored footer dock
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
        title = {"filter": "更换滤光片", "pol": "调整偏振器",
                 "placement": {"Z": "切换到直通光", "F": "放入样品", "B": "核对样品位置"}[row["role"]]}
        self.banner.setText(title[self.changed[0]] if single else
                            f"请确认以下 {len(self.changed)} 项" if self.changed else "核对下一条扫描")
        mode = {"sim": "模拟", "serial": "实机", "file": "文件"}[s.source]
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setText(f"{mode}  ·  第 {s.run['cursor']+1} / {len(s.run['plan'])} 条  ·  "
                            f"{ROLES[s.row['role']]}  ·  {row['angle']:g}°  ·  {row['start']:g}–{row['stop']:g} nm")
        for key, _ in self.fields:
            caption, card, (prior, arrow), target = self.cells[key]
            visible = key in self.changed
            card.setVisible(visible)
            caption.setVisible(visible)
            target.setVisible(visible)
            old_text = _format_value(key, s.before)
            new_text = _format_value(key, row)
            show_diff = bool(old_text and old_text != new_text)
            prior.setText(old_text)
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
