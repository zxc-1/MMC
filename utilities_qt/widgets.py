"""Common Qt widgets, vector prism artwork, top-nav controls, and table delegates for MMC V4."""
import sys
from PyQt5.QtCore import Qt, QUrl, QSize, QRect, QRectF, QPointF, QEvent, QObject
from PyQt5.QtGui import (QColor, QDesktopServices, QFont, QLinearGradient,
                         QPainter, QPainterPath, QPalette, QPen, QRadialGradient)
from PyQt5.QtWidgets import (QApplication, QCheckBox, QDoubleSpinBox, QFrame, QWidget,
                             QVBoxLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                             QStyledItemDelegate, QStyleOptionViewItem, QStyle,
                             QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from measurement.method import require

_app = None


class PositionSpinBox(QDoubleSpinBox):
    """Keep the instrument's precision while shortening the displayed fraction."""

    def setUnit(self, unit):
        from utilities_qt import theme
        if not hasattr(self, "_unit"):
            self._unit = QLabel(self)
            self._unit.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._unit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        compact = bool(self.property("compactSpin"))
        u_sz = "12px" if compact else "13px"
        self._unit.setStyleSheet(f"color:{theme.palette()['text3']}; font-size:{u_sz}; padding:0;")
        self._unit.setText(unit)
        self.setAccessibleDescription(unit)
        self._positionUnit()

    def text(self):
        text = super().text()
        return f"{text} {self._unit.text()}" if hasattr(self, "_unit") else text

    def _positionUnit(self):
        width = self._unit.sizeHint().width()
        compact = bool(self.property("compactSpin"))
        pad_r = 5 if compact else 11
        gap = 2 if compact else 4
        self.lineEdit().setTextMargins(0, 0, width + gap, 0)
        self._unit.setGeometry(self.width() - width - pad_r, 0, width, self.height())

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
        header.setMinimumSectionSize(44)
        header.setStyleSheet("QHeaderView::section {padding:0 6px 0 14px;}")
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

    def set_starts(self, starts):
        self.starts = starts
        self.fit()

    def fit(self):
        table = self.parent()
        count = table.columnCount()
        width = table.viewport().width()
        if count != len(self.starts):
            sizes = [max(96, width // max(count, 1))] * count
        else:
            edges = [round(x * table.width() / 1064) for x in self.starts] + [width]
            sizes = [b - a for a, b in zip(edges, edges[1:])]
        for col, size in enumerate(sizes):
            table.setColumnWidth(col, max(44, size))


class RecordDelegate(QStyledItemDelegate):
    """Format numeric labels for display without changing editable or stored data."""

    def initStyleOption(self, option, index):
        from utilities_qt import theme
        from utilities_qt.typography import mono_family
        p = theme.palette()
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignLeft | Qt.AlignVCenter
        if index.column() == 0:
            if option.text.isdigit():
                option.text = option.text.zfill(2)
            raw = option.text.strip()
            if raw.isdigit() or (raw.startswith("v") and raw[1:].isdigit()) or (len(raw) == 8 and raw[2] == ":" and raw[5] == ":"):
                mono = mono_family()
                fams = option.font.families() or [option.font.family()]
                if mono not in fams:
                    option.font.setFamilies([mono, *fams])
            if option.state & QStyle.State_Selected:
                option.font.setWeight(QFont.DemiBold)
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
    """Decorate manual scan names with series color dot and zero-padded label without mutating item data."""

    def __init__(self, table):
        super().__init__(table)

    def paint(self, painter, option, index):
        from utilities_qt import theme
        p = theme.palette()
        opts = QStyleOptionViewItem(option)
        self.initStyleOption(opts, index)
        raw_text = str(index.data() or "")
        if raw_text.startswith("扫描 ") and raw_text[3:].isdigit():
            display_text = f"扫描 {int(raw_text[3:]):02d}"
        else:
            display_text = raw_text
        opts.text = ""
        if option.widget is not None:
            option.widget.style().drawControl(QStyle.CE_ItemViewItem, opts, painter, option.widget)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            bar_rect = QRect(option.rect)
            bar_rect.setWidth(3)
            painter.fillRect(bar_rect, QColor(p["accent"]))
        colors = p["plot_colors"]
        table = self.parent()
        total = table.rowCount() if table is not None else 1
        color_idx = max(0, total - 1 - index.row()) % len(colors)
        dot_color = QColor(colors[color_idx])
        cx = option.rect.left() + 22
        cy = option.rect.center().y()
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot_color)
        painter.drawEllipse(QPointF(cx, cy + 0.5), 3.3, 3.3)
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold if (option.state & QStyle.State_Selected) else QFont.Normal)
        painter.setFont(font)
        painter.setPen(QColor(p["text1"]))
        text_rect = option.rect.adjusted(33, 0, -6, 0)
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, display_text)
        painter.restore()


