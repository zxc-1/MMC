"""Common Qt widgets and styling for the MMC window."""
import sys
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from measurement.method import require

_app=None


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
