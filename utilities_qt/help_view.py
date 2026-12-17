"""Read the documentation shipped alongside this build."""
from PyQt5.QtWidgets import QDialog, QTextBrowser, QVBoxLayout


class HelpDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self.resize(840, 620)
        self._apply_theme = lambda: self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.browser = QTextBrowser(self)
        self.browser.setOpenLinks(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(self.browser)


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
    if path.suffix == ".md":
        dialog.browser.setMarkdown(text)
    else:
        dialog.browser.setPlainText(text)
    dialog.browser.verticalScrollBar().setValue(0)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
