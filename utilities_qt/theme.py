"""Centralized V4 precision design system, layout metrics, 2x vector assets, and dual-theme QSS."""
import math
from pathlib import Path
import tempfile

from PyQt5.QtCore import Qt, QPointF, QRectF, QSettings
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

METRICS = {
    "top_nav_height": 68,
    "page_header_height": 76,
    "outer_margin": 28,
    "column_gap": 18,
    "control_sidebar_width": 356,
    "page_sidebar_width": 334,
    "footer_height": 46,
    "card_radius": 13,
    "control_radius": 7,
    "input_height": 40,
    "button_height": 38,
    "primary_button_height": 46,
    "title_size": 24,
    "module_title_size": 17,
    "body_size": 14,
    "caption_size": 12.5,
    "readout_size": 30,
}

LIGHT = {
    "name": "light",
    "topnav": "#0C1B34",
    "topnav_border": "#212F46",
    "topnav_active_top": "#0E203F",
    "topnav_active_bot": "#173262",
    "topnav_active_bar": "#6397FF",
    "topnav_text": "#B4C5DF",
    "topnav_text_hover": "#E8F0FC",
    "topnav_text_active": "#FFFFFF",
    "topnav_disabled": "#5C7090",
    "topnav_divider": "#243652",
    "canvas": "#F1F4F9",
    "surface": "#FFFFFF",
    "elevated": "#F6F8FC",
    "sunken": "#E6ECF5",
    "hover": "#EEF3FA",
    "selected": "#EAF1FF",
    "border": "#DFE5EF",
    "border_subtle": "#EAF0F6",
    "border_strong": "#C5D1E1",
    "text1": "#15233A",
    "text2": "#596982",
    "text3": "#73839B",
    "accent": "#205BE5",
    "accent_solid": "#205BE5",
    "accent_solid_hover": "#1A4EC7",
    "accent_solid_pressed": "#1541A8",
    "accent_soft": "#EAF1FF",
    "accent_border": "#C5D9FE",
    "ok": "#08795C",
    "ok_soft": "#E5F7F0",
    "ok_border": "#BCEAD8",
    "warn": "#9C5709",
    "warn_soft": "#FDF3E3",
    "warn_border": "#F5D9A6",
    "danger": "#CF3143",
    "danger_soft": "#FDF0F2",
    "danger_border": "#F4C2C9",
    "purple": "#6D3CC8",
    "purple_soft": "#F2ECFD",
    "purple_border": "#DAC9FA",
    "stop_bg": "#DB3947",
    "stop_hover": "#C42B39",
    "stop_pressed": "#A8222E",
    "prism_bg_start": "#0D1F3E",
    "prism_bg_mid": "#122E5B",
    "prism_bg_end": "#184692",
    "plot_bg": "#FFFFFF",
    "plot_grid": "#EAF0F6",
    "plot_grid_x": "#EAF0F6",
    "plot_grid_minor": "#F3F6FA",
    "plot_axis": "#596982",
    "plot_spine": "#DFE5EF",
    "plot_tip_bg": "#121E33",
    "plot_tip_ec": "#253754",
    "plot_tip_cap": "#B8C7DE",
    "plot_tip_val": "#FFFFFF",
    "plot_legend_bg": "#FFFFFF",
    "plot_legend_ec": "#DFE5EF",
    "plot_curve": "#235FF5",
    "plot_refl": "#235FF5",
    "plot_colors": ("#235FF5", "#08795C", "#7C3AED", "#D97706", "#CF3143"),
    "icon": "#596982",
    "icon_strong": "#15233A",
    "switch_off": "#CBD5E3",
}

