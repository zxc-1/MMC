"""Arrange the original MMC controls and the shared plot in the measurement workspace."""
from datetime import datetime
from pathlib import Path
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, QObject
from PyQt5.QtGui import QColor, QFont, QIcon
from PyQt5.QtWidgets import (QDialog, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
    QStackedWidget, QPushButton, QComboBox, QTabBar, QMenu, QCheckBox, QGraphicsDropShadowEffect,
    QSizePolicy, QPlainTextEdit, QAbstractSpinBox, QScrollArea)
from measurement.method import ROLES, plan
from utilities_qt.widgets import label, bar, ColumnLayout, PolarizationDelegate, ScanNameDelegate, StatusDelegate, dot
from utilities_qt.appearance import action_icon, artwork, glyph


THEME = """
QMainWindow, QWidget#centralwidget {background:#eff3f8;}
QWidget {color:#15243a; font-size:15px; font-weight:450;}
QFrame#panel, QFrame#frame_9, QFrame#frame_10, QFrame#frame_2 {
 background:#fff; border:1px solid #dce4ee; border-radius:7px;}
QFrame#top {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0c1b32,stop:0.5 #122645,stop:1 #10223b); border:0;}
QFrame#top QPushButton {background:transparent; border:none; border-radius:0; padding:0;
 color:#c5d3e7; font-weight:400; font-size:16px; border-bottom:0;}
QFrame#top QPushButton:hover, QFrame#top QPushButton:checked {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #122847,stop:1 #193b68); color:white;}
QFrame#top QPushButton:disabled {color:#a8bad2;}
QFrame#top QLabel#wordmark {color:white; font-size:25px; font-weight:700; padding:0;}
QFrame#connection {background:#1d3453; color:#cbe1fe; border:1px solid #3f5673; border-radius:5px;}
QLabel#modeName {color:#bfdefe; font-size:14px; font-weight:450;}
QFrame#modeStrip {background:#edf1f7; border-radius:7px;}
QFrame#modeStrip QPushButton {color:#465c79; background:transparent; border:none; font-weight:475; font-size:16px;}
QFrame#modeStrip QPushButton:checked {color:#2165f7; background:white; border:1px solid #dce5ef;}
QPushButton {background:white; border:1px solid #d4deeb; color:#2c405b; font-size:14px; padding:4px 10px; border-radius:5px;}
QPushButton#primary, QPushButton#begin_scan_button, QPushButton#begin_scan_button_3, QPushButton#begin_scan_button_4 {
 background:#1d62ed; color:white; border-color:#195ee9;}
QPushButton#master_stop_button {background:#fff6f6; color:#db3039; border:1px solid #ffbdc2;}
QPushButton#link {background:transparent; color:#2166f7; border:none; padding:0 3px;}
QPushButton#master_stop_button:disabled, QPushButton:disabled, QPushButton#primary:disabled {color:#91a0b6;background:#f0f4fa; border-color:#e2eaf3;}
QPushButton#primary:hover, QPushButton#begin_scan_button:hover {background:#154cca;}
QPushButton#link:hover {background:#eaf3ff;}
QLabel#headline {font-size:27px; font-weight:600; color:#15243a;}
QLabel#key {color:#5e7188; font-size:14px;}
QLabel#hint {font-size:14px; color:#556c8b;}
QLabel#positive {color:#008970; font-weight:450; font-size:14px;}
QLabel#number {color:#1960fc; font-size:18px; font-weight:600;}
QLabel#datum {font-weight:600; color:#122642; font-size:16px;}
QLabel#heading, QLabel#plotTitle {font-weight:600;font-size:18px;color:#15243a;}
QFrame#statistics {background:#f8fafd; border-top:1px solid #e0e8f2;}
QFrame#statistics QLabel#measure, QFrame#statistics QLabel#electric {font-size:28px;font-weight:700;}
QFrame#statistics QLabel#electric {color:#1d62ed;}
QFrame#rule {background:#e5ebf3; border:none;}
QLabel#runHint {background:#eff6ff; padding:7px;color:#1851b9;font-size:13px;}
QLabel#runHint[attention="true"] {background:#fff3da;color:#874404;}
QFrame#bottom {background:#f8fafd; border-top:1px solid #dce6f2;}
QFrame#bottom QLabel {color:#506784;font-size:13px;}
QTableView {outline:none; font-weight:450; color:#15243a; font-size:15px; background:white;alternate-background-color:white;selection-background-color:#eaf3ff;selection-color:#143f79; border:0;}
QTableView::item {border:0;border-bottom:1px solid #e5ebf3;padding:3px 5px;}
QTableView[aligned="true"]::item {padding:0 2px 0 19px;}
QHeaderView::section {background:#f6f8fb;color:#60728a;border:none;border-top:1px solid #dfe7f0;border-bottom:1px solid #dfe7f0;font-size:14px; font-weight:450; padding:5px;}
QTabBar {font-size:16px;}
QTabBar::tab {border:0;border-bottom:3px solid transparent; font-size:16px; color:#566c8a; background:white;}
QTabBar::tab:selected {background:white;color:#1a62f4; border-bottom:2px solid #1d62ed;}
QProgressBar {background:#e7edf6;}
QProgressBar::chunk {background:#1d62ed;}
QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox {border:1px solid #d4deeb; border-radius:6px; padding:3px 11px;}
QComboBox::drop-down {border:0;}
QFrame#progress QLabel#number {font-size:22px;}
QFrame#live QLabel#number {font-size:16px;}
QFrame#live QLabel#runHint[confirmed="true"] {font-size:14px; padding:0;}
QFrame#live QLabel#version {color:#1d62ed; background:#edf4ff; border-radius:4px; padding:1px 7px; font-size:13px;}
QFrame#controls QPushButton {min-height:36px; font-size:16px; border-radius:7px;}
QFrame#modeStrip QPushButton {min-height:30px;}
QFrame#manual QComboBox, QFrame#manual QSpinBox, QFrame#manual QDoubleSpinBox,
QFrame#setup QLineEdit, QFrame#setup QComboBox {min-height:32px; font-size:15px;}
QFrame#target QPushButton {min-height:30px;}
QFrame#statistics QLabel#key, QFrame#frame_9 QLabel#key {font-size:14px;}
QFrame#runBar QPushButton#link[checkable="true"] {font-size:16px; min-height:53px; border-radius:0; padding:0 6px; color:#566b88; border-bottom:3px solid transparent;}
QFrame#runBar QLabel#planCount {color:#1d62ed; background:#edf4ff; font-size:13px; border-radius:4px;}
QFrame#runBar QPushButton:checked {background:white; color:#2165ff; border-bottom:3px solid #2165ff;}
QFrame#top QPushButton:checked:disabled {color:white;}
QFrame#frame_9 QLabel#status_label {color:#008970;}
QFrame#target QPushButton#move_pos_button {background:#edf4ff; border-color:#c8dafe; color:#2165ff;}
QFrame#setup QLabel#number {font-size:14px; padding:3px 7px; border-radius:4px; background:#edf4ff;}
QFrame#live QLabel#runHint[confirmed="true"] {color:#008970; background:white;}
QFrame#statistics QLabel#key {color:#465973;}
QFrame#recordButtons QPushButton {color:#284462;}
QTabBar::tab:first {margin-left:22px;}
QTabBar::tab {font-weight:450; margin:0 14px; padding:15px 0;}
QTabBar::tab:selected {font-weight:475; border-bottom:3px solid #1d62ed;}
QToolBar {spacing:4px;}
QToolBar::separator {background:#dce4ee; margin:9px 5px; width:1px;}
QScrollBar:vertical {background:#f8fafd; width:7px;}
QScrollBar::handle:vertical {background:#c6d4e4; border-radius:2px; min-height:26px; margin:0 1px;}
QToolBar QToolButton:checked {background:#edf4ff;}
QFrame#frame_9 QProgressBar {margin:0;}
QTableView::item:selected {background:#eaf3ff;}
QFrame#runBar QPushButton#link[checkable="true"]:checked {color:#1d62ed; border-bottom:3px solid #1d62ed; border-radius:0;}
QFrame#setup QComboBox, QFrame#live QLabel#datum {font-size:15px;}
QFrame#top QPushButton:checked {color:white; font-weight:475;}
QFrame#manual QSpinBox::up-button, QFrame#manual QSpinBox::down-button,
QFrame#panel QSpinBox::up-button, QFrame#panel QSpinBox::down-button {
    width:26px; border:none; background:transparent; }
QTableView QCheckBox {padding-left:9px;}
QFrame#manual QCheckBox {spacing:8px; font-size:14px;}
QFrame#stat QLabel#key {font-weight:450;}
QFrame#manual QLabel#fieldCaption, QFrame#setup QLabel#fieldCaption {
 color:#465c79; font-weight:475; font-size:14px;}
QFrame#manual QLabel#status_label {font-size:14px;}
QFrame#setup QLabel#number {font-size:13px;}
QFrame#live QLabel#datum {font-size:16px;}
QFrame#statistics QFrame#rule {background:#dce4ee;}
QFrame#statistics {border-bottom-left-radius:6px; border-bottom-right-radius:6px;}
QFrame#runBar QComboBox, QFrame#planBar QComboBox {padding:3px 1px 3px 10px; min-height:24px; font-size:14px;}
QFrame#controls QPushButton {font-weight:475;}
QFrame#target QPushButton, QFrame#recordButtons QPushButton {font-weight:450; color:#2c405b;}
QComboBox::drop-down {width:38px; border:0;}
QFrame#runBar QComboBox::drop-down, QFrame#planBar QComboBox::drop-down {width:26px;}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {border-color:#79a8f8;}
QFrame#planBar QLabel#hint {font-size:14px;}
QFrame#progress QLabel#key {font-size:14px;}
QToolButton {padding:6px;}
"""


