"""V4 Precision Workbench: 68px Top Nav, 76px Page Header, 356px Right Control Sidebar, 46px Status Bar."""
from datetime import datetime
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, QObject
from PyQt5.QtGui import QColor, QFont, QIcon
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTabBar, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)
from measurement.method import ROLES, plan
from utilities_qt.widgets import (
    ColumnLayout, EmptyCardState, PrismBanner,
    ScanNameDelegate, StatusDelegate, ToggleSwitch, TopIconButton,
    TopNavButton, bar, fill, label, repolish, set_pill, table,
)
from utilities_qt.appearance import action_icon, brand_pixmap, glyph
from utilities_qt.typography import apply_mono


def frame(name, horizontal=False, margin=0, gap=8):
    f = QFrame()
    f.setObjectName(name)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(f)
    if isinstance(margin, tuple):
        layout.setContentsMargins(*margin)
    else:
        layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return f, layout


def line(layout):
    rule = QFrame()
    rule.setObjectName("rule")
    rule.setFixedHeight(1)
    layout.addWidget(rule)
    return rule


def icon_label(name, color=None, size=16):
    from utilities_qt import theme
    color = color or theme.palette()["icon"]
    icon = label()
    icon._glyph_name = name
    icon._glyph_size = size
    icon.setPixmap(glyph(name, color).pixmap(size, size))
    icon.setFixedSize(size, size)
    return icon


def retint_icon(widget, color):
    if widget is not None and hasattr(widget, "_glyph_name"):
        size = getattr(widget, "_glyph_size", 16)
        widget.setPixmap(glyph(widget._glyph_name, color).pixmap(size, size))


def number_label(kind):
    widget = label("", kind)
    font = widget.font()
    font.setLetterSpacing(QFont.AbsoluteSpacing, -0.35 if kind == "headline" else -0.45)
    widget.setFont(font)
    return widget


def separator(height=18, name="rule"):
    divider = QFrame()
    divider.setObjectName(name)
    divider.setFixedSize(1, height)
    return divider


def highlight_segment(button):
    return button


def toggle_icon(button, shape, active, idle):
    icon = glyph(shape, idle, gap=6)
    on = glyph(shape, active, gap=6).pixmap(48, 36)
    for mode in (QIcon.Normal, QIcon.Active, QIcon.Disabled):
        icon.addPixmap(on, mode, QIcon.On)
    button.setIcon(icon)


def push(title, callback, kind=""):
    b = QPushButton(title)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(callback)
    return b


def stacked_field(caption_text, field_widget):
    col = QVBoxLayout()
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(5)
    cap = label(caption_text, "fieldCaption")
    col.addWidget(cap)
    field_widget.setMinimumWidth(0)
    field_widget.setMaximumWidth(16777215)
    field_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    col.addWidget(field_widget)
    return col


def kv_rows(layout, captions):
    items = []
    group = QVBoxLayout()
    group.setContentsMargins(0, 0, 0, 0)
    group.setSpacing(9)
    layout.addLayout(group)
    for caption in captions:
        k = label(caption, "key")
        v = label("—", "datum")
        v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row = bar(k, None, v)
        row.setContentsMargins(0, 0, 0, 0)
        group.addLayout(row)
        items.append(v)
    return items


def stretch_table(t, starts, row_height=40, header_height=35):
    t.setAlternatingRowColors(False)
    t.columns = ColumnLayout(t, starts)
    t.horizontalHeader().setFixedHeight(header_height)
    t.verticalHeader().setDefaultSectionSize(row_height)
    t.verticalHeader().hide()


def _describe_queue_cmd(raw_line):
    text = raw_line.strip()
    if not text:
        return "", "", ""
    parts = text.split(None, 1)
    cmd = parts[0].upper()
    arg = parts[1].strip() if len(parts) > 1 else ""
    axis_names = {
        "MDA": "单色仪", "SRA": "样品台旋转", "STA": "样品台平移",
        "SAA": "样品角度", "DRA": "探测器旋转", "FWA": "滤光轮",
    }
    tokens = arg.split()
    if cmd == "MOVE" and len(tokens) >= 2:
        ax = axis_names.get(tokens[0].upper(), tokens[0])
        unit = "nm" if tokens[0].upper() == "MDA" else ("mm" if tokens[0].upper() == "STA" else "°")
        note = f"{ax}移动至 {tokens[1]} {unit}"
    elif cmd == "WAIT" and tokens:
        note = f"等待 {tokens[0]} 秒"
    elif cmd == "SAVENEXT":
        note = "设置下一条扫描的保存目录"
    elif cmd == "RUN" and len(tokens) >= 4:
        unit = "nm" if tokens[0].upper() == "MDA" else ("mm" if tokens[0].upper() == "STA" else "°")
        note = f"按 {tokens[3]} {unit} 步长扫描"
    elif cmd == "HOME":
        ax = axis_names.get(tokens[0].upper(), "全部轴") if tokens else "全部轴"
        note = f"{ax}执行机械回零"
    else:
        note = "队列控制指令"
    return cmd, arg, note


def _classify_event(msg):
    if "已接收" in msg or "采集中" in msg or "背景光自动" in msg:
        return "采集"
    if "开始" in msg:
        return "开始"
    if "确认" in msg or "核对" in msg:
        return "核对"
    if "保存" in msg or "校验通过" in msg or "完成" in msg:
        return "保存"
    if "暂停" in msg:
        return "暂停"
    if "停止" in msg or "中断" in msg:
        return "停止"
    return "状态"


def _fmt_electric(val):
    if val == 0 or 1e-3 <= abs(val) < 1e4:
        s = f"{val:.4f}"
        return s[:-1] if s.endswith("0") else s
    return f"{val:.4g}"


