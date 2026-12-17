"""Unified V3 design tokens, dynamic icon assets, and QSS templates (Darkroom Obsidian & Swiss Daylight)."""
from pathlib import Path
import tempfile

from PyQt5.QtCore import Qt, QPointF
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap

DARK = {
    "name": "dark",
    "rail": "#080b11",
    "rail_border": "#171f2e",
    "rail_icon": "#6e82a0",
    "rail_icon_hover": "#e2ecf8",
    "rail_active_bg": "#112136",
    "rail_active_fg": "#38bdf8",
    "canvas": "#0d1118",
    "surface": "#121722",
    "elevated": "#171e2d",
    "hover": "#1d2638",
    "selected": "#14263b",
    "border": "#212b3e",
    "border_strong": "#33425c",
    "text1": "#edf2f9",
    "text2": "#94a5be",
    "text3": "#62748f",
    "accent": "#38bdf8",
    "accent_solid": "#1d62ed",
    "accent_solid_hover": "#2d72f7",
    "accent_soft": "#12273e",
    "accent_border": "#1f4d78",
    "ok": "#10b981",
    "ok_soft": "#0e2b23",
    "warn": "#f59e0b",
    "warn_soft": "#2c2010",
    "danger": "#f43f5e",
    "danger_soft": "#2f141d",
    "danger_border": "#712336",
    "stop_bg": "#dc2626",
    "stop_hover": "#ef4444",
    "plot_bg": "#0e131d",
    "plot_grid": "#1b2434",
    "plot_grid_x": "#171f2f",
    "plot_axis": "#7d90aa",
    "plot_spine": "#2d3a52",
    "plot_tip_bg": "#090e17",
    "plot_tip_ec": "#2b3e59",
    "plot_tip_cap": "#94a9c6",
    "plot_tip_val": "#f3f7fc",
    "plot_curve": "#38bdf8",
    "plot_refl": "#34d399",
    "plot_colors": ("#38bdf8", "#fbbf24", "#a78bfa", "#34d399", "#f472b6"),
    "icon": "#93a5bf",
    "icon_strong": "#dce7f7",
    "badge_s_bg": "#12273e",
    "badge_s_fg": "#38bdf8",
    "badge_p_bg": "#0e2b23",
    "badge_p_fg": "#34d399",
}

LIGHT = {
    "name": "light",
    "rail": "#0f1726",
    "rail_border": "#1e293b",
    "rail_icon": "#7b8da8",
    "rail_icon_hover": "#eef4fc",
    "rail_active_bg": "#1a2a44",
    "rail_active_fg": "#38bdf8",
    "canvas": "#f1f4f8",
    "surface": "#ffffff",
    "elevated": "#f7f9fc",
    "hover": "#eef3f9",
    "selected": "#ecf3ff",
    "border": "#dfe6f0",
    "border_strong": "#c4d0e0",
    "text1": "#0f172a",
    "text2": "#475569",
    "text3": "#7b8da6",
    "accent": "#1d62ed",
    "accent_solid": "#1d62ed",
    "accent_solid_hover": "#154ec4",
    "accent_soft": "#eaf1ff",
    "accent_border": "#bed4fe",
    "ok": "#059669",
    "ok_soft": "#e8f8f2",
    "warn": "#c26d09",
    "warn_soft": "#fef4e2",
    "danger": "#dc2626",
    "danger_soft": "#fef0f2",
    "danger_border": "#fbc8cf",
    "stop_bg": "#dc2626",
    "stop_hover": "#b91c1c",
    "plot_bg": "#ffffff",
    "plot_grid": "#edf1f7",
    "plot_grid_x": "#e6ecf5",
    "plot_axis": "#556882",
    "plot_spine": "#c5d2e3",
    "plot_tip_bg": "#111c2d",
    "plot_tip_ec": "#253854",
    "plot_tip_cap": "#b6c7df",
    "plot_tip_val": "#ffffff",
    "plot_curve": "#2166ff",
    "plot_refl": "#008a89",
    "plot_colors": ("#2166ff", "#d97706", "#7c3aed", "#059669", "#db2777"),
    "icon": "#4c627e",
    "icon_strong": "#1e293b",
    "badge_s_bg": "#eaf1ff",
    "badge_s_fg": "#1d62ed",
    "badge_p_bg": "#e8f8f2",
    "badge_p_fg": "#059669",
}