DARK = {
    "name": "dark",
    "topnav": "#0B1422",
    "topnav_border": "#1E2C40",
    "topnav_active_top": "#0D192E",
    "topnav_active_bot": "#162B4F",
    "topnav_active_bar": "#6397FF",
    "topnav_text": "#A6B7CF",
    "topnav_text_hover": "#EDF2FC",
    "topnav_text_active": "#FFFFFF",
    "topnav_disabled": "#556985",
    "topnav_divider": "#223247",
    "canvas": "#090F1A",
    "surface": "#121D2C",
    "elevated": "#182537",
    "sunken": "#0E1725",
    "hover": "#1B2A3F",
    "selected": "#1A3355",
    "border": "#29394E",
    "border_subtle": "#1F2D40",
    "border_strong": "#3A4E69",
    "text1": "#EDF2FC",
    "text2": "#B4C2D6",
    "text3": "#8698B0",
    "accent": "#85B6FF",
    "accent_solid": "#205BE5",
    "accent_solid_hover": "#2E6BF5",
    "accent_solid_pressed": "#1A4EC7",
    "accent_soft": "#172D4D",
    "accent_border": "#284B7E",
    "ok": "#5CE0BA",
    "ok_soft": "#112F2B",
    "ok_border": "#1D564B",
    "warn": "#F6B458",
    "warn_soft": "#312515",
    "warn_border": "#614722",
    "danger": "#F87171",
    "danger_soft": "#321822",
    "danger_border": "#6A293A",
    "purple": "#B99AFF",
    "purple_soft": "#251E3F",
    "purple_border": "#48387A",
    "stop_bg": "#DB3947",
    "stop_hover": "#E54856",
    "stop_pressed": "#BE2C39",
    "prism_bg_start": "#0D1E3A",
    "prism_bg_mid": "#122B56",
    "prism_bg_end": "#184692",
    "plot_bg": "#121D2C",
    "plot_grid": "#1E2D42",
    "plot_grid_x": "#1E2D42",
    "plot_grid_minor": "#182436",
    "plot_axis": "#B4C2D6",
    "plot_spine": "#29394E",
    "plot_tip_bg": "#1A2B46",
    "plot_tip_ec": "#2E4468",
    "plot_tip_cap": "#B4C2D6",
    "plot_tip_val": "#FFFFFF",
    "plot_legend_bg": "#182537",
    "plot_legend_ec": "#29394E",
    "plot_curve": "#639DFF",
    "plot_refl": "#639DFF",
    "plot_colors": ("#639DFF", "#5CE0BA", "#B99AFF", "#F6B458", "#F87171"),
    "icon": "#B4C2D6",
    "icon_strong": "#EDF2FC",
    "switch_off": "#32445C",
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
    if isinstance(dark, str):
        want = dark.strip().lower() in ("dark", "1", "true", "night")
    else:
        want = bool(dark)
    if want == _dark:
        if persist:
            save_preference()
        return
    _dark = want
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
    """Paint crisp 2x linear vector glyphs matching the Lucide design language."""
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
    stroke = max(2.2, px * 0.082)
    pen = QPen(c, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    u = px / 24.0

    if kind == "sun":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 4.0 * u, 4.0 * u)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            painter.drawLine(
                QPointF((12 + math.cos(rad) * 7.2) * u, (12 + math.sin(rad) * 7.2) * u),
                QPointF((12 + math.cos(rad) * 9.8) * u, (12 + math.sin(rad) * 9.8) * u),
            )
    elif kind == "moon":
        path = QPainterPath()
        outer_r = 8.4 * u
        cx, cy = 12.0 * u, 12.0 * u
        path.addEllipse(QPointF(cx, cy), outer_r, outer_r)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + outer_r * 0.44, cy - outer_r * 0.36), outer_r * 0.82, outer_r * 0.82)
        painter.drawPath(path.subtracted(cut))
    elif kind == "sliders":
        # Lucide sliders-horizontal (top nav settings icon)
        painter.drawLine(QPointF(4 * u, 8 * u), QPointF(10 * u, 8 * u))
        painter.drawLine(QPointF(14 * u, 8 * u), QPointF(20 * u, 8 * u))
        painter.drawEllipse(QPointF(12 * u, 8 * u), 2.1 * u, 2.1 * u)
        painter.drawLine(QPointF(4 * u, 16 * u), QPointF(12 * u, 16 * u))
        painter.drawLine(QPointF(16 * u, 16 * u), QPointF(20 * u, 16 * u))
        painter.drawEllipse(QPointF(14 * u, 16 * u), 2.1 * u, 2.1 * u)
    elif kind == "cpu":
        # Lucide cpu chip icon (Device & Calibration tab)
        painter.drawRoundedRect(QRectF(6 * u, 6 * u, 12 * u, 12 * u), 2 * u, 2 * u)
        painter.drawRoundedRect(QRectF(9.5 * u, 9.5 * u, 5 * u, 5 * u), 1 * u, 1 * u)
        for pos in (9.5, 14.5):
            painter.drawLine(QPointF(pos * u, 3 * u), QPointF(pos * u, 6 * u))
            painter.drawLine(QPointF(pos * u, 18 * u), QPointF(pos * u, 21 * u))
            painter.drawLine(QPointF(3 * u, pos * u), QPointF(6 * u, pos * u))
            painter.drawLine(QPointF(18 * u, pos * u), QPointF(21 * u, pos * u))
    elif kind == "route":
        painter.drawEllipse(QPointF(6 * u, 18 * u), 2.3 * u, 2.3 * u)
        painter.drawEllipse(QPointF(18 * u, 6 * u), 2.3 * u, 2.3 * u)
        path = QPainterPath(QPointF(8.5 * u, 18 * u))
        path.cubicTo(QPointF(15 * u, 18 * u), QPointF(9 * u, 6 * u), QPointF(15.5 * u, 6 * u))
        painter.drawPath(path)
    elif kind == "waves":
        for yy in (8.0, 12.0, 16.0):
            path = QPainterPath(QPointF(3.5 * u, yy * u))
            path.quadTo(QPointF(6.5 * u, (yy - 2.2) * u), QPointF(9.2 * u, yy * u))
            path.quadTo(QPointF(12.0 * u, (yy + 2.2) * u), QPointF(14.8 * u, yy * u))
            path.quadTo(QPointF(17.5 * u, (yy - 2.2) * u), QPointF(20.5 * u, yy * u))
            painter.drawPath(path)
    elif kind == "angle":
        painter.drawPolyline(QPointF(19 * u, 19 * u), QPointF(5 * u, 19 * u), QPointF(17 * u, 6 * u))
        arc = QPainterPath()
        arc.moveTo(QPointF(11.5 * u, 19 * u))
        arc.quadTo(QPointF(11.8 * u, 14.8 * u), QPointF(9.6 * u, 13.8 * u))
        painter.drawPath(arc)
    elif kind == "arrows_h":
        painter.drawLine(QPointF(4 * u, 12 * u), QPointF(20 * u, 12 * u))
        painter.drawPolyline(QPointF(7.5 * u, 8.5 * u), QPointF(4 * u, 12 * u), QPointF(7.5 * u, 15.5 * u))
        painter.drawPolyline(QPointF(16.5 * u, 8.5 * u), QPointF(20 * u, 12 * u), QPointF(16.5 * u, 15.5 * u))
    elif kind == "ruler":
        path = QPainterPath()
        path.moveTo(QPointF(16.5 * u, 3.5 * u))
        path.lineTo(QPointF(20.5 * u, 7.5 * u))
        path.lineTo(QPointF(7.5 * u, 20.5 * u))
        path.lineTo(QPointF(3.5 * u, 16.5 * u))
        path.closeSubpath()
        painter.drawPath(path)
        for off in (7.0, 10.5, 14.0):
            painter.drawLine(QPointF(off * u, (21.0 - off) * u), QPointF((off + 1.8) * u, (22.8 - off) * u))
    elif kind == "alert":
        path = QPainterPath()
        path.moveTo(QPointF(12 * u, 4 * u))
        path.lineTo(QPointF(21 * u, 19.5 * u))
        path.lineTo(QPointF(3 * u, 19.5 * u))
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(12 * u, 9.5 * u), QPointF(12 * u, 13.8 * u))
        painter.drawPoint(QPointF(12 * u, 16.8 * u))
    elif kind == "close":
        painter.drawLine(QPointF(6 * u, 6 * u), QPointF(18 * u, 18 * u))
        painter.drawLine(QPointF(18 * u, 6 * u), QPointF(6 * u, 18 * u))
    elif kind == "refresh":
        painter.drawArc(QRectF(4.5 * u, 4.5 * u, 15 * u, 15 * u), 35 * 16, 290 * 16)
        painter.drawPolyline(QPointF(15.5 * u, 4.2 * u), QPointF(19.5 * u, 5.2 * u), QPointF(18.5 * u, 9.2 * u))
    elif kind == "corner_down_right":
        painter.drawPolyline(QPointF(6 * u, 5 * u), QPointF(6 * u, 15 * u), QPointF(19 * u, 15 * u))
        painter.drawPolyline(QPointF(15 * u, 11 * u), QPointF(19 * u, 15 * u), QPointF(15 * u, 19 * u))
    elif kind == "radio_signal":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 1.8 * u, 1.8 * u)
        painter.drawArc(QRectF(7.2 * u, 7.2 * u, 9.6 * u, 9.6 * u), 135 * 16, 90 * 16)
        painter.drawArc(QRectF(7.2 * u, 7.2 * u, 9.6 * u, 9.6 * u), -45 * 16, 90 * 16)
        painter.drawArc(QRectF(3.8 * u, 3.8 * u, 16.4 * u, 16.4 * u), 135 * 16, 90 * 16)
        painter.drawArc(QRectF(3.8 * u, 3.8 * u, 16.4 * u, 16.4 * u), -45 * 16, 90 * 16)
    elif kind == "zoom_in":
        painter.drawEllipse(QPointF(10.5 * u, 10.5 * u), 6.2 * u, 6.2 * u)
        painter.drawLine(QPointF(15.2 * u, 15.2 * u), QPointF(20 * u, 20 * u))
        painter.drawLine(QPointF(8.0 * u, 10.5 * u), QPointF(13.0 * u, 10.5 * u))
        painter.drawLine(QPointF(10.5 * u, 8.0 * u), QPointF(10.5 * u, 13.0 * u))
    elif kind == "zoom_out":
        painter.drawEllipse(QPointF(10.5 * u, 10.5 * u), 6.2 * u, 6.2 * u)
        painter.drawLine(QPointF(15.2 * u, 15.2 * u), QPointF(20 * u, 20 * u))
        painter.drawLine(QPointF(8.0 * u, 10.5 * u), QPointF(13.0 * u, 10.5 * u))
    elif kind == "check_circle":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 8.5 * u, 8.5 * u)
        painter.drawPolyline(QPointF(8.3 * u, 12.2 * u), QPointF(10.9 * u, 14.8 * u), QPointF(15.8 * u, 9.6 * u))
    elif kind == "stop_square":
        painter.setPen(Qt.NoPen)
        painter.setBrush(c)
        painter.drawRoundedRect(QRectF(5.0 * u, 5.0 * u, 14.0 * u, 14.0 * u), 2.5 * u, 2.5 * u)
    elif kind == "stop_outline":
        painter.drawRoundedRect(QRectF(5.5 * u, 5.5 * u, 13 * u, 13 * u), 2.4 * u, 2.4 * u)
    elif kind == "more":
        painter.setPen(Qt.NoPen)
        painter.setBrush(c)
        for cx_d in (6.0, 12.0, 18.0):
            painter.drawEllipse(QPointF(cx_d * u, 12.0 * u), 1.65 * u, 1.65 * u)
    elif kind == "arrow_up":
        painter.drawLine(QPointF(12 * u, 19 * u), QPointF(12 * u, 5 * u))
        painter.drawPolyline(QPointF(7 * u, 10 * u), QPointF(12 * u, 5 * u), QPointF(17 * u, 10 * u))
    elif kind == "arrow_down":
        painter.drawLine(QPointF(12 * u, 5 * u), QPointF(12 * u, 19 * u))
        painter.drawPolyline(QPointF(7 * u, 14 * u), QPointF(12 * u, 19 * u), QPointF(17 * u, 14 * u))
    elif kind == "git_compare":
        painter.drawEllipse(QPointF(6 * u, 6 * u), 2.3 * u, 2.3 * u)
        painter.drawEllipse(QPointF(18 * u, 18 * u), 2.3 * u, 2.3 * u)
        painter.drawPolyline(QPointF(6 * u, 8.5 * u), QPointF(6 * u, 16 * u), QPointF(13 * u, 16 * u))
        painter.drawPolyline(QPointF(11 * u, 13.5 * u), QPointF(13.5 * u, 16 * u), QPointF(11 * u, 18.5 * u))
        painter.drawPolyline(QPointF(18 * u, 15.5 * u), QPointF(18 * u, 8 * u), QPointF(11 * u, 8 * u))
        painter.drawPolyline(QPointF(13 * u, 5.5 * u), QPointF(10.5 * u, 8 * u), QPointF(13 * u, 10.5 * u))
    elif kind == "send":
        path = QPainterPath()
        path.moveTo(QPointF(21 * u, 3 * u))
        path.lineTo(QPointF(14.5 * u, 21 * u))
        path.lineTo(QPointF(10.5 * u, 13.5 * u))
        path.lineTo(QPointF(3 * u, 9.5 * u))
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(21 * u, 3 * u), QPointF(10.5 * u, 13.5 * u))
    elif kind == "eye":
        path = QPainterPath()
        path.moveTo(QPointF(2.5 * u, 12 * u))
        path.quadTo(QPointF(12 * u, 4.2 * u), QPointF(21.5 * u, 12 * u))
        path.quadTo(QPointF(12 * u, 19.8 * u), QPointF(2.5 * u, 12 * u))
        painter.drawPath(path)
        painter.drawEllipse(QPointF(12 * u, 12 * u), 2.7 * u, 2.7 * u)
    elif kind == "external_link":
        painter.drawPolyline(QPointF(14 * u, 4 * u), QPointF(20 * u, 4 * u), QPointF(20 * u, 10 * u))
        painter.drawLine(QPointF(10 * u, 14 * u), QPointF(20 * u, 4 * u))
        painter.drawPolyline(
            QPointF(18 * u, 13.5 * u), QPointF(18 * u, 19.5 * u),
            QPointF(4.5 * u, 19.5 * u), QPointF(4.5 * u, 6 * u), QPointF(10.5 * u, 6 * u),
        )
    elif kind in ("arrow_left", "back", "backward"):
        painter.drawLine(QPointF(19 * u, 12 * u), QPointF(5 * u, 12 * u))
        painter.drawPolyline(QPointF(10.5 * u, 6.5 * u), QPointF(5 * u, 12 * u), QPointF(10.5 * u, 17.5 * u))
    elif kind in ("arrow_right", "forward"):
        painter.drawLine(QPointF(5 * u, 12 * u), QPointF(19 * u, 12 * u))
        painter.drawPolyline(QPointF(13.5 * u, 6.5 * u), QPointF(19 * u, 12 * u), QPointF(13.5 * u, 17.5 * u))
    elif kind == "edit":
        path = QPainterPath()
        path.moveTo(QPointF(16.5 * u, 3.8 * u))
        path.lineTo(QPointF(20.2 * u, 7.5 * u))
        path.lineTo(QPointF(8.2 * u, 19.5 * u))
        path.lineTo(QPointF(4.0 * u, 20.0 * u))
        path.lineTo(QPointF(4.5 * u, 15.8 * u))
        path.closeSubpath()
        painter.drawPath(path)
    elif kind == "lock":
        painter.drawRoundedRect(QRectF(5 * u, 11 * u, 14 * u, 9.5 * u), 2 * u, 2 * u)
        arc = QPainterPath()
        arc.moveTo(QPointF(8 * u, 11 * u))
        arc.lineTo(QPointF(8 * u, 7.5 * u))
        arc.arcTo(QRectF(8 * u, 3.5 * u, 8 * u, 8 * u), 180, -180)
        arc.lineTo(QPointF(16 * u, 11 * u))
        painter.drawPath(arc)
    elif kind == "check":
        painter.drawPolyline(QPointF(5.0 * u, 12.5 * u), QPointF(9.8 * u, 17.2 * u), QPointF(19.2 * u, 7.2 * u))
    elif kind == "chevron_down":
        painter.drawPolyline(QPointF(6.5 * u, 9.5 * u), QPointF(12.0 * u, 15.0 * u), QPointF(17.5 * u, 9.5 * u))
    elif kind == "chevron_up":
        painter.drawPolyline(QPointF(6.5 * u, 14.5 * u), QPointF(12.0 * u, 9.0 * u), QPointF(17.5 * u, 14.5 * u))
    elif kind == "chevron_left":
        painter.drawPolyline(QPointF(14.5 * u, 6.5 * u), QPointF(9.0 * u, 12.0 * u), QPointF(14.5 * u, 17.5 * u))
    elif kind == "chevron_right":
        painter.drawPolyline(QPointF(9.5 * u, 6.5 * u), QPointF(15.0 * u, 12.0 * u), QPointF(9.5 * u, 17.5 * u))
    elif kind == "shuffle":
        painter.drawPolyline(QPointF(16.5 * u, 4.5 * u), QPointF(20.0 * u, 8.0 * u), QPointF(16.5 * u, 11.5 * u))
        painter.drawPolyline(QPointF(16.5 * u, 12.5 * u), QPointF(20.0 * u, 16.0 * u), QPointF(16.5 * u, 19.5 * u))
        p1 = QPainterPath(QPointF(4.0 * u, 8.0 * u))
        p1.cubicTo(QPointF(10.5 * u, 8.0 * u), QPointF(12.5 * u, 16.0 * u), QPointF(19.5 * u, 16.0 * u))
        painter.drawPath(p1)
        p2 = QPainterPath(QPointF(4.0 * u, 16.0 * u))
        p2.cubicTo(QPointF(10.5 * u, 16.0 * u), QPointF(12.5 * u, 8.0 * u), QPointF(19.5 * u, 8.0 * u))
        painter.drawPath(p2)
    elif kind == "box":
        poly = QPainterPath()
        poly.moveTo(QPointF(12.0 * u, 3.2 * u))
        poly.lineTo(QPointF(20.0 * u, 7.8 * u))
        poly.lineTo(QPointF(20.0 * u, 16.2 * u))
        poly.lineTo(QPointF(12.0 * u, 20.8 * u))
        poly.lineTo(QPointF(4.0 * u, 16.2 * u))
        poly.lineTo(QPointF(4.0 * u, 7.8 * u))
        poly.closeSubpath()
        painter.drawPath(poly)
        painter.drawPolyline(QPointF(4.2 * u, 8.0 * u), QPointF(12.0 * u, 12.4 * u), QPointF(19.8 * u, 8.0 * u))
        painter.drawLine(QPointF(12.0 * u, 12.4 * u), QPointF(12.0 * u, 20.6 * u))
    elif kind == "loader":
        painter.drawArc(QRectF(4.5 * u, 4.5 * u, 15 * u, 15 * u), 45 * 16, 260 * 16)
    elif kind == "pause_circle":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 8.5 * u, 8.5 * u)
        painter.drawLine(QPointF(10.0 * u, 8.8 * u), QPointF(10.0 * u, 15.2 * u))
        painter.drawLine(QPointF(14.0 * u, 8.8 * u), QPointF(14.0 * u, 15.2 * u))
    elif kind == "target":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 8.2 * u, 8.2 * u)
        painter.drawLine(QPointF(12 * u, 3.8 * u), QPointF(12 * u, 7.2 * u))
        painter.drawLine(QPointF(12 * u, 16.8 * u), QPointF(12 * u, 20.2 * u))
        painter.drawLine(QPointF(3.8 * u, 12 * u), QPointF(7.2 * u, 12 * u))
        painter.drawLine(QPointF(16.8 * u, 12 * u), QPointF(20.2 * u, 12 * u))
    elif kind == "book":
        left = QPainterPath(QPointF(12 * u, 6.2 * u))
        left.quadTo(QPointF(8 * u, 4.5 * u), QPointF(3.5 * u, 5.5 * u))
        left.lineTo(QPointF(3.5 * u, 18.5 * u))
        left.quadTo(QPointF(8 * u, 17.5 * u), QPointF(12 * u, 19.2 * u))
        painter.drawPath(left)
        right = QPainterPath(QPointF(12 * u, 6.2 * u))
        right.quadTo(QPointF(16 * u, 4.5 * u), QPointF(20.5 * u, 5.5 * u))
        right.lineTo(QPointF(20.5 * u, 18.5 * u))
        right.quadTo(QPointF(16 * u, 17.5 * u), QPointF(12 * u, 19.2 * u))
        painter.drawPath(right)
        painter.drawLine(QPointF(12 * u, 6.2 * u), QPointF(12 * u, 19.2 * u))
    elif kind == "calculator":
        painter.drawRoundedRect(QRectF(5 * u, 3.5 * u, 14 * u, 17 * u), 2 * u, 2 * u)
        painter.drawRoundedRect(QRectF(8 * u, 6.5 * u, 8 * u, 3.5 * u), 1 * u, 1 * u)
        for gx in (8.8, 12.0, 15.2):
            for gy in (13.2, 16.6):
                painter.drawPoint(QPointF(gx * u, gy * u))
    elif kind == "info_circle":
        painter.drawEllipse(QPointF(12 * u, 12 * u), 8.5 * u, 8.5 * u)
        painter.drawLine(QPointF(12 * u, 11.2 * u), QPointF(12 * u, 16.2 * u))
        painter.drawPoint(QPointF(12 * u, 8.0 * u))
    elif kind == "chart_line":
        painter.drawPolyline(QPointF(4.5 * u, 5 * u), QPointF(4.5 * u, 19 * u), QPointF(19.5 * u, 19 * u))
        painter.drawPolyline(
            QPointF(7.5 * u, 14.5 * u), QPointF(11.0 * u, 10.5 * u),
            QPointF(14.2 * u, 13.0 * u), QPointF(18.5 * u, 7.5 * u),
        )
    elif kind == "shield_check":
        sh = QPainterPath(QPointF(12.0 * u, 3.2 * u))
        sh.lineTo(QPointF(19.2 * u, 6.2 * u))
        sh.lineTo(QPointF(19.2 * u, 11.6 * u))
        sh.quadTo(QPointF(19.2 * u, 17.2 * u), QPointF(12.0 * u, 20.8 * u))
        sh.quadTo(QPointF(4.8 * u, 17.2 * u), QPointF(4.8 * u, 11.6 * u))
        sh.lineTo(QPointF(4.8 * u, 6.2 * u))
        sh.closeSubpath()
        painter.drawPath(sh)
        painter.drawPolyline(QPointF(9.0 * u, 12.0 * u), QPointF(11.2 * u, 14.2 * u), QPointF(15.4 * u, 9.8 * u))
    elif kind == "arrow_left_right":
        painter.drawLine(QPointF(4.5 * u, 8.5 * u), QPointF(19.5 * u, 8.5 * u))
        painter.drawPolyline(QPointF(16.0 * u, 5.2 * u), QPointF(19.5 * u, 8.5 * u), QPointF(16.0 * u, 11.8 * u))
        painter.drawLine(QPointF(19.5 * u, 15.5 * u), QPointF(4.5 * u, 15.5 * u))
        painter.drawPolyline(QPointF(8.0 * u, 12.2 * u), QPointF(4.5 * u, 15.5 * u), QPointF(8.0 * u, 18.8 * u))
    elif kind == "plus":
        painter.drawLine(QPointF(5.5 * u, 12.0 * u), QPointF(18.5 * u, 12.0 * u))
        painter.drawLine(QPointF(12.0 * u, 5.5 * u), QPointF(12.0 * u, 18.5 * u))
    elif kind == "minus":
        painter.drawLine(QPointF(5.5 * u, 12.0 * u), QPointF(18.5 * u, 12.0 * u))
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
    folder = Path(tempfile.gettempdir()) / "mmc_ui_assets_v40" / key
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
            painter.drawRoundedRect(3, 3, 26, 26, 7, 7)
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