class StatusDelegate(RecordDelegate):
    """Paint crisp rounded semantic status pills in table cells."""

    def __init__(self, table):
        super().__init__(table)

    def paint(self, painter, option, index):
        from utilities_qt import theme
        p = theme.palette()
        text = str(index.data() or "").strip()
        if not text or text == "待测":
            opts = QStyleOptionViewItem(option)
            self.initStyleOption(opts, index)
            opts.palette.setColor(QPalette.Text, QColor(p["text2"]))
            opts.palette.setColor(QPalette.HighlightedText, QColor(p["text2"]))
            if option.widget is not None:
                option.widget.style().drawControl(QStyle.CE_ItemViewItem, opts, painter, option.widget)
            else:
                super().paint(painter, opts, index)
            return

        opts = QStyleOptionViewItem(option)
        self.initStyleOption(opts, index)
        opts.text = ""
        if option.widget is not None:
            option.widget.style().drawControl(QStyle.CE_ItemViewItem, opts, painter, option.widget)

        kind = "neutral"
        prefix = ""
        if text in ("已核验", "已保存", "有效", "已选用", "已归档", "通过", "校验通过", "已连接") or text.endswith("已核验"):
            kind = "ok"
            prefix = "dot" if text == "已连接" else ("check" if text not in ("已选用",) else "")
        elif "采集中" in text or text in ("校准中", "可选", "手动采集"):
            kind = "accent"
            prefix = "dot" if text in ("采集中", "校准中") or "采集中" in text else ""
        elif (
            text in ("待确认", "未保存", "交界需复核", "信号不足", "未完成", "已暂停", "暂停中", "待复核", "端口不同", "待停止", "停止中", "自动背景", "待选文件", "待恢复")
            or "待确认" in text or "待暂停" in text
        ):
            kind = "warn"
            prefix = "dot" if ("待" in text and text not in ("待复核",)) or text in ("已暂停", "自动背景") else ""
        elif text in ("已停止", "故障", "校验失败", "校准失败") or "失败" in text:
            kind = "danger"

        bg_map = {
            "ok": p["ok_soft"],
            "accent": p["accent_soft"],
            "warn": p["warn_soft"],
            "danger": p["danger_soft"],
            "neutral": p["elevated"],
        }
        fg_map = {
            "ok": p["ok"],
            "accent": p["accent"],
            "warn": p["warn"],
            "danger": p["danger"],
            "neutral": p["text2"],
        }
        bg = QColor(bg_map[kind])
        fg = QColor(fg_map[kind])

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        icon_w = 14 if prefix else 0
        pill_w = min(max(52, fm.horizontalAdvance(text) + 18 + icon_w), max(52, option.rect.width() - 16))
        pill_h = 24
        left = option.rect.left() + 16
        top = option.rect.top() + (option.rect.height() - pill_h) // 2
        pill_rect = QRectF(left, top, pill_w, pill_h)
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(pill_rect, 11, 11)

        painter.setPen(fg)
        text_left = left + 9
        if prefix == "check":
            pen = QPen(fg, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            cy = pill_rect.center().y()
            painter.drawPolyline(
                QPointF(text_left + 1, cy + 0.3),
                QPointF(text_left + 4.0, cy + 3.2),
                QPointF(text_left + 9.2, cy - 2.6),
            )
            text_left += 13
        elif prefix == "dot":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(text_left + 3.5, pill_rect.center().y() + 0.3), 2.7, 2.7)
            text_left += 11
            painter.setPen(fg)

        painter.setPen(fg)
        t_rect = QRectF(text_left, top, pill_rect.right() - text_left - 6, pill_h)
        painter.drawText(t_rect, Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()


class TopNavButton(QPushButton):
    """68px horizontal top navigation tab with icon, label, subtle active gradient, and 3px bottom bar."""

    def __init__(self, title, icon_name):
        super().__init__(title)
        self.icon_name = icon_name
        self.setCheckable(True)
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedHeight(68)
        self.setMinimumWidth(132)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(max(132, fm.horizontalAdvance(self.text()) + 54), 68)

    def paintEvent(self, event):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        active = self.isChecked()
        hovered = self.underMouse() and self.isEnabled()
        r = self.rect()
        if active:
            grad = QLinearGradient(0, 0, 0, r.height())
            grad.setColorAt(0.0, QColor(p["topnav_active_top"]))
            grad.setColorAt(1.0, QColor(p["topnav_active_bot"]))
            painter.fillRect(r.adjusted(0, 0, 0, -1), grad)
            painter.fillRect(QRect(r.left(), r.bottom() - 2, r.width(), 3), QColor(p["topnav_active_bar"]))
        elif hovered:
            painter.fillRect(r.adjusted(0, 0, 0, -1), QColor(255, 255, 255, 14))

        if not self.isEnabled():
            fg = p["topnav_disabled"]
        elif active:
            fg = p["topnav_text_active"]
        elif hovered:
            fg = p["topnav_text_hover"]
        else:
            fg = p["topnav_text"]

        icon_color = p["topnav_active_bar"] if active else fg
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setWeight(QFont.DemiBold if active else QFont.Normal)
        painter.setFont(font)
        fm = painter.fontMetrics()
        text_w = fm.horizontalAdvance(self.text())
        icon_sz = 17
        gap = 8
        total_w = icon_sz + gap + text_w
        start_x = (r.width() - total_w) // 2
        pix = glyph(self.icon_name, icon_color).pixmap(icon_sz, icon_sz)
        painter.drawPixmap(start_x, (r.height() - icon_sz) // 2, pix)
        painter.setPen(QColor(fg))
        painter.drawText(
            QRect(start_x + icon_sz + gap, 0, text_w + 6, r.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.text(),
        )
        painter.end()


class TopIconButton(QPushButton):
    """Compact icon button inside the 68px dark top navigation bar."""

    def __init__(self, tooltip, icon_name):
        super().__init__("")
        self.icon_name = icon_name
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        hovered = self.underMouse() and self.isEnabled()
        if hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 22))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        fg = p["topnav_text_hover"] if hovered else p["topnav_text"]
        if not self.isEnabled():
            fg = p["topnav_disabled"]
        pix = glyph(self.icon_name, fg).pixmap(18, 18)
        painter.drawPixmap((self.width() - 18) // 2, (self.height() - 18) // 2, pix)
        painter.end()


class ToggleSwitch(QCheckBox):
    """Pill toggle switch matching C01 ('自动保存'), 100% API-compatible with QCheckBox."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)

    def sizeHint(self):
        return QSize(42, 24)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        from utilities_qt import theme
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        checked = self.isChecked()
        enabled = self.isEnabled()
        track = QColor(p["accent_solid"] if checked else p["switch_off"])
        if not enabled:
            track.setAlpha(120)
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(1, 1, 40, 22), 11, 11)
        knob_x = 21.0 if checked else 3.0
        knob = QColor("#FFFFFF")
        if not enabled:
            knob.setAlpha(190)
        painter.setBrush(knob)
        painter.drawEllipse(QRectF(knob_x, 3.0, 18.0, 18.0))
        painter.end()


def paint_prism_artwork(painter, rect, *, hero=False):
    """Render high-precision vector VUV optical prism and dispersive spectrum rays."""
    from utilities_qt import theme
    p = theme.palette()
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)

    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor(p["prism_bg_start"]))
    grad.setColorAt(0.55, QColor(p["prism_bg_mid"]))
    grad.setColorAt(1.0, QColor(p["prism_bg_end"]))
    painter.setPen(Qt.NoPen)
    painter.setBrush(grad)
    painter.drawRect(rect)

    # Subtle background wave grid lines
    grid_pen = QPen(QColor(135, 185, 255, 18), 1.0)
    painter.setPen(grid_pen)
    rows = 12 if hero else 7
    for i in range(rows):
        y0 = rect.top() + rect.height() * (0.18 + 0.72 * i / max(1, rows - 1))
        painter.drawLine(
            QPointF(rect.left(), y0 + 14),
            QPointF(rect.right(), y0 - 18),
        )

    if hero:
        cx = rect.left() + rect.width() * 0.45
        cy = rect.top() + rect.height() * 0.63
        scale = min(rect.width(), rect.height()) * 0.34
    else:
        cx = rect.right() - 82.0
        cy = rect.top() + rect.height() * 0.56
        scale = 44.0

    # 3D triangular prism vertices
    apex = QPointF(cx, cy - scale * 0.88)
    bl = QPointF(cx - scale * 0.78, cy + scale * 0.58)
    br = QPointF(cx + scale * 0.52, cy + scale * 0.72)
    back_r = QPointF(cx + scale * 0.84, cy + scale * 0.44)

    # Soft radial glow behind prism
    glow = QRadialGradient(QPointF(cx + scale * 0.1, cy), scale * 1.45)
    glow.setColorAt(0.0, QColor(96, 165, 250, 72))
    glow.setColorAt(1.0, QColor(14, 32, 63, 0))
    painter.setPen(Qt.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(QPointF(cx + scale * 0.1, cy), scale * 1.45, scale * 1.45)

    # Incident beam from left into left prism facet
    hit_in = QPointF(
        apex.x() * 0.46 + bl.x() * 0.54,
        apex.y() * 0.46 + bl.y() * 0.54,
    )
    in_start = QPointF(rect.left() if hero else cx - scale * 2.2, hit_in.y() + scale * 0.28)
    beam_grad = QLinearGradient(in_start, hit_in)
    beam_grad.setColorAt(0.0, QColor(125, 211, 252, 0))
    beam_grad.setColorAt(0.5, QColor(125, 211, 252, 95))
    beam_grad.setColorAt(1.0, QColor(224, 242, 254, 220))
    painter.setPen(QPen(beam_grad, 2.2 if hero else 1.6, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(in_start, hit_in)

    # Dispersive VUV/UV spectrum fan exiting right facet
    ray_colors = [
        QColor(56, 189, 248, 175),
        QColor(78, 168, 255, 175),
        QColor(99, 149, 255, 175),
        QColor(129, 140, 248, 175),
        QColor(167, 139, 250, 175),
        QColor(192, 132, 252, 170),
        QColor(216, 116, 250, 155),
    ]
    num_rays = 18 if hero else 13
    for i in range(num_rays):
        t = i / max(1, num_rays - 1)
        exit_pt = QPointF(
            apex.x() * (0.68 - 0.28 * t) + br.x() * (0.32 + 0.28 * t),
            apex.y() * (0.68 - 0.28 * t) + br.y() * (0.32 + 0.28 * t),
        )
        # Internal refraction line
        c_idx = min(len(ray_colors) - 1, int(t * len(ray_colors)))
        base_col = QColor(ray_colors[c_idx])
        inner_col = QColor(base_col)
        inner_col.setAlpha(75)
        painter.setPen(QPen(inner_col, 1.0))
        painter.drawLine(hit_in, exit_pt)

        # Exiting ray to right boundary
        end_y = exit_pt.y() + (t - 0.36) * (scale * (2.25 if hero else 1.85))
        end_pt = QPointF(rect.right() + 4, end_y)
        r_grad = QLinearGradient(exit_pt, end_pt)
        c1 = QColor(base_col)
        c1.setAlpha(185)
        c2 = QColor(base_col)
        c2.setAlpha(28)
        r_grad.setColorAt(0.0, c1)
        r_grad.setColorAt(1.0, c2)
        painter.setPen(QPen(r_grad, 1.25 if hero else 1.05))
        painter.drawLine(exit_pt, end_pt)

    # Prism glass facets (front & side)
    side_face = QPainterPath()
    side_face.moveTo(apex)
    side_face.lineTo(br)
    side_face.lineTo(back_r)
    side_face.closeSubpath()
    painter.setPen(QPen(QColor(147, 197, 253, 135), 1.1))
    painter.setBrush(QColor(59, 130, 246, 48))
    painter.drawPath(side_face)

    front_face = QPainterPath()
    front_face.moveTo(apex)
    front_face.lineTo(bl)
    front_face.lineTo(br)
    front_face.closeSubpath()
    f_grad = QLinearGradient(apex, bl)
    f_grad.setColorAt(0.0, QColor(191, 219, 254, 72))
    f_grad.setColorAt(1.0, QColor(30, 64, 175, 34))
    painter.setPen(QPen(QColor(186, 230, 253, 210), 1.35))
    painter.setBrush(f_grad)
    painter.drawPath(front_face)

    # Sparkle at incident point
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(255, 255, 255, 235))
    painter.drawEllipse(hit_in, 2.6 if hero else 2.0, 2.6 if hero else 2.0)
    painter.restore()


class PrismBanner(QFrame):
    """Top rounded card header with vector VUV prism artwork (used in B01 sample card & F01 station card)."""

    def __init__(self, height=126, rounded_top=12, parent=None):
        super().__init__(parent)
        self.setObjectName("prismBanner")
        self._rounded_top = rounded_top
        self.setFixedHeight(height)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        rad = float(self._rounded_top)
        clip = QPainterPath()
        if rad > 0:
            clip.moveTo(r.left(), r.bottom())
            clip.lineTo(r.left(), r.top() + rad)
            clip.quadTo(r.left(), r.top(), r.left() + rad, r.top())
            clip.lineTo(r.right() - rad, r.top())
            clip.quadTo(r.right(), r.top(), r.right(), r.top() + rad)
            clip.lineTo(r.right(), r.bottom())
            clip.closeSubpath()
            painter.setClipPath(clip)
        paint_prism_artwork(painter, self.rect(), hero=False)
        painter.end()


class PrismHeroPanel(QFrame):
    """Left vertical hero panel with 3D dispersive prism spectrum artwork for Device Manager (A01–A05)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dmwHero")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        paint_prism_artwork(painter, self.rect(), hero=True)
        painter.end()


class EmptyCardState(QWidget):
    """Centered scientific empty-state placeholder for cards and tables (B02, C02, D15, E20)."""

    def __init__(self, icon_name, title, subtitle="", parent=None, *, tone="accent"):
        super().__init__(parent)
        self.icon_name = icon_name
        self.title_text = title
        self.subtitle_text = subtitle
        self.tone = tone
        self.setMinimumHeight(140)

    def set_content(self, title, subtitle="", icon_name=None, *, tone=None):
        self.title_text = title
        self.subtitle_text = subtitle
        if icon_name:
            self.icon_name = icon_name
        if tone:
            self.tone = tone
        self.update()

    set_message = set_content

    def paintEvent(self, event):
        from utilities_qt import theme
        from utilities_qt.appearance import glyph
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cy = h // 2
        has_sub = bool(self.subtitle_text)
        badge_sz = 44
        badge_top = cy - (48 if has_sub else 34)
        badge_rect = QRect((w - badge_sz) // 2, badge_top, badge_sz, badge_sz)
        fg = p["danger"] if self.tone == "danger" else p["accent"]
        bg = p["danger_soft"] if self.tone == "danger" else p["accent_soft"]
        bd = p["danger_border"] if self.tone == "danger" else p["accent_border"]
        painter.setPen(QPen(QColor(bd), 1.0))
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(badge_rect, 12, 12)
        pix = glyph(self.icon_name, fg).pixmap(20, 20)
        painter.drawPixmap(badge_rect.center().x() - 9, badge_rect.center().y() - 9, pix)

        t_font = QFont(self.font())
        t_font.setPixelSize(15)
        t_font.setWeight(QFont.DemiBold)
        painter.setFont(t_font)
        painter.setPen(QColor(p["text1"]))
        ty = badge_rect.bottom() + 14
        painter.drawText(QRect(20, ty, max(0, w - 40), 24), Qt.AlignHCenter | Qt.AlignVCenter, self.title_text)
        if has_sub:
            s_font = QFont(self.font())
            s_font.setPixelSize(13)
            s_font.setWeight(QFont.Normal)
            painter.setFont(s_font)
            painter.setPen(QColor(p["text2"]))
            painter.drawText(QRect(24, ty + 26, max(0, w - 48), 22), Qt.AlignHCenter | Qt.AlignVCenter, self.subtitle_text)
        painter.end()


def app_instance():
    global _app
    if not QApplication.instance():
        _app = QApplication(sys.argv)
    return QApplication.instance()


def label(text="", kind=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setText(text)
    return w


def bar(*items):
    box = QHBoxLayout()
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
                name.setStyleSheet(f"color:{color}; font-weight:500; font-size:14.5px;")


def repolish(widget):
    """Force Qt to re-evaluate dynamic QSS property selectors."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_pill(widget, kind):
    """Apply a unified semantic pill role ('accent', 'ok', 'warn', 'danger', 'purple', 'neutral')."""
    if widget.property("pill") == kind:
        return widget
    widget.setProperty("pill", kind)
    repolish(widget)
    return widget


def dot(color, size=7):
    indicator = label()
    indicator.setFixedSize(size, size)
    r = max(3, size // 2)
    indicator.setStyleSheet(f"border-radius:{r}px; background:{color};")
    return indicator


def tint_dot(indicator, color):
    r = max(3, indicator.width() // 2)
    indicator.setStyleSheet(f"border-radius:{r}px; background:{color};")


def search_icon(edit):
    from utilities_qt.appearance import glyph
    from utilities_qt import theme
    action = edit.addAction(glyph("search", theme.palette()["icon"]), edit.LeadingPosition)
    return action


def panel():
    w = QWidget()
    box = QVBoxLayout(w)
    box.setSpacing(12)
    box.setContentsMargins(16, 14, 16, 14)
    return w, box


def table(fields, wide=0):
    t = QTableWidget(0, len(fields))
    t.setHorizontalHeaderLabels(fields)
    t.setWordWrap(False)
    t.setAlternatingRowColors(False)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(40)
    t.horizontalHeader().setMinimumSectionSize(54)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(wide, QHeaderView.Stretch)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    return t


def fill(t, rows):
    t.setRowCount(0)
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            cell = QTableWidgetItem(str(text))
            cell.setToolTip(str(text))
            cell.setTextAlignment(Qt.AlignCenter)
            t.setItem(i, j, cell)


def open_file(path):
    require(path.exists() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve()))),
            f"无法打开，请直接查看 {path}")


def ask(text, parent=None):
    if parent is None:
        parent = QApplication.activeWindow()
        if parent is None:
            parent = next((w for w in QApplication.topLevelWidgets() if w.isVisible()), None)
    return QMessageBox.question(
        parent, "确认操作", text,
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    ) == QMessageBox.Yes