_dark = False
_subscribers = []
_asset_cache = {}


def is_dark():
    return _dark


def palette():
    return DARK if _dark else LIGHT


def subscribe(callback):
    if callback not in _subscribers:
        _subscribers.append(callback)


def unsubscribe(callback):
    if callback in _subscribers:
        _subscribers.remove(callback)


def set_theme(dark):
    global _dark
    if bool(dark) == _dark:
        return
    _dark = bool(dark)
    for cb in list(_subscribers):
        try:
            cb()
        except RuntimeError:
            unsubscribe(cb)


def toggle_theme():
    set_theme(not _dark)
    return _dark


def _assets():
    """Generate razor-sharp 2x theme-matched UI indicator PNGs for QSS subcontrols."""
    p = palette()
    key = p["name"]
    if key in _asset_cache:
        return _asset_cache[key]
    folder = Path(tempfile.gettempdir()) / "mmc_ui_assets_v3" / key
    folder.mkdir(parents=True, exist_ok=True)

    def save_chevron(name, up=False):
        path = folder / name
        pix = QPixmap(24, 24)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(p["icon"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        if up:
            painter.drawPolyline(QPointF(6.5, 14.5), QPointF(12.0, 9.0), QPointF(17.5, 14.5))
        else:
            painter.drawPolyline(QPointF(6.5, 9.5), QPointF(12.0, 15.0), QPointF(17.5, 9.5))
        painter.end()
        pix.save(str(path), "PNG")
        return path.as_posix()

    def save_checkbox(name, checked=False):
        path = folder / name
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        if checked:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p["accent_solid"]))
            painter.drawRoundedRect(2, 2, 28, 28, 7, 7)
            pen = QPen(QColor("#ffffff"), 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPointF(8.5, 16.5), QPointF(13.8, 21.8), QPointF(23.5, 10.5))
        else:
            painter.setBrush(QColor(p["surface"]))
            painter.setPen(QPen(QColor(p["border_strong"]), 2.2))
            painter.drawRoundedRect(3, 3, 26, 26, 6, 6)
        painter.end()
        pix.save(str(path), "PNG")
        return path.as_posix()

    assets = {
        "chev_down": save_chevron("chev_down.png", up=False),
        "chev_up": save_chevron("chev_up.png", up=True),
        "chk_on": save_checkbox("chk_on.png", checked=True),
        "chk_off": save_checkbox("chk_off.png", checked=False),
    }
    _asset_cache[key] = assets
    return assets