def _pill_qss(d):
    return """
QLabel[pill="accent"] {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
QLabel[pill="ok"] {
    background:%(ok_soft)s; color:%(ok)s; border:1px solid %(ok_border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
QLabel[pill="warn"] {
    background:%(warn_soft)s; color:%(warn)s; border:1px solid %(warn_border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
QLabel[pill="danger"] {
    background:%(danger_soft)s; color:%(danger)s; border:1px solid %(danger_border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
QLabel[pill="purple"] {
    background:%(purple_soft)s; color:%(purple)s; border:1px solid %(purple_border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
QLabel[pill="neutral"] {
    background:%(elevated)s; color:%(text2)s; border:1px solid %(border)s;
    border-radius:11px; padding:0 10px; min-height:20px; font-size:12.5px; font-weight:500;
}
""" % d


def qss_main():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QMainWindow, QWidget#centralwidget { background:%(canvas)s; }
QDialog, QMessageBox, QInputDialog { background:%(surface)s; color:%(text1)s; }
QWidget { color:%(text1)s; font-size:14px; font-weight:400; font-style:normal; }
QLabel { background:transparent; border:none; }

/* 68px Top Horizontal Navigation Bar */
QFrame#topNav {
    background:%(topnav)s; border:0; border-bottom:1px solid %(topnav_border)s;
}
QMenu {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    border-radius:10px; padding:6px; font-size:13.5px; font-weight:400;
}
QMenu::item { padding:8px 26px 8px 12px; border-radius:7px; }
QMenu::item:selected { background:%(selected)s; color:%(accent)s; font-weight:500; }
QMenu::item:disabled { color:%(text3)s; }
QMenu::separator { height:1px; background:%(border)s; margin:5px 6px; }
QMenu::icon { padding-left:4px; }
QFrame#topNav QLabel#wordmark {
    color:#FFFFFF; font-size:21px; font-weight:600; letter-spacing:0.6px;
}
QFrame#topNav QFrame#topDivider {
    background:%(topnav_divider)s; border:0;
}
QFrame#topNav QLabel#modeName {
    color:%(topnav_text)s; font-size:13.5px; font-weight:500;
}
QFrame#topNav QLabel#modeName[instrument="true"] {
    color:#5CE0BA;
}
QFrame#topNav QLabel#modeName[locked="true"] {
    color:#F6B458;
}
QPushButton#master_stop_button, QPushButton#quickStop {
    background:%(stop_bg)s; border:1px solid %(stop_bg)s; color:#FFFFFF;
    border-radius:8px; padding:0 16px; min-height:38px; max-height:38px;
    font-size:14px; font-weight:600;
}
QPushButton#master_stop_button:hover, QPushButton#quickStop:hover {
    background:%(stop_hover)s; border-color:%(stop_hover)s; color:#FFFFFF;
}
QPushButton#master_stop_button:pressed, QPushButton#quickStop:pressed {
    background:%(stop_pressed)s; border-color:%(stop_pressed)s; color:#FFFFFF;
}
QPushButton#master_stop_button:disabled, QPushButton#quickStop:disabled {
    background:rgba(219,57,71,0.42); border-color:rgba(219,57,71,0.32); color:rgba(255,255,255,0.68);
}

