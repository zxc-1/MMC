"""Read the documentation shipped alongside this build (G16–G17)."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from utilities_qt.typography import font_rule
from utilities_qt.widgets import label


class HelpDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        self.setMinimumSize(820, 580)
        self.resize(840, 610)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QFrame()
        head.setObjectName("switchHead")
        h_row = QHBoxLayout(head)
        h_row.setContentsMargins(24, 18, 24, 16)
        h_row.setSpacing(13)
        badge = QFrame()
        badge.setObjectName("dialogIconBadge")
        badge.setProperty("tone", "accent")
        badge.setFixedSize(38, 38)
        bl = QHBoxLayout(badge)
        bl.setContentsMargins(0, 0, 0, 0)
        self._head_icon = QLabel()
        self._head_icon.setAlignment(Qt.AlignCenter)
        bl.addWidget(self._head_icon)
        h_row.addWidget(badge, 0, Qt.AlignVCenter)
        self.header_title = label("本版使用说明", "title")
        h_row.addWidget(self.header_title, 1, Qt.AlignVCenter)
        lay.addWidget(head)

        body = QVBoxLayout()
        body.setContentsMargins(24, 16, 24, 16)
        self.browser = QTextBrowser(self)
        self.browser.setOpenLinks(False)
        body.addWidget(self.browser, 1)
        lay.addLayout(body, 1)

        foot = QFrame()
        foot.setObjectName("dialogFooter")
        f_row = QHBoxLayout(foot)
        f_row.setContentsMargins(24, 14, 24, 14)
        f_row.addStretch()
        self.close_button = QPushButton("关闭", self)
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.clicked.connect(self.close)
        f_row.addWidget(self.close_button)
        lay.addWidget(foot)

        def _apply():
            p = theme.palette()
            self.setStyleSheet(
                font_rule() + theme.qss_dialog()
                + f" QTextBrowser {{ background:{p['surface']}; border:0; padding:6px 4px; font-size:14px; }}"
            )
            self._head_icon.setPixmap(theme.vector_pixmap("book", p["accent"], 18))

        self._apply_theme = _apply
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))


def show_document(host, path, title):
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        host.QMessageBoxWarning(title, str(error))
        return
    if not hasattr(host, "help_dialog"):
        host.help_dialog = HelpDialog(host)
    dialog = host.help_dialog
    dialog.setWindowTitle(title)
    dialog.header_title.setText(title.split("·")[-1].strip() if "·" in title else title)
    if path.suffix == ".md":
        dialog.browser.setMarkdown(text)
    else:
        dialog.browser.setPlainText(text)
    dialog.browser.verticalScrollBar().setValue(0)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
