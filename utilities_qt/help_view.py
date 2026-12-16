"""Read the documentation shipped alongside this build."""
from PyQt5.QtWidgets import QDialog, QTextBrowser, QVBoxLayout


class HelpDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.resize(820, 600)
        self.browser = QTextBrowser(self)
        self.browser.setOpenLinks(False)
        QVBoxLayout(self).addWidget(self.browser)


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