/* 76px Page Title Header Region */
QFrame#pageHeader { background:transparent; border:0; }
QLabel#pageTitle { color:%(text1)s; font-size:24px; font-weight:500; letter-spacing:-0.3px; }
QLabel#pageSlash { color:%(text3)s; font-size:15px; }
QLabel#pageContext { color:%(text2)s; font-size:14px; font-weight:400; }
QLabel#runIdLabel { color:%(text2)s; font-size:13px; font-weight:400; letter-spacing:0.4px; }
QFrame#headerDivider { background:%(border_strong)s; border:0; }

/* Segmented Mode Switch in Page Header & Reference Drawer */
QFrame#modeStrip, QFrame#refModeStrip {
    background:%(sunken)s; border:1px solid %(border)s; border-radius:9px;
}
QFrame#modeStrip QPushButton, QFrame#refModeStrip QPushButton {
    color:%(text2)s; background:transparent; border:1px solid transparent; border-radius:7px;
    font-weight:400; font-size:13.5px; min-height:28px; max-height:30px; padding:0 14px; outline:none;
}
QFrame#modeStrip QPushButton:hover:!checked, QFrame#refModeStrip QPushButton:hover:!checked {
    color:%(text1)s; background:%(hover)s;
}
QFrame#modeStrip QPushButton:checked, QFrame#refModeStrip QPushButton:checked {
    color:%(accent)s; background:%(surface)s; border:1px solid %(border)s; font-weight:500;
}

/* Cards & Panels (13px radius) */
QFrame#panel, QFrame#frame_9, QFrame#frame_10, QFrame#frame_2 {
    background:%(surface)s; border:1px solid %(border)s; border-radius:13px;
}
QFrame#summaryCard {
    background:transparent; border:0;
}
QFrame#infoBanner {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:9px;
}
QFrame#infoBanner QLabel { color:%(accent)s; font-size:13px; font-weight:400; }
QFrame#infoBanner[tone="warn"] {
    background:%(warn_soft)s; border:1px solid %(warn_border)s;
}
QFrame#infoBanner[tone="warn"] QLabel { color:%(warn)s; }
QFrame#infoBanner[tone="danger"] {
    background:%(danger_soft)s; border:1px solid %(danger_border)s;
}
QFrame#infoBanner[tone="danger"] QLabel { color:%(danger)s; }
QFrame#infoBanner[tone="ok"] {
    background:%(ok_soft)s; border:1px solid %(ok_border)s;
}
QFrame#infoBanner[tone="ok"] QLabel { color:%(ok)s; }

