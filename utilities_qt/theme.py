"""Unified V3.5 precision design tokens, dynamic 2x vector assets, and dual-theme QSS."""
from pathlib import Path
import tempfile

from PyQt5.QtCore import Qt, QPointF, QRectF, QSettings
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

DARK = {
    "name": "dark",
    "rail": "#070a10",
    "rail_border": "#151d2c",
    "rail_icon": "#7a8da8",
    "rail_icon_hover": "#eaf1fb",
    "rail_disabled": "#3c4b62",
    "rail_active_bg": "#112238",
    "rail_active_border": "#1d3d61",
    "rail_active_fg": "#38bdf8",
    "canvas": "#0a0e15",
    "surface": "#111621",
    "elevated": "#161d2b",
    "sunken": "#0c1018",
    "hover": "#1d2638",
    "selected": "#13273f",
    "border": "#1f293b",
    "border_subtle": "#182132",
    "border_strong": "#32415c",
    "text1": "#eef3fa",
    "text2": "#9aaac2",
    "text3": "#7c90ad",
    "accent": "#38bdf8",
    "accent_solid": "#2166f3",
    "accent_solid_hover": "#3576f8",
    "accent_solid_pressed": "#1a56d6",
    "accent_soft": "#10253c",
    "accent_border": "#1e4b76",
    "ok": "#34d399",
    "ok_soft": "#0c2821",
    "ok_border": "#185443",
    "warn": "#fbbf24",
    "warn_soft": "#2a1e0e",
    "warn_border": "#604318",
    "danger": "#fb7185",
    "danger_soft": "#2d131c",
    "danger_border": "#6e2235",
    "stop_bg": "#dc2626",
    "stop_hover": "#ef4444",
    "stop_pressed": "#b91c1c",
    "plot_bg": "#0d121b",
    "plot_grid": "#1a2334",
    "plot_grid_x": "#161e2e",
    "plot_grid_minor": "#141c2b",
    "plot_axis": "#879bb5",
    "plot_spine": "#2c3952",
    "plot_tip_bg": "#080d15",
    "plot_tip_ec": "#2b3e59",
    "plot_tip_cap": "#9bb0cc",
    "plot_tip_val": "#f5f8fd",
    "plot_legend_bg": "#111827",
    "plot_legend_ec": "#26334a",
    "plot_curve": "#38bdf8",
    "plot_refl": "#34d399",
    "plot_colors": ("#38bdf8", "#fbbf24", "#a78bfa", "#34d399", "#f472b6"),
    "icon": "#93a6c2",
    "icon_strong": "#e0eaf8",
    "badge_s_bg": "#10253c",
    "badge_s_fg": "#38bdf8",
    "badge_p_bg": "#0c2821",
    "badge_p_fg": "#34d399",
}

LIGHT = {
    "name": "light",
    "rail": "#0d1320",
    "rail_border": "#1b2538",
    "rail_icon": "#8597b3",
    "rail_icon_hover": "#f1f5fb",
    "rail_disabled": "#47566e",
    "rail_active_bg": "#182742",
    "rail_active_border": "#274166",
    "rail_active_fg": "#38bdf8",
    "canvas": "#edf1f6",
    "surface": "#ffffff",
    "elevated": "#f6f8fb",
    "sunken": "#eef2f7",
    "hover": "#edf2f8",
    "selected": "#e8f1ff",
    "border": "#dce3ee",
    "border_subtle": "#e8edf4",
    "border_strong": "#c2cedf",
    "text1": "#0f172a",
    "text2": "#46556b",
    "text3": "#5b6d85",
    "accent": "#1a5be0",
    "accent_solid": "#1d62ed",
    "accent_solid_hover": "#154cc4",
    "accent_solid_pressed": "#113ea4",
    "accent_soft": "#eaf1ff",
    "accent_border": "#bdd3fe",
    "ok": "#047857",
    "ok_soft": "#e6f6f0",
    "ok_border": "#b5e6d4",
    "warn": "#a15807",
    "warn_soft": "#fef3e1",
    "warn_border": "#f5d7a1",
    "danger": "#c2242c",
    "danger_soft": "#fef0f1",
    "danger_border": "#f7c2c7",
    "stop_bg": "#d4242b",
    "stop_hover": "#b81d24",
    "stop_pressed": "#99171d",
    "plot_bg": "#ffffff",
    "plot_grid": "#edf1f7",
    "plot_grid_x": "#e6ecf5",
    "plot_grid_minor": "#f3f6fa",
    "plot_axis": "#4f627b",
    "plot_spine": "#c2cfdf",
    "plot_tip_bg": "#0f1826",
    "plot_tip_ec": "#253854",
    "plot_tip_cap": "#b3c4dc",
    "plot_tip_val": "#ffffff",
    "plot_legend_bg": "#ffffff",
    "plot_legend_ec": "#dce3ee",
    "plot_curve": "#2166ff",
    "plot_refl": "#008a89",
    "plot_colors": ("#2166ff", "#d97706", "#7c3aed", "#059669", "#db2777"),
    "icon": "#465c78",
    "icon_strong": "#1e293b",
    "badge_s_bg": "#eaf1ff",
    "badge_s_fg": "#1a5be0",
    "badge_p_bg": "#e6f6f0",
    "badge_p_fg": "#047857",
}