def qss_main():
    d = dict(palette(), **_assets())
    return """
QMainWindow, QWidget#centralwidget { background:%(canvas)s; }
QWidget { color:%(text1)s; font-size:14px; font-weight:450; }
QLabel { background:transparent; border:none; }

/* Activity Rail */
QFrame#rail { background:%(rail)s; border:0; border-right:1px solid %(rail_border)s; }
QFrame#rail QFrame#railDivider { background:%(rail_border)s; border:0; }

/* Integrated Top Titlebar */
QFrame#top { background:%(surface)s; border:0; border-bottom:1px solid %(border)s; }
QLabel#pageTitle { color:%(text1)s; font-size:15px; font-weight:600; }
QLabel#pageSlash { color:%(text3)s; font-size:13.5px; }
QLabel#pageContext { color:%(text2)s; font-size:13px; }
QFrame#connection {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:15px;
}
QLabel#modeName { color:%(text2)s; font-size:12.5px; font-weight:500; }
QPushButton#themeToggle {
    background:%(elevated)s; border:1px solid %(border)s; color:%(text2)s;
    border-radius:7px; padding:0 12px; min-height:30px; font-size:12.5px; font-weight:500;
}
QPushButton#themeToggle:hover { border-color:%(border_strong)s; color:%(text1)s; background:%(hover)s; }
QPushButton#quickStop {
    background:%(stop_bg)s; border:1px solid %(stop_bg)s; color:#ffffff;
    border-radius:7px; padding:0 14px; min-height:30px; font-size:12.5px; font-weight:600;
}
QPushButton#quickStop:hover { background:%(stop_hover)s; border-color:%(stop_hover)s; }
QPushButton#quickStop:disabled { background:%(elevated)s; color:%(text3)s; border-color:%(border)s; }

/* Panels & Surfaces */
QFrame#panel, QFrame#frame_9, QFrame#frame_10, QFrame#frame_2 {
    background:%(surface)s; border:1px solid %(border)s; border-radius:10px;
}
QFrame#summaryCard {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:8px;
}
QFrame#calCard {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:8px;
}
QFrame#planBar {
    background:%(surface)s; border:0; border-bottom:1px solid %(border)s;
    border-top-left-radius:10px; border-top-right-radius:10px;
}
QFrame#runBar {
    background:%(surface)s; border:0; border-bottom:1px solid %(border)s;
    border-top-left-radius:10px; border-top-right-radius:10px;
}
QFrame#frame_11, QFrame#frame_12, QFrame#table_frame { border:none; background:transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background:%(surface)s; border:0; }

/* Segmented Mode Switch */
QFrame#modeStrip { background:%(canvas)s; border:1px solid %(border)s; border-radius:8px; }
QFrame#modeStrip QPushButton {
    color:%(text2)s; background:transparent; border:1px solid transparent; border-radius:6px;
    font-weight:500; font-size:13.5px; min-height:30px; padding:0 8px;
}
QFrame#modeStrip QPushButton:hover:!checked { color:%(text1)s; }
QFrame#modeStrip QPushButton:checked {
    color:%(text1)s; background:%(elevated)s; border:1px solid %(border_strong)s; font-weight:600;
}

/* Buttons */
QPushButton {
    background:%(elevated)s; border:1px solid %(border)s; color:%(text1)s;
    font-size:13.5px; padding:5px 12px; border-radius:7px; min-height:28px; font-weight:500;
}
QPushButton:hover { background:%(hover)s; border-color:%(border_strong)s; }
QPushButton:pressed { background:%(selected)s; }
QPushButton#primary, QPushButton#begin_scan_button, QPushButton#begin_scan_button_3,
QPushButton#begin_scan_button_4, QPushButton#acc_button {
    background:%(accent_solid)s; color:#ffffff; border:1px solid %(accent_solid)s; font-weight:600;
}
QPushButton#primary:hover, QPushButton#begin_scan_button:hover,
QPushButton#begin_scan_button_3:hover, QPushButton#begin_scan_button_4:hover,
QPushButton#acc_button:hover {
    background:%(accent_solid_hover)s; border-color:%(accent_solid_hover)s;
}
QPushButton#softPrimary {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s; font-weight:600;
}
QPushButton#softPrimary:hover { background:%(selected)s; border-color:%(accent)s; }
QPushButton#master_stop_button {
    background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s; font-weight:600;
}
QPushButton#master_stop_button:hover { background:%(stop_bg)s; color:#ffffff; border-color:%(stop_bg)s; }
QPushButton#link {
    background:transparent; color:%(accent)s; border:none; padding:2px 6px; min-height:22px;
}
QPushButton#link:hover { background:%(accent_soft)s; border-radius:5px; }
QPushButton#delete_data_button { color:%(danger)s; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#softPrimary:disabled,
QPushButton#begin_scan_button:disabled, QPushButton#master_stop_button:disabled,
QPushButton#acc_button:disabled {
    background:%(elevated)s; color:%(text3)s; border-color:%(border)s;
}

/* Inputs */
QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox {
    background:%(elevated)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:7px; padding:4px 10px; min-height:30px; font-size:13.5px;
    selection-background-color:%(accent_solid)s; selection-color:#ffffff;
}
QComboBox:hover, QDoubleSpinBox:hover, QLineEdit:hover, QSpinBox:hover {
    border-color:%(border_strong)s;
}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QSpinBox:focus {
    border-color:%(accent)s; background:%(surface)s;
}
QComboBox:disabled, QLineEdit:read-only, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color:%(text3)s; background:%(canvas)s; border-color:%(border)s;
}
QComboBox::drop-down { width:28px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    selection-background-color:%(selected)s; selection-color:%(accent)s; outline:0; padding:4px;
}
QPlainTextEdit {
    background:%(canvas)s; border:1px solid %(border)s; color:%(text2)s;
    font-size:13px; border-radius:7px; padding:8px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width:24px; border:none; background:transparent;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image:url("%(chev_up)s"); width:11px; height:11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image:url("%(chev_down)s"); width:11px; height:11px; }

/* Checkboxes */
QCheckBox { spacing:8px; font-size:13.5px; color:%(text2)s; }
QCheckBox::indicator { width:16px; height:16px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QTableView QCheckBox { padding-left:9px; }

/* Typography */
QLabel#headline { font-size:21px; font-weight:600; color:%(text1)s; }
QLabel#heading, QLabel#plotTitle { font-size:15px; font-weight:600; color:%(text1)s; }
QLabel#fieldCaption { color:%(text2)s; font-size:12.5px; font-weight:500; }
QLabel#key { color:%(text3)s; font-size:12.5px; }
QLabel#hint { color:%(text2)s; font-size:12.5px; }
QLabel#positive { color:%(ok)s; font-weight:500; font-size:13px; }
QLabel#number { color:%(accent)s; font-size:16px; font-weight:600; }
QLabel#datum { color:%(text1)s; font-size:14.5px; font-weight:600; }
QLabel#emptyPlot { font-size:15.5px; font-weight:500; color:%(text3)s; }
QFrame#setup QLabel#number {
    font-size:12px; padding:3px 9px; border-radius:10px; background:%(accent_soft)s; color:%(accent)s;
}
QFrame#live QLabel#version {
    color:%(accent)s; background:%(accent_soft)s; border-radius:4px; padding:1px 7px; font-size:12px;
}
QLabel#runHint { background:%(accent_soft)s; padding:8px 10px; color:%(accent)s; font-size:12.5px; border-radius:6px; }
QLabel#runHint[attention="true"] { background:%(warn_soft)s; color:%(warn)s; }
QFrame#live QLabel#runHint[confirmed="true"] { color:%(ok)s; background:transparent; padding:0; font-size:13px; }
QFrame#frame_9 QLabel#status_label { color:%(ok)s; font-size:13px; font-weight:500; }
QFrame#target QPushButton[moveBtn="true"], QFrame#target QPushButton#move_pos_button {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; color:%(accent)s; font-weight:600;
}
QFrame#target QPushButton[moveBtn="true"]:hover, QFrame#target QPushButton#move_pos_button:hover {
    background:%(selected)s; border-color:%(accent)s;
}

/* Telemetry Strip (Integrated into Spectrum Card) */
QFrame#statistics {
    background:%(surface)s; border-bottom:1px solid %(border)s;
    border-top-left-radius:9px; border-top-right-radius:9px;
}
QFrame#statistics QLabel#measure { font-size:22px; font-weight:600; color:%(text1)s; }
QFrame#statistics QLabel#electric { font-size:22px; font-weight:600; color:%(accent)s; }
QFrame#statistics QLabel#key { color:%(text3)s; font-size:11.5px; }
QFrame#rule { background:%(border)s; border:none; }

/* Progress & Controls */
QFrame#progress QLabel#number { font-size:17px; }
QFrame#controls QPushButton { min-height:36px; font-size:14px; border-radius:7px; }
QProgressBar { border:0; background:%(border)s; border-radius:3px; text-align:center; }
QProgressBar::chunk { background:%(accent)s; border-radius:3px; }

/* Tables & Tabs */
QTabWidget::pane { border:0; background:%(surface)s; }
QTabBar::tab {
    border:0; border-bottom:2px solid transparent; font-size:13.5px;
    color:%(text2)s; background:transparent; font-weight:500; margin:0 12px; padding:12px 0;
}
QTabBar::tab:first { margin-left:20px; }
QTabBar::tab:hover:!selected { color:%(text1)s; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QFrame#runBar QPushButton#link[checkable="true"] {
    font-size:13.5px; min-height:46px; border-radius:0; padding:0 6px;
    color:%(text2)s; border-bottom:2px solid transparent;
}
QFrame#runBar QPushButton#link[checkable="true"]:checked {
    color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; background:transparent;
}
QFrame#runBar QLabel#planCount {
    color:%(accent)s; background:%(accent_soft)s; font-size:11.5px; border-radius:8px; padding:1px 6px;
}
QTableView, QTableWidget {
    outline:none; font-weight:450; color:%(text1)s; font-size:13.5px;
    background:%(surface)s; alternate-background-color:%(surface)s;
    selection-background-color:%(selected)s; selection-color:%(text1)s; border:0;
    gridline-color:%(border)s;
}
QTableView::item, QTableWidget::item { border:0; border-bottom:1px solid %(border)s; padding:4px 6px; }
QTableView[aligned="true"]::item { padding:0 4px 0 18px; }
QTableView::item:selected, QTableWidget::item:selected { background:%(selected)s; }
QHeaderView::section, QTableCornerButton::section {
    background:%(elevated)s; color:%(text3)s; border:none;
    border-top:1px solid %(border)s; border-bottom:1px solid %(border)s;
    font-size:12px; font-weight:500; padding:6px 6px;
}

/* Toolbar & Menus */
QToolBar { background:transparent; border:none; spacing:3px; }
QToolBar::separator { background:%(border)s; margin:7px 5px; width:1px; }
QToolButton {
    background:transparent; border:1px solid transparent; border-radius:6px;
    padding:4px 6px; color:%(text2)s; font-size:12px; font-weight:500;
}
QToolButton:hover { background:%(hover)s; color:%(text1)s; }
QToolButton:checked { background:%(accent_soft)s; border-color:%(accent_border)s; color:%(accent)s; }
QMenu {
    background:%(surface)s; border:1px solid %(border_strong)s;
    border-radius:8px; padding:5px; color:%(text1)s;
}
QMenu::item { padding:7px 20px; border-radius:5px; font-size:13px; }
QMenu::item:selected { background:%(selected)s; color:%(accent)s; }
QMenu::separator { height:1px; background:%(border)s; margin:4px 8px; }

/* Scrollbars */
QScrollBar:vertical { background:transparent; width:6px; margin:2px 0; }
QScrollBar::handle:vertical { background:%(border_strong)s; border-radius:3px; min-height:28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QScrollBar:horizontal { background:transparent; height:6px; margin:0 2px; }
QScrollBar::handle:horizontal { background:%(border_strong)s; border-radius:3px; min-width:28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }

/* Bottom Status Bar */
QFrame#bottom { background:%(surface)s; border-top:1px solid %(border)s; }
QFrame#bottom QLabel { color:%(text3)s; font-size:12px; }
""" % d