_icons = (Path(__file__).resolve().parents[1] / "res").as_posix()
THEME += """
QFrame#manual QCheckBox::indicator, QTableView QCheckBox::indicator {
 width:16px; height:16px; image:url("%(icons)s/workspace/unchecked.png");}
QFrame#manual QCheckBox::indicator:checked, QTableView QCheckBox::indicator:checked {
 image:url("%(icons)s/workspace/checked.png");}
QComboBox::down-arrow {image:url("%(icons)s/workspace/chevron.png"); width:14px; height:14px;}
QFrame#manual QSpinBox::up-arrow, QFrame#panel QSpinBox::up-arrow {
    image:url("%(icons)s/chevron-up.png"); width:12px; height:12px;}
QFrame#manual QSpinBox::down-arrow, QFrame#panel QSpinBox::down-arrow {
    image:url("%(icons)s/chevron.png"); width:12px; height:12px;}
""" % {"icons": _icons}


def frame(name, horizontal=False, margin=0, gap=8):
    f = QFrame()
    f.setObjectName(name)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(f)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return f, layout


def line(layout):
    rule = QFrame()
    rule.setObjectName("rule")
    rule.setFixedHeight(1)
    layout.addWidget(rule)


def icon_label(name, color=None, size=16):
    from utilities_qt import theme
    color = color or theme.palette()["icon"]
    icon = label()
    icon.setPixmap(glyph(name, color).pixmap(size, size))
    icon.setFixedSize(size, size)
    return icon


def number_label(kind):
    widget = label("", kind)
    font = widget.font()
    # The portable face has wider digits and capitals than the native Mac face.
    compact = ".AppleSystemUIFont" not in font.families()
    font.setLetterSpacing(QFont.AbsoluteSpacing, (-0.8 if kind == "headline" else -1.0) if compact else -.35)
    widget.setFont(font)
    return widget


def separator(height=20):
    divider = QFrame()
    divider.setObjectName("rule")
    divider.setFixedSize(1, height)
    return divider


def highlight_segment(button):
    """Subtle elevation handled cleanly via QSS border/surface tokens in both themes."""
    return button


def toggle_icon(button, shape, active, idle):
    icon = glyph(shape, idle, gap=8)
    on = glyph(shape, active, gap=8).pixmap(64, 48)
    for mode in (QIcon.Normal, QIcon.Active, QIcon.Disabled):
        icon.addPixmap(on, mode, QIcon.On)
    button.setIcon(icon)


def push(title, callback, kind=""):
    b = QPushButton(title)
    b.setObjectName(kind)
    b.clicked.connect(callback)
    return b


def grid_fields(layout, pairs, row_height=47):
    grid = QGridLayout()
    grid.setHorizontalSpacing(16)
    grid.setVerticalSpacing(8)
    for i,(text,field) in enumerate(pairs):
        row, col = divmod(i,2)
        caption = label(text,"fieldCaption")
        caption.setFixedHeight(19)
        grid.addWidget(caption,row*2,col)
        if row:
            grid.setRowMinimumHeight(row*2-1, row_height)
            grid.setAlignment(grid.itemAtPosition(row*2-1,col).widget(), Qt.AlignTop)
        field.setMinimumWidth(0)
        field.setMaximumWidth(16777215)
        field.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        grid.addWidget(field,row*2+1,col)
        grid.setColumnStretch(col,1)
    layout.addLayout(grid)


def legend(layout, captions, version=None):
    items = []
    group = QVBoxLayout()
    group.setSpacing(12)
    layout.addLayout(group)
    for caption in captions:
        v = label()
        v.setWordWrap(True)
        key = label(caption,"key")
        key.setFixedWidth(74)
        row = bar(key,v)
        if not items and version:
            row.addWidget(version)
            row.addStretch()
        else:
            row.setStretch(1,1)
        group.addLayout(row)
        items.append(v)
    return items


def stretch_table(t, starts):
    t.setAlternatingRowColors(False)
    t.columns = ColumnLayout(t, starts)
    t.horizontalHeader().setFixedHeight(39)
    t.verticalHeader().setDefaultSectionSize(39)
    t.verticalHeader().hide()