_dark = False
_subscribers = []
_asset_cache = {}
_theme_icon_cache = {}
_SETTINGS_ORG = "McPherson"
_SETTINGS_APP = "MMC"
_SETTINGS_KEY = "ui/theme"


def is_dark():
    return _dark


def palette():
    return DARK if _dark else LIGHT


def bind(widget, callback):
    """Subscribe a widget-bound callback and auto-unsubscribe when destroyed."""
    subscribe(callback)
    widget.destroyed.connect(lambda *_: unsubscribe(callback))
    return callback


def subscribe(callback):
    if callback not in _subscribers:
        _subscribers.append(callback)


def unsubscribe(callback):
    if callback in _subscribers:
        _subscribers.remove(callback)


def load_preference():
    """Restore persisted user theme choice at application startup."""
    try:
        stored = QSettings(_SETTINGS_ORG, _SETTINGS_APP).value(_SETTINGS_KEY, "light")
    except Exception:
        return _dark
    set_theme(str(stored).strip().lower() == "dark", persist=False)
    return _dark


def save_preference():
    try:
        settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        settings.setValue(_SETTINGS_KEY, "dark" if _dark else "light")
        settings.sync()
    except Exception:
        pass


def set_theme(dark, *, persist=False):
    global _dark
    if bool(dark) == _dark:
        if persist:
            save_preference()
        return
    _dark = bool(dark)
    if persist:
        save_preference()
    for cb in list(_subscribers):
        try:
            cb()
        except (RuntimeError, ReferenceError):
            unsubscribe(cb)


def toggle_theme(persist=True):
    set_theme(not _dark, persist=persist)
    return _dark