def qss_library():
    d = dict(palette(), **_assets())
    return """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QFrame#libraryFooter {
    border-bottom-left-radius:10px; border-bottom-right-radius:10px;
    background:%(elevated)s; border-top:1px solid %(border)s;
}
QListWidget { background:%(surface)s; border:0; border-top:1px solid %(border)s; outline:none; }
QListWidget::item { border:0; border-bottom:1px solid %(border)s; }
QListWidget::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget::item:hover:!selected { background:%(hover)s; }
QLabel#recipeName { color:%(text1)s; font-size:19px; font-weight:600; }
QLabel#version { font-size:12px; color:%(accent)s; background:%(accent_soft)s; border-radius:5px; padding:2px 8px; }
QLabel#bandHead { color:%(text3)s; background:%(elevated)s; padding:9px; font-size:12.5px; font-weight:500; }
QLabel#bandCell { padding:9px; color:%(text1)s; }
QFrame#bandTable, QFrame#angles { background:%(surface)s; border:1px solid %(border)s; border-radius:7px; }
QPushButton#angle { background:%(accent_soft)s; color:%(accent)s; border:0; padding:3px 9px; font-size:12.5px; border-radius:5px; min-height:22px; }
QPushButton#link { background:transparent; color:%(accent)s; border:0; padding:3px 6px; min-height:22px; }
QPushButton#link:hover { background:%(accent_soft)s; border-radius:5px; }
QPushButton#link:disabled { color:%(text3)s; }
QToolButton { color:%(text2)s; }
QToolButton::menu-indicator { image:none; }
QPlainTextEdit { font-size:13.5px; background:%(elevated)s; color:%(text1)s; border:1px solid %(border)s; padding:6px; border-radius:7px; }
QTabBar::tab { background:transparent; color:%(text2)s; padding:13px 0; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
""" % d


