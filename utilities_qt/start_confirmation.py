"""Operator verification of the stored open-loop reference after probing the station."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout,
                             QPushButton, QVBoxLayout)

from utilities_qt.widgets import label
from utilities_qt.typography import apply_mono


def _number(value):
    text = str(value)
    return text[:-2] if text.endswith(".0") else text


class StartConfirmation(QDialog):
    """Only an explicit confirmation releases the pending device connection."""
    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MMC · 确认三轴起点")
        self.setObjectName("startReference")
        self.setWindowModality(Qt.WindowModal)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self._apply_theme = lambda: self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.setMinimumWidth(560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(26, 22, 26, 20)
        body.setSpacing(0)
        outer.addLayout(body)
        body.addWidget(label("确认三轴起点", "title"))
        body.addSpacing(9)
        status = QHBoxLayout()
        status.setSpacing(8)
        dot = label("", "dot")
        dot.setFixedSize(8, 8)
        status.addWidget(dot)
        status.addWidget(label("设备已连接，状态检查通过", "success"))
        status.addStretch()
        body.addLayout(status)
        body.addSpacing(21)

        panel = QFrame()
        panel.setObjectName("references")
        axes = QGridLayout(panel)
        axes.setContentsMargins(12, 17, 12, 17)
        axes.setHorizontalSpacing(9)
        axes.setVerticalSpacing(7)
        for i, (key, name, unit) in enumerate((("wave", "单色仪波长", " nm"),
                                               ("sample", "样品台角度", "°"),
                                               ("detector", "探测器角度", "°"))):
            if i:
                line = QFrame()
                line.setObjectName("rule")
                line.setFixedWidth(1)
                axes.addWidget(line, 0, i*2-1, 2, 1)
            title = label(name, "axis")
            value = apply_mono(label(_number(profile["initial"][key]) + unit, "value"))
            for row, field in enumerate((title, value)):
                field.setAlignment(Qt.AlignCenter)
                field.setWordWrap(False)
                axes.addWidget(field, row, i*2)
            axes.setColumnStretch(i*2, 1)
        body.addWidget(panel)
        body.addSpacing(18)
        body.addWidget(label("请确认三轴已静止，实际位置与上方档案值一致。"))
        body.addSpacing(6)
        body.addWidget(label("三轴采用开环定位，软件无法读取实际位置。", "note"))
        body.addSpacing(9)

        toggle = QHBoxLayout()
        toggle.setSpacing(5)
        self.arrow = label("›")
        self.arrow.setFixedWidth(12)
        self.arrow.setAlignment(Qt.AlignCenter)
        self.more = QPushButton("查看设备及连接详情")
        self.more.setObjectName("disclose")
        self.more.setCheckable(True)
        toggle.addWidget(self.arrow)
        toggle.addWidget(self.more)
        toggle.addStretch()
        body.addLayout(toggle)
        self.details = self._details(profile)
        self.details.hide()
        body.addWidget(self.details)
        self.more.toggled.connect(self._expand)
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        actions = QHBoxLayout(foot)
        actions.setContentsMargins(26, 14, 26, 14)
        actions.setSpacing(10)
        actions.addStretch()
        self.cancel = QPushButton("取消")
        self.cancel.setMinimumWidth(72)
        self.confirm = QPushButton("确认并启用")
        self.confirm.setObjectName("enable")
        self.confirm.setMinimumWidth(104)
        for button in (self.more, self.cancel, self.confirm):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.setCursor(Qt.PointingHandCursor)
        self.cancel.clicked.connect(self.reject)
        self.confirm.clicked.connect(self.accept)
        actions.addWidget(self.cancel)
        actions.addWidget(self.confirm)
        outer.addWidget(foot)
        self.cancel.setFocus()

    @staticmethod
    def _details(profile):
        panel = QFrame()
        panel.setObjectName("details")
        grid = QGridLayout(panel)
        grid.setContentsMargins(16, 13, 16, 13)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(7)
        ports = profile["ports"]
        fields = (("机台", profile["machine"]), ("校准编号", profile["calibration_id"]),
                  ("单色仪", "MP 789A-4   ·   " + ports["main"]),
                  ("旋转控制器", "MP 792   ·   " + ports["rotation"]),
                  ("皮安计", "KI 6485   ·   " + ports["meter"]),
                  ("皮安计序列号", profile["meter_serial"]))
        for row, (name, value) in enumerate(fields):
            grid.addWidget(label(name, "note"), row, 0)
            field = label(value)
            field.setWordWrap(True)
            grid.addWidget(field, row, 1)
        grid.setColumnStretch(1, 1)
        return panel

    def _expand(self, expanded):
        self.details.setVisible(expanded)
        self.arrow.setText("⌄" if expanded else "›")
        self.more.setText("收起设备及连接详情" if expanded else "查看设备及连接详情")
        self.adjustSize()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)