def vector_pixmap(kind, color, size=18):
    """Paint crisp 2x astronomical sun/moon glyphs for theme controls."""
    key = (kind, color, size)
    cached = _theme_icon_cache.get(key)
    if cached is not None:
        return cached
    scale = 2
    px = size * scale
    pix = QPixmap(px, px)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    if kind == "sun":
        pen = QPen(c, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        center = px / 2.0
        r = px * 0.20
        painter.drawEllipse(QPointF(center, center), r, r)
        import math
        inner = px * 0.32
        outer = px * 0.43
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            painter.drawLine(
                QPointF(center + math.cos(rad) * inner, center + math.sin(rad) * inner),
                QPointF(center + math.cos(rad) * outer, center + math.sin(rad) * outer),
            )
    elif kind == "moon":
        path = QPainterPath()
        outer_r = px * 0.36
        cx, cy = px * 0.50, px * 0.50
        path.addEllipse(QPointF(cx, cy), outer_r, outer_r)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + outer_r * 0.42, cy - outer_r * 0.34), outer_r * 0.82, outer_r * 0.82)
        crescent = path.subtracted(cut)
        painter.setPen(QPen(c, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(crescent)
    painter.end()
    pix.setDevicePixelRatio(scale)
    _theme_icon_cache[key] = pix
    return pix


def vector_icon(kind, color, size=18):
    return QIcon(vector_pixmap(kind, color, size))


def _assets():
    """Generate razor-sharp 2x theme-matched UI indicator PNGs for QSS subcontrols."""
    p = palette()
    key = p["name"]
    if key in _asset_cache:
        return _asset_cache[key]
    folder = Path(tempfile.gettempdir()) / "mmc_ui_assets_v35" / key
    folder.mkdir(parents=True, exist_ok=True)

    def save_chevron(name, up=False, color=None):
        path = folder / name
        pix = QPixmap(24, 24)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(color or p["icon"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        if up:
            painter.drawPolyline(QPointF(6.5, 14.5), QPointF(12.0, 9.0), QPointF(17.5, 14.5))
        else:
            painter.drawPolyline(QPointF(6.5, 9.5), QPointF(12.0, 15.0), QPointF(17.5, 9.5))
        painter.end()
        pix.save(str(path), "PNG")
        return path.as_posix()

    def save_checkbox(name, checked=False, disabled=False):
        path = folder / name
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        if checked:
            painter.setPen(Qt.NoPen)
            fill = QColor(p["border_strong"] if disabled else p["accent_solid"])
            painter.setBrush(fill)
            painter.drawRoundedRect(2, 2, 28, 28, 7, 7)
            pen = QPen(QColor(p["text3"] if disabled else "#ffffff"), 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPointF(8.5, 16.5), QPointF(13.8, 21.8), QPointF(23.5, 10.5))
        else:
            painter.setBrush(QColor(p["sunken"] if disabled else p["surface"]))
            painter.setPen(QPen(QColor(p["border"] if disabled else p["border_strong"]), 2.2))
            painter.drawRoundedRect(3, 3, 26, 26, 6, 6)
        painter.end()
        pix.save(str(path), "PNG")
        return path.as_posix()

    def save_radio(name, checked=False):
        path = folder / name
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        if checked:
            painter.setBrush(QColor(p["accent_solid"]))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QRectF(2, 2, 28, 28))
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QRectF(10.5, 10.5, 11, 11))
        else:
            painter.setBrush(QColor(p["surface"]))
            painter.setPen(QPen(QColor(p["border_strong"]), 2.2))
            painter.drawEllipse(QRectF(3, 3, 26, 26))
        painter.end()
        pix.save(str(path), "PNG")
        return path.as_posix()

    assets = {
        "chev_down": save_chevron("chev_down.png", up=False),
        "chev_up": save_chevron("chev_up.png", up=True),
        "chev_down_dis": save_chevron("chev_down_dis.png", up=False, color=p["text3"]),
        "chk_on": save_checkbox("chk_on.png", checked=True),
        "chk_off": save_checkbox("chk_off.png", checked=False),
        "chk_on_dis": save_checkbox("chk_on_dis.png", checked=True, disabled=True),
        "chk_off_dis": save_checkbox("chk_off_dis.png", checked=False, disabled=True),
        "radio_on": save_radio("radio_on.png", checked=True),
        "radio_off": save_radio("radio_off.png", checked=False),
    }
    _asset_cache[key] = assets
    return assets


def qss_main():
    d = dict(palette(), **_assets())
    return """
QMainWindow, QWidget#centralwidget { background:%(canvas)s; }
QWidget { color:%(text1)s; font-size:14px; font-weight:450; font-style:normal; }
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
QPushButton#quickStop {
    background:%(danger_soft)s; border:1px solid %(danger_border)s; color:%(danger)s;
    border-radius:7px; padding:0 13px; min-height:30px; font-size:12.5px; font-weight:600;
}
QPushButton#quickStop:hover {
    background:%(stop_bg)s; border-color:%(stop_bg)s; color:#ffffff;
}
QPushButton#quickStop[active="true"] {
    background:%(stop_bg)s; border:1px solid %(stop_bg)s; color:#ffffff;
}
QPushButton#quickStop[active="true"]:hover {
    background:%(stop_hover)s; border-color:%(stop_hover)s;
}
QPushButton#quickStop:pressed { background:%(stop_pressed)s; border-color:%(stop_pressed)s; color:#ffffff; }
QPushButton#quickStop:disabled { background:%(elevated)s; color:%(text3)s; border-color:%(border)s; }

/* Panels & Surfaces */
QFrame#panel, QFrame#frame_9, QFrame#frame_10, QFrame#frame_2 {
    background:%(surface)s; border:1px solid %(border)s; border-radius:10px;
}
QFrame#summaryCard {
    background:%(elevated)s; border:1px solid %(border_subtle)s; border-radius:8px;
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
QFrame#modeStrip { background:%(sunken)s; border:1px solid %(border)s; border-radius:8px; }
QFrame#modeStrip QPushButton {
    color:%(text2)s; background:transparent; border:1px solid transparent; border-radius:6px;
    font-weight:500; font-size:13.5px; min-height:30px; padding:0 8px;
}
QFrame#modeStrip QPushButton:hover:!checked { color:%(text1)s; background:%(hover)s; }
QFrame#modeStrip QPushButton:checked {
    color:%(text1)s; background:%(surface)s; border:1px solid %(border_strong)s; font-weight:600;
}

/* Buttons */
QPushButton {
    background:%(elevated)s; border:1px solid %(border)s; color:%(text1)s;
    font-size:13.5px; padding:5px 12px; border-radius:7px; min-height:28px; font-weight:500;
}
QPushButton:hover { background:%(hover)s; border-color:%(border_strong)s; }
QPushButton:pressed { background:%(selected)s; border-color:%(accent_border)s; }
QPushButton#primary, QPushButton#begin_scan_button, QPushButton#begin_scan_button_3,
QPushButton#begin_scan_button_4, QPushButton#acc_button {
    background:%(accent_solid)s; color:#ffffff; border:1px solid %(accent_solid)s; font-weight:600;
}
QPushButton#primary:hover, QPushButton#begin_scan_button:hover,
QPushButton#begin_scan_button_3:hover, QPushButton#begin_scan_button_4:hover,
QPushButton#acc_button:hover {
    background:%(accent_solid_hover)s; border-color:%(accent_solid_hover)s;
}
QPushButton#primary:pressed, QPushButton#begin_scan_button:pressed,
QPushButton#begin_scan_button_3:pressed, QPushButton#begin_scan_button_4:pressed,
QPushButton#acc_button:pressed {
    background:%(accent_solid_pressed)s; border-color:%(accent_solid_pressed)s;
}
QPushButton#softPrimary {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s; font-weight:600;
}
QPushButton#softPrimary:hover { background:%(selected)s; border-color:%(accent)s; }
QPushButton#master_stop_button, QPushButton#cancelRun {
    background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s; font-weight:600;
}
QPushButton#master_stop_button:hover, QPushButton#cancelRun:hover {
    background:%(stop_bg)s; color:#ffffff; border-color:%(stop_bg)s;
}
QPushButton#link {
    background:transparent; color:%(accent)s; border:none; padding:2px 6px; min-height:22px;
}
QPushButton#link:hover { background:%(accent_soft)s; border-radius:5px; }
QPushButton#delete_data_button { color:%(danger)s; }
QPushButton#delete_data_button:hover {
    background:%(danger_soft)s; border-color:%(danger_border)s; color:%(danger)s;
}
QFrame#recordButtons QPushButton {
    min-height:24px; padding:3px 10px; font-size:13px; border-radius:6px;
}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#softPrimary:disabled,
QPushButton#begin_scan_button:disabled, QPushButton#begin_scan_button_3:disabled,
QPushButton#begin_scan_button_4:disabled, QPushButton#master_stop_button:disabled,
QPushButton#cancelRun:disabled, QPushButton#acc_button:disabled,
QPushButton#delete_data_button:disabled {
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
    border:1.5px solid %(accent)s; background:%(surface)s;
}
QComboBox:disabled, QLineEdit:read-only, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color:%(text3)s; background:%(sunken)s; border-color:%(border_subtle)s;
}
QComboBox::drop-down { width:26px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox::down-arrow:disabled { image:url("%(chev_down_dis)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    selection-background-color:%(selected)s; selection-color:%(accent)s; outline:0; padding:4px;
}
QPlainTextEdit {
    background:%(sunken)s; border:1px solid %(border)s; color:%(text2)s;
    font-size:13px; border-radius:7px; padding:8px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width:24px; border:none; background:transparent;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image:url("%(chev_up)s"); width:11px; height:11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image:url("%(chev_down)s"); width:11px; height:11px; }

/* Checkboxes & Radios */
QCheckBox, QRadioButton { spacing:8px; font-size:13.5px; color:%(text2)s; }
QCheckBox::indicator { width:16px; height:16px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QCheckBox::indicator:disabled { image:url("%(chk_off_dis)s"); }
QCheckBox::indicator:checked:disabled { image:url("%(chk_on_dis)s"); }
QRadioButton::indicator { width:16px; height:16px; image:url("%(radio_off)s"); }
QRadioButton::indicator:checked { image:url("%(radio_on)s"); }
QTableView QCheckBox { padding-left:9px; }

/* Typography & Semantic Labels */
QLabel#headline { font-size:21px; font-weight:600; color:%(text1)s; }
QLabel#heading, QLabel#plotTitle { font-size:15px; font-weight:600; color:%(text1)s; }
QLabel#sectionHeading { font-size:13.5px; font-weight:600; color:%(accent)s; padding:3px 0; }
QLabel#errorText { color:%(danger)s; font-size:13px; font-weight:500; }
QLabel#fieldCaption { color:%(text2)s; font-size:12.5px; font-weight:500; }
QLabel#key { color:%(text3)s; font-size:12.5px; }
QLabel#hint { color:%(text2)s; font-size:12.5px; }
QLabel#positive { color:%(ok)s; font-weight:600; font-size:13px; }
QLabel#positive[ready="false"] { color:%(warn)s; }
QLabel#number { color:%(accent)s; font-size:16px; font-weight:600; }
QLabel#datum { color:%(text1)s; font-size:14.5px; font-weight:600; }
QLabel#emptyPlot { font-size:15px; font-weight:600; color:%(text2)s; }

/* Unified Semantic Pills */
QLabel[pill="accent"] {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="ok"] {
    background:%(ok_soft)s; color:%(ok)s; border:1px solid %(ok_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="warn"] {
    background:%(warn_soft)s; color:%(warn)s; border:1px solid %(warn_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="danger"] {
    background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="neutral"] {
    background:%(elevated)s; color:%(text3)s; border:1px solid %(border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}

QFrame#setup QLabel#number {
    font-size:12px; padding:2px 9px; border-radius:10px;
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
}
QFrame#live QLabel#version {
    color:%(accent)s; background:%(accent_soft)s; border:1px solid %(accent_border)s;
    border-radius:5px; padding:1px 7px; font-size:12px; font-weight:600;
}
QLabel#runHint { background:%(accent_soft)s; padding:8px 10px; color:%(accent)s; font-size:12.5px; border-radius:6px; }
QLabel#runHint[attention="true"] { background:%(warn_soft)s; color:%(warn)s; }
QFrame#live QLabel#runHint[confirmed="true"] { color:%(ok)s; background:transparent; padding:0; font-size:13px; }
QFrame#frame_9 QLabel#status_label { color:%(ok)s; font-size:13px; font-weight:600; }
QFrame#target QPushButton[moveBtn="true"], QFrame#target QPushButton#move_pos_button {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; color:%(accent)s; font-weight:600;
}
QFrame#target QPushButton[moveBtn="true"]:hover, QFrame#target QPushButton#move_pos_button:hover {
    background:%(selected)s; border-color:%(accent)s;
}

/* Telemetry Strip (Integrated Instrument Readout Bar) */
QFrame#statistics {
    background:%(elevated)s; border:0; border-bottom:1px solid %(border)s;
    border-top-left-radius:9px; border-top-right-radius:9px;
}
QFrame#statistics QLabel#wavelength { font-size:23px; font-weight:700; color:%(text1)s; }
QFrame#statistics QLabel#electric { font-size:23px; font-weight:700; color:%(accent)s; }
QFrame#statistics QLabel#measure { font-size:20px; font-weight:600; color:%(text1)s; }
QFrame#statistics QLabel#key { color:%(text3)s; font-size:11.5px; font-weight:500; letter-spacing:0.4px; }
QFrame#statistics QLabel#unit { color:%(text3)s; font-size:12px; font-weight:500; }
QFrame#rule { background:%(border)s; border:none; }

/* Progress & Controls */
QFrame#progress QLabel#number { font-size:17px; }
QFrame#progress QLabel#heading[completed="true"] { font-size:14px; color:%(ok)s; }
QFrame#controls QPushButton { min-height:36px; font-size:14px; border-radius:7px; }
QProgressBar { border:0; background:%(border)s; border-radius:4px; text-align:center; }
QProgressBar::chunk { background:%(accent_solid)s; border-radius:4px; }
QProgressBar[completed="true"]::chunk { background:%(ok)s; }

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
    color:%(accent)s; background:%(accent_soft)s; font-size:11.5px; font-weight:600;
    border-radius:8px; padding:1px 6px;
}
QFrame#runBar QPushButton#locateBtn {
    background:transparent; border:none; color:%(text2)s; padding:3px 8px; min-height:24px;
}
QFrame#runBar QPushButton#locateBtn:hover { color:%(accent)s; background:%(accent_soft)s; border-radius:5px; }
QTableView, QTableWidget {
    outline:none; font-weight:450; color:%(text1)s; font-size:13.5px;
    background:%(surface)s; alternate-background-color:%(surface)s;
    selection-background-color:%(selected)s; selection-color:%(text1)s; border:0;
    gridline-color:%(border_subtle)s;
}
QTableView::item, QTableWidget::item { border:0; border-bottom:1px solid %(border_subtle)s; padding:4px 6px; }
QTableView[aligned="true"]::item { padding:0 4px 0 18px; }
QTableView::item:hover:!selected, QTableWidget::item:hover:!selected { background:%(hover)s; }
QTableView::item:selected, QTableWidget::item:selected { background:%(selected)s; }
QHeaderView::section, QTableCornerButton::section {
    background:%(elevated)s; color:%(text3)s; border:none;
    border-top:1px solid %(border)s; border-bottom:1px solid %(border)s;
    font-size:12px; font-weight:600; padding:6px 6px;
}

/* Toolbar & Menus */
QToolBar { background:transparent; border:none; spacing:3px; }
QToolBar::separator { background:%(border)s; margin:7px 5px; width:1px; }
QToolButton {
    background:transparent; border:1px solid transparent; border-radius:6px;
    padding:4px 6px; color:%(text2)s; font-size:12px; font-weight:600;
}
QToolButton:hover { background:%(hover)s; color:%(text1)s; }
QToolButton:checked { background:%(accent_soft)s; border-color:%(accent_border)s; color:%(accent)s; }
QMenu {
    background:%(surface)s; border:1px solid %(border_strong)s;
    border-radius:8px; padding:5px; color:%(text1)s;
}
QMenu::item { padding:7px 20px; border-radius:5px; font-size:13px; }
QMenu::item:selected { background:%(selected)s; color:%(accent)s; }
QMenu::item:disabled { color:%(text3)s; }
QMenu::separator { height:1px; background:%(border)s; margin:4px 8px; }

/* Scrollbars */
QScrollBar:vertical { background:transparent; width:6px; margin:2px 0; }
QScrollBar::handle:vertical { background:%(border_strong)s; border-radius:3px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:%(text3)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QScrollBar:horizontal { background:transparent; height:6px; margin:0 2px; }
QScrollBar::handle:horizontal { background:%(border_strong)s; border-radius:3px; min-width:28px; }
QScrollBar::handle:horizontal:hover { background:%(text3)s; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:none; }

/* Bottom Status Bar */
QFrame#bottom { background:%(surface)s; border-top:1px solid %(border)s; }
QFrame#bottom QLabel { color:%(text3)s; font-size:12px; }
""" % d


def _pill_qss(d):
    return """
QLabel[pill="accent"] {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="ok"] {
    background:%(ok_soft)s; color:%(ok)s; border:1px solid %(ok_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="warn"] {
    background:%(warn_soft)s; color:%(warn)s; border:1px solid %(warn_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="danger"] {
    background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
QLabel[pill="neutral"] {
    background:%(elevated)s; color:%(text3)s; border:1px solid %(border)s;
    border-radius:10px; padding:1px 9px; font-size:12px; font-weight:600;
}
""" % d


def qss_library():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QFrame#libraryFooter {
    border-bottom-left-radius:10px; border-bottom-right-radius:10px;
    background:%(elevated)s; border-top:1px solid %(border)s;
}
QListWidget { background:%(surface)s; border:0; border-top:1px solid %(border)s; outline:none; }
QListWidget::item { border:0; border-bottom:1px solid %(border_subtle)s; }
QListWidget::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget::item:hover:!selected { background:%(hover)s; }
QLabel#recipeName { color:%(text1)s; font-size:19px; font-weight:600; }
QLabel#version {
    font-size:12px; font-weight:600; color:%(accent)s; background:%(accent_soft)s;
    border:1px solid %(accent_border)s; border-radius:5px; padding:1px 8px;
}
QLabel#bandHead { color:%(text3)s; background:%(elevated)s; padding:9px; font-size:12px; font-weight:600; }
QLabel#bandCell { padding:9px; color:%(text1)s; }
QFrame#bandTable, QFrame#angles { background:%(surface)s; border:1px solid %(border)s; border-radius:7px; }
QPushButton#angle {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    padding:2px 9px; font-size:12.5px; font-weight:500; border-radius:5px; min-height:22px;
}
QPushButton#angle:hover { background:%(selected)s; border-color:%(accent)s; }
QPushButton#link { background:transparent; color:%(accent)s; border:0; padding:3px 6px; min-height:22px; }
QPushButton#link:hover { background:%(accent_soft)s; border-radius:5px; }
QPushButton#link:disabled { color:%(text3)s; }
QToolButton { color:%(text2)s; }
QToolButton#rowMore { color:%(text3)s; font-size:11px; border:none; border-radius:5px; padding:3px 6px; }
QToolButton#rowMore:hover { color:%(text1)s; background:%(hover)s; }
QToolButton::menu-indicator { image:none; }
QPlainTextEdit {
    font-size:13.5px; background:%(elevated)s; color:%(text1)s;
    border:1px solid %(border)s; padding:6px; border-radius:7px;
}
QPlainTextEdit:focus { border:1.5px solid %(accent)s; background:%(surface)s; }
QTabBar::tab { background:transparent; color:%(text2)s; padding:13px 0; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
""" % d


def qss_history():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QListWidget#runList { border:0; background:%(surface)s; outline:0; }
QListWidget#runList::item { border-bottom:1px solid %(border_subtle)s; }
QListWidget#runList::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget#runList::item:hover:!selected { background:%(hover)s; }
QLabel#listName { font-weight:600; font-size:14.5px; color:%(text1)s; }
QLabel#historyTitle { font-weight:600; font-size:19px; color:%(text1)s; }
QLabel#problemText { padding:10px; color:%(danger)s; font-size:13px; font-weight:500; }
QFrame#historyTools { border-top:1px solid %(border)s; }
QFrame#historyFooter {
    background:%(elevated)s; border-top:1px solid %(border)s;
    border-bottom-left-radius:10px; border-bottom-right-radius:10px;
}
QPushButton#link { background:transparent; border:none; padding:3px 6px; color:%(text2)s; }
QPushButton#link:hover { color:%(accent)s; background:%(accent_soft)s; border-radius:5px; }
QPushButton#link:disabled { color:%(text3)s; }
QFrame#metrics { background:%(sunken)s; border:1px solid %(border)s; border-radius:7px; }
QPushButton#metric {
    border:1px solid transparent; background:transparent; color:%(text2)s;
    border-radius:5px; padding:3px 7px; min-height:20px; font-weight:500;
}
QPushButton#metric:hover:!checked { color:%(text1)s; background:%(hover)s; }
QPushButton#metric:checked {
    background:%(surface)s; color:%(accent)s; border:1px solid %(border_strong)s; font-weight:600;
}
QTabBar::tab { background:transparent; padding:13px 0; color:%(text2)s; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QTableView::item { border-bottom:1px solid %(border_subtle)s; }
""" % d


def qss_device():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:10px; }
QTabBar::tab { background:transparent; color:%(text2)s; border-bottom:2px solid transparent; padding:14px 0; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QFrame#machineRow { background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:8px; }
QFrame#machineRow QLabel { color:%(accent)s; font-weight:600; }
QFrame#deviceRow { background:%(surface)s; border-bottom:1px solid %(border_subtle)s; }
QFrame#deviceFooter {
    background:%(elevated)s; border-top:1px solid %(border)s;
    border-bottom-left-radius:10px; border-bottom-right-radius:10px;
}
QFrame#portsGrid { border:1px solid %(border)s; border-radius:8px; background:%(surface)s; }
QFrame#portsHead { background:%(elevated)s; border-top-left-radius:7px; border-top-right-radius:7px; }
QFrame#instBadge { background:%(elevated)s; border:1px solid %(border)s; border-radius:9px; }
QLabel#deviceCaption { font-size:13px; color:%(text2)s; }
QLabel#deviceStrong { font-size:14.5px; font-weight:600; color:%(text1)s; }
QLabel#deviceBadge {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    padding:1px 9px; border-radius:10px; font-size:12px; font-weight:600;
}
QLabel#calTitle { font-size:13.5px; font-weight:600; color:%(text1)s; }
QPushButton#deviceLink { color:%(accent)s; background:transparent; border:none; padding:3px 6px; }
QPushButton#deviceLink:hover { background:%(accent_soft)s; border-radius:5px; }
QComboBox QLineEdit { border:none; padding:0; min-height:0; background:transparent; }
QScrollArea#deviceForm { border:0; background:%(surface)s; }
""" % d


def qss_dialog():
    d = dict(palette(), **_assets())
    return """