def qss_history():
    d = dict(palette(), **_assets())
    return """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QListWidget#runList { border:0; background:%(surface)s; outline:0; }
QListWidget#runList::item { border-bottom:1px solid %(border)s; }
QListWidget#runList::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget#runList::item:hover:!selected { background:%(hover)s; }
QLabel#listName { font-weight:600; font-size:14.5px; color:%(text1)s; }
QLabel#historyTitle { font-weight:600; font-size:19px; color:%(text1)s; }
QLabel#historyState { background:%(accent_soft)s; color:%(accent)s; padding:3px 9px; border-radius:5px; font-size:12px; font-weight:500; }
QFrame#historyTools { border-top:1px solid %(border)s; }
QFrame#historyFooter { background:%(elevated)s; border-top:1px solid %(border)s; border-bottom-left-radius:10px; border-bottom-right-radius:10px; }
QPushButton#link { background:transparent; border:none; padding:3px 6px; color:%(text2)s; }
QPushButton#link:hover { color:%(accent)s; background:%(accent_soft)s; }
QPushButton#link:disabled { color:%(text3)s; }
QFrame#metrics { background:%(canvas)s; border:1px solid %(border)s; border-radius:7px; }
QPushButton#metric { border:1px solid transparent; background:transparent; color:%(text2)s; border-radius:5px; padding:3px 9px; }
QPushButton#metric:checked { background:%(elevated)s; color:%(accent)s; border:1px solid %(border_strong)s; font-weight:600; }
QTabBar::tab { background:transparent; padding:13px 0; color:%(text2)s; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QTableView::item { border-bottom:1px solid %(border)s; }
""" % d