class Workspace(QObject):
    PAGE_TITLES = ("测量工作台", "配方库", "历史与报告", "设备与校准")

    @property
    def _host(self):
        parent = self.parent()
        return parent.window() if parent is not None else None

    def __init__(self, parent, *, state, recipe, display, area, toolbar, manual, records):
        super().__init__(parent)
        from utilities_qt import theme
        self.r, self.display = recipe, display
        self.area, self.manual, self.record_panel = area, manual, records
        self.navigation = state
        self.extra = {}
        if hasattr(self._host, "ref_area"):
            self._host.ref_area.setParent(area.hidden)
            self._host.ref_area.hide()

        outer = area.layout
        area.hidden.hide()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.shell, main_col = frame("shell", False, 0, 0)
        outer.insertWidget(0, self.shell, 1)

        self.header(main_col, toolbar)

        self.pages = QStackedWidget()
        self.pages.setContentsMargins(28, 0, 28, 0)
        main_col.addWidget(self.pages, 1)

        # Page 0: Measurement Workbench (Left Main Area + 18px Gap + 356px Right Control Sidebar)
        self.work, work_row = frame("work", True, 0, 18)
        self.pages.addWidget(self.work)

        self.left_area, left_col = frame("workArea", False, 0, 18)
        work_row.addWidget(self.left_area, 1)
        left_col.addWidget(self.area.graph, 456)
        left_col.addWidget(self.area.records, 296)
        self.area.records.setMinimumSize(0, 0)
        self.area.graph.setMinimumSize(0, 0)

        self.sidebar = self.area.sidebar
        self.sidebar.setMinimumSize(316, 0)
        self.sidebar.setMaximumWidth(356)
        work_row.addWidget(self.sidebar, 0)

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
        if obj is self.parent() and event.type() == QEvent.Resize:
            self.resize()
        if obj in getattr(self.record_panel, "tables", ()) and event.type() in (QEvent.Resize, QEvent.Show):
            self._sync_empty_table_overlay()
        return False

    def resize(self):
        w = self.parent().width()
        h = self.parent().height()
        margin = 20 if w < 1340 else 28
        gap = 14 if w < 1340 else 18
        self.top_nav.layout().setContentsMargins(margin, 0, margin, 0)
        self.page_header.layout().setContentsMargins(margin, 0, margin, 0)
        self.pages.setContentsMargins(margin, 0, margin, 0)
        self.bottom_bar.layout().setContentsMargins(margin, 0, margin, 0)
        self.work.layout().setSpacing(gap)
        self.left_area.layout().setSpacing(12 if h < 820 else gap)

        ctrl_w = 356 if w >= 1400 else max(316, round(w * 0.248))
        self.sidebar.setFixedWidth(ctrl_w)
        page_side_w = 334 if w >= 1400 else max(296, round(w * 0.235))
        for index, page in self.extra.items():
            (page.left if index == 1 else page.sidebar).setFixedWidth(page_side_w)
            page.layout().setSpacing(gap)

        compact = h < 840
        self.page_header.setFixedHeight(60 if compact else 76)
        self.bottom_bar.setFixedHeight(40 if compact else 46)
        self.statistics.setFixedHeight(78 if compact else 102)
        self._style_stats(compact)
        pad_v = 12 if compact else 20
        pad_h = 18 if compact else 22
        if hasattr(self, "actions_wrap"):
            self.actions_wrap.layout().setContentsMargins(pad_h, 8, pad_h, 12 if compact else 18)
        if hasattr(self, "manual_panel_layout"):
            self.manual_panel_layout.setContentsMargins(pad_h, 10 if compact else 18, pad_h, 6 if compact else 12)
            self.manual_panel_layout.setSpacing(5 if compact else 12)
        if hasattr(self, "setup_page_layout"):
            self.setup_page_layout.setContentsMargins(pad_h, pad_v - 2, pad_h, pad_v - 4)
            self.setup_page_layout.setSpacing(8 if compact else 13)
        if hasattr(self, "live_body_layout"):
            self.live_prism.setFixedHeight(88 if compact else 122)
            self.live_body_layout.setContentsMargins(pad_h, 10 if compact else 15, pad_h, 12 if compact else 18)
            self.live_body_layout.setSpacing(6 if compact else 11)
        if hasattr(self, "live_rows_box"):
            self.live_rows_box.setSpacing(5 if compact else 8)
        self.modes.setFixedHeight(38 if compact else 40)
        self.plan_bar.setFixedHeight(54 if compact else 60)
        self.run_bar.setFixedHeight(52 if compact else 58)
        self.fit_statistics()
        self._sync_empty_table_overlay()

    def _accent_color(self):
        from utilities_qt import theme
        return theme.palette()["accent"]

    def _style_stats(self, compact=None):
        if not hasattr(self, "stats"):
            return
        if compact is None:
            compact = self.parent().height() < 840
        accent = self._accent_color()
        sig = (compact, accent)
        if getattr(self, "_stats_style_sig", None) == sig:
            return
        self._stats_style_sig = sig
        readout_px = 24 if compact else 30
        for s_lbl in self.stats:
            s_lbl.setStyleSheet(
                f"font-size:{readout_px}px; font-weight:500;"
                + (f" color:{accent};" if s_lbl.objectName() == "wavelength" else "")
            )

    def header(self, main_col, toolbar):
        from utilities_qt import theme
        p = theme.palette()

        # 1. 68px Dark Navy Top Horizontal Navigation Bar (#0C1B34 / #0B1422)
        self.top_nav, top_row = frame("topNav", True, (28, 0, 28, 0), 0)
        self.top_nav.setFixedHeight(68)

        brand_icon = label()
        brand_icon.setPixmap(brand_pixmap(24))
        brand_icon.setAlignment(Qt.AlignVCenter)
        top_row.addWidget(brand_icon)
        top_row.addSpacing(10)
        wordmark = label("MMC", "wordmark")
        top_row.addWidget(wordmark)
        top_row.addSpacing(34)

        self.nav = []
        nav_icons = ("wave", "layers", "history", "cpu")
        for n, (title, icon) in enumerate(zip(self.PAGE_TITLES, nav_icons)):
            b = TopNavButton(title, icon)
            b.clicked.connect(lambda checked, i=n: self.r.guard(lambda: self.show_page(i)))
            b.setChecked(n == 0)
            top_row.addWidget(b)
            self.nav.append(b)

        top_row.addStretch()

        # Mode badge in top bar
        mode_wrap, mode_box = frame("topMode", True, (6, 0, 6, 0), 7)
        self.flask = icon_label("flask", "#9CC2FF", 16)
        self.source = label("模拟模式", "modeName")
        mode_box.addWidget(self.flask)
        mode_box.addWidget(self.source)
        top_row.addWidget(mode_wrap)
        top_row.addSpacing(14)
        top_row.addWidget(separator(20, "topDivider"))
        top_row.addSpacing(10)

        # Settings Menu (G01-G06)
        self.settings_menu = QMenu(self.parent())
        for folder in toolbar.menus:
            self.settings_menu.addMenu(folder)
        self.settings_menu.addSeparator()

        self.axis_config = QDialog(self.parent())
        self.axis_config.setWindowTitle("MMC  ·  轴映射配置")
        self.axis_config.setFixedWidth(488)
        from utilities_qt.typography import font_rule
        setup = QVBoxLayout(self.axis_config)
        setup.setContentsMargins(0, 0, 0, 0)
        setup.setSpacing(0)

        ax_head_frame, ax_head_row = frame("switchHead", True, (24, 18, 24, 16), 13)
        ax_badge, axb_row = frame("dialogIconBadge", True, 0, 0)
        ax_badge.setProperty("tone", "accent")
        ax_badge.setFixedSize(38, 38)
        self._axis_head_icon = QLabel()
        self._axis_head_icon.setAlignment(Qt.AlignCenter)
        axb_row.addWidget(self._axis_head_icon)
        ax_head_row.addWidget(ax_badge, 0, Qt.AlignVCenter)
        ax_head_row.addWidget(label("轴映射配置", "title"), 1, Qt.AlignVCenter)
        setup.addWidget(ax_head_frame)

        ax_body = QVBoxLayout()
        ax_body.setContentsMargins(24, 18, 24, 18)
        ax_body.setSpacing(12)
        for title, selector in zip(("单色仪", "样品台旋转", "样品台平移", "样品角度", "探测器旋转", "滤光轮"), toolbar.axes):
            selector.setMinimumWidth(272)
            ax_body.addLayout(bar(label(title), None, selector))
            selector.show()
        ax_info, axi_row = frame("infoBanner", True, (14, 10, 14, 10), 9)
        self._axis_info_icon = QLabel()
        self._axis_info_icon.setFixedSize(18, 18)
        self._axis_info_icon.setAlignment(Qt.AlignCenter)
        axi_row.addWidget(self._axis_info_icon, 0, Qt.AlignVCenter)
        axi_row.addWidget(label("同一物理轴只能分配一次。"), 1)
        ax_body.addWidget(ax_info)
        setup.addLayout(ax_body)

        ax_foot_frame, ax_foot_row = frame("dialogFooter", True, (24, 14, 24, 14), 10)
        self._axis_done_btn = push("完成", self.axis_config.accept, "primary")
        ax_foot_row.addStretch()
        ax_foot_row.addWidget(self._axis_done_btn)
        setup.addWidget(ax_foot_frame)

        def apply_axis_theme():
            pal = theme.palette()
            self.axis_config.setStyleSheet(font_rule() + theme.qss_dialog())
            self._axis_head_icon.setPixmap(theme.vector_pixmap("route", pal["accent"], 18))
            self._axis_info_icon.setPixmap(theme.vector_pixmap("info_circle", pal["accent"], 16))
            action_icon(self._axis_done_btn, "check", "#FFFFFF", 4)

        apply_axis_theme()
        theme.subscribe(apply_axis_theme)
        self.axis_config.destroyed.connect(lambda: theme.unsubscribe(apply_axis_theme))

        self.axis_action = self.settings_menu.addAction(glyph("route", p["icon"]), "轴映射", self.axis_config.exec)
        self.home_all_action = self.settings_menu.addAction(glyph("home", p["icon"]), "全部回零", toolbar.home)
        self.spectral_action = self.settings_menu.addAction(glyph("calc", p["icon"]), "光谱运算", toolbar.spectral)
        self.clear_action = self.settings_menu.addAction(glyph("minus", p["icon"]), "清空显示", toolbar.clear)

        self.theme_toggle = TopIconButton("切换暗室光学模式 / 浅色模式", "moon")
        self.theme_toggle.clicked.connect(lambda: theme.toggle_theme(persist=True))
        top_row.addWidget(self.theme_toggle)
        top_row.addSpacing(4)

        self.options = TopIconButton("机台设置与系统菜单", "sliders")
        self.options.clicked.connect(self._open_settings_menu)
        top_row.addWidget(self.options)
        top_row.addSpacing(4)

        self.help_button = TopIconButton("本版使用说明", "help")
        self.help_button.clicked.connect(toolbar.manual)
        top_row.addWidget(self.help_button)
        top_row.addSpacing(10)
        top_row.addWidget(separator(20, "topDivider"))
        top_row.addSpacing(14)

        # Global Top-Right Stop Button (w.master_stop_button, ALWAYS accessible)
        self.quick_stop = self.area.stop
        self.quick_stop.setText("停止")
        self.quick_stop.setToolTip("紧急停止当前运动与采集")
        self.quick_stop.setCursor(Qt.PointingHandCursor)
        self.quick_stop.setFixedHeight(38)
        self.quick_stop.setMinimumWidth(84)
        action_icon(self.quick_stop, "stop_square", "#FFFFFF", 4)
        self.quick_stop.show()
        top_row.addWidget(self.quick_stop)
        main_col.addWidget(self.top_nav)

        # 2. 76px Page Title Header Region
        self.page_header, h_row = frame("pageHeader", True, (28, 0, 28, 0), 14)
        self.page_header.setFixedHeight(76)
        self.page_title = label("测量工作台", "pageTitle")
        h_row.addWidget(self.page_title)

        #Workbench Mode Switcher: [配方测量 | 手动扫描] (B01, B03, C01)
        self.header_div = separator(22, "headerDivider")
        h_row.addWidget(self.header_div)
        self.modes, mode_row = frame("modeStrip", True, 3, 3)
        self.modes.setFixedHeight(40)
        for button, icon in ((self.r.run_mode, "layers"), (self.r.manual, "sliders")):
            button.setMinimumHeight(32)
            button.setCursor(Qt.PointingHandCursor)
            highlight_segment(button)
            toggle_icon(button, icon, p["accent"], p["icon"])
            button.setIconSize(QSize(18, 15))
            mode_row.addWidget(button)
        h_row.addWidget(self.modes)

        # Auxiliary left context badges for Library / History / Device pages
        self.page_slash = label("/", "pageSlash")
        self.page_slash.hide()
        self.page_context = label("", "pageContext")
        self.page_context.hide()
        self.page_pill = label("", "pagePill")
        self.page_pill.setFixedHeight(24)
        self.page_pill.hide()
        h_row.addWidget(self.page_pill)
        h_row.addWidget(self.page_slash)
        h_row.addWidget(self.page_context)

        h_row.addStretch()

        # Dynamic Right Action Area per Page
        self.header_right_stack = QStackedWidget()
        self.header_right_stack.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)

        # Slot 0: Workbench right status (RUN · ID + Status Pill)
        wb_right, wb_r_row = frame("wbHeaderRight", True, 0, 12)
        wb_r_row.addStretch()
        self.run_id_label = label("", "runIdLabel")
        apply_mono(self.run_id_label)
        self.run_id_label.hide()
        self.header_status_pill = label("● 等待采集")
        self.header_status_pill.setFixedHeight(28)
        self.header_status_pill.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        set_pill(self.header_status_pill, "ok")
        wb_r_row.addWidget(self.run_id_label)
        wb_r_row.addWidget(self.header_status_pill)
        self.header_right_stack.addWidget(wb_right)

        # Slot 1: Library actions ([导入记录] [+ 新建配方])
        lib_right, lib_r_row = frame("libHeaderRight", True, 0, 10)
        self.hdr_lib_import = push("导入记录", lambda: self._page_action(1, "import_record"))
        self.hdr_lib_import.setFixedHeight(38)
        self.hdr_lib_new = push("新建配方", lambda: self._page_action(1, "create_new"), "primary")
        self.hdr_lib_new.setFixedHeight(38)
        lib_r_row.addWidget(self.hdr_lib_import)
        lib_r_row.addWidget(self.hdr_lib_new)
        self.header_right_stack.addWidget(lib_right)

        # Slot 2: History actions ([打开数据目录] [导入旧测量])
        hist_right, hist_r_row = frame("histHeaderRight", True, 0, 12)
        from utilities_qt.widgets import open_file
        self.hdr_hist_folder = push("打开数据目录", lambda: self.r.guard(lambda: open_file(self.r.lib.root)), "link")
        self.hdr_hist_import = push("导入旧测量", lambda: self._page_action(2, "import_measurements"))
        self.hdr_hist_import.setFixedHeight(38)
        hist_r_row.addWidget(self.hdr_hist_folder)
        hist_r_row.addWidget(self.hdr_hist_import)
        self.header_right_stack.addWidget(hist_right)

        # Slot 3: Device status note / calibration badge
        dev_right, dev_r_row = frame("devHeaderRight", True, 0, 8)
        dev_r_row.addStretch()
        self.hdr_dev_note = label("当前连接保持原配置", "hint")
        self.hdr_dev_info = icon_label("info", p["icon"], 16)
        self.hdr_dev_cal_pill = label("校准中")
        self.hdr_dev_cal_pill.setFixedHeight(26)
        self.hdr_dev_cal_pill.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        set_pill(self.hdr_dev_cal_pill, "warn")
        self.hdr_dev_cal_pill.hide()
        dev_r_row.addWidget(self.hdr_dev_note)
        dev_r_row.addWidget(self.hdr_dev_info)
        dev_r_row.addWidget(self.hdr_dev_cal_pill)
        self.header_right_stack.addWidget(dev_right)

        h_row.addWidget(self.header_right_stack)
        main_col.addWidget(self.page_header)

    def _open_settings_menu(self):
        pos = self.options.mapToGlobal(self.options.rect().bottomRight())
        hint_w = self.settings_menu.sizeHint().width()
        pos.setX(pos.x() - hint_w + 4)
        pos.setY(pos.y() + 6)
        self.settings_menu.exec_(pos)

    def _page_action(self, page_idx, action_name):
        page = self.extra.get(page_idx)
        if page is None:
            return

        def _run():
            if action_name == "import_record":
                page.import_record()
            elif action_name == "create_new":
                page.create(True)
            elif action_name == "import_measurements":
                page.import_measurements()

        self.r.guard(_run)
        self._sync_breadcrumb()

    def _sync_breadcrumb(self):
        r = self.r
        idx = self.active
        self.page_title.setText(self.PAGE_TITLES[idx])
        self.header_div.setVisible(idx == 0)
        self.modes.setVisible(idx == 0)
        self.header_right_stack.setCurrentIndex(idx)

        if idx == 0:
            self.page_pill.hide()
            self.page_slash.hide()
            self.page_context.hide()
            if r.session:
                run = r.session.run
                self.page_context.setText(f"{run['sample']}  ·  {run['recipe']['name']} v{run['recipe']['version']}")
                self.run_id_label.setText(f"RUN · {run['id']}")
                self.run_id_label.show()
            else:
                self.run_id_label.hide()
                if self.display.run_mode:
                    rec = r.pick.currentText() or "请选择配方"
                    self.page_context.setText(f"配方测量  ·  {rec}")
                else:
                    self.page_context.setText(f"手动扫描  ·  {self.axis.currentText()}")
        elif idx == 1:
            self.page_pill.hide()
            self.page_slash.hide()
            lib = self.extra.get(1)
            cnt = lib.list.count() if lib is not None else len(r.lib.items)
            self.page_context.setText(f"{cnt} 个版本")
            self.page_context.show()
            if lib is not None:
                self.hdr_lib_import.setEnabled(not lib.dirty)
                self.hdr_lib_new.setEnabled(not lib.dirty)
        elif idx == 2:
            self.page_pill.hide()
            self.page_slash.hide()
            self.page_context.setText("测量归档、UV 曲线比对与原生 Excel 导出")
            self.page_context.hide()
        elif idx == 3:
            dev = self.extra.get(3)
            active = r.station.profile or {}
            m_name = "模拟机台" if r.view.simulated else active.get("machine", "手动控制")
            self.page_pill.setText(m_name)
            set_pill(self.page_pill, "accent")
            self.page_pill.show()
            calibrating = bool(dev is not None and dev.wave.active)
            cal_running = bool(dev is not None and dev.wave.timer.isActive())
            self.page_slash.setVisible(calibrating)
            self.page_context.setText("波长校准" if calibrating else "机台档案核验与 160.8 nm 波长校准")
            self.page_context.setVisible(calibrating)
            self.hdr_dev_note.setVisible(not cal_running)
            self.hdr_dev_info.setVisible(not cal_running)
            self.hdr_dev_cal_pill.setVisible(cal_running)

    def apply_theme(self):
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        p = theme.palette()
        self._host.setStyleSheet(font_rule() + theme.qss_main())
        self.theme_toggle.icon_name = "sun" if theme.is_dark() else "moon"
        for b in (*self.nav, self.theme_toggle, self.options, self.help_button):
            b.update()
        for menu, icon in (
            (self._host.menuFile, "report"),
            (self._host.menuEdit, "route"),
            (self._host.menuView, "monitor"),
            (self._host.menuHelp, "summary"),
            (self._host.menuAbout, "info"),
        ):
            menu.setIcon(glyph(icon, p["icon"]))
        self.axis_action.setIcon(glyph("route", p["icon"]))
        self.home_all_action.setIcon(glyph("home", p["icon"]))
        self.spectral_action.setIcon(glyph("calc", p["icon"]))
        self.clear_action.setIcon(glyph("minus", p["icon"]))

        action_icon(self.hdr_lib_import, "import", p["icon"])
        action_icon(self.hdr_lib_new, "plus", "#FFFFFF")
        action_icon(self.hdr_hist_folder, "folder", p["icon"])
        action_icon(self.hdr_hist_import, "import", p["icon"])
        retint_icon(self.hdr_dev_info, p["icon"])

        if hasattr(self, "r"):
            for button, icon in ((self.r.run_mode, "layers"), (self.r.manual, "sliders")):
                toggle_icon(button, icon, p["accent"], p["icon"])
        if hasattr(self, "axis_map_link"):
            action_icon(self.axis_map_link, "route", p["accent"], 3)
        if hasattr(self, "queue_link"):
            action_icon(self.queue_link, "list", p["accent"], 3)
        if hasattr(self, "manage_button"):
            action_icon(self.manage_button, "layers", p["accent"], 3)
        if hasattr(self, "locate_button"):
            action_icon(self.locate_button, "fit", p["icon"], 4)
        if hasattr(self, "ref_settings_link"):
            action_icon(self.ref_settings_link, "sliders", p["accent"], 3)
        if hasattr(self, "ref_close_btn"):
            self.ref_close_btn.setIcon(glyph("close", p["icon"]))
        if hasattr(self, "run_stop"):
            action_icon(self.run_stop, "stop_outline", p["danger"], 4)
        if hasattr(self, "r"):
            action_icon(self.r.retest, "refresh", p["icon"], 4)
            action_icon(self.r.change, "check", p["icon"], 4)
            action_icon(self.r.save_run, "archive", p["icon"], 4)
            action_icon(self.r.show_report, "wave", "#FFFFFF", 5)
            action_icon(self.r.check_switch, "check", "#FFFFFF", 5)
            action_icon(self.r.pause, "pause", p["text1"], 5)
        for icon_widget, color in (
            (getattr(self, "progress_done", None), p["ok"]),
            (getattr(self, "confirmed", None), p["accent"]),
            (getattr(self, "path_icon", None), p["icon"]),
            (getattr(self, "ports_icon", None), p["accent"]),
            (getattr(self, "ref_info_icon", None), p["accent"]),
            (getattr(self, "footer_monitor_icon", None), p["icon"]),
            (getattr(self, "footer_cal_icon", None), p["icon"]),
            (getattr(self, "disk_icon", None), p["icon"]),
            (getattr(self, "clock_icon", None), p["icon"]),
        ):
            retint_icon(icon_widget, color)
        for ic in getattr(self, "live_row_icons", ()):
            retint_icon(ic, p["icon"])
        for spin, move, home, _ in self.manual.moves:
            action_icon(move, "move", p["text1"])
            action_icon(home, "home", p["icon"])
            if hasattr(spin, "_unit"):
                spin._unit.setStyleSheet(f"color:{p['text3']}; font-size:13px; padding:0;")
        for group in self.manual.ranges:
            for spin in group:
                if hasattr(spin, "_unit"):
                    spin._unit.setStyleSheet(f"color:{p['text3']}; font-size:13px; padding:0;")
        for button, icon in zip(self.record_panel.tools, ("calc", "save", "trash")):
            action_icon(button, icon, p["danger"] if icon == "trash" else p["icon"])
        if len(self.record_panel.queue_actions) >= 2:
            action_icon(self.record_panel.queue_actions[0], "folder", p["icon"])
            action_icon(self.record_panel.queue_actions[1], "start", "#FFFFFF")
        if hasattr(self._host, "ref_reset"):
            action_icon(self._host.ref_reset, "refresh", p["icon"])
            action_icon(self._host.ref_enact, "calc", "#FFFFFF")
        if hasattr(self, "display") and hasattr(self.display, "canvas"):
            self.display.canvas.apply_theme()
        for t in (*self.record_panel.tables, self.r.plan, self.r.steps):
            t.viewport().update()
        if hasattr(self, "live_prism"):
            self.live_prism.update()
        if hasattr(self, "auto"):
            self.auto.update()
        self._style_stats()
        if hasattr(self, "display") and getattr(self.display, "series_items", None):
            cols = p["plot_colors"]
            self.display.series_items = [
                (cols[i % len(cols)], name_txt)
                for i, (_, name_txt) in enumerate(self.display.series_items)
            ]
        if hasattr(self, "r") and self.r.session is not None:
            self.live()
        self._refresh_series_legend(force=True)
        self.status()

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
            page = (LibraryPage, HistoryPage, DevicePage)[index - 1](r)
            self.extra[index] = page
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
        for i, button in enumerate(self.nav):
            button.setChecked(i == index)
        if index == 2:
            self.extra[2].enter()
        elif index:
            self.extra[index].refresh()
        else:
            if previous != 2:
                self.display.restore()
            self.set_mode()
        self._sync_breadcrumb()

    def controls(self):
        from utilities_qt import theme
        p = theme.palette()
        r = self.r
        box = self.manual.layout
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        r.history_button.hide()
        self.manual.modes.setContentsMargins(0, 0, 0, 0)
        box.removeItem(self.manual.modes)

        self.manual_controls()
        self.reference_drawer()
        self.recipe_controls()

        # Pinned action buttons for Manual & Recipe Setup (at bottom of right sidebar)
        self.actions_wrap, actions_outer = frame("controlsWrap", False, (22, 8, 22, 18), 0)
        self.actions, actions = frame("controls", True, 0, 10)
        actions_outer.addWidget(self.actions)

        self.run_stop = push("停止", self.area.stop.click, "runStopBtn")
        action_icon(self.run_stop, "stop_outline", p["danger"], 4)
        self.run_stop.hide()

        self.buttons = [
            *self.manual.starts,
            r.start,
            r.pause,
            r.check_switch,
            r.back,
            r.show_report,
            self.run_stop,
        ]
        for b in (*self.manual.starts, r.start):
            b.setProperty("hero", True)
            b.setMinimumSize(0, 46)
            b.setMaximumSize(16777215, 46)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setCursor(Qt.PointingHandCursor)
            action_icon(b, "start", "#FFFFFF")
            actions.addWidget(b, 1)

        # Recipe Live Run buttons sit inside the live card footer (below 总进度)
        self.live_actions_row.setSpacing(8)
        for b in (r.pause, r.check_switch, r.back, r.show_report, self.run_stop):
            b.setMinimumSize(72 if b is self.run_stop else 0, 44)
            b.setMaximumSize(16777215, 46)
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setCursor(Qt.PointingHandCursor)
            stretch = 90 if b is r.back else (130 if b is self.run_stop else 206)
            self.live_actions_row.addWidget(b, stretch)

        r.pause.setObjectName("")
        r.pause.setText("暂停采集")
        action_icon(r.pause, "pause", p["text1"], 5)
        r.check_switch.setObjectName("primary")
        action_icon(r.check_switch, "check", "#FFFFFF", 5)
        r.show_report.setObjectName("primary")
        r.show_report.setText("查看结果")
        action_icon(r.show_report, "wave", "#FFFFFF", 5)
        r.back.setObjectName("")
        r.back.setText("返回")

        box.addWidget(self.ref_drawer, 1)
        box.addWidget(self.actions_wrap, 0)
        box.setStretchFactor(self.manual.scroll, 1)
        box.setStretchFactor(r, 1)

    def manual_controls(self):
        from utilities_qt import theme
        p = theme.palette()
        self.old_controls = self.manual.scroll.takeWidget()
        self.old_controls.setParent(self.area.hidden)
        self.old_controls.hide()
        panel_w, v = frame("manual", False, (22, 18, 22, 14), 12)
        self.manual_panel_layout = v
        self.manual.scroll.setWidgetResizable(True)
        self.manual.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.manual.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.manual.scroll.setMinimumSize(0, 0)
        self.manual.scroll.setWidget(panel_w)

        self.manual.status.setParent(self.area.hidden)
        self.manual.status.hide()

        self.axis_map_link = push("轴映射", self.axis_config.exec, "link")
        action_icon(self.axis_map_link, "route", p["accent"], 3)
        v.addLayout(bar(label("设备控制", "heading"), None, self.axis_map_link))

        self.axis = QComboBox()
        self.axis.addItems(["单色仪", "样品台旋转", "样品台平移", "联动扫描", "探测器旋转", "样品角度"])
        v.addLayout(stacked_field("扫描轴", self.axis))
        self.source_field_wrap = QWidget()
        sf_lay = stacked_field("信号来源", self.area.detectors)
        self.source_field_wrap.setLayout(sf_lay)
        v.addWidget(self.source_field_wrap)

        self.target_text = label("目标位置", "fieldCaption")
        target = QVBoxLayout()
        target.setSpacing(6)
        target.addWidget(self.target_text)
        self.hidden_axis = label("", "key")
        self.hidden_axis.setWordWrap(True)
        target.addWidget(self.hidden_axis)

        self.move_stack = QStackedWidget()
        self.move_stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for spin, move, home, unit in self.manual.moves:
            f, col_box = frame("target", False, 0, 8)
            self.spin(spin, unit)
            col_box.addWidget(spin)
            btn_row = QHBoxLayout()
            btn_row.setContentsMargins(0, 0, 0, 0)
            btn_row.setSpacing(10)
            for b, title in ((move, "移动"), (home, "回零")):
                b.setMinimumSize(0, 38)
                b.setMaximumSize(16777215, 38)
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                action_icon(b, "move" if b is move else "home")
                b.setText(title)
                btn_row.addWidget(b, 1)
            col_box.addLayout(btn_row)
            self.move_stack.addWidget(f)
        target.addWidget(self.move_stack)
        v.addLayout(target)

        line(v)

        self.queue_link = push("指令队列", self.open_queue, "link")
        action_icon(self.queue_link, "list", p["accent"], 3)
        v.addLayout(bar(label("扫描参数", "heading"), None, self.queue_link))

        self.scan_stack = QStackedWidget()
        self.scan_stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for k, repeat in enumerate(self.manual.repeats):
            f, fields = frame("params", False, 0, 10)
            tri = QHBoxLayout()
            tri.setContentsMargins(0, 0, 0, 0)
            tri.setSpacing(8)
            for spin, title in zip(self.manual.ranges[k], ("起点", "终点", "步长")):
                spin.setProperty("compactSpin", True)
                self.spin(spin, "nm" if not k else "°")
                tri.addLayout(stacked_field(title, spin), 1)
            fields.addLayout(tri)
            repeat.setMinimumHeight(38)
            repeat.setMaximumHeight(40)
            fields.addLayout(stacked_field("重复次数", repeat))
            self.scan_stack.addWidget(f)
        v.addWidget(self.scan_stack)

        line(v)

        self.auto = ToggleSwitch()
        self.auto.setAccessibleName("自动保存")
        self.auto.setChecked(self.manual.autosave.isChecked())
        self.auto.toggled.connect(self.manual.autosave.setChecked)
        self.manual.autosave.toggled.connect(self.auto.setChecked)

        self.directory = push("选择目录", self.manual.directory.trigger, "link")
        storage = QVBoxLayout()
        storage.setContentsMargins(0, 0, 0, 0)
        storage.setSpacing(8)
        auto_lbl = label("自动保存", "subHeading")
        storage.addLayout(bar(auto_lbl, None, self.auto))
        self.path = label("", "key")
        self.path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.path_icon = icon_label("folder", p["icon"], 15)
        path_row = bar(self.path_icon, self.path, self.directory)
        path_row.setStretch(1, 1)
        storage.addLayout(path_row)
        v.addLayout(storage)
        v.addStretch()

        self.axis.currentIndexChanged.connect(self.sync_axis)
        for action in self.manual.axis_views:
            action.toggled.connect(self.sync_axis)

    def reference_drawer(self):
        """Right-sidebar Reference Math Drawer matching C05 (single-channel) & C06 (dual-channel)."""
        from utilities_qt import theme
        p = theme.palette()
        host = self._host
        self.ref_drawer, box = frame("refDrawer", False, (22, 18, 22, 18), 14)
        self.ref_drawer.hide()

        self.ref_close_btn = QPushButton()
        self.ref_close_btn.setFixedSize(28, 28)
        self.ref_close_btn.setObjectName("link")
        self.ref_close_btn.setCursor(Qt.PointingHandCursor)
        self.ref_close_btn.setToolTip("关闭参考运算")
        self.ref_close_btn.setIcon(glyph("close", p["icon"]))
        self.ref_close_btn.clicked.connect(host.ref_collap.click)
        box.addLayout(bar(label("参考运算", "heading"), None, self.ref_close_btn))

        mode_strip, m_row = frame("refModeStrip", True, 3, 3)
        mode_strip.setFixedHeight(38)
        self.ref_single_btn = QPushButton("单通道")
        self.ref_single_btn.setCheckable(True)
        self.ref_single_btn.setChecked(True)
        self.ref_dual_btn = QPushButton("双通道")
        self.ref_dual_btn.setCheckable(True)
        self.ref_mode_group = QButtonGroup(mode_strip)
        self.ref_mode_group.setExclusive(True)
        self.ref_mode_group.addButton(self.ref_single_btn, 0)
        self.ref_mode_group.addButton(self.ref_dual_btn, 1)
        self.ref_single_btn.clicked.connect(lambda: host.ref_advanced.setChecked(False))
        self.ref_dual_btn.clicked.connect(lambda: host.ref_advanced.setChecked(True))
        m_row.addWidget(self.ref_single_btn, 1)
        m_row.addWidget(self.ref_dual_btn, 1)
        box.addWidget(mode_strip)

        self.ref_mode_stack = QStackedWidget()
        # Page 0: Single-channel (C05)
        single_w, s_col = frame("refSingle", False, 0, 12)
        self.ref0_combo = QComboBox()
        self.ref0_combo.currentIndexChanged.connect(
            lambda _: self._pick_ref_from_combo(self.ref0_combo, "ref0_data", host.fir_order_ref_set, "选择参考")
        )
        s_col.addLayout(stacked_field("参考记录", self.ref0_combo))

        s_col.addWidget(label("运算方式", "fieldCaption"))
        self.ref_formula_label = label("测量值   ÷   参考值", "datum")
        self.ref_settings_link = push("设置", host.show_window_spectral_ops, "link")
        action_icon(self.ref_settings_link, "sliders", p["accent"], 3)
        s_col.addLayout(bar(self.ref_formula_label, None, self.ref_settings_link))
        s_col.addStretch()
        self.ref_mode_stack.addWidget(single_w)

        # Page 1: Dual-channel (C06)
        dual_w, d_col = frame("refDual", False, 0, 12)
        self.ref2_combo = QComboBox()
        self.ref2_combo.currentIndexChanged.connect(
            lambda _: self._pick_ref_from_combo(self.ref2_combo, "ref2_data", host.sec_order_ref_setr2, "Set R0")
        )
        d_col.addLayout(stacked_field("参考记录", self.ref2_combo))
        self.ref1_combo = QComboBox()
        self.ref1_combo.currentIndexChanged.connect(
            lambda _: self._pick_ref_from_combo(self.ref1_combo, "ref1_data", host.sec_order_ref_setr1, "Set S0")
        )
        d_col.addLayout(stacked_field("样品记录", self.ref1_combo))
        det_row = QHBoxLayout()
        det_row.setSpacing(10)
        det_row.addLayout(stacked_field("参考探测器", host.ref_det), 1)
        det_row.addLayout(stacked_field("样品探测器", host.sample_det), 1)
        d_col.addLayout(det_row)
        d_col.addStretch()
        self.ref_mode_stack.addWidget(dual_w)

        box.addWidget(self.ref_mode_stack)

        info_card, info_row = frame("infoBanner", True, (12, 10, 12, 10), 9)
        self.ref_info_icon = icon_label("info", p["accent"], 16)
        info_txt = label("请检查扫描轴、定点位置、横坐标和完整点数。")
        info_txt.setWordWrap(True)
        info_row.addWidget(self.ref_info_icon, 0, Qt.AlignTop)
        info_row.addWidget(info_txt, 1)
        box.addWidget(info_card)
        box.addStretch()

        host.ref_reset.setText("重置参考")
        host.ref_reset.setMinimumHeight(40)
        host.ref_enact.setText("启用运算")
        host.ref_enact.setObjectName("primary")
        host.ref_enact.setProperty("hero", True)
        host.ref_enact.setMinimumHeight(46)
        action_icon(host.ref_reset, "refresh", p["icon"])
        action_icon(host.ref_enact, "calc", "#FFFFFF")
        box.addWidget(host.ref_reset)
        box.addWidget(host.ref_enact)

    def _populate_ref_combos(self):
        host = self._host
        items = []
        for d_idx, t in enumerate(self.record_panel.tables[1:], 1):
            for key in reversed(t.store.keys):
                if t.store.ready(key):
                    rec = t.store.records[key]
                    nm = rec["name"] or f"扫描 {key[0] + 1:02d}"
                    items.append((f"{nm}   ·   探测器 {d_idx}", (d_idx - 1, key)))
        bindings = (
            (self.ref0_combo, "ref0_data"),
            (self.ref1_combo, "ref1_data"),
            (self.ref2_combo, "ref2_data"),
        )
        for combo, attr_name in bindings:
            cur_val = getattr(host, attr_name, None)
            prev = combo.currentData() if cur_val is not None else None
            combo.blockSignals(True)
            combo.clear()
            if not items:
                combo.addItem("请先完成一条扫描记录", None)
            else:
                combo.addItem("请选择扫描记录", None)
                for text, payload in items:
                    combo.addItem(text, payload)
                if prev is not None:
                    for i in range(combo.count()):
                        if combo.itemData(i) == prev:
                            combo.setCurrentIndex(i)
                            break
                elif cur_val is not None and "_combo_key" in cur_val:
                    for i in range(combo.count()):
                        if combo.itemData(i) == cur_val["_combo_key"]:
                            combo.setCurrentIndex(i)
                            break
            combo.blockSignals(False)

    def _pick_ref_from_combo(self, combo, attr_name, legacy_btn, empty_label):
        host = self._host
        if getattr(host, "reference", None) is not None:
            return
        payload = combo.currentData()
        if not payload:
            setattr(host, attr_name, None)
            legacy_btn.setText(empty_label)
            return
        det_idx, key = payload
        table_w = self.record_panel.tables[det_idx + 1]
        data, metadata = table_w.store.export(key)
        if not metadata:
            return
        setattr(host, attr_name, dict(
            x=data["x"].copy(), y=data["y"].copy(),
            axis=metadata.get("axis"), fixed_position=metadata.get("fixed_position"),
            _combo_key=payload,
        ))
        legacy_btn.setText(f"D{det_idx + 1}S{metadata.get('scan_id', key[0])}")

    def sync_ref_drawer(self):
        host = self._host
        if not hasattr(self, "ref_drawer"):
            return
        open_drawer = not self.display.run_mode and not getattr(host, "ref_collapsed", True)
        self.ref_drawer.setVisible(open_drawer)
        self.manual.scroll.setVisible(not self.display.run_mode and not open_drawer)
        self.actions_wrap.setVisible(not open_drawer and not (self.display.run_mode and self.r.session is not None))
        if open_drawer:
            self._populate_ref_combos()
        active_ref = getattr(host, "reference", None) is not None
        for w_ctrl in (
            self.ref_single_btn, self.ref_dual_btn,
            self.ref0_combo, self.ref1_combo, self.ref2_combo,
            host.ref_det, host.sample_det,
        ):
            w_ctrl.setEnabled(not active_ref)
        dual = host.ref_advanced.isChecked()
        self.ref_single_btn.setChecked(not dual)
        self.ref_dual_btn.setChecked(dual)
        self.ref_mode_stack.setCurrentIndex(1 if dual else 0)
        op_idx = host.fir_order_ref_op.currentIndex()
        sym = ("×", "÷", "＋", "−")[op_idx] if 0 <= op_idx < 4 else host.fir_order_ref_op.currentText()
        if getattr(host, "reference_order_meas_ref", True):
            self.ref_formula_label.setText(f"测量值   {sym}   参考值")
        else:
            self.ref_formula_label.setText(f"参考值   {sym}   测量值")

    @staticmethod
    def spin(spin, unit):
        spin.setMinimumSize(0, 38)
        spin.setMaximumSize(16777215, 40)
        spin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin.setProperty("noButtons", True)
        spin.setUnit(unit)

    def sync_axis(self):
        i = self.axis.currentIndex()
        self.move_stack.setCurrentIndex([0, 1, 2, 1, 3, 4][i])
        self.scan_stack.setCurrentIndex([0, 1, 1, 1, 2, 1][i])
        wave, sample, detector = self.manual.axis_views
        action = (wave, sample, sample, sample, detector, sample)[i]
        visible = action.isChecked()
        self.hidden_axis.setText(f"已隐藏{action.text()}，可在「设置 → 视图」中恢复")
        self.hidden_axis.setVisible(not visible)
        self.target_text.setVisible(visible)
        self.move_stack.setVisible(visible)
        self.scan_stack.setVisible(visible and i != 5)
        if i in (1, 2, 3):
            self.manual.scan_type.setCurrentIndex(i - 1)
            for spin in self.manual.ranges[1]:
                spin.setUnit("mm" if i == 2 else "°")
        in_ref = not getattr(self._host, "ref_collapsed", True)
        for j, b in enumerate(self.buttons[:3]):
            b.setVisible(visible and not self.display.run_mode and not in_ref and i != 5 and j == self.scan_stack.currentIndex())
        self._sync_breadcrumb()

    def recipe_controls(self):
        from utilities_qt import theme
        p = theme.palette()
        r = self.r
        r.setObjectName("recipeBox")
        r.setFlat(True)
        r.setTitle("")
        r.stack.hide()
        r.stack.setParent(self.area.hidden)
        r.layout().setContentsMargins(0, 0, 0, 0)
        self.recipe_stack = QStackedWidget()
        self.recipe_stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        r.layout().addWidget(self.recipe_stack)

        # --- Subpage 0: New Measurement Setup (B02, B03, B04) ---
        page, v = frame("setup", False, (22, 18, 22, 12), 13)
        self.setup_page_layout = v
        self.setup_mode_pill = label("模拟")
        self.setup_mode_pill.setFixedHeight(24)
        set_pill(self.setup_mode_pill, "accent")
        v.addLayout(bar(label("新建测量", "heading"), None, self.setup_mode_pill))
        line(v)

        v.addLayout(stacked_field("样品编号", r.sample))
        two_col = QHBoxLayout()
        two_col.setContentsMargins(0, 0, 0, 0)
        two_col.setSpacing(10)
        two_col.addLayout(stacked_field("样品尺寸", r.sizebox), 1)
        two_col.addLayout(stacked_field("批次编号", r.batch), 1)
        v.addLayout(two_col)
        v.addLayout(stacked_field("操作员", r.operator))

        line(v)

        self.manage_button = push("管理配方", lambda: self.show_page(1), "link")
        action_icon(self.manage_button, "layers", p["accent"], 3)
        v.addLayout(bar(label("测量配方", "heading"), None, self.manage_button))
        v.addWidget(r.pick)

        self.spec_summary_card, spec_box = frame("summaryCard", False, (0, 4, 0, 0), 8)
        self.details = kv_rows(spec_box, ["测试角度", "偏振顺序", "扫描范围", "测量轮数"])
        v.addWidget(self.spec_summary_card)

        v.addStretch()

        self.setup_banner, banner_row = frame("infoBanner", True, (12, 10, 12, 10), 8)
        self.ports_icon = icon_label("flask", p["accent"], 16)
        r.desc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        banner_row.addWidget(self.ports_icon, 0, Qt.AlignVCenter)
        banner_row.addWidget(r.desc, 1)
        v.addWidget(self.setup_banner)

        # --- Subpage 1: Live Run & Review Card (B01, B06-B11, B17-B19) ---
        live, live_outer = frame("live", False, 0, 0)
        self.live_prism = PrismBanner(height=122, rounded_top=12)
        prism_lay = QVBoxLayout(self.live_prism)
        prism_lay.setContentsMargins(22, 16, 22, 14)
        prism_lay.setSpacing(4)
        cap_sample = label("当前样品")
        cap_sample.setStyleSheet("color:#B8CCF0; font-size:12.5px; font-weight:400;")
        self.sample = number_label("headline")
        self.sample.setWordWrap(True)
        self.sample.setStyleSheet("color:#FFFFFF; font-size:22px; font-weight:500;")
        self.live_recipe_sub = label("")
        self.live_recipe_sub.setStyleSheet("color:#C5D6F5; font-size:13px; font-weight:400;")
        prism_lay.addWidget(cap_sample)
        prism_lay.addWidget(self.sample)
        prism_lay.addWidget(self.live_recipe_sub)
        prism_lay.addStretch()
        live_outer.addWidget(self.live_prism)

        live_body, b = frame("liveBody", False, (22, 15, 22, 18), 11)
        self.live_body_layout = b
        live_outer.addWidget(live_body, 1)

        # 2x2 Metadata Grid (批次编号, 样品尺寸, 操作员, 测量轮次)
        meta_grid = QGridLayout()
        meta_grid.setContentsMargins(0, 0, 0, 0)
        meta_grid.setHorizontalSpacing(16)
        meta_grid.setVerticalSpacing(4)
        self.spec = []
        for idx_m, cap_m in enumerate(("批次编号", "样品尺寸", "操作员", "测量轮次")):
            rm, cm = divmod(idx_m, 2)
            meta_grid.addWidget(label(cap_m, "fieldCaption"), rm * 2, cm)
            val_m = label("—", "datum")
            if rm == 0:
                val_m.setContentsMargins(0, 0, 0, 6)
            meta_grid.addWidget(val_m, rm * 2 + 1, cm)
            meta_grid.setColumnStretch(cm, 1)
            self.spec.append(val_m)
        b.addLayout(meta_grid)

        line(b)

        self.live_scan_heading = label("当前扫描", "heading")
        self.step = label("01", "number")
        apply_mono(self.step)
        self.step_total = label("/ 18", "hint")
        apply_mono(self.step_total)
        scan_hdr = bar(self.live_scan_heading, None, self.step, self.step_total)
        scan_hdr.setSpacing(4)
        b.addLayout(scan_hdr)

        # 6-Row Iconized Scan Parameter List (B01)
        rows_box = QVBoxLayout()
        self.live_rows_box = rows_box
        rows_box.setContentsMargins(0, 2, 0, 2)
        rows_box.setSpacing(8)
        self.info = []
        self.live_row_icons = []
        param_defs = (
            ("光路", "route"),
            ("偏振", "waves"),
            ("测试角度", "angle"),
            ("扫描波段", "arrows_h"),
            ("步长", "ruler"),
            ("滤片", "layers"),
        )
        for title_p, icon_p in param_defs:
            ic = icon_label(icon_p, p["icon"], 15)
            self.live_row_icons.append(ic)
            val_lbl = label("—", "datum")
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            r_line = bar(ic, label(title_p, "key"), None, val_lbl)
            r_line.setSpacing(8)
            rows_box.addLayout(r_line)
            self.info.append(val_lbl)
        b.addLayout(rows_box)

        b.addStretch()

        self.confirmed = icon_label("pulse", p["accent"], 16)
        r.notice.setWordWrap(True)
        notice_row = bar(self.confirmed, r.notice)
        notice_row.setSpacing(7)
        notice_row.setStretch(1, 1)
        b.addLayout(notice_row)

        line(b)

        # Total Progress Block inside Live Run Card
        self.progress, progress = frame("progress", False, 0, 8)
        self.progress_heading = label("总进度", "heading")
        self.progress_done = icon_label("check", p["ok"])
        self.progress_done.hide()
        self.manual_done = False
        self.percent = label("0%", "number")
        self.count = label("", "key")
        self.finished_count = label("", "key")
        self.finished_count.hide()

        prog_top = bar(self.progress_done, self.progress_heading, None, self.count, self.finished_count, self.percent)
        prog_top.setSpacing(8)
        progress.addLayout(prog_top)
        self.area.progress.setFixedHeight(7)
        self.area.progress.setTextVisible(False)
        self.area.progress.setRange(0, 100)
        progress.addWidget(self.area.progress)
        b.addWidget(self.progress)

        self.live_actions_wrap, self.live_actions_row = frame("controls", True, 0, 8)
        self.live_actions_wrap.setMinimumWidth(0)
        b.addWidget(self.live_actions_wrap)

        for f_page in (page, live):
            f_page.setMinimumWidth(0)
            f_page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(f_page)
            self.recipe_stack.addWidget(scroll)

        r.pick.currentIndexChanged.connect(self.preview)
        for field in (r.sample, r.sizebox, r.operator):
            field.textChanged.connect(self._sync_ready)
        r.pick.currentIndexChanged.connect(self._sync_ready)
        r.start.setMinimumWidth(0)

    def _sync_ready(self):
        from utilities_qt import theme
        p = theme.palette()
        ready = self.r.start.isEnabled()
        live_hw = not self.r.view.simulated
        self.setup_mode_pill.setText("仪器" if live_hw else "模拟")
        warn_tone = live_hw and not ready and ("校准" in self.r.desc.text() or "核实" in self.r.desc.text() or "档案" in self.r.desc.text())
        tone = "warn" if warn_tone else "accent"
        if self.setup_banner.property("tone") != tone:
            self.setup_banner.setProperty("tone", tone)
            repolish(self.setup_banner)
        self.ports_icon._glyph_name = "alert" if warn_tone else ("ports" if live_hw else "flask")
        retint_icon(self.ports_icon, p["warn"] if warn_tone else p["accent"])
        if hasattr(self, "header_status_pill"):
            self._sync_header_status_pill(self.r.busy())

    def plots(self):
        from utilities_qt import theme
        p = theme.palette()
        self.display.plot_layout.setContentsMargins(0, 0, 0, 6)
        self.display.plot_layout.setSpacing(0)
        self.display.header.setContentsMargins(22, 10, 18, 6)
        self.display.header.setSpacing(10)

        self.legend_line = separator(16)
        self.series_legend_wrap, self.series_legend_row = frame("seriesLegend", True, 0, 14)
        self.trace = label("", "key")
        self.trace.setStyleSheet(f"font-size:13px; color:{p['text2']};")
        self.trace.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.legend_icon = icon_label("trace", p["plot_curve"], 18)

        self.display.header.insertWidget(1, self.legend_line)
        self.display.header.insertWidget(2, self.series_legend_wrap)
        self.display.header.insertWidget(3, self.legend_icon)
        self.display.header.insertWidget(4, self.trace)

        stats, row = frame("statistics", True, (10, 8, 10, 8), 0)
        self.statistics = stats
        self.stats = []
        self.stat_blocks = []
        self.stat_titles = []
        self.units = []
        for title, kind in (
            ("单色仪波长", "wavelength"),
            ("实时电流", "electric"),
            ("样品台角度", "measure"),
            ("探测器角度", "measure"),
            ("采集点数", "measure"),
        ):
            if self.stats:
                divider = QFrame()
                divider.setObjectName("rule")
                divider.setFixedSize(1, 44)
                row.addWidget(divider, 0, Qt.AlignVCenter)
            block, col = frame("stat", False, (18, 0, 6, 0), 4)
            col.setAlignment(Qt.AlignVCenter)
            self.stat_titles.append(label(title, "key"))
            col.addWidget(self.stat_titles[-1])
            v = number_label(kind)
            v.setText("—")
            suffix = label("", "unit")
            values = bar(v, suffix, None)
            values.setSpacing(5)
            col.addLayout(values)
            self.units.append(suffix)
            self.stats.append(v)
            values.setAlignment(suffix, Qt.AlignBottom)
            suffix.setContentsMargins(0, 0, 0, 4)
            self.stat_blocks.append(block)
            row.addWidget(block, 1)
        self.point_label = self.stats[-1]
        self.display.readout.hide()
        self.display.clear_button.hide()
        self.display.plot_layout.insertWidget(0, stats)
        self.display.plot_layout.setStretch(2, 1)

    def _refresh_series_legend(self, force=False):
        from utilities_qt import theme
        p = theme.palette()
        items = getattr(self.display, "series_items", [])
        sig = (bool(self.display.run_mode), tuple(items[:4]), self.trace.text(), p["name"])
        if not force and getattr(self, "_legend_sig", None) == sig:
            return
        self._legend_sig = sig
        while self.series_legend_row.count():
            item = self.series_legend_row.takeAt(0)
            w_child = item.widget()
            if w_child is not None:
                w_child.hide()
                w_child.setParent(self.area.hidden)
                w_child.deleteLater()
        items = getattr(self.display, "series_items", [])
        if not self.display.run_mode and len(items) > 1:
            for col_hex, name_txt in items[:4]:
                chip, c_row = frame("legendItem", True, 0, 6)
                sw = QFrame()
                sw.setFixedSize(14, 3)
                sw.setStyleSheet(f"background:{col_hex}; border-radius:1.5px;")
                txt = label(name_txt, "key")
                txt.setStyleSheet(f"font-size:13px; color:{p['text2']}; font-weight:400;")
                c_row.addWidget(sw, 0, Qt.AlignVCenter)
                c_row.addWidget(txt, 0, Qt.AlignVCenter)
                self.series_legend_row.addWidget(chip)
            self.series_legend_wrap.show()
            self.legend_icon.hide()
            self.trace.hide()
            self.legend_line.show()
        else:
            self.series_legend_wrap.hide()
            has_trace = bool(self.trace.text())
            if not self.display.run_mode and not has_trace:
                self.trace.setText("尚无记录")
                self.trace.setStyleSheet(f"font-size:13px; color:{p['text3']};")
                self.legend_icon.hide()
                self.trace.show()
                self.legend_line.show()
            else:
                self.trace.setStyleSheet(f"font-size:13px; color:{p['text2']};")
                self.legend_icon.setVisible(has_trace)
                self.trace.setVisible(has_trace)
                self.legend_line.setVisible(has_trace)

    def records(self):
        from utilities_qt import theme
        p = theme.palette()
        r = self.r
        self.record_panel.layout.setContentsMargins(1, 0, 1, 1)
        self.record_panel.layout.setSpacing(0)
        self.record_panel.title.hide()

        # 1. Recipe Setup Plan Header Bar (B02, B03, B04)
        self.plan_bar, row = frame("planBar", True, (22, 12, 20, 12), 10)
        row.addWidget(label("扫描计划", "heading"))
        self.setup_plan_pill = label("", "planCount")
        self.setup_plan_pill.hide()
        row.addWidget(self.setup_plan_pill)
        row.addWidget(r.summary, 1)
        self.pol, self.band = QComboBox(), QComboBox()
        for cb in (self.pol, self.band):
            cb.setProperty("compact", True)
            cb.setMinimumWidth(114)
            cb.currentTextChanged.connect(lambda text, box=cb: box.setMinimumWidth(
                max(114, box.fontMetrics().horizontalAdvance(text) + 46)))
            row.addWidget(cb)
            cb.currentIndexChanged.connect(self.filter_plan)
        self.record_panel.layout.insertWidget(0, self.plan_bar)

        # Replace plain empty label in plan_view[0] with rich EmptyCardState (B02)
        old_empty = r.plan_view.widget(0)
        self.plan_empty_card = EmptyCardState(
            "layers",
            "选择配方后查看扫描计划",
            "在右侧填写样品信息，并为本次测量选择配方。",
        )
        r.plan_view.removeWidget(old_empty)
        old_empty.setParent(self.area.hidden)
        old_empty.hide()
        r.plan_view.insertWidget(0, self.plan_empty_card)

        # 2. Recipe Live Run Tab & Filter Bar (B01, B05, B07, B11)
        self.run_bar, row = frame("runBar", True, (22, 0, 20, 0), 8)
        self.scan_tab = push("扫描计划", lambda: self.show_log(False), "link")
        self.log_tab = push("运行日志", lambda: self.show_log(True), "link")
        self.scan_tab.setCheckable(True)
        self.scan_tab.setFixedHeight(56)
        self.plan_count = label("", "planCount")
        self.plan_count.setParent(self.area.hidden)
        self.plan_count.setAlignment(Qt.AlignCenter)
        self.plan_count.setFixedSize(40, 22)
        self.plan_count.hide()
        self.log_tab.setFixedHeight(56)
        self.log_tab.setCheckable(True)
        self.scan_tab.setChecked(True)
        row.addWidget(self.scan_tab)
        row.addSpacing(12)
        row.addWidget(self.log_tab)
        row.addStretch()

        # Filters during active run (B01, B07)
        self.run_filters_wrap, rf_row = frame("runFilters", True, 0, 8)
        self.run_pol, self.run_band, self.state_filter = QComboBox(), QComboBox(), QComboBox()
        for cb in (self.run_pol, self.run_band, self.state_filter):
            cb.setProperty("compact", True)
            cb.setMinimumWidth(108)
            cb.currentTextChanged.connect(lambda text, box=cb: box.setMinimumWidth(
                max(108, box.fontMetrics().horizontalAdvance(text) + 44)))
            rf_row.addWidget(cb)
        self.run_pol.addItem("全部偏振")
        self.run_band.addItem("全部波段")
        self.state_filter.addItems(["全部状态", "已核验", "待测", "采集中", "待确认"])
        self.run_pol.currentIndexChanged.connect(self.filter_steps)
        self.run_band.currentIndexChanged.connect(self.filter_steps)
        self.state_filter.currentIndexChanged.connect(self.filter_steps)
        self.locate_button = push("定位当前", self.locate, "locateBtn")
        action_icon(self.locate_button, "fit", p["icon"], 4)
        rf_row.addWidget(self.locate_button)
        row.addWidget(self.run_filters_wrap)

        # Review actions in run_bar during review state (B11: [复测] [选用记录] [复核归档])
        self.review_buttons, rev_row = frame("recordButtons", True, 0, 8)
        r.retest.setText("复测")
        r.change.setText("选用记录")
        r.save_run.setText("复核归档")
        action_icon(r.retest, "refresh", p["icon"], 4)
        action_icon(r.change, "check", p["icon"], 4)
        action_icon(r.save_run, "archive", p["icon"], 4)
        for btn in (r.retest, r.change, r.save_run):
            btn.setCursor(Qt.PointingHandCursor)
            rev_row.addWidget(btn)
        self.review_buttons.hide()
        row.addWidget(self.review_buttons)

        self.record_panel.layout.insertWidget(1, self.run_bar)

        # Structured 4-column Run Log table (B05) while keeping r.log synchronized
        r.log.setParent(self.area.hidden)
        r.log.hide()
        self.log_table = table(["时间", "扫描", "事件", "详情"], 3)
        stretch_table(self.log_table, (0, 150, 260, 380))
        r.plan_view.addWidget(self.log_table)

        stretch_table(r.plan, (0, 86, 182, 276, 446, 578, 706, 824))
        stretch_table(r.steps, (0, 88, 190, 286, 464, 586, 728, 872))
        r.steps.setItemDelegateForColumn(7, StatusDelegate(r.steps))
        r.plan.setVerticalScrollMode(r.plan.ScrollPerPixel)
        r.steps.setVerticalScrollMode(r.steps.ScrollPerPixel)

        # Recipe Setup Plan Footer (B03, B04)
        self.plan_footer, pf_row = frame("planFooter", True, (22, 8, 22, 8), 10)
        self.plan_footer.setFixedHeight(38)
        self.plan_count_hint = label("", "hint")
        self.plan_filter_hint = label("筛选仅影响预览", "hint")
        pf_row.addWidget(self.plan_count_hint)
        pf_row.addStretch()
        pf_row.addWidget(self.plan_filter_hint)
        self.plan_footer.hide()
        self.record_panel.layout.addWidget(self.plan_footer)

        # 3. Manual Command Queue Tab (C04: 4-column structured table)
        self.queue, q_box = frame("queue", False, 0, 0)
        self.queue_table = table(["行号", "指令", "参数", "说明"], 3)
        stretch_table(self.queue_table, (0, 110, 260, 520))
        self.queue_empty = EmptyCardState("list", "尚未载入指令队列", "点击右上角「载入队列」导入 .txt 批处理扫描脚本。")
        self.queue_stack = QStackedWidget()
        self.queue_stack.addWidget(self.queue_empty)
        self.queue_stack.addWidget(self.queue_table)
        q_box.addWidget(self.queue_stack, 1)
        self.record_panel.tabs.addTab(self.queue, "指令队列")
        self.queue_index = self.record_panel.tabs.indexOf(self.queue)

        # Corner action buttons for Manual Tabs (Detector/Result vs Queue)
        self.corner_wrap, corner_lay = frame("recordButtons", True, (0, 6, 18, 6), 8)
        self.record_buttons = self.corner_wrap
        self.data_tools_wrap, dt_row = frame("dataTools", True, 0, 8)
        for button, icon in zip(self.record_panel.tools, ("calc", "save", "trash")):
            action_icon(button, icon)
            button.setCursor(Qt.PointingHandCursor)
            dt_row.addWidget(button)
        self.queue_tools_wrap, qt_row = frame("queueTools", True, 0, 8)
        q_open, q_run = self.record_panel.queue_actions
        q_open.setText("载入队列")
        q_run.setText("执行队列")
        q_run.setObjectName("primary")
        action_icon(q_open, "folder", p["icon"])
        action_icon(q_run, "start", "#FFFFFF")
        q_open.setCursor(Qt.PointingHandCursor)
        q_run.setCursor(Qt.PointingHandCursor)
        qt_row.addWidget(q_open)
        qt_row.addWidget(q_run)
        self.queue_tools_wrap.hide()
        corner_lay.addWidget(self.data_tools_wrap)
        corner_lay.addWidget(self.queue_tools_wrap)
        self.record_panel.tabs.setCornerWidget(self.corner_wrap, Qt.TopRightCorner)
        self.corner_wrap.adjustSize()
        self.record_panel.tabs.updateGeometry()

        self.empty_table_overlays = {}
        for idx_t, t in enumerate(self.record_panel.tables):
            stretch_table(t, (0, 200, 336, 466, 594, 718, 816, 916), row_height=42, header_height=35)
            t.setItemDelegateForColumn(0, ScanNameDelegate(t))
            t.setItemDelegateForColumn(7, StatusDelegate(t))
            ov = EmptyCardState(
                "wave",
                "暂无计算结果。" if idx_t == 0 else "扫描完成后，记录会出现在这里。",
                "",
                t.viewport(),
            )
            ov.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.empty_table_overlays[t] = ov
            t.installEventFilter(self)
            t.model().rowsInserted.connect(self._sync_empty_table_overlay)
            t.model().rowsRemoved.connect(self._sync_empty_table_overlay)

        tabs = self.record_panel.tabs
        order = [*range(1, len(self.record_panel.tables)), 0, self.queue_index]
        self.record_tabs = QTabBar()
        self.record_tabs.setDrawBase(False)
        self.record_tabs.setExpanding(False)
        self.record_tabs.setFixedHeight(56)
        for index in order:
            self.record_tabs.addTab(tabs.tabText(index))
        tabs.tabBar().setFixedSize(0, 56)
        tabs.tabBar().setFocusPolicy(Qt.NoFocus)
        tabs.setCornerWidget(self.record_tabs, Qt.TopLeftCorner)
        if tabs.currentIndex() in order:
            self.record_tabs.setCurrentIndex(order.index(tabs.currentIndex()))
        self.record_tabs.currentChanged.connect(lambda i: tabs.setCurrentIndex(order[i]) if i >= 0 else None)
        tabs.currentChanged.connect(lambda i: self.record_tabs.setCurrentIndex(order.index(i)) if i in order else None)
        tabs.currentChanged.connect(self._on_manual_tab_changed)
        self.record_panel.queue_actions[0].clicked.connect(self.queue_changed)
        self._on_manual_tab_changed()

    def _sync_empty_table_overlay(self, *_):
        for t, ov in getattr(self, "empty_table_overlays", {}).items():
            empty = t.rowCount() == 0
            t.horizontalHeader().setVisible(not empty)
            ov.setVisible(empty)
            if empty:
                ov.setGeometry(t.viewport().rect())

    def _on_manual_tab_changed(self, *_):
        is_queue = self.record_panel.tabs.currentWidget() is self.queue
        self.data_tools_wrap.setVisible(not is_queue)
        self.queue_tools_wrap.setVisible(is_queue)
        self.queue_changed()
        self._sync_empty_table_overlay()

    def queue_changed(self):
        lines = list(self.record_panel.queue() or [])
        rows = []
        for idx_q, raw in enumerate(lines, 1):
            if not raw.strip() or raw.strip().startswith("#"):
                continue
            cmd, arg, note = _describe_queue_cmd(raw)
            rows.append([f"{idx_q:02d}", cmd, arg, note])
        fill(self.queue_table, rows)
        for r_i in range(self.queue_table.rowCount()):
            for c_i in range(4):
                it = self.queue_table.item(r_i, c_i)
                if it is not None:
                    it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.queue_stack.setCurrentIndex(1 if rows else 0)

    def open_queue(self):
        self.record_panel.tabs.setCurrentWidget(self.queue)

    def show_log(self, show):
        self.r.plan_view.setCurrentWidget(self.log_table if show else self.r.steps)
        self.log_tab.setChecked(show)
        self.scan_tab.setChecked(not show)
        review = bool(self.r.session and self.r.session.state == "review")
        self.run_filters_wrap.setVisible(not show and not review)

    def locate(self):
        self.show_log(False)
        self.run_pol.setCurrentIndex(0)
        self.run_band.setCurrentIndex(0)
        self.state_filter.setCurrentIndex(0)
        t = self.r.steps
        if t.currentRow() >= 0 and t.item(t.currentRow(), 0):
            t.scrollToItem(t.item(t.currentRow(), 0), t.PositionAtCenter)

    def filter_steps(self):
        t = self.r.steps
        wanted = self.state_filter.currentText()
        for n in range(t.rowCount()):
            pol_ok = self.run_pol.currentIndex() <= 0 or (t.item(n, 2) and t.item(n, 2).text() == self.run_pol.currentText())
            band_ok = self.run_band.currentIndex() <= 0 or (t.item(n, 3) and t.item(n, 3).text() == self.run_band.currentText())
            cell = t.item(n, 7).text() if t.item(n, 7) else ""
            state_ok = self.state_filter.currentIndex() <= 0 or cell == wanted or cell.endswith("· " + wanted)
            t.setRowHidden(n, not (pol_ok and band_ok and state_ok))

    def filter_plan(self):
        t = self.r.plan
        shown = 0
        for i in range(t.rowCount()):
            hide = any(
                cb.currentIndex() > 0 and t.item(i, col) and cb.currentText() != t.item(i, col).text()
                for cb, col in ((self.pol, 2), (self.band, 3))
            )
            t.setRowHidden(i, hide)
            if not hide:
                shown += 1
        total = t.rowCount()
        if total:
            self.plan_count_hint.setText(f"显示 {shown} 条，共 {total} 条" if shown != total else f"共 {total} 条扫描计划")

    def preview(self):
        r = self.r
        idx = r.pick.currentData()
        values = ["—"] * 4
        items = []
        if idx is not None:
            recipe = r.lib.items[idx]["recipe"]
            try:
                items = plan(recipe)
            except ValueError:
                items = []
            if items:
                pols = list(dict.fromkeys(item["pol"] for item in items))
                values = [
                    "、".join(f"{ang:g}°" for ang in recipe["angles"]),
                    " → ".join(pols),
                    f"{min(i['start'] for i in items):g} – {max(i['stop'] for i in items):g} nm",
                    f"{max(i['repeat'] for i in items)} 轮",
                ]
        for field, val in zip(self.details, values):
            field.setText(val)
        has_recipe = bool(items)
        self.spec_summary_card.setVisible(idx is not None)
        self.setup_plan_pill.setVisible(has_recipe)
        if has_recipe:
            self.setup_plan_pill.setText(f"{len(items)} 条扫描")
        self.plan_footer.setVisible(self.display.run_mode and self.r.session is None and has_recipe)
        for cb, name, col in ((self.pol, "全部偏振", 2), (self.band, "全部波段", 3)):
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(name)
            cb.addItems(list(dict.fromkeys(
                r.plan.item(i, col).text() for i in range(r.plan.rowCount()) if r.plan.item(i, col)
            )))
            cb.setMinimumWidth(max(114, cb.fontMetrics().horizontalAdvance(cb.currentText()) + 46))
            cb.blockSignals(False)
        self.filter_plan()
        self._sync_breadcrumb()

    def fit_statistics(self):
        sizes = (232, 236, 212, 212, 186)
        layout = self.statistics.layout()
        pad_l = 22 if self.parent().width() >= 1440 else 14
        for block, size in zip(self.stat_blocks, sizes):
            layout.setStretchFactor(block, size)
            block.layout().setContentsMargins(pad_l, 0, 4, 2)

    def set_mode(self):
        r = self.r
        self.fit_statistics()
        recipe = self.display.run_mode
        running = recipe and r.session is not None
        self.recipe_stack.setCurrentIndex(1 if running else 0)
        self.area.graph.setVisible(not recipe or running)
        self.area.records.setVisible(recipe or self.area.show_records.isChecked())
        self.corner_wrap.setVisible(not recipe)
        self.record_tabs.setVisible(not recipe)
        self.plan_bar.setVisible(recipe and not running)
        self.plan_footer.setVisible(recipe and not running and r.plan.rowCount() > 0)
        self.run_bar.setVisible(running)
        self.area.detectors.setVisible(not recipe)
        self.source_field_wrap.setVisible(not recipe)
        self.area.stop.show()

        for b in self.buttons[3:]:
            b.hide()
        r.start.setVisible(recipe and not running)
        self.sync_ref_drawer()
        if recipe and not running:
            self.preview()
        self.sync_axis()
        if running:
            self._populate_run_filters()
            self.live()
        else:
            self.update_values()
        self._sync_empty_table_overlay()
        self.status()

    def _populate_run_filters(self):
        t = self.r.steps
        for cb, title, col in ((self.run_pol, "全部偏振", 2), (self.run_band, "全部波段", 3)):
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(title)
            cb.addItems(list(dict.fromkeys(
                t.item(i, col).text() for i in range(t.rowCount()) if t.item(i, col)
            )))
            cb.blockSignals(False)

    def live(self):
        from utilities_qt import theme
        p = theme.palette()
        r = self.r
        s = r.session
        run = s.run
        state = s.state
        t = s.row
        self.sample.setText(run["sample"])
        self.live_recipe_sub.setText(f"{run['recipe']['name']}   v{run['recipe']['version']}")
        max_rep = max((item.get("repeat", 1) for item in run["plan"]), default=1)
        cur_rep = t.get("repeat", 1)
        for fld, value in zip(self.spec, [
            run["batch"] or "—",
            run["size"],
            run["operator"],
            f"第 {cur_rep} 轮 / 共 {max_rep} 轮",
        ]):
            fld.setText(value)

        finished_state = state in ("review", "archived")
        self.live_scan_heading.setText("测量完成" if finished_state else "当前扫描")
        step_num = len(run["plan"]) if finished_state else (run["cursor"] + 1)
        self.step.setText(f"{step_num:02d}")
        self.step_total.setText(f"/ {len(run['plan'])}")

        role = ROLES[t["role"]]
        pol = t["pol"] + " 偏振"
        if "source_scan" in t:
            role += f" · Scan{t['source_scan']}"
            pol += f" {t['polarizer']:g}°"
        for fld, value in zip(self.info, [
            role,
            pol,
            f"{t['angle']:.2f}°" if isinstance(t["angle"], (int, float)) else f"{t['angle']}°",
            f"{t['start']:g} – {t['stop']:g} nm",
            f"{t['step']:.2f} nm" if isinstance(t["step"], (int, float)) else f"{t['step']} nm",
            t["filter"],
        ]):
            fld.setText(value)

        if state == "scanning":
            if s.pausing:
                r.notice.setText("暂停请求已提交，本条完成后暂停")
                self.confirmed._glyph_name = "timer"
                retint_icon(self.confirmed, p["warn"])
            elif s.automatic_background:
                r.notice.setText("背景光自动采集 · 保持样品位置")
                self.confirmed._glyph_name = "pulse"
                retint_icon(self.confirmed, p["accent"])
            else:
                r.notice.setText("光路已确认，正在采集")
                self.confirmed._glyph_name = "pulse"
                retint_icon(self.confirmed, p["accent"])
        elif state == "confirm":
            r.notice.setText("等待人工核对光路")
            self.confirmed._glyph_name = "check_circle"
            retint_icon(self.confirmed, p["warn"])
        elif state in ("review", "archived"):
            r.notice.setText("结果已归档，可供查看与导出" if state == "archived" else "结果已保存，等待复核")
            self.confirmed._glyph_name = "check_circle"
            retint_icon(self.confirmed, p["ok"])
        else:
            self.confirmed._glyph_name = "alert"
            retint_icon(self.confirmed, p["warn"])

        self.confirmed.show()
        r.notice.setProperty("confirmed", state in ("scanning", "review", "archived") and not s.pausing)
        r.notice.setProperty("attention", state in ("confirm", "paused", "fault", "locked") or s.pausing)
        repolish(r.notice)
        if state in ("review", "archived"):
            r.notice.setStyleSheet(f"color:{p['ok']}; padding:0;")
        else:
            r.notice.setStyleSheet("padding:0;")

        # Update structured 4-column Run Log table (B05)
        events = run["events"]
        log_sig = (run["id"], len(events), events[-1]["message"] if events else "")
        if getattr(self, "_last_log_sig", None) != log_sig:
            self._last_log_sig = log_sig
            log_rows = []
            for ev in reversed(events[-40:]):
                stamp = ev["time"][11:19] if len(ev["time"]) >= 19 else ev["time"]
                step_s = f"{ev['step']:02d}"
                msg = ev["message"]
                log_rows.append([stamp, step_s, _classify_event(msg), msg])
            fill(self.log_table, log_rows)
            for ri in range(self.log_table.rowCount()):
                for ci in range(4):
                    it = self.log_table.item(ri, ci)
                    if it is not None:
                        it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        review = state == "review"
        self.review_buttons.setVisible(review)
        self.run_filters_wrap.setVisible(not review and not self.log_tab.isChecked())
        r.pause.setVisible(state in ("scanning", "confirm"))
        r.check_switch.setVisible(state in ("confirm", "paused", "fault", "file"))
        r.back.setVisible(state in ("stopped", "locked", "review", "archived"))
        r.show_report.setVisible(state in ("review", "archived"))
        self.run_stop.setVisible(state not in ("stopped", "locked", "review", "archived"))
        self.run_stop.setEnabled(self.area.stop.isEnabled())

        self.filter_steps()
        if state == "scanning" and r.steps.currentRow() == run["cursor"]:
            if r.steps.item(run["cursor"], 0):
                r.steps.scrollToItem(r.steps.item(run["cursor"], 0), r.steps.PositionAtCenter)
        self._sync_breadcrumb()
        self.update_values()

    def update_values(self):
        r = self.r
        s = r.session
        completed = not s and bool(self.area.progress.property("manualComplete"))
        self.stat_titles[1].setText("末点电流" if (completed or (s and s.state in ("confirm", "review", "archived", "paused"))) else "实时电流")
        if completed != self.manual_done:
            self.manual_done = completed
            flag = "true" if completed else "false"
            self.progress_heading.setProperty("completed", flag)
            repolish(self.progress_heading)
            self.area.progress.setProperty("completed", flag)
            repolish(self.area.progress)
            self.percent.setVisible(not completed)
            self.finished_count.setVisible(completed)
            self.progress_done.setVisible(completed)
            self.count.setVisible(not completed)
        if s:
            from measurement.workflow import progress
            done, total, active = progress(s)
            percent = done * 100 / total if total else 0
            self.count.setText(f"{done:,} / {total:,} 点")
            self.percent.setText("100%" if done == total and total else f"{percent:.1f}%")
            self.progress_heading.setText("总进度")
            done_flag = "true" if (total and done == total) else "false"
            if self.area.progress.property("completed") != done_flag:
                self.area.progress.setProperty("completed", done_flag)
                repolish(self.area.progress)
            r.progress.setValue(int(percent))
            count_text = str(len(s.run["plan"]))
            self.plan_count.setText(count_text)
            badge_width = max(36, self.plan_count.fontMetrics().horizontalAdvance(count_text) + 20)
            self.plan_count.setFixedSize(badge_width, 22)
            n = s.run["cursor"]
            if r.steps.item(n, 6):
                retesting = n == s.run.get("retest_index")
                shown = active if retesting or not s.run["selected"][n] else s.row["count"]
                r.steps.item(n, 6).setText(f"{shown} / {s.row['count']}")
            self.display.title.setText("实时光谱")
            t = s.row
            if s.state in ("review", "archived") and r.steps.currentRow() >= 0:
                t = s.run["plan"][r.steps.currentRow()]
            elif s.points and s.run["attempts"] and s.run["attempts"][-1]["index"] != n:
                t = s.run["plan"][s.run["attempts"][-1]["index"]]
            if s.state == "confirm" and s.points and s.run["attempts"] and s.run["attempts"][-1]["index"] != n:
                self.trace.setText("上一条已完成扫描")
            else:
                self.trace.setText(ROLES[t["role"]] + " · " + t["pol"] + " 偏振")
            points = self.navigation.run_points
            count = len(points)
            last = points[-1][1] if count else 0
            unit = "pA" if s.source != "file" else ""
            target = t["count"]
        else:
            self.progress_heading.setText("上次扫描已完成" if completed else "扫描进度")
            if completed and self.area.progress.value() != 100:
                self.area.progress.setValue(100)
            self.percent.setText(f"{max(0, self.area.progress.value())}%")
            reading = self.navigation.readout
            self.trace.setText(reading.title)
            self.display.title.setText("计算曲线" if self.display.state.table == 0 else "扫描曲线")
            count = target = reading.count
            last, unit = reading.last, reading.unit
            committed = self.area.progress.property("committedPoints") or 0
            if completed:
                self.finished_count.setText(f"{committed:,} / {committed:,} 点")
            else:
                self.count.setText(f"{count:,} 点" if count else "")
        self._refresh_series_legend()
        if hasattr(self, "ref_drawer") and self.ref_drawer.isVisible():
            row_counts = tuple(t.rowCount() for t in self.record_panel.tables[1:])
            if getattr(self, "_ref_combo_row_counts", None) != row_counts:
                self._ref_combo_row_counts = row_counts
                self._populate_ref_combos()

        def set_stat(index, value, suffix=""):
            self.stats[index].setText(str(value))
            self.units[index].setText(suffix)

        wave, sample_angle, detector_angle = self.area.readings()
        if s and count and s.source == "sim":
            wave = f"{points[-1][0]:.2f}"
            if "axes_deg" in t:
                sample_angle, detector_angle = (f"{v:g}" for v in t["axes_deg"])
        elif wave != "—" and "." in wave:
            try:
                f_val = float(wave)
                wave = f"{f_val:.2f}" if abs(f_val - round(f_val, 2)) < 1e-6 else wave.rstrip("0").rstrip(".")
            except ValueError:
                pass
        for idx_a, raw_a in ((2, sample_angle), (3, detector_angle)):
            if raw_a != "—" and "." in raw_a:
                try:
                    fa = float(raw_a)
                    val_s = f"{fa:.2f}" if abs(fa - round(fa, 2)) < 1e-6 else f"{fa:g}"
                    if idx_a == 2:
                        sample_angle = val_s
                    else:
                        detector_angle = val_s
                except ValueError:
                    pass

        set_stat(0, wave, "nm")
        set_stat(1, _fmt_electric(last) if count else "—", unit if count else "pA")
        set_stat(2, sample_angle, "°")
        set_stat(3, detector_angle, "°")
        if count or s:
            set_stat(4, str(count), f" / {target}" if target else "")
        else:
            set_stat(4, "—", "")

    def footer(self, outer):
        self.bottom_bar, row = frame("bottom", True, (28, 0, 28, 0), 10)
        self.bottom_bar.setFixedHeight(46)
        self.machine, self.saved, self.clock_label = label(), label(), label()
        apply_mono(self.clock_label)
        self.footer_monitor_icon = icon_label("monitor", size=15)
        row.addWidget(self.footer_monitor_icon)
        row.addWidget(self.machine)
        row.addStretch()
        self.disk_icon = icon_label("disk", size=15)
        row.addWidget(self.disk_icon)
        row.addWidget(self.saved)
        row.addSpacing(8)
        row.addWidget(separator(13))
        row.addSpacing(8)
        self.clock_icon = icon_label("clock", size=15)
        row.addWidget(self.clock_icon)
        row.addWidget(self.clock_label)
        outer.addWidget(self.bottom_bar)

    def _sync_header_status_pill(self, busy):
        r = self.r
        if r.session:
            from measurement.records import STATE
            st = r.session.state
            txt = STATE.get(st, st)
            tone = "ok" if st == "scanning" and not r.session.pausing else (
                "danger" if st in ("fault", "locked", "stopped") else "warn"
            )
            if r.session.pausing and st == "scanning":
                txt = "暂停请求"
                tone = "warn"
            self.header_status_pill.setText(f"● {txt}")
            set_pill(self.header_status_pill, tone)
        elif self.display.run_mode:
            if r.start.isEnabled():
                self.header_status_pill.setText("● 准备就绪")
                set_pill(self.header_status_pill, "ok")
            elif not r.view.simulated and not r.station.calibration:
                self.header_status_pill.setText("● 待校准")
                set_pill(self.header_status_pill, "warn")
            else:
                self.header_status_pill.setText("● 待填写")
                set_pill(self.header_status_pill, "warn")
        else:
            if busy:
                self.header_status_pill.setText("● 采集中")
                set_pill(self.header_status_pill, "ok")
            elif bool(self.area.progress.property("manualComplete")):
                self.header_status_pill.setText("● 扫描完成")
                set_pill(self.header_status_pill, "ok")
            else:
                self.header_status_pill.setText("● 等待采集")
                set_pill(self.header_status_pill, "ok")

    def status(self):
        from utilities_qt import theme
        p = theme.palette()
        r = self.r
        now = datetime.now()
        self.clock_label.setText(now.strftime("%Y-%m-%d   %H:%M:%S"))

        sim = r.view.simulated
        locked = r.station.locked
        self.source.setText("模拟模式" if sim else ("待核验" if locked else "仪器模式"))
        inst_flag = "true" if (not sim and not locked) else "false"
        lock_flag = "true" if locked else "false"
        if self.source.property("instrument") != inst_flag or self.source.property("locked") != lock_flag:
            self.source.setProperty("instrument", inst_flag)
            self.source.setProperty("locked", lock_flag)
            repolish(self.source)
        self.flask._glyph_name = "flask" if sim else ("alert" if locked else "radio_signal")
        retint_icon(self.flask, "#9CC2FF" if sim else ("#F6B458" if locked else "#5CE0BA"))

        busy = r.busy()
        if hasattr(self, "run_stop"):
            self.run_stop.setEnabled(self.area.stop.isEnabled())
        for start_btn in self.manual.starts:
            start_btn.setText("扫描中" if busy else "开始扫描")

        self._sync_ready()
        self._sync_breadcrumb()

        from measurement.station import station_status
        from html import escape
        status_raw = station_status(r.station, sim)
        machine_sig = (status_raw, locked, p["name"])
        if getattr(self, "_last_machine_sig", None) != machine_sig:
            self._last_machine_sig = machine_sig
            parts = [escape(val.strip()) for val in status_raw.split("|")]
            dot_col = p["warn"] if locked else p["ok"]
            if len(parts) >= 3:
                sep_html = f"&#160;&#160;&#160;<span style='color:{p['border_strong']}'>│</span>&#160;&#160;&#160;"
                tail_html = sep_html.join(parts[2:])
                self.machine.setTextFormat(Qt.RichText)
                self.machine.setText(
                    f"{parts[0]}{sep_html}<span style='color:{dot_col}'>●&#160;{parts[1]}</span>{sep_html}{tail_html}"
                )
            else:
                self.machine.setTextFormat(Qt.PlainText)
                self.machine.setText(status_raw)
            self.machine.setToolTip(status_raw)

        warning = "试测归档待核查" if r.lib.recovery_errors else ""
        msg_txt = self.area.message() or ("停止后须核对位置" if locked else warning) or "本地存储"
        self.saved.setText(msg_txt)
        self.disk_icon.setVisible(True)
        self.saved.setToolTip("\n".join(r.lib.recovery_errors))

        directory = str(self.area.directory())
        self.path.setToolTip(directory)
        self.path.setText(directory)

        can_cfg = not busy and r.session is None and not r.view.refresh_positions
        self.axis_action.setEnabled(can_cfg)
        self.axis_map_link.setEnabled(can_cfg)
        self.home_all_action.setEnabled(can_cfg)
        self.spectral_action.setEnabled(not busy and r.session is None and not self.display.run_mode)
        self.clear_action.setEnabled(not busy and r.session is None and not self.display.run_mode)
        self.manual.autosave.setEnabled(not busy and r.session is None)
        self.manual.directory.setEnabled(not busy and r.session is None)
        self.sync_navigation(busy)
        for widget in (self.axis, self.auto, self.directory):
            widget.setDisabled(busy)
        if not self.active and not r.session:
            self.update_values()
