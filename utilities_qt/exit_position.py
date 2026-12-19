"""One exit choice. Keep processing the main window heartbeat while parking (H01–H04)."""
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from measurement.manual_control import position_summary
from utilities_qt.appearance import action_icon
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import label


class ExitPosition(QDialog):
    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        self.host = host
        self.jobs = getattr(host.station_controls, "jobs", None)
        self.setWindowTitle("MMC  ·  退出回位")
        self.setMinimumWidth(548)
        self._badge_shape = "corner_down_right"
        self._badge_tone = "warn"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- Header Band (H01–H03) ---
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
        self._badge_icon = QLabel()
        self._badge_icon.setAlignment(Qt.AlignCenter)
        hb_lay.addWidget(self._badge_icon)
        head_row.addWidget(self.head_badge, 0, Qt.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(3)
        self.title = label("退出前将三轴回位？", "title")
        self.detail = label(position_summary(host.station.bench, mechanical=True), "hint")
        self.detail.setWordWrap(True)
        title_col.addWidget(self.title)
        title_col.addWidget(self.detail)
        head_row.addLayout(title_col, 1)
        outer.addWidget(head)

        # --- Body ---
        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 18)
        body.setSpacing(14)

        self.axes_wrap = QWidget()
        axes_row = QHBoxLayout(self.axes_wrap)
        axes_row.setContentsMargins(0, 0, 0, 0)
        axes_row.setSpacing(10)
        for cap, val in (("单色仪目标", "0 nm"), ("样品台目标", "0°"), ("探测器目标", "180°")):
            card = QFrame()
            card.setObjectName("axisCard")
            c_col = QVBoxLayout(card)
            c_col.setContentsMargins(14, 12, 14, 12)
            c_col.setSpacing(5)
            c = label(cap, "axis")
            v = label(val, "value")
            c_col.addWidget(c)
            c_col.addWidget(v)
            axes_row.addWidget(card, 1)
        body.addWidget(self.axes_wrap)

        self.warn_banner = QFrame()
        self.warn_banner.setObjectName("warnBanner")
        w_row = QHBoxLayout(self.warn_banner)
        w_row.setContentsMargins(14, 10, 14, 10)
        w_row.setSpacing(9)
        self._warn_icon = QLabel()
        self._warn_icon.setFixedSize(18, 18)
        self._warn_icon.setAlignment(Qt.AlignCenter)
        warn_txt = label("回位按坐标定位，保持运动区域畅通。直接退出会保留下次启动的原参考坐标。")
        warn_txt.setWordWrap(True)
        w_row.addWidget(self._warn_icon, 0, Qt.AlignVCenter)
        w_row.addWidget(warn_txt, 1)
        body.addWidget(self.warn_banner)

        self.progress_row = QWidget()
        p_row = QHBoxLayout(self.progress_row)
        p_row.setContentsMargins(2, 4, 2, 2)
        p_row.setSpacing(9)
        self._spin_icon = QLabel()
        self._spin_icon.setFixedSize(18, 18)
        self._spin_icon.setAlignment(Qt.AlignCenter)
        p_row.addWidget(self._spin_icon, 0, Qt.AlignVCenter)
        p_row.addWidget(label("正在等待三轴停稳，确认后自动退出。"), 1)
        self.progress_row.hide()
        body.addWidget(self.progress_row)

        self.stopping_note = label("正在等待设备应答。请保持运动区域畅通，确认现场静止后核对各轴位置。")
        self.stopping_note.setWordWrap(True)
        self.stopping_note.hide()
        body.addWidget(self.stopping_note)
        outer.addLayout(body)

        # --- Footer ---
        foot = QFrame()
        foot.setObjectName("dialogFooter")
        foot_row = QHBoxLayout(foot)
        foot_row.setContentsMargins(24, 14, 24, 14)
        foot_row.setSpacing(10)
        self.skip = QPushButton("直接退出")
        self.skip.setObjectName("mutedLink")
        self.cancel = QPushButton("取消")
        self.park = QPushButton("回位并退出")
        self.park.setObjectName("primary")
        self.park.setLayoutDirection(Qt.RightToLeft)
        self.skip.clicked.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
        self.park.clicked.connect(self.start)
        for button in (self.skip, self.cancel, self.park):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.setCursor(Qt.PointingHandCursor)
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

        self._apply_theme = self._refresh_theme
        self._refresh_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.cancel.setFocus()

    def _set_badge(self, shape, tone):
        self._badge_shape = shape
        self._badge_tone = tone
        self.head_badge.setProperty("tone", "" if tone == "warn" else tone)
        self.head_badge.style().unpolish(self.head_badge)
        self.head_badge.style().polish(self.head_badge)
        self._refresh_theme()

    def _refresh_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        self.setStyleSheet(font_rule() + theme.qss_dialog())
        tone_color = p["accent"] if self._badge_tone == "accent" else p["warn"]
        self._badge_icon.setPixmap(theme.vector_pixmap(self._badge_shape, tone_color, 18))
        self._warn_icon.setPixmap(theme.vector_pixmap("alert", p["warn"], 16))
        self._spin_icon.setPixmap(theme.vector_pixmap("loader", p["accent"], 16))
        park_fg = "#FFFFFF" if self.park.isEnabled() else p["text3"]
        action_icon(self.park, "arrow_right", park_fg, 4)
        if self.stopping:
            action_icon(self.cancel, "loader", p["text3"], 4)
        elif self.timer.isActive():
            action_icon(self.cancel, "stop_square", "#FFFFFF", 4)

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
        self.warn_banner.hide()
        self.progress_row.show()
        self.title.setText("正在回位")
        self.cancel.setObjectName("dangerSolid")
        self.cancel.setText("停止回位")
        self.timer.start(25)
        self._set_badge("corner_down_right", "accent")
        self.adjustSize()

    def reject(self):
        if self.timer.isActive():
            if not self.stopping:
                self.stopping = True
                self.jobs.cancel()
                self.title.setText("正在停止回位")
                self.detail.hide()
                self.axes_wrap.hide()
                self.progress_row.hide()
                self.stopping_note.show()
                self.cancel.setObjectName("")
                self.cancel.setText("等待设备应答")
                self.cancel.setEnabled(False)
                self._set_badge("pause_circle", "warn")
                self.adjustSize()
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