QFrame#planBar, QFrame#runBar {
    background:transparent; border:0; border-bottom:1px solid %(border)s;
}
QFrame#planFooter {
    background:transparent; border:0; border-top:1px solid %(border)s;
}
QFrame#frame_11, QFrame#frame_12, QFrame#table_frame { border:none; background:transparent; }
QGroupBox#recipeBox, QGroupBox#recipeControls { border:0; margin:0; padding:0; background:transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; border:0; }

/* Standard Buttons (38px, 7px radius) & Primary Action Buttons (46px) */
QPushButton {
    background:%(surface)s; border:1px solid %(border_strong)s; color:%(text1)s;
    font-size:14px; padding:0 14px; border-radius:7px; min-height:36px; font-weight:500; outline:none;
}
QPushButton:hover { background:%(hover)s; border-color:%(border_strong)s; }
QPushButton:pressed { background:%(selected)s; border-color:%(accent_border)s; }

QPushButton#primary, QPushButton#begin_scan_button, QPushButton#begin_scan_button_3,
QPushButton#begin_scan_button_4, QPushButton#acc_button {
    background:%(accent_solid)s; color:#FFFFFF; border:1px solid %(accent_solid)s;
    font-weight:500; font-size:14.5px;
}
QPushButton#begin_scan_button, QPushButton#begin_scan_button_3, QPushButton#begin_scan_button_4,
QPushButton[hero="true"] {
    min-height:46px; max-height:46px; border-radius:8px;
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
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s; font-weight:500;
}
QPushButton#softPrimary:hover { background:%(selected)s; border-color:%(accent)s; }
QPushButton#cancelRun, QPushButton#runStopBtn {
    background:%(surface)s; color:%(danger)s; border:1px solid %(danger_border)s;
    font-weight:500; min-height:46px; max-height:46px; border-radius:8px;
}
QPushButton#cancelRun:hover, QPushButton#runStopBtn:hover {
    background:%(danger_soft)s; border-color:%(danger)s;
}
QPushButton#link {
    background:transparent; color:%(accent)s; border:none; padding:2px 6px;
    min-height:24px; font-size:13.5px; font-weight:500;
}
QPushButton#link:hover { background:%(accent_soft)s; border-radius:6px; }
QPushButton#delete_data_button:hover {
    background:%(danger_soft)s; border-color:%(danger_border)s; color:%(danger)s;
}
QFrame#recordButtons QPushButton {
    min-height:32px; max-height:32px; padding:0 12px; font-size:13px; border-radius:7px;
    border:1px solid %(border)s;
}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#softPrimary:disabled,
QPushButton#begin_scan_button:disabled, QPushButton#begin_scan_button_3:disabled,
QPushButton#begin_scan_button_4:disabled, QPushButton#cancelRun:disabled,
QPushButton#runStopBtn:disabled, QPushButton#acc_button:disabled,
QPushButton#delete_data_button:disabled {
    background:%(elevated)s; color:%(text3)s; border-color:%(border)s;
}

/* Standard Inputs (40px height, 7px radius) */
QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:7px; padding:0 12px; min-height:38px; max-height:40px; font-size:14px; font-weight:400;
    selection-background-color:%(accent_solid)s; selection-color:#FFFFFF;
}
QComboBox:hover, QDoubleSpinBox:hover, QLineEdit:hover, QSpinBox:hover {
    border-color:%(border_strong)s;
}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QSpinBox:focus {
    border:1.5px solid %(accent)s; background:%(surface)s;
}
QComboBox:disabled, QLineEdit:read-only, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color:%(text3)s; background:%(elevated)s; border-color:%(border_subtle)s;
}
QComboBox::drop-down { width:28px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox::down-arrow:disabled { image:url("%(chev_down_dis)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    border-radius:8px; selection-background-color:%(selected)s; selection-color:%(accent)s;
    outline:0; padding:4px;
}
QComboBox[compact="true"] {
    min-height:32px; max-height:34px; font-size:13px; padding:0 10px;
}
QSpinBox[compact="true"], QDoubleSpinBox[compact="true"] {
    min-height:32px; max-height:34px; font-size:13px; padding:0 8px;
}
QAbstractSpinBox[compactSpin="true"], QDoubleSpinBox[compactSpin="true"] {
    padding:0 6px; font-size:13px;
}
QPlainTextEdit {
    background:%(surface)s; border:1px solid %(border)s; color:%(text1)s;
    font-size:13.5px; border-radius:7px; padding:8px 10px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width:24px; border:none; background:transparent;
}
QAbstractSpinBox[noButtons="true"]::up-button, QAbstractSpinBox[noButtons="true"]::down-button {
    width:0px; height:0px; border:none;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image:url("%(chev_up)s"); width:11px; height:11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image:url("%(chev_down)s"); width:11px; height:11px; }

/* Checkboxes & Radios */
QCheckBox, QRadioButton { spacing:8px; font-size:13.5px; color:%(text1)s; font-weight:400; outline:none; }
QCheckBox::indicator { width:17px; height:17px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QCheckBox::indicator:disabled { image:url("%(chk_off_dis)s"); }
QCheckBox::indicator:checked:disabled { image:url("%(chk_on_dis)s"); }
QRadioButton::indicator { width:17px; height:17px; image:url("%(radio_off)s"); }
QRadioButton::indicator:checked { image:url("%(radio_on)s"); }
QTableView QCheckBox { padding-left:14px; }

/* Typography & Semantic Labels */
QLabel#headline { font-size:22px; font-weight:500; color:#FFFFFF; }
QLabel#heading, QLabel#plotTitle { font-size:17px; font-weight:500; color:%(text1)s; }
QLabel#subHeading { font-size:15px; font-weight:500; color:%(text1)s; }
QLabel#sectionHeading { font-size:13.5px; font-weight:500; color:%(accent)s; padding:3px 0; }
QLabel#errorText { color:%(danger)s; font-size:13px; font-weight:400; }
QLabel#errorText[tone="warn"] { color:%(warn)s; }
QLabel#errorText[tone="ok"] { color:%(ok)s; }
QLabel#fieldCaption { color:%(text2)s; font-size:12.5px; font-weight:400; }
QLabel#key { color:%(text2)s; font-size:13px; font-weight:400; }
QLabel#hint { color:%(text2)s; font-size:13px; }
QLabel#positive { color:%(ok)s; font-weight:500; font-size:13px; }
QLabel#positive[ready="false"] { color:%(warn)s; }
QLabel#number { color:%(accent)s; font-size:19px; font-weight:500; }
QLabel#datum { color:%(text1)s; font-size:13.5px; font-weight:500; }
QLabel#emptyPlot { font-size:15px; font-weight:500; color:%(text2)s; }

QLabel#runHint {
    background:transparent; padding:0; color:%(accent)s; font-size:13px; font-weight:500;
}
QLabel#runHint[attention="true"] { color:%(warn)s; }
QLabel#runHint[confirmed="true"] { color:%(accent)s; }

/* 5-Column Core Live Readout Strip (30px readings) */
QFrame#statistics {
    background:transparent; border:0; border-bottom:1px solid %(border)s;
}
QFrame#statistics QLabel#wavelength { font-size:29px; font-weight:400; color:%(accent)s; }
QFrame#statistics QLabel#electric { font-size:29px; font-weight:400; color:%(text1)s; }
QFrame#statistics QLabel#measure { font-size:29px; font-weight:400; color:%(text1)s; }
QFrame#statistics QLabel#key { color:%(text2)s; font-size:12.5px; font-weight:400; }
QFrame#statistics QLabel#unit { color:%(text2)s; font-size:14px; font-weight:400; }
QFrame#rule { background:%(border)s; border:none; }

/* Progress & Controls */
QFrame#progress QLabel#heading { font-size:14px; font-weight:500; }
QFrame#progress QLabel#number { font-size:14px; font-weight:500; color:%(text1)s; }
QFrame#progress QLabel#heading[completed="true"] { color:%(ok)s; }
QFrame#controls QPushButton { min-height:44px; max-height:46px; font-size:13.5px; border-radius:8px; padding:0 10px; }
QProgressBar { border:0; background:%(sunken)s; border-radius:3.5px; text-align:center; }
QProgressBar::chunk { background:%(accent_solid)s; border-radius:3.5px; }
QProgressBar[completed="true"]::chunk { background:%(ok)s; }

/* Tables & Tabs */
QTabWidget::pane { border:0; background:transparent; }
QTabBar { outline:none; }
QTabBar::tab {
    border:0; border-bottom:2.5px solid transparent; font-size:14.5px; outline:none;
    color:%(text2)s; background:transparent; font-weight:400; margin:0 14px; padding:16px 0 14px 0;
}
QTabBar::tab:first { margin-left:22px; }
QTabBar::tab:hover:!selected { color:%(text1)s; }
QTabBar::tab:selected { color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; }

QFrame#runBar QPushButton#link[checkable="true"] {
    font-size:14.5px; min-height:56px; border-radius:0; padding:0 4px;
    color:%(text2)s; border-bottom:2.5px solid transparent; font-weight:400;
}
QFrame#runBar QPushButton#link[checkable="true"]:checked {
    color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; background:transparent;
}
QFrame#runBar QLabel#planCount, QFrame#planBar QLabel#planCount {
    color:%(accent)s; background:%(accent_soft)s; border:1px solid %(accent_border)s;
    font-size:12px; font-weight:500; border-radius:10px; padding:0 9px; min-height:20px;
}
QFrame#runBar QPushButton#locateBtn {
    background:transparent; border:none; color:%(text2)s; padding:4px 8px;
    min-height:28px; font-size:13px; font-weight:500;
}
QFrame#runBar QPushButton#locateBtn:hover { color:%(accent)s; background:%(accent_soft)s; border-radius:6px; }