QDialog { background:%(surface)s; color:%(text1)s; font-style:normal; }
QLabel { color:%(text1)s; background:transparent; border:0; font-style:normal; }
QLabel#title, QLabel#deviceTitle { font-size:20px; font-weight:600; color:%(text1)s; }
QLabel#heading { font-size:15px; font-weight:600; color:%(text1)s; }
QLabel#sectionHeading { font-size:13.5px; font-weight:600; color:%(accent)s; padding:3px 0; }
QLabel#errorText { color:%(danger)s; font-size:13px; font-weight:500; }
QLabel#hint, QLabel#note, QLabel#axis { font-size:13px; color:%(text2)s; }
QLabel#success { font-size:13.5px; color:%(ok)s; font-weight:600; }
QLabel#dot { background:%(ok)s; border-radius:4px; }
QLabel#value { font-size:22px; font-weight:700; color:%(accent)s; }
QFrame#references { background:%(elevated)s; border:1px solid %(border)s; border-radius:9px; }
QFrame#details { background:%(sunken)s; border:1px solid %(border)s; border-radius:7px; }
QFrame#rule { background:%(border)s; border:none; }
QLabel#warning { font-size:17px; font-weight:600; color:%(warn)s; background:transparent; border:0; padding:0; }
QLabel#action { font-size:15.5px; font-weight:600; color:%(text1)s; padding:0; }
QLabel#priorValue { font-size:13px; color:%(text3)s; text-decoration:line-through; }
QLabel#arrowGlyph { font-size:14px; font-weight:700; color:%(warn)s; }
QFrame#switchHead {
    background:%(warn_soft)s; border:0; border-bottom:1px solid %(warn_border)s;
}
QFrame#diffCard {
    background:%(elevated)s; border:1px solid %(border_strong)s; border-radius:8px;
}
QFrame#dialogFooter {
    background:%(elevated)s; border:0; border-top:1px solid %(border)s;
}
QLabel#signal {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    border-radius:10px; padding:2px 9px; font-size:12px; font-weight:600;
}
QTextBrowser, QPlainTextEdit {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:8px; padding:10px; font-size:13.5px;
}
QTabWidget::pane { border:1px solid %(border)s; border-radius:7px; background:%(surface)s; }
QTabBar::tab {
    background:transparent; color:%(text2)s; padding:9px 14px;
    border-bottom:2px solid transparent; font-size:13px; font-weight:500;
}
QTabBar::tab:hover:!selected { color:%(text1)s; }
QTabBar::tab:selected { color:%(text1)s; border-bottom:2px solid %(accent)s; font-weight:600; }
QTableWidget, QTableView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:7px; gridline-color:%(border_subtle)s;
    selection-background-color:%(selected)s; selection-color:%(text1)s;
    outline:none;
}
QTableWidget::item, QTableView::item { border-bottom:1px solid %(border_subtle)s; padding:4px 6px; }
QHeaderView::section {
    background:%(elevated)s; color:%(text3)s; border:0;
    border-bottom:1px solid %(border)s; padding:6px; font-size:12px; font-weight:600;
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
    selection-background-color:%(accent_solid)s; selection-color:#ffffff;
}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color:%(text3)s;
}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border:1.5px solid %(accent)s;
}
QComboBox:disabled, QLineEdit:disabled, QLineEdit:read-only, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background:%(sunken)s; color:%(text3)s; border-color:%(border)s;
}
QComboBox::drop-down { width:26px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox::down-arrow:disabled { image:url("%(chev_down_dis)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    selection-background-color:%(selected)s; selection-color:%(accent)s; outline:0; padding:4px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width:24px; border:none; background:transparent;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image:url("%(chev_up)s"); width:11px; height:11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image:url("%(chev_down)s"); width:11px; height:11px; }
QCheckBox, QRadioButton { spacing:8px; font-size:13.5px; color:%(text1)s; }
QCheckBox::indicator { width:16px; height:16px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QCheckBox::indicator:disabled { image:url("%(chk_off_dis)s"); }
QCheckBox::indicator:checked:disabled { image:url("%(chk_on_dis)s"); }
QRadioButton::indicator { width:16px; height:16px; image:url("%(radio_off)s"); }
QRadioButton::indicator:checked { image:url("%(radio_on)s"); }
QPushButton {
    background:%(elevated)s; border:1px solid %(border_strong)s; color:%(text1)s;
    border-radius:7px; padding:5px 14px; min-height:30px; font-weight:500;
}
QPushButton:hover { background:%(hover)s; border-color:%(accent)s; }
QPushButton:pressed { background:%(selected)s; }
QPushButton#d_add, QPushButton#d_sub, QPushButton#mc_add, QPushButton#mc_sub {
    padding:0; min-height:0; font-size:16px; font-weight:600;
}
QPushButton#primary, QPushButton#enable, QPushButton#acc_button {
    background:%(accent_solid)s; border-color:%(accent_solid)s; color:#ffffff; font-weight:600;
}
QPushButton#primary:hover, QPushButton#enable:hover, QPushButton#acc_button:hover {
    background:%(accent_solid_hover)s; border-color:%(accent_solid_hover)s;
}
QPushButton#primary:pressed, QPushButton#enable:pressed, QPushButton#acc_button:pressed {
    background:%(accent_solid_pressed)s; border-color:%(accent_solid_pressed)s;
}
QPushButton#cancelRun { background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s; font-weight:600; }
QPushButton#cancelRun:hover { background:%(stop_bg)s; color:#ffffff; border-color:%(stop_bg)s; }
QPushButton#disclose { color:%(accent)s; border:0; background:transparent; text-align:left; padding:0; font-weight:500; }
QPushButton#disclose:hover { color:%(accent_solid_hover)s; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#enable:disabled,
QPushButton#acc_button:disabled, QPushButton#cancelRun:disabled {
    background:%(elevated)s; color:%(text3)s; border-color:%(border)s;
}
QProgressBar { border:0; background:%(border)s; border-radius:4px; }
QProgressBar::chunk { background:%(accent_solid)s; border-radius:4px; }
QScrollBar:vertical { background:transparent; width:6px; margin:2px 0; }
QScrollBar::handle:vertical { background:%(border_strong)s; border-radius:3px; min-height:28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QScrollBar:horizontal { background:transparent; height:6px; margin:0 2px; }
QScrollBar::handle:horizontal { background:%(border_strong)s; border-radius:3px; min-width:28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:none; }
""" % d
