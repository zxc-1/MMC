"""Common Qt widgets and styling for the MMC window."""
import sys
from PyQt5.QtCore import Qt, QUrl, QSize, QRect, QEvent, QObject
from PyQt5.QtGui import QColor, QDesktopServices, QPalette
from PyQt5.QtWidgets import (QApplication, QDoubleSpinBox, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QMessageBox, QStyledItemDelegate, QStyleOptionViewItem, QStyle,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from measurement.method import require

_app=None


class PositionSpinBox(QDoubleSpinBox):
    """Keep the instrument's precision while shortening the displayed fraction."""

    def setUnit(self, unit):
        from utilities_qt import theme
        if not hasattr(self, "_unit"):
            self._unit = QLabel(self)
            self._unit.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._unit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._unit.setStyleSheet(f"color:{theme.palette()['text3']}; font-size:13px; padding:0;")
        self._unit.setText(unit)
        self.setAccessibleDescription(unit)
        self._positionUnit()

    def text(self):
        text = super().text()
        return f"{text} {self._unit.text()}" if hasattr(self, "_unit") else text

    def _positionUnit(self):
        width = self._unit.sizeHint().width()
        self.lineEdit().setTextMargins(0, 0, width + 4, 0)
        self._unit.setGeometry(self.width()-width-12, 0, width, self.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_unit"):
            self._positionUnit()

    def textFromValue(self, value):
        text = super().textFromValue(value)
        whole, separator, digits = text.partition(self.locale().decimalPoint())
        if len(digits) <= 3:
            return text
        return whole + separator + digits[:3] + digits[3:].rstrip(self.locale().zeroDigit())


class ColumnLayout(QObject):
    """Scale the design's column starts with the table, reserving room for a scrollbar."""

    def __init__(self, table, starts):
        super().__init__(table)
        self.starts = starts
        header = table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setMinimumSectionSize(48)
        header.setStyleSheet("QHeaderView::section {padding:0 4px 2px 21px;}")
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.sectionCountChanged.connect(self.fit)
        table.viewport().installEventFilter(self)
        table.setProperty("aligned", True)
        table.setItemDelegate(RecordDelegate(table))
        self.fit()

    def eventFilter(self, widget, event):
        if event.type() in (QEvent.Resize, QEvent.Show):
            self.fit()
        return False

    def fit(self):
        table = self.parent()
        count = table.columnCount()
        width = table.viewport().width()
        if count != len(self.starts):
            # The UV comparison adds four fields. Preserve readable precision.
            sizes = [max(110, width // max(count, 1))] * count
        else:
            edges = [round(x * table.width() / 1064) for x in self.starts] + [width]
            sizes = [b - a for a, b in zip(edges, edges[1:])]
        for col, size in enumerate(sizes):
            table.setColumnWidth(col, max(48, size))


class RecordDelegate(QStyledItemDelegate):
    """Format numeric labels for display without changing editable or stored data."""

    def initStyleOption(self, option, index):
        from utilities_qt import theme
        p = theme.palette()
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignLeft | Qt.AlignVCenter
        if index.column() == 0:
            if option.text.isdigit():
                option.text = option.text.zfill(2)
            if option.state & QStyle.State_Selected:
                option.font.setBold(True)
                option.palette.setColor(QPalette.HighlightedText, QColor(p["accent"]))
        if index.column() == 5 and index.data(Qt.ForegroundRole):
            option.palette.setBrush(QPalette.HighlightedText, index.data(Qt.ForegroundRole))

    def paint(self, painter, option, index):
        from utilities_qt import theme
        super().paint(painter, option, index)
        if index.column() == 0 and option.state & QStyle.State_Selected:
            rect = QRect(option.rect)
            rect.setWidth(3)
            painter.fillRect(rect, QColor(theme.palette()["accent"]))


class ScanNameDelegate(RecordDelegate):
    """Decorate record names without changing their editable values."""

    def __init__(self, table):
        super().__init__(table)

    def initStyleOption(self, option, index):
        from utilities_qt.appearance import glyph
        from utilities_qt import theme
        p = theme.palette()
        super().initStyleOption(option, index)
        option.text = str(index.data())
        option.icon = glyph("record", p["accent"] if option.state & QStyle.State_Selected else p["text2"])
        option.features |= QStyleOptionViewItem.HasDecoration
        option.decorationSize = QSize(16, 16)


class PolarizationDelegate(RecordDelegate):
    """Keep the original S/P values available for sorting and filtering."""
    def paint(self, painter, option, index):
        from utilities_qt import theme
        text = index.data()
        if text not in ("S", "P"):
            return super().paint(painter, option, index)
        p = theme.palette()
        opts = QStyleOptionViewItem(option)
        self.initStyleOption(opts, index)
        opts.text = ""
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, opts, painter, option.widget)
        painter.save()
        painter.setRenderHint(painter.Antialiasing)
        badge = QRect(option.rect)
        badge.setSize(badge.size().boundedTo(QSize(24, 22)))
        badge.moveCenter(option.rect.center())
        badge.moveLeft(option.rect.left() + min(18, (option.rect.width() - badge.width()) // 2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["badge_s_bg"] if text == "S" else p["badge_p_bg"]))
        painter.drawRoundedRect(badge, 5, 5)
        painter.setPen(QColor(p["badge_s_fg"] if text == "S" else p["badge_p_fg"]))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(badge, Qt.AlignCenter, text)
        painter.restore()


class StatusDelegate(RecordDelegate):
    """Draw success only for committed, verified or valid records."""
    def __init__(self, table):
        super().__init__(table)

    def initStyleOption(self, option, index):
        from utilities_qt.appearance import glyph
        from utilities_qt import theme
        p = theme.palette()
        super().initStyleOption(option, index)
        if option.text in ("已核验", "已保存", "有效"):
            option.icon = glyph("check", p["ok"])
            color = QColor(p["ok"])
        elif option.text == "采集中":
            option.icon = glyph("pulse", p["accent"])
            color = QColor(p["accent"])
        elif option.text == "待测":
            option.icon = glyph("circle", p["text3"])
            color = QColor(p["text3"])
        elif option.text == "待确认":
            option.icon = glyph("circle", p["warn"])
            color = QColor(p["warn"])
        else:
            return
        option.decorationSize = QSize(15, 15)
        option.features |= QStyleOptionViewItem.HasDecoration
        option.palette.setColor(QPalette.Text, color)
        option.palette.setColor(QPalette.HighlightedText, color)


def app_instance():
    global _app
    if not QApplication.instance():
        _app=QApplication(sys.argv)
    return QApplication.instance()


def label(text="",kind=""):
    w=QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setText(text)
    return w


def bar(*items):
    box=QHBoxLayout()
    box.setSpacing(10)
    for i in items:
        if i is None:
            box.addStretch()
        else:
            box.addWidget(i)
    return box


def highlight_name(view, current):
    """List rows contain embedded labels, so they need the selection color too."""
    from utilities_qt import theme
    p = theme.palette()
    for i in range(view.count()):
        card = view.itemWidget(view.item(i))
        if card is not None:
            name = card.findChild(QLabel, "listName")
            if name:
                color = p["accent"] if i == current else p["text1"]
                name.setStyleSheet(f"color:{color}; font-weight:600; font-size:15px;")


def repolish(widget):
    """Force Qt to re-evaluate dynamic QSS property selectors."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_pill(widget, kind):
    """Apply a unified semantic pill role ('accent', 'ok', 'warn', 'danger', 'neutral')."""
    widget.setProperty("pill", kind)
    repolish(widget)
    return widget


def dot(color):
    indicator = label()
    indicator.setFixedSize(7, 7)
    indicator.setStyleSheet(f"border-radius:3px; background:{color};")
    return indicator


def tint_dot(indicator, color):
    indicator.setStyleSheet(f"border-radius:3px; background:{color};")


def search_icon(edit):
    from utilities_qt.appearance import glyph
    from utilities_qt import theme
    action = edit.addAction(glyph("search", theme.palette()["icon"]), edit.LeadingPosition)
    return action


def panel():
    w=QWidget()
    box=QVBoxLayout(w)
    box.setSpacing(12)
    box.setContentsMargins(12,12,12,12)
    return w,box


def table(fields,wide=0):
    t=QTableWidget(0,len(fields))
    t.setHorizontalHeaderLabels(fields)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(31)
    t.horizontalHeader().setMinimumSectionSize(58)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(wide,QHeaderView.Stretch)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    return t


def fill(t, rows):
    t.setRowCount(0)
    t.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,text in enumerate(row):
            cell=QTableWidgetItem(str(text))
            cell.setToolTip(str(text))
            cell.setTextAlignment(Qt.AlignCenter)
            t.setItem(i,j,cell)


def open_file(path):
    require(path.exists() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve()))),
            f"无法打开，请直接查看 {path}")


def ask(text, parent=None):
    return QMessageBox.question(parent,"确认操作",text,
               QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