QTableView, QTableWidget {
    outline:none; font-weight:400; color:%(text1)s; font-size:13.5px;
    background:transparent; alternate-background-color:transparent;
    selection-background-color:%(selected)s; selection-color:%(text1)s; border:0;
    gridline-color:%(border_subtle)s;
}
QTableView::item, QTableWidget::item {
    border:0; border-bottom:1px solid %(border_subtle)s; padding:4px 8px;
}
QTableView[aligned="true"]::item { padding:0 6px 0 14px; }
QTableView::item:hover:!selected, QTableWidget::item:hover:!selected { background:%(hover)s; }
QTableView::item:selected, QTableWidget::item:selected { background:%(selected)s; }
QHeaderView::section, QTableCornerButton::section {
    background:%(elevated)s; color:%(text2)s; border:none;
    border-top:1px solid %(border)s; border-bottom:1px solid %(border)s;
    font-size:12.5px; font-weight:500; padding:6px 8px;
}

/* Toolbar & Menus */
QToolBar { background:transparent; border:none; spacing:4px; }
QToolBar::separator { background:%(border)s; margin:7px 6px; width:1px; }
QToolButton {
    background:transparent; border:1px solid transparent; border-radius:6px;
    padding:1px 6px; color:%(text2)s; font-size:12.5px; font-weight:500; outline:none;
}
QToolButton[iconRowBtn="true"] {
    background:%(surface)s; border:1px solid %(border)s; border-radius:7px;
    padding:0; min-width:28px; min-height:28px;
}
QToolButton[iconRowBtn="true"]:hover:enabled {
    background:%(hover)s; border-color:%(border_strong)s;
}
QToolButton[iconRowBtn="true"]:disabled {
    background:%(elevated)s; border-color:%(border_subtle)s;
}
QToolButton:hover { background:%(hover)s; color:%(text1)s; }
QToolButton:checked { background:%(accent_soft)s; border-color:%(accent_border)s; color:%(accent)s; }
QMenu {
    background:%(surface)s; border:1px solid %(border)s;
    border-radius:11px; padding:6px; color:%(text1)s;
}
QMenu::item { padding:9px 22px 9px 14px; border-radius:7px; font-size:13.5px; font-weight:400; }
QMenu::item:selected { background:%(selected)s; color:%(accent)s; font-weight:500; }
QMenu::item:disabled { color:%(text3)s; }
QMenu::separator { height:1px; background:%(border)s; margin:5px 8px; }