def qss_device():
    d = dict(palette(), **_assets())
    return """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QTabBar::tab { background:transparent; color:%(text2)s; border-bottom:2px solid transparent; padding:14px 0; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QFrame#machineRow { background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:8px; }
QFrame#machineRow QLabel { color:%(accent)s; font-weight:600; }
QFrame#deviceRow { background:%(surface)s; border-bottom:1px solid %(border)s; }
QFrame#deviceFooter { background:%(elevated)s; border-top:1px solid %(border)s; border-bottom-left-radius:10px; border-bottom-right-radius:10px; }
QFrame#portsGrid { border:1px solid %(border)s; border-radius:8px; background:%(surface)s; }
QFrame#portsHead { background:%(elevated)s; }
QFrame#instBadge { background:%(elevated)s; border:1px solid %(border)s; border-radius:9px; }
QLabel#deviceCaption { font-size:13px; color:%(text2)s; }
QLabel#deviceStrong { font-size:14.5px; font-weight:600; color:%(text1)s; }
QLabel#deviceBadge { background:%(accent_soft)s; color:%(accent)s; padding:3px 9px; border-radius:5px; font-size:12px; }
QPushButton#deviceLink { color:%(accent)s; background:transparent; border:none; padding:3px 6px; }
QPushButton#deviceLink:hover { background:%(accent_soft)s; border-radius:5px; }
QComboBox QLineEdit { border:none; padding:0; min-height:0; background:transparent; }
QScrollArea#deviceForm { border:0; background:%(surface)s; }
""" % d


