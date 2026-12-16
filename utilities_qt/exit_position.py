"""One exit choice. Keep processing the main window heartbeat while parking."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QDialog, QPushButton, QVBoxLayout

from measurement.manual_control import position_summary
from utilities_qt.widgets import bar, label


class ExitPosition(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.jobs = host.station_controls.jobs
        self.setWindowTitle("退出 MMC")
        self.setMinimumWidth(455)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        self.title = label("退出前将三轴回位？", "heading")
        layout.addWidget(self.title)
        self.detail = label(position_summary(host.station.bench, mechanical=True), "hint")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        layout.addWidget(label("目标    0 nm     /     样品 0°     /     探测器 180°"))
        self.skip = QPushButton("直接退出")
        self.cancel = QPushButton("取消")
        self.park = QPushButton("回位并退出")
        self.park.setObjectName("primary")
        self.skip.clicked.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
        self.park.clicked.connect(self.start)
        for button in (self.skip, self.cancel, self.park):
            button.setAutoDefault(False)
        self.cancel.setFocus()
        layout.addLayout(bar(self.skip, None, self.cancel, self.park))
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
