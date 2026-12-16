"""Operator acknowledgement at an existing Session confirmation boundary."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QGridLayout, QPushButton, QVBoxLayout
from utilities_qt.widgets import label, bar
from measurement.method import ROLES


class SwitchDialog(QDialog):
    fields = (("filter", "滤光片"), ("placement", "光路位置"), ("pol", "偏振器"))

    def __init__(self, recipe):
        super().__init__(recipe.view.parent)
        self.recipe = recipe
        self.setWindowTitle("MMC   /   暂停采集")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(440)
        self.setStyleSheet("""
            QDialog {background:white;}
            QLabel#warning {font-size:20px; font-weight:600; color:#933c05;
                background:#fff1d7; border-left:4px solid #ed9506; padding:15px;}
            QLabel#action {font-size:18px; font-weight:600; color:#143251; padding:4px;}
            QPushButton {min-height:30px;}
            QPushButton#cancelRun {color:#bf263c; border:1px solid #f1b4bf;}
        """)
        self.token = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24,24,24,22)
        layout.setSpacing(12)
        self.banner = label("等待人工切换", "warning")
        self.detail = label()
        self.detail.setWordWrap(True)
        layout.addWidget(self.banner)
        layout.addWidget(self.detail)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        self.cells = {}
        for index, (key, name) in enumerate(self.fields):
            caption, target = label(name, "hint"), label("", "action")
            target.setWordWrap(True)
            target.setTextFormat(Qt.PlainText)
            self.cells[key] = (caption, None, None, target)
            grid.addWidget(caption, index, 0)
            grid.addWidget(target, index, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        self.positions = label("", "hint")
        self.positions.setWordWrap(True)
        layout.addWidget(self.positions)
        self.stop = QPushButton("停止测量")
        self.stop.setObjectName("cancelRun")
        self.stop.clicked.connect(recipe.view.stop_measurement)
        self.later = QPushButton("稍后核对")
        self.later.clicked.connect(self.reject)
        self.confirm = QPushButton("已完成，继续")
        self.confirm.setObjectName("primary")
        self.confirm.clicked.connect(self.acknowledge)
        for b in (self.stop,self.later,self.confirm):
            b.setAutoDefault(False)
            b.setDefault(False)
        layout.addLayout(bar(self.stop, None, self.later, self.confirm))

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
        self.detail.setText(f"{mode}　{s.run['cursor']+1}/{len(s.run['plan'])}　"
                            f"{ROLES[s.row['role']]}　{row['angle']:g}°　{row['start']:g}–{row['stop']:g} nm")
        for key, _ in self.fields:
            caption, _, _, target = self.cells[key]
            caption.setVisible(key in self.changed and not single)
            target.setVisible(key in self.changed)
            value = row[key]
            if key == "placement":
                value = ROLES[row["role"]] + " · " + value
            elif key == "pol":
                value += " 偏振"
                if "polarizer" in row:
                    value += f"　{row['polarizer']:g}°"
            target.setText(str(value))
        self.positions.setText(s.run["sample"])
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
