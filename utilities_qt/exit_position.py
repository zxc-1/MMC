"""One exit choice. Keep processing the main window heartbeat while parking."""
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout

from measurement.manual_control import position_summary
from utilities_qt.widgets import bar, label
from utilities_qt.typography import apply_mono


class ExitPosition(QDialog):
    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self.host = host
        self.jobs = host.station_controls.jobs
        self.setWindowTitle("MMC  ·  退出回位")
        self.setMinimumWidth(480)
        self._apply_theme = lambda: self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QVBoxLayout()
        body.setContentsMargins(24, 22, 24, 20)
        body.setSpacing(14)
        self.title = label("退出前将三轴回位？", "title")
        body.addWidget(self.title)
        self.detail = label(position_summary(host.station.bench, mechanical=True), "hint")
        self.detail.setWordWrap(True)
        body.addWidget(self.detail)

        card = QFrame()
        card.setObjectName("references")
        grid = QGridLayout(card)
        grid.setContentsMargins(12, 14, 12, 14)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        for i, (cap, val) in enumerate((("单色仪目标", "0 nm"), ("样品台目标", "0°"), ("探测器目标", "180°"))):
            if i:
                rule = QFrame()
                rule.setObjectName("rule")
                rule.setFixedWidth(1)
                grid.addWidget(rule, 0, i * 2 - 1, 2, 1)
            c = label(cap, "axis")
            v = apply_mono(label(val, "value"))
            c.setAlignment(Qt.AlignCenter)
            v.setAlignment(Qt.AlignCenter)
            grid.addWidget(c, 0, i * 2)
            grid.addWidget(v, 1, i * 2)
            grid.setColumnStretch(i * 2, 1)
        body.addWidget(card)
        outer.addLayout(body)

        foot = QFrame()
        foot.setObjectName("dialogFooter")
        foot_row = QHBoxLayout(foot)
        foot_row.setContentsMargins(24, 14, 24, 14)
        foot_row.setSpacing(10)
        self.skip = QPushButton("直接退出")
        self.cancel = QPushButton("取消")
        self.park = QPushButton("回位并退出")
        self.park.setObjectName("primary")
        self.skip.clicked.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
        self.park.clicked.connect(self.start)
        for button in (self.skip, self.cancel, self.park):
            button.setAutoDefault(False)
            button.setCursor(Qt.PointingHandCursor)
        self.cancel.setFocus()
        foot_row.addWidget(self.skip)
        foot_row.addStretch()
        foot_row.addWidget(self.cancel)
        foot_row.addWidget(self.park)
        outer.addWidget(foot)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.stopping = False
        self.had_run = host.recipe.session is not None
        if host.operations.motion_blocked or host.station.locked or host.runtime.motion.moving:
            self.park.setEnabled(False)
            self.title.setText("设备状态未确认，无法自动回位")

    def start(self):
        try:
            self.host.runtime.release_run()
            self.jobs.park()
        except Exception as exc:
            if self.had_run:
                try:
                    self.host.recipe.reset()
                except Exception:
                    pass
            self.host.QMessageBoxCritical("无法回位", str(exc))
            self.reject()
            return
        self.skip.hide()
        self.park.hide()
        self.title.setText("正在回位，停稳后自动退出")
        self.cancel.setText("停止回位")
        self.timer.start(25)

    def reject(self):
        if self.timer.isActive():
            self.stopping = True
            self.jobs.cancel()
            self.title.setText("正在停止，请等待设备应答")
            self.cancel.setEnabled(False)
        else:
            super().reject()

    def poll(self):
        if not self.jobs.poll(lambda event: None):
            return
        self.timer.stop()
        h = self.host
        h.station_controls.refresh_positions()
        error = self.jobs.error
        if error or self.stopping or h.station.locked or not h.station.bench or h.station.needs_park():
            if self.had_run:
                h.recipe.reset()
            else:
                h.recipe.ready()
            h.QMessageBoxWarning("已取消退出", str(error or "回位未确认，请核对机台位置。"))
            self.reject()
        else:
            self.accept()


def allow_exit(host):
    if not host.station.needs_park():
        return True
    dialog = ExitPosition(host)
    try:
        return dialog.exec() == QDialog.Accepted
    finally:
        dialog.deleteLater()