def qss_dialog():
    d = dict(palette(), **_assets())
    return """
QDialog { background:%(surface)s; color:%(text1)s; }
QLabel { color:%(text1)s; background:transparent; border:0; }
QLabel#title, QLabel#deviceTitle { font-size:20px; font-weight:600; color:%(text1)s; }
QLabel#hint, QLabel#note, QLabel#axis { font-size:13px; color:%(text2)s; }
QLabel#success { font-size:13.5px; color:%(ok)s; font-weight:500; }
QLabel#dot { background:%(ok)s; border-radius:4px; }
QLabel#value { font-size:22px; font-weight:600; color:%(accent)s; }
QFrame#references { background:%(elevated)s; border:1px solid %(border)s; border-radius:9px; }
QFrame#details { background:%(canvas)s; border:1px solid %(border)s; border-radius:7px; }
QFrame#rule { background:%(border)s; border:none; }
QLabel#warning { font-size:17px; font-weight:600; color:%(warn)s; background:transparent; border:0; padding:0; }
QLabel#action { font-size:15.5px; font-weight:600; color:%(text1)s; padding:0; }
QLabel#priorValue { font-size:13px; color:%(text3)s; text-decoration:line-through; }
QLabel#arrowGlyph { font-size:14px; font-weight:700; color:%(warn)s; }
QFrame#switchHead {
    background:%(warn_soft)s; border:0; border-bottom:1px solid %(border)s;
}
QFrame#diffCard {
    background:%(elevated)s; border:1px solid %(border_strong)s; border-radius:8px;
}
QFrame#dialogFooter {
    background:%(elevated)s; border:0; border-top:1px solid %(border)s;
}
QLabel#signal {
    background:%(accent_soft)s; color:%(accent)s; border-radius:5px;
    padding:3px 9px; font-size:12px; font-weight:600;
}
QTextBrowser {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:8px; padding:12px; font-size:13.5px;
}
QTabWidget::pane { border:1px solid %(border)s; border-radius:7px; background:%(surface)s; }
QTabBar::tab {
    background:transparent; color:%(text2)s; padding:9px 14px;
    border-bottom:2px solid transparent; font-size:13px; font-weight:500;
}
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QTableWidget, QTableView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:7px; gridline-color:%(border)s;
    selection-background-color:%(selected)s; selection-color:%(text1)s;
}
QHeaderView::section {
    background:%(elevated)s; color:%(text3)s; border:0;
    border-bottom:1px solid %(border)s; padding:6px; font-size:12px;
}
QGroupBox {
    border:1px solid %(border)s; border-radius:9px; margin-top:14px;
    padding:14px 10px 10px 10px; font-weight:600; font-size:13px;
    background:%(elevated)s; color:%(text1)s;
}
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; color:%(text2)s; }
QScrollArea, QScrollArea > QWidget > QWidget { background:%(elevated)s; border:0; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    border-radius:7px; min-height:28px; padding:3px 10px; font-size:13.5px;
}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus { border-color:%(accent)s; }
QComboBox::drop-down { width:26px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    selection-background-color:%(selected)s; selection-color:%(accent)s; outline:0; padding:4px;
}
QCheckBox { spacing:8px; font-size:13.5px; color:%(text1)s; }
QCheckBox::indicator { width:16px; height:16px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QPushButton {
    background:%(elevated)s; border:1px solid %(border_strong)s; color:%(text1)s;
    border-radius:7px; padding:5px 14px; min-height:30px; font-weight:500;
}
QPushButton:hover { background:%(hover)s; border-color:%(accent)s; }
QPushButton#d_add, QPushButton#d_sub, QPushButton#mc_add, QPushButton#mc_sub {
    padding:0; min-height:0; font-size:16px; font-weight:600;
}
QPushButton#primary, QPushButton#enable, QPushButton#acc_button {
    background:%(accent_solid)s; border-color:%(accent_solid)s; color:#ffffff; font-weight:600;
}
QPushButton#primary:hover, QPushButton#enable:hover, QPushButton#acc_button:hover {
    background:%(accent_solid_hover)s; border-color:%(accent_solid_hover)s;
}
QPushButton#cancelRun { background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s; }
QPushButton#disclose { color:%(accent)s; border:0; background:transparent; text-align:left; padding:0; }
QProgressBar { border:0; background:%(border)s; border-radius:3px; }
QProgressBar::chunk { background:%(accent)s; border-radius:3px; }
""" % d
