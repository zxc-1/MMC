"""Operator verification of the stored open-loop reference after probing the station (A06–A07)."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout,
)

from utilities_qt.appearance import action_icon
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import label


def _number(value):
    text = str(value)
    return text[:-2] if text.endswith(".0") else text


class StartConfirmation(QDialog):
    """Only an explicit acknowledgement + confirmation releases the pending device connection."""

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        from utilities_qt import theme
        self.setWindowTitle("MMC · 确认三轴起点")
        self.setObjectName("startReference")
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(568)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- Header Band (A06.png) ---
        head = QFrame()
        head.setObjectName("switchHead")
        head_row = QHBoxLayout(head)
        head_row.setContentsMargins(24, 18, 24, 16)
        head_row.setSpacing(13)

        self.head_badge = QFrame()
        self.head_badge.setObjectName("dialogIconBadge")
        self.head_badge.setProperty("tone", "ok")
        self.head_badge.setFixedSize(38, 38)
        b_lay = QHBoxLayout(self.head_badge)
        b_lay.setContentsMargins(0, 0, 0, 0)
        self._badge_icon = QLabel()
        self._badge_icon.setAlignment(Qt.AlignCenter)
        b_lay.addWidget(self._badge_icon)
        head_row.addWidget(self.head_badge, 0, Qt.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(3)
        title_col.addWidget(label("确认三轴起点", "title"))
        title_col.addWidget(label("设备已连接，状态检查通过", "success"))
        head_row.addLayout(title_col, 1)
        outer.addWidget(head)

        # --- Body ---
        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 18)
        body.setSpacing(14)
        outer.addLayout(body)

        axes_row = QHBoxLayout()
        axes_row.setContentsMargins(0, 0, 0, 0)
        axes_row.setSpacing(10)
        for key, name, unit in (
            ("wave", "单色仪波长", " nm"),
            ("sample", "样品台角度", "°"),
            ("detector", "探测器角度", "°"),
        ):
            card = QFrame()
            card.setObjectName("axisCard")
            c_col = QVBoxLayout(card)
            c_col.setContentsMargins(14, 12, 14, 12)
            c_col.setSpacing(5)
            title = label(name, "axis")
            title.setWordWrap(False)
            value = apply_mono(label(_number(profile["initial"][key]) + unit, "value"))
            value.setWordWrap(False)
            c_col.addWidget(title)
            c_col.addWidget(value)
            axes_row.addWidget(card, 1)
        body.addLayout(axes_row)

        self.ack_check = QCheckBox("已确认三轴静止，现场实际位置与以上档案值一致。")
        self.ack_check.setCursor(Qt.PointingHandCursor)
        body.addWidget(self.ack_check)

        warn_box = QFrame()
        warn_box.setObjectName("warnBanner")
        warn_row = QHBoxLayout(warn_box)
        warn_row.setContentsMargins(14, 10, 14, 10)
        warn_row.setSpacing(9)
        self._warn_icon = QLabel()
        self._warn_icon.setFixedSize(18, 18)
        self._warn_icon.setAlignment(Qt.AlignCenter)
        warn_msg = label("三轴采用开环定位，软件无法读取实际位置；请核对三轴静止且与档案一致，本次确认不会移动设备。")
        warn_msg.setWordWrap(True)
        warn_row.addWidget(self._warn_icon, 0, Qt.AlignVCenter)
        warn_row.addWidget(warn_msg, 1)
        body.addWidget(warn_box)

        toggle = QHBoxLayout()
        toggle.setContentsMargins(0, 0, 0, 0)
        toggle.setSpacing(4)
        self.arrow = QLabel()
        self.arrow.setFixedSize(16, 16)
        self.arrow.setAlignment(Qt.AlignCenter)
        self.more = QPushButton("查看设备及连接详情")
        self.more.setObjectName("disclose")
        self.more.setCheckable(True)
        toggle.addWidget(self.arrow, 0, Qt.AlignVCenter)
        toggle.addWidget(self.more, 0, Qt.AlignVCenter)
        toggle.addStretch()
        body.addLayout(toggle)

        self.details = self._details(profile)
        self.details.hide()
        body.addWidget(self.details)
        self.more.toggled.connect(self._expand)

        # --- Footer ---
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        actions = QHBoxLayout(foot)
        actions.setContentsMargins(24, 14, 24, 14)
        actions.setSpacing(10)
        actions.addStretch()
        self.cancel = QPushButton("取消")
        self.cancel.setMinimumWidth(76)
        self.confirm = QPushButton("确认并启用")
        self.confirm.setObjectName("enable")
        self.confirm.setMinimumWidth(124)
        self.confirm.setEnabled(False)
        for button in (self.more, self.cancel, self.confirm):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.setCursor(Qt.PointingHandCursor)
        self.ack_check.toggled.connect(self._on_ack_toggled)
        self.cancel.clicked.connect(self.reject)
        self.confirm.clicked.connect(self.accept)
        actions.addWidget(self.cancel)
        actions.addWidget(self.confirm)
        outer.addWidget(foot)

        self._apply_theme = self._refresh_theme
        self._refresh_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.cancel.setFocus()

    def _refresh_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._badge_icon.setPixmap(theme.vector_pixmap("target", p["ok"], 19))
        self._warn_icon.setPixmap(theme.vector_pixmap("alert", p["warn"], 16))
        chev = "chevron_up" if self.more.isChecked() else "chevron_down"
        self.arrow.setPixmap(theme.vector_pixmap(chev, p["accent"], 15))
        fg = "#FFFFFF" if self.confirm.isEnabled() else p["text3"]
        action_icon(self.confirm, "check", fg, 4)

    def _on_ack_toggled(self, checked):
        from utilities_qt import theme
        p = theme.palette()
        self.confirm.setEnabled(bool(checked))
        action_icon(self.confirm, "check", "#FFFFFF" if checked else p["text3"], 4)

    @staticmethod
    def _details(profile):
        panel = QFrame()
        panel.setObjectName("details")
        grid = QGridLayout(panel)
        grid.setContentsMargins(16, 13, 16, 13)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        ports = profile["ports"]
        fields = (
            ("机台 / 校准编号", f"{profile['machine']}  /  {profile['calibration_id']}"),
            ("单色仪控制器", f"MP 789A-4   ·   {ports['main']}"),
            ("旋转控制器", f"MP 792   ·   {ports['rotation']}"),
            ("皮安计", f"KI 6485   ·   {ports['meter']}"),
            ("仪表序列号", str(profile["meter_serial"])),
        )
        for row, (name, value) in enumerate(fields):
            grid.addWidget(label(name, "note"), row, 0)
            field = apply_mono(label(value))
            field.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            field.setWordWrap(True)
            grid.addWidget(field, row, 1)
        grid.setColumnStretch(1, 1)
        return panel

    def _expand(self, expanded):
        from utilities_qt import theme
        self.details.setVisible(expanded)
        chev = "chevron_up" if expanded else "chevron_down"
        self.arrow.setPixmap(theme.vector_pixmap(chev, theme.palette()["accent"], 15))
        self.more.setText("收起设备及连接详情" if expanded else "查看设备及连接详情")
        self.adjustSize()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)