/* Scrollbars */
QScrollBar:vertical { background:transparent; width:7px; margin:3px 1px; }
QScrollBar::handle:vertical { background:%(border_strong)s; border-radius:3.5px; min-height:30px; }
QScrollBar::handle:vertical:hover { background:%(text3)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QScrollBar:horizontal { background:transparent; height:7px; margin:1px 3px; }
QScrollBar::handle:horizontal { background:%(border_strong)s; border-radius:3.5px; min-width:30px; }
QScrollBar::handle:horizontal:hover { background:%(text3)s; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:none; }

/* 46px Bottom Status Bar */
QFrame#bottom { background:transparent; border:0; }
QFrame#bottom QLabel { color:%(text2)s; font-size:12.5px; font-weight:400; }
""" % d


def qss_library():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QDialog, QMessageBox, QInputDialog { background:%(surface)s; color:%(text1)s; }
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:13px; }
QFrame#libraryHeader {
    background:transparent; border:0; border-bottom:1px solid %(border)s;
}
QFrame#libraryFooter {
    border-bottom-left-radius:13px; border-bottom-right-radius:13px;
    background:transparent; border-top:1px solid %(border)s;
}
QFrame#iconBadge {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:10px;
}
QFrame#rangeCard {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:10px;
}
QFrame#infoBanner {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:9px;
}
QFrame#infoBanner QLabel { color:%(accent)s; font-size:13px; font-weight:400; }
QFrame#rule { background:%(border)s; border:0; }
QListWidget { background:transparent; border:0; border-top:1px solid %(border)s; outline:none; }
QListWidget::item { border:0; border-bottom:1px solid %(border_subtle)s; }
QListWidget::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget::item:hover:!selected { background:%(hover)s; }
QLabel#listName { font-weight:500; font-size:14.5px; color:%(text1)s; }
QLabel#recipeName { color:%(text1)s; font-size:19px; font-weight:500; }
QLabel#version {
    font-size:12px; font-weight:400; color:%(text2)s; background:%(elevated)s;
    border:1px solid %(border)s; border-radius:6px; padding:0 8px;
}
QLabel#bandHead {
    color:%(text2)s; background:%(elevated)s; border-bottom:1px solid %(border)s;
    padding:9px 12px; font-size:12.5px; font-weight:500;
}
QLabel#bandCell { padding:9px 12px; color:%(text1)s; font-weight:400; }
QFrame#bandTable { background:%(surface)s; border:1px solid %(border)s; border-radius:9px; }
QFrame#angles { background:transparent; border:0; }
QPushButton#angle {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    padding:0 11px; font-size:12.5px; font-weight:500; border-radius:6px; min-height:26px; max-height:28px; outline:none;
}
QPushButton#angle:hover { background:%(selected)s; border-color:%(accent)s; }
QPushButton#link { background:transparent; color:%(accent)s; border:0; padding:3px 8px; min-height:26px; font-weight:500; }
QPushButton#link:hover { background:%(accent_soft)s; border-radius:6px; }
QPushButton#link:disabled { color:%(text3)s; }
QPushButton#mutedLink { background:transparent; color:%(text2)s; border:0; padding:4px 10px; min-height:32px; font-weight:500; }
QPushButton#mutedLink:hover { color:%(danger)s; background:%(danger_soft)s; border-radius:6px; }
QPushButton#mutedLink:disabled { color:%(text3)s; }
QPushButton#addBandBtn {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    border-radius:7px; padding:0 12px; min-height:32px; max-height:34px; font-size:13px; font-weight:500;
}
QPushButton#addBandBtn:hover { background:%(hover)s; }
QToolButton { color:%(text2)s; }
QToolButton#rowMore {
    color:%(text2)s; font-size:13px; border:1px solid %(border_strong)s; background:%(surface)s;
    border-radius:7px; padding:4px 8px; min-height:34px; min-width:34px;
}
QToolButton#rowMore[bare="true"] {
    border:1px solid transparent; background:transparent; min-height:26px; min-width:28px; padding:2px 6px;
}
QToolButton#rowMore:hover { color:%(text1)s; background:%(hover)s; }
QToolButton::menu-indicator { image:none; }
QPlainTextEdit {
    font-size:13.5px; background:%(surface)s; color:%(text1)s;
    border:1px solid %(border)s; padding:6px 12px; border-radius:7px;
}
QPlainTextEdit:focus { border:1.5px solid %(accent)s; }
QTabWidget::pane { border:0; border-top:1px solid %(border)s; background:transparent; }
QTabBar::tab {
    background:transparent; color:%(text2)s; padding:12px 0; margin:0 14px;
    border-bottom:2.5px solid transparent; font-size:14.5px; font-weight:400;
}
QTabBar::tab:first { margin-left:24px; }
QTabBar::tab:selected { color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; }
""" % d


def qss_history():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QDialog, QMessageBox, QInputDialog { background:%(surface)s; color:%(text1)s; }
QFrame#panel, QFrame#emptyHistoryPanel {
    background:%(surface)s; border:1px solid %(border)s; border-radius:13px;
}
QListWidget#runList { border:0; border-top:1px solid %(border)s; background:transparent; outline:0; }
QListWidget#runList::item { border-bottom:1px solid %(border_subtle)s; }
QListWidget#runList::item:selected { background:%(selected)s; border-left:3px solid %(accent)s; }
QListWidget#runList::item:hover:!selected { background:%(hover)s; }
QLabel#listName { font-weight:500; font-size:14.5px; color:%(text1)s; }
QLabel#historyTitle { font-weight:500; font-size:20px; color:%(text1)s; }
QLabel#rawPlotHeading { font-weight:500; font-size:16px; color:%(text1)s; }
QLabel#problemText { padding:6px 12px; color:%(danger)s; font-size:13px; font-weight:500; }
QFrame#historyTools { border-top:1px solid %(border)s; background:transparent; }
QFrame#historyFooter, QFrame#detailsFooter {
    background:transparent; border-top:1px solid %(border)s;
    border-bottom-left-radius:13px; border-bottom-right-radius:13px;
}
QPushButton#pageNavBtn {
    background:%(surface)s; border:1px solid %(border)s; color:%(text1)s;
    border-radius:6px; min-height:28px; max-height:28px; min-width:28px; max-width:28px;
    padding:0; font-size:15px; font-weight:500;
}
QPushButton#pageNavBtn:hover { background:%(hover)s; border-color:%(border_strong)s; }
QPushButton#pageNavBtn:disabled { background:%(elevated)s; color:%(text3)s; border-color:%(border_subtle)s; }
QPushButton#cornerAction {
    background:%(surface)s; border:1px solid %(border_strong)s; color:%(text1)s;
    border-radius:7px; min-height:30px; max-height:32px; padding:0 12px; font-size:13px; font-weight:500; outline:none;
}
QPushButton#cornerAction:hover { background:%(hover)s; }
QPushButton#cornerAction:disabled { background:%(elevated)s; color:%(text3)s; border-color:%(border)s; }
QPushButton#link { background:transparent; border:none; padding:2px 8px; min-height:26px; color:%(accent)s; font-weight:500; font-size:13px; outline:none; }
QPushButton#link:hover { background:%(accent_soft)s; border-radius:6px; }
QPushButton#link:disabled { color:%(text3)s; }
QFrame#metrics { background:%(sunken)s; border:1px solid %(border)s; border-radius:8px; }
QPushButton#metric {
    border:1px solid transparent; background:transparent; color:%(text2)s;
    border-radius:6px; padding:0 12px; min-height:26px; max-height:28px; font-weight:400; font-size:13px; outline:none;
}
QPushButton#metric:hover:!checked { color:%(text1)s; background:%(hover)s; }
QPushButton#metric:checked {
    background:%(surface)s; color:%(accent)s; border:1px solid %(border)s; font-weight:500;
}
QTabWidget::pane { border:0; background:transparent; }
QTabBar::tab {
    background:transparent; padding:14px 0; margin:0 14px; color:%(text2)s;
    border-bottom:2.5px solid transparent; font-size:14.5px; font-weight:400;
}
QTabBar::tab:first { margin-left:22px; }
QTabBar::tab:selected { color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; }
QTableView::item { border-bottom:1px solid %(border_subtle)s; }
""" % d


def qss_device():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QDialog, QMessageBox, QInputDialog { background:%(surface)s; color:%(text1)s; }
QFrame#panel { background:%(surface)s; border:1px solid %(border)s; border-radius:13px; }
QFrame#deviceHeader {
    background:transparent; border:0; border-bottom:1px solid %(border)s;
}
QTabWidget::pane { border:0; border-top:1px solid %(border)s; background:transparent; }
QTabBar::tab {
    background:transparent; color:%(text2)s; border-bottom:2.5px solid transparent;
    padding:13px 0; margin:0 14px; font-size:14.5px; font-weight:400;
}
QTabBar::tab:first { margin-left:24px; }
QTabBar::tab:selected { color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; }
QFrame#deviceRow { background:transparent; border:0; border-bottom:1px solid %(border_subtle)s; }
QFrame#deviceFooter {
    background:transparent; border-top:1px solid %(border)s;
    border-bottom-left-radius:13px; border-bottom-right-radius:13px;
}
QFrame#portsGrid { border:1px solid %(border)s; border-radius:10px; background:%(surface)s; }
QFrame#portsHead {
    background:%(elevated)s; border-bottom:1px solid %(border)s;
    border-top-left-radius:9px; border-top-right-radius:9px;
}
QFrame#checkCard {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:9px;
}
QFrame#calStatCard {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:9px;
}
QFrame#iconBadge {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:10px;
}
QFrame#infoBanner {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:9px;
}
QFrame#infoBanner QLabel { color:%(accent)s; font-size:13px; font-weight:400; }
QFrame#infoBanner[tone="warn"] { background:%(warn_soft)s; border:1px solid %(warn_border)s; }
QFrame#infoBanner[tone="warn"] QLabel { color:%(warn)s; }
QFrame#infoBanner[tone="ok"] { background:%(ok_soft)s; border:1px solid %(ok_border)s; }
QFrame#infoBanner[tone="ok"] QLabel { color:%(ok)s; }
QFrame#infoBanner[tone="danger"] { background:%(danger_soft)s; border:1px solid %(danger_border)s; }
QFrame#infoBanner[tone="danger"] QLabel { color:%(danger)s; }
QFrame#rule { background:%(border)s; border:0; }
QLabel#deviceCaption { font-size:12.5px; color:%(text2)s; font-weight:400; }
QLabel#deviceStrong { font-size:14px; font-weight:500; color:%(text1)s; }
QLabel#deviceBadge {
    background:%(accent_soft)s; color:%(accent)s; border:1px solid %(accent_border)s;
    padding:0 10px; border-radius:10px; font-size:12px; font-weight:500;
}
QLabel#calWaveValue { font-size:28px; font-weight:400; color:%(accent)s; }
QLabel#calTitle { font-size:16px; font-weight:500; color:%(text1)s; }
QLabel#checkIdx { font-size:12px; color:%(text3)s; font-weight:400; }
QLabel#footerStatus, QLabel#errorText { font-size:13px; font-weight:500; color:%(warn)s; }
QLabel#footerStatus[tone="ok"], QLabel#errorText[tone="ok"] { color:%(ok)s; }
QLabel#footerStatus[tone="accent"], QLabel#errorText[tone="accent"] { color:%(accent)s; }
QLabel#footerStatus[tone="danger"], QLabel#errorText[tone="danger"] { color:%(danger)s; }
QPushButton#deviceLink { color:%(accent)s; background:transparent; border:none; padding:3px 8px; min-height:26px; font-weight:500; }
QPushButton#deviceLink:hover { background:%(accent_soft)s; border-radius:6px; }
QComboBox QLineEdit { border:none; padding:0; min-height:0; background:transparent; }
QScrollArea#deviceForm { border:0; background:transparent; }
""" % d