class RailButton(QPushButton):
    """Custom Activity Rail button: crisp centered icon + 10px caption, keeping full text() for API/tests."""

    def __init__(self, full_title, short_label, icon_name):
        super().__init__(full_title)
        self.short_label = short_label
        self.icon_name = icon_name
        self.setCheckable(True)
        self.setAccessibleName(full_title)
        self.setToolTip(full_title)
        self.setFixedSize(46, 48)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        from PyQt5.QtGui import QPainter, QColor
        from utilities_qt import theme
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        active = self.isChecked()
        hovered = self.underMouse() and self.isEnabled()
        if active:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p["rail_active_bg"]))
            painter.drawRoundedRect(self.rect().adjusted(2, 1, -2, -1), 9, 9)
            painter.setBrush(QColor(p["rail_active_fg"]))
            painter.drawRoundedRect(0, 12, 3, self.height() - 24, 1.5, 1.5)
        elif hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 16))
            painter.drawRoundedRect(self.rect().adjusted(2, 1, -2, -1), 9, 9)
        color = p["rail_active_fg"] if active else (p["rail_icon_hover"] if hovered else p["rail_icon"])
        if not self.isEnabled():
            color = "#3d4c63"
        pix = glyph(self.icon_name, color).pixmap(18, 18)
        painter.drawPixmap((self.width() - 18) // 2, 7, pix)
        font = painter.font()
        font.setPixelSize(10)
        font.setWeight(QFont.DemiBold if active else QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(self.rect().adjusted(0, 27, 0, -2), Qt.AlignHCenter | Qt.AlignVCenter, self.short_label)
        painter.end()


class Workspace(QObject):
    PAGE_TITLES = ("测量工作台", "配方库", "历史与报告", "设备与校准")
    RAIL_SHORT = ("工作台", "配方库", "历史", "设备")

    def __init__(self, parent, *, state, recipe, display, area, toolbar, manual, records):
        super().__init__(parent)
        from utilities_qt import theme
        self.r, self.display = recipe, display
        self.area, self.manual, self.record_panel = area, manual, records
        self.navigation = state
        self.extra = {}
        outer = area.layout
        area.hidden.hide()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.shell, shell_row = frame("shell", True, 0, 0)
        outer.insertWidget(0, self.shell, 1)
        self.main_col_widget, main_col = frame("mainCol", False, 0, 0)

        self.header(shell_row, main_col, toolbar)
        shell_row.addWidget(self.main_col_widget, 1)

        self.pages = QStackedWidget()
        self.pages.setContentsMargins(16, 14, 16, 14)
        main_col.addWidget(self.pages, 1)

        self.work, layout = frame("work", True, 0, 14)
        self.pages.addWidget(self.work)
        self.sidebar = self.area.sidebar
        self.sidebar.setMinimumSize(300, 0)
        self.sidebar.setMaximumWidth(400)
        layout.addWidget(self.sidebar)
        self.right, right = frame("workArea", gap=14)
        layout.addWidget(self.right, 1)
        right.addWidget(self.area.graph, 540)
        right.addWidget(self.area.records, 280)
        self.area.records.setMinimumSize(0, 0)
        self.area.graph.setMinimumSize(0, 0)
        self.controls()
        self.plots()
        self.records()
        self.footer(main_col)
        display.changed = self.update_values
        self.r.manual.setChecked(True)
        self.set_mode()
        parent.installEventFilter(self)
        self.resize()
        theme.subscribe(self.apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self.apply_theme))
        self.apply_theme()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.status)
        self.clock.start(1000)
        self.status()

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type()==QEvent.Resize:
            self.resize()
        return False

    def resize(self):
        width = max(316, min(390, round((self.parent().width() - 56) * .255)))
        self.sidebar.setFixedWidth(width)
        for index, page in self.extra.items():
            (page.left if index == 1 else page.sidebar).setFixedWidth(width)
        compact = self.parent().height() < 850
        self.statistics.setFixedHeight(64 if compact else 74)
        gap = max(8, min(18, 14 + (self.parent().height() - 900) // 6))
        self.manual.layout.setSpacing(gap)
        self.manual.scroll.widget().layout().setSpacing(8 if self.parent().height() < 930 else 12)
        self.modes.setFixedHeight(38 if compact else 42)
        self.fit_progress()
        self.plan_bar.setFixedHeight(58)
        self.run_bar.setFixedHeight(48)
        self.fit_statistics()

    def fit_progress(self):
        live = self.display.run_mode
        self.progress.setMinimumHeight(max(0, min(116 if live else 86, self.parent().height()-800)))
        self.progress.layout().setSpacing(8 if self.parent().height() >= 930 else 5)

    def header(self, shell_row, main_col, toolbar):
        from utilities_qt import theme
        # 1. Left Slim 60px Activity Rail
        rail, col = frame("rail", False, 0, 6)
        rail.setFixedWidth(60)
        col.setContentsMargins(7, 14, 7, 14)
        col.setAlignment(Qt.AlignHCenter)

        logo_wrap, logo_box = frame("brandLogo", False, 0, 0)
        logo_wrap.setFixedSize(38, 38)
        logo_wrap.setStyleSheet(
            "QFrame#brandLogo { background:rgba(56,189,248,0.14); border:1px solid rgba(56,189,248,0.32); border-radius:10px; }"
        )
        logo = label()
        logo.setPixmap(glyph("wave", "#38bdf8").pixmap(20, 20))
        logo.setAlignment(Qt.AlignCenter)
        logo_box.addWidget(logo)
        col.addWidget(logo_wrap, 0, Qt.AlignHCenter)
        wordmark = label("MMC", "wordmark")
        wordmark.setAlignment(Qt.AlignCenter)
        wordmark.setStyleSheet("color:#93a5bf; font-size:10px; font-weight:700; letter-spacing:1px;")
        col.addWidget(wordmark, 0, Qt.AlignHCenter)
        col.addSpacing(8)

        self.nav = []
        for n, (title, short_text, icon) in enumerate(zip(
                self.PAGE_TITLES, self.RAIL_SHORT, ("wave", "layers", "history", "ports"))):
            b = RailButton(title, short_text, icon)
            b.clicked.connect(lambda checked, i=n: self.r.guard(lambda: self.show_page(i)))
            b.setChecked(n == 0)
            col.addWidget(b, 0, Qt.AlignHCenter)
            self.nav.append(b)

        col.addStretch()

        rail_div = QFrame()
        rail_div.setObjectName("railDivider")
        rail_div.setFixedSize(28, 1)
        col.addWidget(rail_div, 0, Qt.AlignHCenter)
        col.addSpacing(6)

        menu = QMenu(self.parent())
        for folder in toolbar.menus:
            menu.addMenu(folder)
        menu.addSeparator()
        self.axis_config = QDialog(self.parent())
        self.axis_config.setWindowTitle("MMC  ·  轴映射配置")
        self.axis_config.setMinimumWidth(420)
        from utilities_qt.typography import font_rule
        apply_axis_theme = lambda: self.axis_config.setStyleSheet(font_rule() + theme.qss_dialog())
        apply_axis_theme()
        theme.subscribe(apply_axis_theme)
        self.axis_config.destroyed.connect(lambda: theme.unsubscribe(apply_axis_theme))
        setup = QVBoxLayout(self.axis_config)
        setup.setContentsMargins(24, 20, 24, 20)
        setup.setSpacing(12)
        for title, selector in zip(("单色仪", "样品台旋转", "样品台平移", "样品角度", "探测器旋转"), toolbar.axes):
            selector.setMinimumWidth(250)
            setup.addLayout(bar(label(title), None, selector))
            selector.show()
        setup.addLayout(bar(None, push("完成", self.axis_config.accept, "primary")))
        self.axis_action = menu.addAction("轴映射", self.axis_config.exec)
        menu.addAction("全部回零", toolbar.home)
        self.spectral_action = menu.addAction("光谱运算", toolbar.spectral)
        menu.addAction("清空显示", toolbar.clear)

        self.options = RailButton("机台设置与原 MMC 菜单", "设置", "gear")
        self.options.setCheckable(False)
        self.options.clicked.connect(lambda: menu.exec_(self.options.mapToGlobal(self.options.rect().topRight())))
        col.addWidget(self.options, 0, Qt.AlignHCenter)

        help_button = RailButton("MMC 使用手册", "手册", "help")
        help_button.setCheckable(False)
        help_button.clicked.connect(toolbar.manual)
        col.addWidget(help_button, 0, Qt.AlignHCenter)
        shell_row.addWidget(rail)

        # 2. Integrated 50px Desktop Titlebar
        top, row = frame("top", True, 0, 10)
        top.setFixedHeight(50)
        row.setContentsMargins(20, 0, 18, 0)
        self.page_title = label("测量工作台", "pageTitle")
        self.page_slash = label("/", "pageSlash")
        self.page_context = label("McPherson VUV Spectroscopy", "pageContext")
        row.addWidget(self.page_title)
        row.addWidget(self.page_slash)
        row.addWidget(self.page_context)
        row.addStretch()

        mode, group = frame("connection", True, 0, 7)
        mode.setFixedHeight(30)
        group.setContentsMargins(12, 0, 12, 0)
        self.conn_dot = dot("#10b981")
        group.addWidget(self.conn_dot)
        self.flask = icon_label("flask", "#38bdf8", 14)
        group.addWidget(self.flask)
        self.source = label("", "modeName")
        group.addWidget(self.source)
        row.addWidget(mode)

        self.theme_toggle = push("明亮模式", theme.toggle_theme, "themeToggle")
        self.theme_toggle.setToolTip("切换暗室光学模式 / 瑞士浅色模式")
        row.addWidget(self.theme_toggle)

        self.quick_stop = push("停止", self.area.stop.click, "quickStop")
        self.quick_stop.setToolTip("紧急停止当前运动与采集")
        self.quick_stop.setIcon(glyph("stop", "#ffffff", gap=4))
        self.quick_stop.setIconSize(QSize(12, 12))
        row.addWidget(self.quick_stop)
        main_col.addWidget(top)

    def apply_theme(self):
        from utilities_qt import theme
        p = theme.palette()
        self.theme_toggle.setText("明亮模式" if theme.is_dark() else "暗室模式")
        for b in self.nav:
            b.update()
        if hasattr(self, "trace"):
            self.trace.setStyleSheet(f"font-size:13px; color:{p['text2']};")
        if hasattr(self, "legend_icon"):
            self.legend_icon.setPixmap(glyph("trace", p["accent"]).pixmap(22, 22))
        if hasattr(self, "r"):
            for button, icon in ((self.r.run_mode, "layers"), (self.r.manual, "config")):
                toggle_icon(button, icon, p["accent"], p["icon"])
        if hasattr(self, "queue_link"):
            action_icon(self.queue_link, "list", p["accent"], 3)
        if hasattr(self, "directory"):
            action_icon(self.directory, "folder", p["accent"], 3)
        for spin, move, home, _ in self.manual.moves:
            action_icon(move, "move", p["accent"])
            action_icon(home, "home", p["icon"])
            if hasattr(spin, "_unit"):
                spin._unit.setStyleSheet(f"color:{p['text3']}; font-size:13px; padding:0;")
        for button, icon in zip(self.record_panel.tools, ("calc", "save", "trash")):
            action_icon(button, icon, p["danger"] if icon == "trash" else p["icon"])
        if hasattr(self, "display") and hasattr(self.display, "canvas"):
            self.display.canvas.apply_theme()
        for t in (*self.record_panel.tables, self.r.plan, self.r.steps):
            t.viewport().update()

    @property
    def active(self):
        return self.navigation.page

    def sync_navigation(self, busy):
        run = self.r.session.state if self.r.session else None
        for i, button in enumerate(self.nav):
            button.setEnabled(self.navigation.allowed(i, busy=busy, run=run))

    def show_page(self, index):
        busy = self.r.busy()
        self.sync_navigation(busy)
        r = self.r
        run = r.session.state if r.session else None
        if self.active == index or not self.navigation.allowed(index, busy=busy, run=run):
            for i, button in enumerate(self.nav):
                button.setChecked(i == self.active)
            return
        if index not in self.extra and index:
            from utilities_qt.library_page import LibraryPage
            from utilities_qt.history_page import HistoryPage
            from utilities_qt.device_page import DevicePage
            page=(LibraryPage,HistoryPage,DevicePage)[index-1](r)
            self.extra[index]=page
            self.pages.addWidget(page)
            self.resize()
        previous = self.active
        if not self.navigation.navigate(index, busy=busy, run=run):
            return
        if previous == 2:
            self.extra[2].leave()
        elif previous == 3:
            self.extra[3].wave.leave()
        self.pages.setCurrentWidget(self.extra[index] if index else self.work)
        self.page_title.setText(self.PAGE_TITLES[index])
        for i,button in enumerate(self.nav):
            button.setChecked(i==index)
        if index==2:
            self.extra[2].enter()
        elif index:
            self.extra[index].refresh()
        else:
            if previous != 2:
                self.display.restore()
            self.set_mode()

    def controls(self):
        r=self.r
        box=self.manual.layout
        box.setContentsMargins(23,19,23,24)
        box.setSpacing(8)
        self.modes, row=frame("modeStrip",True,4,3)
        from utilities_qt import theme
        p = theme.palette()
        for button, icon in ((r.run_mode, "layers"), (r.manual, "config")):
            button.setMinimumHeight(28)
            highlight_segment(button)
            toggle_icon(button, icon, p["accent"], p["icon"])
            button.setIconSize(QSize(24, 17))
            row.addWidget(button, 1)
        box.insertWidget(0,self.modes)
        r.history_button.hide()
        self.manual.modes.setContentsMargins(0,0,0,0)
        box.removeItem(self.manual.modes)
        self.manual_controls()
        self.recipe_controls()
        self.progress, progress=frame("progress",gap=11)
        line(progress)
        progress.addSpacing(14)
        progress.setContentsMargins(0, 0, 0, 0)
        self.progress_heading=label("总进度","heading")
        self.progress_done = icon_label("check", "#008970")
        self.progress_done.hide()
        self.manual_done = False
        self.percent=label("0%","number")
        self.count, self.timer_text = label("","key"), label("","key")
        self.finished_count = label("", "key")
        self.finished_count.hide()
        progress.addLayout(bar(self.progress_done,self.progress_heading,None,self.finished_count,self.percent))
        self.area.progress.setFixedHeight(8)
        self.area.progress.setTextVisible(False)
        self.area.progress.setRange(0,100)
        progress.addWidget(self.area.progress)
        self.elapsed_icon = icon_label("timer")
        progress.addLayout(bar(self.count,None,self.elapsed_icon,self.timer_text))
        progress.addStretch()
        box.addWidget(self.progress)
        self.actions, actions = frame("controls",True,0,12)
        self.buttons=[*self.manual.starts,
                      r.start,r.pause,r.check_switch,r.back,r.show_report,self.area.stop]
        for b in self.buttons:
            b.setMinimumSize(0,36)
            b.setMaximumSize(16777215, 16777215)
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            actions.addWidget(b, 158 if b is self.area.stop else 194)
            b.setIconSize(QSize(26,18))
        for start in (*self.manual.starts, r.start):
            start.setIcon(glyph("start",gap=8))
        self.area.stop.setText("停止")
        self.area.stop.setIcon(glyph("stop","#db3039",gap=8))
        r.pause.setIcon(glyph("pause",gap=8))
        r.pause.setText("暂停采集")
        r.pause.setObjectName("primary")
        r.show_report.setText("查看结果")
        r.back.setText("返回")
        box.addWidget(self.actions)
        box.setStretchFactor(self.manual.scroll,1)
        box.setStretchFactor(r,1)

    def manual_controls(self):
        self.old_controls=self.manual.scroll.takeWidget()
        self.old_controls.setParent(self.area.hidden)
        self.old_controls.hide()
        panel,v=frame("manual",gap=13)
        self.manual.scroll.setWidgetResizable(True)
        self.manual.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.manual.scroll.setMinimumSize(0,0)
        self.manual.scroll.setWidget(panel)
        self.manual.status.setMinimumWidth(0)
        self.manual.status.setMaximumWidth(170)
        self.manual_ready = icon_label("check", "#008970")
        v.addLayout(bar(label("设备控制","heading"),None,self.manual_ready,self.manual.status))
        self.axis=QComboBox()
        self.axis.addItems(["单色仪","样品台旋转","样品台平移","联动扫描","探测器旋转","样品角度"])
        axis_fields = QVBoxLayout()
        axis_fields.setContentsMargins(0, 3, 0, 0)
        grid_fields(axis_fields, [("扫描轴",self.axis),("信号来源",self.area.detectors)])
        v.addLayout(axis_fields)
        self.target_text=label("目标位置","fieldCaption")
        target = QVBoxLayout()
        target.setSpacing(7)
        target.addWidget(self.target_text)
        self.hidden_axis=label("", "key")
        self.hidden_axis.setWordWrap(True)
        target.addWidget(self.hidden_axis)
        self.move_stack=QStackedWidget()
        self.move_stack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        for spin,move,home,unit in self.manual.moves:
            f, row = frame("target",True,0,10)
            self.spin(spin,unit)
            row.addWidget(spin,1)
            for b,title in ((move,"移动"),(home,"回零")):
                b.setMinimumSize(0,0)
                b.setMaximumSize(84,40)
                if b is move:
                    b.setProperty("moveBtn", True)
                action_icon(b, "move" if b is move else "home")
                b.setFixedWidth(84)
                b.setText(title)
                row.addWidget(b)
            self.move_stack.addWidget(f)
        target.addWidget(self.move_stack)
        v.addLayout(target)
        v.addSpacing(9)
        line(v)
        v.addSpacing(7)
        self.queue_link=push("指令队列",self.open_queue,"link")
        action_icon(self.queue_link, "list", "#1d62ed", 3)
        v.addLayout(bar(label("扫描参数","heading"),None,self.queue_link))
        v.addSpacing(3)
        self.scan_stack=QStackedWidget()
        self.scan_stack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        for k,repeat in enumerate(self.manual.repeats):
            f, fields = frame("params")
            pairs=[]
            for spin,title in zip(self.manual.ranges[k],("起点","终点","步长")):
                self.spin(spin,"nm" if not k else "°")
                pairs.append((title,spin))
            grid_fields(fields,pairs+[("重复次数",repeat)])
            self.scan_stack.addWidget(f)
        v.addWidget(self.scan_stack)
        v.addSpacing(7)
        self.auto=QCheckBox("自动保存")
        self.auto.setChecked(self.manual.autosave.isChecked())
        self.auto.toggled.connect(self.manual.autosave.setChecked)
        self.manual.autosave.toggled.connect(self.auto.setChecked)
        self.directory=push("选择目录",self.manual.directory.trigger,"link")
        action_icon(self.directory, "folder", "#1d62ed", 3)
        storage = QVBoxLayout()
        storage.setSpacing(8)
        storage.addLayout(bar(self.auto,None,self.directory))
        self.path=label("","key")
        self.path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        storage.addLayout(bar(icon_label("folder"), self.path))
        v.addLayout(storage)
        v.addStretch()
        self.axis.currentIndexChanged.connect(self.sync_axis)
        for action in self.manual.axis_views:
            action.toggled.connect(self.sync_axis)

    @staticmethod
    def spin(spin,unit):
        spin.setMinimumSize(0,0)
        spin.setMaximumSize(16777215,40)
        spin.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin.setUnit(unit)

    def sync_axis(self):
        i=self.axis.currentIndex()
        self.move_stack.setCurrentIndex([0,1,2,1,3,4][i])
        self.scan_stack.setCurrentIndex([0,1,1,1,2,1][i])
        wave, sample, detector = self.manual.axis_views
        action = (wave, sample, sample, sample, detector, sample)[i]
        visible = action.isChecked()
        self.hidden_axis.setText(f"已隐藏{action.text()}，可在「设置 → 视图」中恢复")
        self.hidden_axis.setVisible(not visible)
        self.target_text.setVisible(visible)
        self.move_stack.setVisible(visible)
        self.scan_stack.setVisible(visible and i != 5)
        if i in (1,2,3):
            self.manual.scan_type.setCurrentIndex(i-1)
            for spin in self.manual.ranges[1]:
                spin.setUnit("mm" if i==2 else "°")
        for j,b in enumerate(self.buttons[:3]):
            b.setVisible(visible and not self.display.run_mode and i!=5 and j==self.scan_stack.currentIndex())

    def recipe_controls(self):
        r=self.r
        r.stack.hide()
        r.stack.setParent(self.area.hidden)
        r.layout().setContentsMargins(0,0,0,0)
        self.recipe_stack=QStackedWidget()
        self.recipe_stack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        r.layout().addWidget(self.recipe_stack)
        page, v=frame("setup",gap=20)
        self.recipe_stack.addWidget(page)
        v.addLayout(bar(label("新建测量","heading"),None,label("待开始","number")))
        grid_fields(v,[("样品编号",r.sample),("样品尺寸",r.sizebox),("批次编号",r.batch),("操作员",r.operator)], row_height=50)
        v.addSpacing(5)
        line(v)
        manage = push("管理配方", lambda:self.show_page(1), "link")
        action_icon(manage, "layers", "#1d62ed", 3)
        v.addLayout(bar(label("测量配方","heading"),None,manage))
        v.addWidget(r.pick)
        spec_card, spec_box = frame("summaryCard", False, 14, 10)
        self.details = legend(spec_box, ["测试角度", "偏振", "扫描范围", "测量轮数"])
        v.addWidget(spec_card)
        v.addSpacing(6)
        line(v)
        self.ready_text=label("","positive")
        self.ready_icon = icon_label("check", "#008970")
        v.addLayout(bar(label("测量准备","heading"),None,self.ready_icon,self.ready_text))
        v.addLayout(bar(icon_label("ports"),r.desc))
        v.addStretch()
        live,b=frame("live",gap=18)
        self.recipe_stack.addWidget(live)
        self.state = label("","positive")
        self.state_dot = dot("#008970")
        sample_block = QVBoxLayout()
        sample_block.setSpacing(16)
        sample_block.addLayout(bar(label("当前样品","heading"),None,self.state_dot,self.state))
        b.addLayout(sample_block)
        self.sample=number_label("headline")
        self.sample.setWordWrap(True)
        sample_block.addWidget(self.sample)
        self.version = label("", "version")
        self.version.setFixedHeight(22)
        self.spec = legend(b, ["测量配方","批次编号","样品尺寸","操作员"], self.version)
        b.addSpacing(11)
        line(b)
        b.addSpacing(4)
        self.step=label("","number")
        self.step_total = label("", "hint")
        self.step_total.setStyleSheet("font-size:16px;")
        scan = bar(label("当前扫描","heading"), None, self.step, self.step_total)
        scan.setSpacing(4)
        b.addLayout(scan)
        grid=QGridLayout()
        grid.setHorizontalSpacing(32)
        grid.setVerticalSpacing(6)
        grid.setRowMinimumHeight(1, 38)
        self.info=[]
        for n,title in enumerate(("光路","偏振","测试角度","扫描波段","步长","滤片")):
            row,col=divmod(n,3)
            grid.addWidget(label(title,"key"),row*2,col)
            field=label("","datum")
            grid.addWidget(field,row*2+1,col)
            self.info.append(field)
        b.addLayout(grid)
        self.confirmed = icon_label("check", "#008970")
        r.notice.setStyleSheet("padding:0;")
        notice = bar(self.confirmed, r.notice)
        notice.setStretch(1,1)
        b.addLayout(notice)
        notice.setSpacing(6)
        b.addStretch()
        self.review_buttons, row=frame("reviewButtons",True,0,4)
        r.retest.setText("复测")
        r.change.setText("选用记录")
        for btn in (r.retest,r.change,r.save_run):
            row.addWidget(btn)
        b.addWidget(self.review_buttons)
        for f in [page,live]:
            scroll=QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(f)
            self.recipe_stack.addWidget(scroll)
        r.pick.currentIndexChanged.connect(self.preview)
        r.start.setMinimumWidth(0)

    def plots(self):
        from utilities_qt import theme
        p = theme.palette()
        self.display.plot_layout.setContentsMargins(0, 0, 0, 0)
        self.display.plot_layout.setSpacing(0)
        self.display.header.setContentsMargins(20, 8, 20, 8)
        self.display.header.setSpacing(12)
        self.trace = label("", "key")
        self.trace.setStyleSheet(f"font-size:13px; color:{p['text2']};")
        self.trace.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.legend_icon = icon_label("trace", p["accent"], 22)
        self.legend_line = separator(16)
        self.display.header.insertWidget(1, self.legend_line)
        self.display.header.insertWidget(2, self.legend_icon)
        self.display.header.insertWidget(3, self.trace)
        stats, row = frame("statistics", True, 0, 0)
        self.statistics = stats
        row.setContentsMargins(8, 6, 8, 6)
        self.stats = []
        self.stat_blocks = []
        self.stat_titles = []
        self.units = []
        for title in ("单色仪波长", "实时电流", "样品台角度", "探测器角度", "采集点数"):
            if self.stats:
                divider = QFrame()
                divider.setObjectName("rule")
                divider.setFixedSize(1, 34)
                row.addWidget(divider, 0, Qt.AlignVCenter)
            block, col = frame("stat", gap=3)
            col.setContentsMargins(16, 0, 4, 0)
            col.setAlignment(Qt.AlignVCenter)
            self.stat_titles.append(label(title, "key"))
            col.addWidget(self.stat_titles[-1])
            v = number_label("electric" if title == "实时电流" else "measure")
            v.setText("—")
            suffix = label("", "key")
            values = bar(v, suffix, None)
            values.setSpacing(5)
            col.addLayout(values)
            self.units.append(suffix)
            self.stats.append(v)
            values.setAlignment(suffix, Qt.AlignBottom)
            suffix.setContentsMargins(0, 0, 0, 3)
            self.stat_blocks.append(block)
            row.addWidget(block, 1)
        self.point_label = self.stats[-1]
        self.display.readout.hide()
        self.display.clear_button.hide()
        self.display.plot_layout.insertWidget(0, stats)
        self.display.plot_layout.setStretch(2, 1)

    def records(self):
        r=self.r
        self.record_panel.layout.setContentsMargins(1,0,1,1)
        self.record_panel.layout.setSpacing(0)
        self.record_panel.title.hide()
        self.plan_bar, row=frame("planBar",True,0,10)
        row.setContentsMargins(22,18,20,18)
        row.addWidget(label("扫描计划","heading"))
        row.addWidget(separator(18))
        row.addWidget(r.summary,1)
        self.pol, self.band = QComboBox(), QComboBox()
        for cb in (self.pol,self.band):
            cb.setFixedWidth(100)
            cb.currentTextChanged.connect(lambda text, box=cb: box.setFixedWidth(
                max(100, box.fontMetrics().horizontalAdvance(text) + 44)))
            row.addWidget(cb)
            cb.currentIndexChanged.connect(self.filter_plan)
        self.record_panel.layout.insertWidget(0,self.plan_bar)
        self.run_bar, row=frame("runBar",True,0,8)
        row.setContentsMargins(20,0,20,0)
        self.scan_tab=push("扫描计划",lambda:self.show_log(False),"link")
        self.log_tab=push("运行日志",lambda:self.show_log(True),"link")
        self.scan_tab.setCheckable(True)
        self.scan_tab.setFixedHeight(56)
        self.scan_tab.setStyleSheet("QPushButton {padding-left:0; padding-right:36px;}")
        self.plan_count = label("", "planCount")
        self.plan_count.setParent(self.scan_tab)
        self.plan_count.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.plan_count.setAlignment(Qt.AlignCenter)
        self.plan_count.setGeometry(72, 17, 28, 22)
        self.log_tab.setFixedHeight(56)
        self.log_tab.setCheckable(True)
        self.scan_tab.setChecked(True)
        row.addWidget(self.scan_tab)
        row.addSpacing(12)
        row.addWidget(self.log_tab)
        row.addStretch()
        locate = push("定位当前", self.locate, "link")
        action_icon(locate, "target", "#405978", 4)
        locate.setStyleSheet("color:#405978;")
        row.addWidget(locate)
        row.addWidget(separator(18))
        self.state_filter=QComboBox()
        self.state_filter.setFixedWidth(100)
        self.state_filter.addItems(["全部状态","已核验","待测","采集中","待确认"])
        self.state_filter.currentIndexChanged.connect(self.filter_steps)
        row.addWidget(self.state_filter)
        self.record_panel.layout.insertWidget(1,self.run_bar)
        r.log.setMaximumHeight(16777215)
        r.plan_view.addWidget(r.log)
        stretch_table(r.plan, (0, 83, 178, 274, 442, 572, 700, 818))
        stretch_table(r.steps, (0, 87, 192, 288, 467, 586, 728, 875))
        r.plan.setItemDelegateForColumn(2, PolarizationDelegate(r.plan))
        r.steps.setItemDelegateForColumn(7, StatusDelegate(r.steps))
        r.steps.setVerticalScrollMode(r.steps.ScrollPerPixel)
        self.queue, box=frame("queue")
        self.queue_data=QPlainTextEdit(readOnly=True)
        box.addWidget(self.queue_data)
        box.addLayout(bar(None,*self.record_panel.queue_actions))
        self.record_panel.tabs.addTab(self.queue,"指令队列")
        self.queue_index=self.record_panel.tabs.indexOf(self.queue)
        self.record_buttons, actions = frame("recordButtons",True,0,7)
        actions.setContentsMargins(0,12,21,12)
        actions.setSpacing(9)
        for button, icon in zip(self.record_panel.tools, ("calc", "save", "trash")):
            action_icon(button, icon)
            actions.addWidget(button)
        self.record_panel.tabs.setCornerWidget(self.record_buttons)
        if len(self.record_panel.tables)>1:
            self.record_panel.tabs.setTabText(1,"数据记录" if len(self.record_panel.tables)==2 else "探测器 1")
        for t in self.record_panel.tables:
            stretch_table(t, (0, 200, 332, 462, 587, 710, 811, 914))
            t.verticalHeader().setDefaultSectionSize(48)
            t.setItemDelegateForColumn(0, ScanNameDelegate(t))
            t.setItemDelegateForColumn(7, StatusDelegate(t))
        # Keep the acquisition controller's result=0, detector=n+1 convention.
        # The visible strip presents data first, followed by calculations and queue.
        tabs = self.record_panel.tabs
        order = [*range(1, len(self.record_panel.tables)), 0, self.queue_index]
        self.record_tabs = QTabBar()
        self.record_tabs.setDrawBase(False)
        self.record_tabs.setExpanding(False)
        self.record_tabs.setFixedHeight(56)
        self.record_tabs.setStyleSheet("QTabBar::tab {min-height:23px;}")
        for index in order:
            self.record_tabs.addTab(tabs.tabText(index))
        tabs.tabBar().setFixedSize(0, 56)
        tabs.tabBar().setFocusPolicy(Qt.NoFocus)
        tabs.setCornerWidget(self.record_tabs, Qt.TopLeftCorner)
        if tabs.currentIndex() in order:
            self.record_tabs.setCurrentIndex(order.index(tabs.currentIndex()))
        self.record_tabs.currentChanged.connect(lambda i: tabs.setCurrentIndex(order[i]) if i >= 0 else None)
        tabs.currentChanged.connect(lambda i: self.record_tabs.setCurrentIndex(order.index(i)) if i in order else None)
        tabs.currentChanged.connect(self.queue_changed)
        self.record_panel.queue_actions[0].clicked.connect(self.queue_changed)

    def queue_changed(self):
        self.queue_data.setPlainText("\n".join(self.record_panel.queue() or []))

    def open_queue(self):
        self.record_panel.tabs.setCurrentWidget(self.queue)

    def show_log(self, show):
        self.r.plan_view.setCurrentWidget(self.r.log if show else self.r.steps)
        self.log_tab.setChecked(show)
        self.scan_tab.setChecked(not show)

    def locate(self):
        self.show_log(False)
        self.state_filter.setCurrentIndex(0)
        t=self.r.steps
        t.scrollToItem(t.item(t.currentRow(),0),t.PositionAtCenter)

    def filter_steps(self):
        t=self.r.steps
        for n in range(t.rowCount()):
            t.setRowHidden(n, bool(self.state_filter.currentIndex() and
                                  t.item(n,7).text()!=self.state_filter.currentText()))

    def filter_plan(self):
        t=self.r.plan
        for i in range(t.rowCount()):
            t.setRowHidden(i,any(cb.currentIndex()>0 and cb.currentText()!=t.item(i,col).text()
                                 for cb,col in ((self.pol,2),(self.band,3))))

    def preview(self):
        r=self.r
        idx=r.pick.currentData()
        values=["—"]*4
        if idx is not None:
            recipe=r.lib.items[idx]["recipe"]
            items=plan(recipe)
            values=["、".join(f"{ang:g}°" for ang in recipe["angles"]),
                    "、".join(dict.fromkeys(item["pol"] for item in items)),
                    f"{min(i['start'] for i in items):g} – {max(i['stop'] for i in items):g} nm",
                    f"{max(i['repeat'] for i in items)} 轮"]
        for field,val in zip(self.details,values):
            field.setText(val)
        for cb,name,col in ((self.pol,"全部偏振",2),(self.band,"全部波段",3)):
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(name)
            cb.addItems(list(dict.fromkeys(r.plan.item(i,col).text() for i in range(r.plan.rowCount()))))
            cb.setFixedWidth(100)
            cb.blockSignals(False)
        self.filter_plan()

    def fit_statistics(self):
        live = self.display.run_mode
        sizes = (228,232,220,220,160) if live else (225,226,214,214,181)
        pads = (37,60,60,60,60) if live else (37,57,56,56,56)
        factor = min(1., max(0., (self.parent().width()-1190)/346))
        layout = self.statistics.layout()
        for block, size, pad in zip(self.stat_blocks, sizes, pads):
            layout.setStretchFactor(block, size)
            block.layout().setContentsMargins(round(10+(pad-10)*factor), 0, 1, 6)

    def set_mode(self):
        r=self.r
        self.fit_statistics()
        self.fit_progress()
        recipe=self.display.run_mode
        running=recipe and r.session is not None
        self.recipe_stack.setCurrentIndex(1 if running else 0)
        self.area.graph.setVisible(not recipe or running)
        self.area.records.setVisible(recipe or self.area.show_records.isChecked())
        self.record_buttons.setVisible(not recipe)
        self.record_tabs.setVisible(not recipe)
        self.plan_bar.setVisible(recipe and not running)
        self.run_bar.setVisible(running)
        self.progress.setVisible(not recipe or running)
        self.area.stop.setVisible(not recipe or running)
        self.area.detectors.setVisible(not recipe)
        for b in self.buttons[3:8]:
            b.hide()
        r.start.setVisible(recipe and not running)
        if recipe and not running:
            self.preview()
        self.sync_axis()
        if running:
            self.live()
        else:
            self.update_values()
        self.status()

    def live(self):
        from measurement.records import STATE
        r=self.r
        s=r.session
        run=s.run
        state=s.state
        t=s.row
        self.state_dot.setVisible(state == "scanning")
        self.state.setText(STATE[state])
        self.sample.setText(run['sample'])
        self.version.setText(f"v{run['recipe']['version']}")
        for fld,value in zip(self.spec,[run["recipe"]["name"],
                run["batch"] or "—",run["size"],run["operator"]]):
            fld.setText(value)
        self.step.setText(str(run['cursor'] + 1))
        self.step_total.setText(f"/ {len(run['plan'])}")
        role = ROLES[t["role"]]
        pol = t["pol"]+" 偏振"
        if "source_scan" in t:
            role += f" · Scan{t['source_scan']}"
            pol += f" {t['polarizer']:g}°"
        for fld,value in zip(self.info,[role,pol,f"{t['angle']:g}°",
                f"{t['start']:g}–{t['stop']:g} nm",f"{t['step']:g} nm",t["filter"]]):
            fld.setText(value)
        confirmed = state == "scanning" and not s.pausing
        self.confirmed.setVisible(confirmed)
        r.notice.setProperty("confirmed", confirmed)
        r.notice.style().unpolish(r.notice)
        r.notice.style().polish(r.notice)
        r.notice.updateGeometry()
        if state=="scanning":
            status = "背景光自动采集 · 保持样品位置" if s.automatic_background else "已确认"+s.before["placement"]
            r.notice.setText(status if not s.pausing else "本条完成后暂停")
        self.review_buttons.setVisible(state=="review")
        r.pause.setVisible(state in ("scanning","confirm"))
        r.check_switch.setVisible(state in ("confirm","paused","fault","file"))
        r.back.setVisible(state in ("stopped","locked","review","archived"))
        r.show_report.setVisible(state in ("review","archived"))
        self.area.stop.setVisible(state not in ("stopped","locked","review","archived"))
        self.filter_steps()
        if state == "scanning" and r.steps.currentRow() == run["cursor"]:
            r.steps.scrollToItem(r.steps.item(run["cursor"], 0), r.steps.PositionAtCenter)
        self.update_values()

    def update_values(self):
        r=self.r
        s=r.session
        completed = not s and bool(self.area.progress.property("manualComplete"))
        self.stat_titles[1].setText("末点电流" if completed else "实时电流")
        if completed != self.manual_done:
            self.manual_done = completed
            self.progress_heading.setStyleSheet("font-size:14px;color:#008970;" if completed else "")
            self.area.progress.setStyleSheet("QProgressBar::chunk {background:#0ba58d;}" if completed else "")
            self.percent.setVisible(not completed)
            self.finished_count.setVisible(completed)
            self.progress_done.setVisible(completed)
            self.count.setVisible(not completed)
        if s:
            from measurement.workflow import progress
            done, total, active = progress(s)
            percent = done * 100 / total
            self.count.setText(f"{done:,} / {total:,} 点")
            self.percent.setText(f"{percent:.1f}%")
            self.progress_heading.setText("总进度")
            r.progress.setValue(int(percent))
            count_text = str(len(s.run["plan"]))
            self.plan_count.setText(count_text)
            badge_width = max(28, self.plan_count.fontMetrics().horizontalAdvance(count_text) + 10)
            self.plan_count.setFixedWidth(badge_width)
            self.scan_tab.setFixedWidth(72 + badge_width)
            n=s.run['cursor']
            if r.steps.item(n,6):
                r.steps.item(n,6).setText(f"{s.row['count'] if s.run['selected'][n] else active} / {s.row['count']}")
            self.display.title.setText("实时光谱")
            t = s.row
            if s.state in ("review","archived") and r.steps.currentRow()>=0:
                t=s.run["plan"][r.steps.currentRow()]
            elif s.points and s.run["attempts"] and s.run["attempts"][-1]["index"]!=n:
                t=s.run["plan"][s.run["attempts"][-1]["index"]]
            self.trace.setText(ROLES[t["role"]]+" · "+t["pol"]+" 偏振")
            points = self.navigation.run_points
            count = len(points)
            last = points[-1][1] if count else 0
            unit="pA" if s.source!="file" else ""
            target=t["count"]
        else:
            self.progress_heading.setText("上次扫描已完成" if completed else "扫描进度")
            if completed and self.area.progress.value() != 100:
                self.area.progress.setValue(100)
            self.percent.setText(f"{max(0,self.area.progress.value())}%")
            reading = self.navigation.readout
            self.trace.setText(reading.title)
            self.display.title.setText("扫描曲线")
            count = target = reading.count
            last, unit = reading.last, reading.unit
            committed = self.area.progress.property("committedPoints") or 0
            if completed:
                self.finished_count.setText(f"{committed:,} / {committed:,} 点")
            else:
                self.count.setText(f"{count:,} 点" if count else "")
        self.legend_icon.setVisible(bool(self.trace.text()))
        self.legend_line.setVisible(bool(self.trace.text()))
        def field(index, value, suffix=""):
            self.stats[index].setText(str(value))
            self.units[index].setText(suffix)
        wave, sample_angle, detector_angle = self.area.readings()
        if s and count and s.source == "sim":
            wave = f"{points[-1][0]:.3f}"
            if "axes_deg" in t:
                sample_angle, detector_angle = (f"{v:g}" for v in t["axes_deg"])
        if wave.endswith("0") and "." in wave and len(wave.rsplit(".", 1)[1]) > 3:
            whole, digits = wave.rsplit(".", 1)
            wave = whole + "." + digits[:3] + digits[3:].rstrip("0")
        field(0, wave, "nm")
        field(1,f"{last:.3f}" if count else "—",unit if count else "")
        field(2, sample_angle,"°")
        field(3, detector_angle,"°")
        field(4,str(count),f" / {target}" if target else "")

    def footer(self, outer):
        bottom, row = frame("bottom", True, 0, 12)
        bottom.setFixedHeight(30)
        row.setContentsMargins(20, 0, 20, 0)
        self.machine, self.saved, self.clock_label = label(), label(), label()
        row.setSpacing(8)
        row.addWidget(icon_label("monitor", size=14))
        row.addWidget(self.machine)
        row.addStretch()
        self.disk_icon = icon_label("disk", size=14)
        row.addWidget(self.disk_icon)
        row.addWidget(self.saved)
        row.addSpacing(8)
        row.addWidget(separator(12))
        row.addSpacing(8)
        row.addWidget(icon_label("clock", size=14))
        row.addWidget(self.clock_label)
        outer.addWidget(bottom)

    def status(self):
        r=self.r
        now=datetime.now()
        self.clock_label.setText(now.strftime("%Y-%m-%d    %H:%M:%S"))
        self.flask.setVisible(self.r.view.simulated)
        self.source.setText("模拟模式" if self.r.view.simulated else ("待核验" if self.r.station.locked else "仪器模式"))
        dot_color = "#f59e0b" if self.r.station.locked else ("#38bdf8" if self.r.view.simulated else "#10b981")
        self.conn_dot.setStyleSheet(f"border-radius:3px; background:{dot_color};")
        self.quick_stop.setEnabled(self.area.stop.isEnabled())
        # Dynamic contextual subtitle in top titlebar
        if self.active == 0:
            if r.session:
                run = r.session.run
                self.page_context.setText(f"{run['sample']}  ·  {run['recipe']['name']} v{run['recipe']['version']}")
            elif self.display.run_mode:
                rec = r.pick.currentText() or "请选择测量配方"
                self.page_context.setText(f"配方测量  ·  {rec}")
            else:
                self.page_context.setText(f"手动扫描  ·  {self.axis.currentText()}")
        elif self.active == 1:
            self.page_context.setText("配方模板、波段分段与版本修订")
        elif self.active == 2:
            self.page_context.setText("测量归档、UV 曲线比对与原生 Excel 导出")
        elif self.active == 3:
            self.page_context.setText("机台档案核验与 160.8 nm 波长校准")
        from measurement.station import station_status
        status = station_status(r.station, r.view.simulated)
        if r.view.simulated:
            from html import escape
            parts = [escape(value.strip()) for value in status.split("|")]
            self.machine.setTextFormat(Qt.RichText)
            self.machine.setText(parts[0] + "&#160;&#160;&#160;&#160;<span style='color:#ccdaeb'>│</span>" +
                                 "".join(f"&#160;&#160;&#160;&#160;&#160;<span style='color:#00a38a;font-size:10px'>●</span>&#160;&#160;{v}" for v in parts[1:]))
        else:
            self.machine.setTextFormat(Qt.PlainText)
            self.machine.setText(status)
        self.machine.setToolTip(status)
        warning = "试测归档待核查" if r.lib.recovery_errors else ""
        self.saved.setText(self.area.message() or ("停止后须核对位置" if r.station.locked else warning))
        self.disk_icon.setVisible(bool(self.saved.text()))
        self.saved.setToolTip("\n".join(r.lib.recovery_errors))
        directory = str(self.area.directory())
        self.path.setToolTip(directory)
        self.path.setText(directory)
        self.manual_ready.setVisible("就绪" in self.manual.status.text() and not self.r.busy())
        self.ready_icon.setVisible(r.start.isEnabled())
        self.ready_text.setText("准备就绪" if r.start.isEnabled() else "待核对")
        busy=self.r.busy()
        self.axis_action.setEnabled(not busy and r.session is None and not self.r.view.refresh_positions)
        self.spectral_action.setEnabled(not busy and r.session is None and not self.display.run_mode)
        self.manual.autosave.setEnabled(not busy and r.session is None)
        self.manual.directory.setEnabled(not busy and r.session is None)
        self.sync_navigation(busy)
        for widget in (self.axis,self.auto,self.directory):
            widget.setDisabled(busy)
        self.elapsed_icon.setVisible(bool(r.session))
        if r.session:
            start=datetime.fromisoformat(r.session.run["started"])
            elapsed=datetime.now(start.tzinfo)-start
            self.timer_text.setText(str(elapsed).split(".")[0].zfill(8))
        else:
            self.timer_text.clear()
        if not self.active and not r.session:
            self.update_values()
