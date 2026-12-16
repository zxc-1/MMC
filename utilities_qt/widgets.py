"""Common Qt widgets and styling for the MMC window."""
import sys
from PyQt5.QtCore import Qt, QUrl, QSize, QRect
from PyQt5.QtGui import QColor, QDesktopServices, QPalette
from PyQt5.QtWidgets import (QApplication, QDoubleSpinBox, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QMessageBox, QStyledItemDelegate, QStyleOptionViewItem, QStyle,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from measurement.method import require

_app=None


class PositionSpinBox(QDoubleSpinBox):
    """Keep the instrument's precision while shortening the displayed fraction."""

    def textFromValue(self, value):
        text = super().textFromValue(value)
        whole, separator, digits = text.partition(self.locale().decimalPoint())
        if len(digits) <= 3:
            return text
        return whole + separator + digits[:3] + digits[3:].rstrip(self.locale().zeroDigit())


class PolarizationDelegate(QStyledItemDelegate):
    """Keep the original S/P values available for sorting and filtering."""
    def paint(self, painter, option, index):
        text = index.data()
        if text not in ("S", "P"):
            return super().paint(painter, option, index)
        opts = QStyleOptionViewItem(option)
        self.initStyleOption(opts, index)
        opts.text = ""
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, opts, painter, option.widget)
        painter.save()
        painter.setRenderHint(painter.Antialiasing)
        badge = QRect(option.rect)
        badge.setSize(badge.size().boundedTo(QSize(23, 23)))
        badge.moveCenter(option.rect.center())
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#edf4ff" if text == "S" else "#dbf6f1"))
        painter.drawRoundedRect(badge, 5, 5)
        painter.setPen(QColor("#2165ff" if text == "S" else "#008970"))
        painter.drawText(badge, Qt.AlignCenter, text)
        painter.restore()


class StatusDelegate(QStyledItemDelegate):
    """Draw success only for committed, verified or valid records."""
    def __init__(self, table):
        super().__init__(table)
        from utilities_qt.appearance import glyph
        self.check = glyph("check", "#008970")
        self.active = glyph("wave", "#2166ff")

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if option.text in ("已核验", "已保存", "有效"):
            option.icon = self.check
            color = QColor("#008970")
        elif option.text == "采集中":
            option.icon = self.active
            color = QColor("#2166ff")
        else:
            return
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


def ask(text):
    return QMessageBox.question(None,"确认操作",text,
               QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