def qss_dialog():
    d = dict(palette(), **_assets())
    return _pill_qss(d) + """
QDialog, QMessageBox, QInputDialog { background:%(surface)s; color:%(text1)s; font-style:normal; }
QLabel { color:%(text1)s; background:transparent; border:0; font-style:normal; }
QLabel#title, QLabel#deviceTitle { font-size:19px; font-weight:500; color:%(text1)s; }
QLabel#heading { font-size:15.5px; font-weight:500; color:%(text1)s; }
QLabel#sectionHeading { font-size:13.5px; font-weight:500; color:%(accent)s; padding:3px 0; }
QLabel#errorText { color:%(danger)s; font-size:13px; font-weight:400; }
QLabel#errorText[tone="warn"] { color:%(warn)s; }
QLabel#errorText[tone="ok"] { color:%(ok)s; }
QLabel#hint, QLabel#note, QLabel#axis { font-size:13px; color:%(text2)s; }
QLabel#success { font-size:13px; color:%(text2)s; font-weight:400; }
QLabel#dot { background:%(ok)s; border-radius:4px; }
QLabel#value { font-size:23px; font-weight:500; color:%(text1)s; }
QFrame#references, QFrame#axisCard {
    background:%(elevated)s; border:1px solid %(border)s; border-radius:10px;
}
QFrame#details { background:%(elevated)s; border:1px solid %(border)s; border-radius:9px; }
QFrame#warnBanner {
    background:%(warn_soft)s; border:1px solid %(warn_border)s; border-radius:8px;
}
QFrame#warnBanner QLabel { color:%(warn)s; font-size:13px; font-weight:400; }
QFrame#infoBanner {
    background:%(accent_soft)s; border:1px solid %(accent_border)s; border-radius:8px;
}
QFrame#infoBanner QLabel { color:%(accent)s; font-size:13px; font-weight:400; }
QFrame#rule { background:%(border)s; border:none; }
QLabel#warning { font-size:18px; font-weight:500; color:%(text1)s; background:transparent; border:0; padding:0; }
QLabel#action { font-size:14.5px; font-weight:500; color:%(accent)s; padding:0; }
QFrame#switchHead {
    background:%(surface)s; border:0; border-bottom:1px solid %(border)s;
}
QFrame#diffCard {
    background:transparent; border:0; border-bottom:1px solid %(border_subtle)s; border-radius:0;
}
QLabel#priorValue { color:%(text3)s; font-size:13px; }
QLabel#arrowGlyph { color:%(text3)s; font-size:13px; }
QFrame#dialogIconBadge {
    background:%(warn_soft)s; border:1px solid %(warn_border)s; border-radius:10px;
}
QFrame#dialogIconBadge[tone="ok"] {
    background:%(ok_soft)s; border:1px solid %(ok_border)s;
}
QFrame#dialogIconBadge[tone="accent"] {
    background:%(accent_soft)s; border:1px solid %(accent_border)s;
}
QFrame#dialogIconBadge[tone="danger"] {
    background:%(danger_soft)s; border:1px solid %(danger_border)s;
}
QFrame#dialogFooter {
    background:%(surface)s; border:0; border-top:1px solid %(border)s;
}
QPushButton {
    background:%(surface)s; border:1px solid %(border_strong)s; color:%(text1)s;
    font-size:13.5px; padding:0 16px; border-radius:7px; min-height:36px; font-weight:500; outline:none;
}
QPushButton:hover { background:%(hover)s; border-color:%(border_strong)s; }
QPushButton#primary, QPushButton#enable, QPushButton#acc_button {
    background:%(accent_solid)s; color:#FFFFFF; border:1px solid %(accent_solid)s; font-weight:500;
}
QPushButton#primary:hover, QPushButton#enable:hover, QPushButton#acc_button:hover {
    background:%(accent_solid_hover)s; border-color:%(accent_solid_hover)s;
}
QPushButton#cancelRun {
    background:%(surface)s; color:%(danger)s; border:1px solid %(danger_border)s; font-weight:500;
}
QPushButton#cancelRun:hover { background:%(danger_soft)s; border-color:%(danger)s; }
QPushButton#dangerSolid {
    background:%(stop_bg)s; color:#FFFFFF; border:1px solid %(stop_bg)s; font-weight:600;
}
QPushButton#dangerSolid:hover { background:%(stop_hover)s; border-color:%(stop_hover)s; }
QPushButton#mutedLink {
    background:transparent; color:%(text2)s; border:0; padding:0 8px; min-height:28px; font-weight:500; outline:none;
}
QPushButton#mutedLink:hover { color:%(text1)s; background:%(hover)s; border-radius:6px; }
QPushButton#disclose, QPushButton#link {
    background:transparent; color:%(accent)s; border:0; padding:0 8px; min-height:24px; font-weight:500; outline:none;
}
QPushButton#disclose:hover, QPushButton#link:hover { background:%(accent_soft)s; border-radius:5px; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#enable:disabled, QPushButton#acc_button:disabled {
    background:%(elevated)s; color:%(text3)s; border-color:%(border)s;
}
QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:7px; padding:0 11px; min-height:38px; font-size:13.5px; font-weight:400;
    selection-background-color:%(accent_solid)s; selection-color:#FFFFFF;
}
QSpinBox[compact="true"], QDoubleSpinBox[compact="true"] {
    min-height:32px; max-height:34px; font-size:13px; padding:0 8px;
}
QAbstractSpinBox[compactSpin="true"], QDoubleSpinBox[compactSpin="true"] {
    padding:0 6px; font-size:13px;
}
QAbstractSpinBox[noButtons="true"]::up-button,
QAbstractSpinBox[noButtons="true"]::down-button {
    width:0px; height:0px; border:0;
}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QSpinBox:focus {
    border:1.5px solid %(accent)s;
}
QComboBox::drop-down { width:26px; border:0; }
QComboBox::down-arrow { image:url("%(chev_down)s"); width:12px; height:12px; }
QComboBox QAbstractItemView {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border_strong)s;
    selection-background-color:%(selected)s; selection-color:%(accent)s; outline:0; padding:4px;
}
QCheckBox, QRadioButton { spacing:8px; font-size:13.5px; color:%(text1)s; outline:none; }
QCheckBox::indicator { width:17px; height:17px; image:url("%(chk_off)s"); }
QCheckBox::indicator:checked { image:url("%(chk_on)s"); }
QCheckBox::indicator:disabled { image:url("%(chk_off_dis)s"); }
QCheckBox::indicator:checked:disabled { image:url("%(chk_on_dis)s"); }
QRadioButton::indicator { width:17px; height:17px; image:url("%(radio_off)s"); }
QRadioButton::indicator:checked { image:url("%(radio_on)s"); }
QGroupBox {
    border:1px solid %(border)s; border-radius:10px; margin-top:12px; padding-top:10px;
    font-weight:500; color:%(text1)s;
}
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; }
QTabWidget::pane { border:1px solid %(border)s; border-radius:9px; background:%(surface)s; }
QTabWidget#mcwTabs::pane { border:0; border-top:1px solid %(border)s; border-radius:0; background:transparent; }
QFrame#portsGrid { border:1px solid %(border)s; border-radius:9px; background:%(surface)s; }
QFrame#portsHead {
    background:%(elevated)s; border-bottom:1px solid %(border)s;
    border-top-left-radius:8px; border-top-right-radius:8px;
}
QFrame#modeStrip {
    background:%(sunken)s; border:1px solid %(border)s; border-radius:8px;
}
QFrame#modeStrip QPushButton {
    color:%(text2)s; background:transparent; border:1px solid transparent; border-radius:6px;
    font-weight:400; font-size:13.5px; min-height:28px; max-height:30px; padding:0 14px; outline:none;
}
QFrame#modeStrip QPushButton:hover:!checked { color:%(text1)s; background:%(hover)s; }
QFrame#modeStrip QPushButton:checked {
    color:%(accent)s; background:%(surface)s; border:1px solid %(border)s; font-weight:500;
}
QTabBar { outline:none; }
QTabBar::tab {
    border:0; border-bottom:2.5px solid transparent; color:%(text2)s; outline:none;
    padding:10px 4px; margin:0 12px; font-size:13.5px; font-weight:400;
}
QToolButton { outline:none; }
QToolButton[iconRowBtn="true"] {
    background:%(surface)s; border:1px solid %(border)s; border-radius:7px;
    padding:0; min-width:28px; min-height:28px;
}
QToolButton[iconRowBtn="true"]:hover:enabled {
    background:%(hover)s; border-color:%(border_strong)s;
}
QToolButton[iconRowBtn="true"]:disabled {
    background:%(elevated)s; border-color:%(border_subtle)s;
}
QTabBar::tab:selected { color:%(accent)s; border-bottom:2.5px solid %(accent)s; font-weight:500; }
QTableView, QTableWidget {
    background:%(surface)s; color:%(text1)s; border:1px solid %(border)s; border-radius:8px;
    gridline-color:%(border_subtle)s; selection-background-color:%(selected)s; selection-color:%(text1)s;
}
QHeaderView::section {
    background:%(elevated)s; color:%(text2)s; border:0; border-bottom:1px solid %(border)s;
    padding:6px 8px; font-size:12.5px; font-weight:500;
}
QPlainTextEdit, QTextBrowser {
    background:%(elevated)s; color:%(text1)s; border:1px solid %(border)s;
    border-radius:8px; padding:10px; font-size:13.5px;
}
QProgressBar { border:0; background:%(sunken)s; border-radius:3px; }
QProgressBar::chunk { background:%(accent_solid)s; border-radius:3px; }
""" % d
