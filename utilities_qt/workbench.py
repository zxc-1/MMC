"""Arrange the original MMC controls and the shared plot in the measurement workspace."""
from datetime import datetime
from pathlib import Path
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, QObject
from PyQt5.QtGui import QPixmap, QIcon
from PyQt5.QtWidgets import (QDialog, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
    QStackedWidget, QPushButton, QComboBox, QHeaderView, QMenu, QCheckBox,
    QSizePolicy, QPlainTextEdit, QAbstractSpinBox, QScrollArea)
from measurement.method import ROLES, plan
from utilities_qt.widgets import label, bar, PolarizationDelegate, StatusDelegate
from utilities_qt.appearance import glyph


THEME = """
QMainWindow, QWidget#centralwidget {background:#eff3f9;}
QWidget {color:#192c48;}
QFrame#panel, QFrame#frame_9, QFrame#frame_10, QFrame#frame_2 {
 background:#fff; border:1px solid #d9e3ef; border-radius:7px;}
QFrame#top {background:#112441; border:0;}
QFrame#top QPushButton {background:transparent; border:none; border-radius:0; padding:0 24px;
 color:#c5d3e7; font-weight:400; font-size:16px; border-bottom:3px solid transparent;}
QFrame#top QPushButton:hover, QFrame#top QPushButton:checked {background:#19365c; color:white; border-bottom:3px solid #5ea6ff;}
QFrame#top QPushButton:disabled {color:#8fa6c5;}
QFrame#top QLabel#wordmark {color:white; font-size:24px; font-weight:700; padding-right:24px;}
QLabel#connection {background:#1d3453; color:#cbe1fe; border:1px solid #3f5673; border-radius:5px; padding:5px 14px;}
QFrame#modeStrip {background:#ebf0f7; border-radius:7px;}
QFrame#modeStrip QPushButton {color:#465c79; background:transparent; border:none; font-weight:600; font-size:15px;}
QFrame#modeStrip QPushButton:checked {color:#2165f7; background:white; border:1px solid #dce5ef;}
QPushButton {background:white; border:1px solid #cfdaeb; color:#243e61; font-size:14px; padding:4px 10px; border-radius:5px;}
QPushButton#primary, QPushButton#begin_scan_button, QPushButton#begin_scan_button_3, QPushButton#begin_scan_button_4 {
 background:#2161ed; color:white; border-color:#195ee9;}
QPushButton#master_stop_button {background:#fff6f6; color:#ce3242; border:1px solid #ffbdc2;}
QPushButton#link {background:transparent; color:#2166f7; border:none; padding:0 3px;}
QPushButton#master_stop_button:disabled, QPushButton:disabled, QPushButton#primary:disabled {color:#91a0b6;background:#f0f4fa; border-color:#e2eaf3;}
QPushButton#primary:hover, QPushButton#begin_scan_button:hover {background:#154cca;}
QPushButton#link:hover {background:#eaf2ff;}
QLabel#headline {font-size:23px; font-weight:600; color:#13233c;}
QLabel#key {color:#637793; font-size:13px;}
QLabel#positive {color:#008970; font-weight:500; font-size:14px;}
QLabel#number {color:#1960fc; font-size:18px; font-weight:600;}
QLabel#datum {font-weight:600; color:#122642; font-size:16px;}
QLabel#heading, QLabel#plotTitle {font-weight:600;font-size:18px;color:#12233d;}
QFrame#statistics {background:#f7faff; border-top:1px solid #e0e8f2;}
QFrame#statistics QLabel#measure, QFrame#statistics QLabel#electric {font-size:27px;font-weight:600;}
QFrame#statistics QLabel#electric {color:#2166ff;}
QFrame#rule {background:#e4eaf4; border:none;}
QLabel#runHint {background:#eff6ff; padding:7px;color:#1851b9;font-size:13px;}
QLabel#runHint[attention="true"] {background:#fff3da;color:#874404;}
QFrame#bottom {background:#f9fbff; border-top:1px solid #dce6f2;}
QFrame#bottom QLabel {color:#536c8d;font-size:13px;}
QTableView {outline:none; font-size:14px; background:white;alternate-background-color:white;selection-background-color:#eaf2ff;selection-color:#1558dc; border:0;}
QTableView::item {border:0;border-bottom:1px solid #e4eaf3;padding:3px 5px;}
QHeaderView::section {background:#f5f8fc;color:#60728e;border:none;border-top:1px solid #e1e8f2;border-bottom:1px solid #e1e8f2;font-size:14px; font-weight:500; padding:5px;}
QTabBar::tab {border:0;border-bottom:2px solid transparent; font-weight:500; font-size:15px; padding:15px 14px; color:#566c8a; background:white;}
QTabBar::tab:selected {background:white;color:#1a62f4; border-bottom:2px solid #2166ff;}
QProgressBar {background:#e7edf6;}
QProgressBar::chunk {background:#2166ff;}
QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox {border:1px solid #cfdced; border-radius:5px; padding:3px 8px;}
QComboBox::drop-down {border:0;}
QFrame#controls QPushButton {min-height:36px; font-size:16px; border-radius:7px;}
QFrame#modeStrip QPushButton {min-height:30px;}
QFrame#manual QComboBox, QFrame#manual QSpinBox, QFrame#manual QDoubleSpinBox,
QFrame#setup QLineEdit, QFrame#setup QComboBox {min-height:32px; font-size:15px;}
QFrame#target QPushButton {min-height:30px;}
QFrame#statistics QLabel#key, QFrame#frame_9 QLabel#key {font-size:14px;}
QFrame#runBar QPushButton#link:checkable {font-size:15px; min-height:52px; border-radius:0; padding:0 6px; color:#566b88; border-bottom:3px solid transparent;}
QFrame#runBar QPushButton:checked {background:white; color:#2165ff; border-bottom:3px solid #2165ff;}
QFrame#top QPushButton:checked:disabled {color:white;}
QFrame#frame_9 QLabel#status_label {color:#008970;}
QFrame#target QPushButton#move_pos_button {background:#edf4ff; border-color:#c8dafe; color:#2165ff;}
QFrame#setup QLabel#number {font-size:14px; padding:3px 7px; border-radius:4px; background:#edf4ff;}
QFrame#live QLabel#runHint[confirmed="true"] {color:#008970; background:white;}
QFrame#statistics QLabel#key {color:#496181;}
QFrame#recordButtons QPushButton {color:#284462;}
QFrame#frame_9 QProgressBar {margin:0;}
QTableView::item:selected {background:#eaf2ff;}
QFrame#runBar QPushButton#link:checked {color:#2165ff; border-radius:0;}
QFrame#setup QComboBox, QFrame#live QLabel#datum {font-size:15px;}
QFrame#top QPushButton:checked {color:white; font-weight:600;}
QFrame#manual QSpinBox::up-button, QFrame#manual QSpinBox::down-button,
QFrame#panel QSpinBox::up-button, QFrame#panel QSpinBox::down-button {
    width:26px; border:none; background:transparent; }
QFrame#manual QCheckBox::indicator {width:15px; height:15px;}
QFrame#planBar QLabel#hint {font-size:14px;}
QFrame#progress QLabel#key {font-size:14px;}
QToolBar {spacing:6px;}
QToolButton {padding:6px;}
"""


_icons = (Path(__file__).resolve().parents[1] / "res").as_posix()
THEME += """
QComboBox::down-arrow {image:url("%(icons)s/chevron.png"); width:14px; height:14px;}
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


def push(title, callback, kind=""):
    b = QPushButton(title)
    b.setObjectName(kind)
    b.clicked.connect(callback)
    return b


def grid_fields(layout, pairs):
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    for i,(text,field) in enumerate(pairs):
        row, col = divmod(i,2)
        grid.addWidget(label(text,"key"),row*2,col)
        field.setMinimumWidth(0)
        field.setMaximumWidth(16777215)
        field.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        grid.addWidget(field,row*2+1,col)
        grid.setColumnStretch(col,1)
    layout.addLayout(grid)


def legend(layout, captions):
    items = []
    for caption in captions:
        v = label()
        v.setWordWrap(True)
        key = label(caption,"key")
        key.setFixedWidth(80)
        row = bar(key,v)
        row.setStretch(1,1)
        layout.addLayout(row)
        items.append(v)
    return items


def stretch_table(t):
    t.setAlternatingRowColors(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.horizontalHeader().setMinimumSectionSize(48)
    t.horizontalHeader().setFixedHeight(39)
    t.verticalHeader().setDefaultSectionSize(39)
    t.verticalHeader().hide()


class Workspace(QObject):
    def __init__(self, parent, *, state, recipe, display, area, toolbar, manual, records):
        super().__init__(parent)
        self.r, self.display = recipe, display
        self.area, self.manual, self.record_panel = area, manual, records
        self.navigation = state
        self.extra = {}
        outer = area.layout
        area.hidden.hide()
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        self.header(outer, toolbar)
        self.pages = QStackedWidget()
        self.pages.setContentsMargins(20,18,20,18)
        outer.insertWidget(1,self.pages,1)
        self.work, layout = frame("work",True,0,16)
        self.pages.addWidget(self.work)
        self.sidebar = self.area.sidebar
        self.sidebar.setMinimumSize(300,0)
        self.sidebar.setMaximumWidth(430)
        layout.addWidget(self.sidebar)
        self.right, right = frame("workArea",gap=16)
        layout.addWidget(self.right,1)
        right.addWidget(self.area.graph,510)
        right.addWidget(self.area.records,294)
        self.area.records.setMinimumSize(0,0)
        self.area.graph.setMinimumSize(0,0)
        self.controls()
        self.plots()
        self.records()
        self.footer(outer)
        display.changed = self.update_values
        self.r.manual.setChecked(True)
        self.set_mode()
        parent.installEventFilter(self)
        self.resize()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.status)
        self.clock.start(1000)
        self.status()

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type()==QEvent.Resize:
            self.resize()
        return False

    def resize(self):
        width = max(324, min(430, round(self.parent().width() * .2695)))
        self.sidebar.setFixedWidth(width)
        for index, page in self.extra.items():
            (page.left if index == 1 else page.sidebar).setFixedWidth(width)
        compact = self.parent().height() < 850
        self.statistics.setFixedHeight(76 if compact else 100)
        self.manual.layout.setSpacing(9 if compact else 19)
        self.manual.scroll.widget().layout().setSpacing(8 if self.parent().height() < 930 else 13)
        self.modes.setFixedHeight(42 if compact else 48)
        self.progress.setMinimumHeight(max(0, min(115, self.parent().height() - 845)))
        self.plan_bar.setFixedHeight(70)
        self.run_bar.setFixedHeight(56)

    def header(self, outer, toolbar):
        top, row = frame("top",True,0,0)
        top.setFixedHeight(66)
        row.setContentsMargins(24,0,18,0)
        logo = label()
        logo.setPixmap(QPixmap(str(Path(__file__).resolve().parents[1]/"res/mmc_mark.png")).scaled(
            46,32,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        row.addWidget(logo)
        wordmark = label("  MMC","wordmark")
        wordmark.setFixedWidth(118)
        row.addWidget(wordmark)
        self.nav=[]
        for n,(title,icon) in enumerate(zip(("测量工作台","配方库","历史与报告","设备与校准"),
                                          ("wave","layers","history","ports"))):
            b=push(title,lambda checked,i=n:self.r.guard(lambda:self.show_page(i)))
            b.setIcon(glyph(icon,"#ccd9ee"))
            b.setFixedWidth(122 if n == 1 else 158)
            b.setIconSize(QSize(19,19))
            b.setFixedHeight(66)
            b.setCheckable(True)
            b.setChecked(n==0)
            row.addWidget(b)
            self.nav.append(b)
        row.addStretch()
        self.source = label("", "connection")
        self.source.setFixedHeight(32)
        row.addWidget(self.source)
        row.addSpacing(12)
        menu = QMenu(self.parent())
        for folder in toolbar.menus:
            menu.addMenu(folder)
        menu.addSeparator()
        self.axis_config=QDialog(self.parent())
        self.axis_config.setWindowTitle("轴映射")
        setup=QVBoxLayout(self.axis_config)
        for title,selector in zip(("单色仪","样品台旋转","样品台平移","样品角度","探测器旋转"), toolbar.axes):
            selector.setMinimumWidth(250)
            setup.addLayout(bar(label(title),None,selector))
            selector.show()
        setup.addLayout(bar(None,push("完成",self.axis_config.accept,"primary")))
        self.axis_action=menu.addAction("轴映射",self.axis_config.exec)
        menu.addAction("全部回零",toolbar.home)
        self.spectral_action=menu.addAction("光谱运算",toolbar.spectral)
        menu.addAction("清空显示",toolbar.clear)
        self.options=push("",lambda:menu.exec_(self.options.mapToGlobal(self.options.rect().bottomLeft())))
        self.options.setIcon(glyph("config","#d6e6fa"))
        self.options.setToolTip("机台设置和原 MMC 菜单")
        self.options.setFixedSize(46, 40)
        row.addWidget(self.options)
        help_button=push("",toolbar.manual)
        help_button.setFixedSize(46, 40)
        help_button.setIcon(glyph("help", "#d6e6fa"))
        help_button.setToolTip("MMC 使用手册")
        row.addWidget(help_button)
        outer.insertWidget(0,top)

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
        box.setContentsMargins(22,19,22,23)
        box.setSpacing(8)
        self.modes, row=frame("modeStrip",True,4,3)
        for button,icon in ((r.run_mode,"layers"),(r.manual,"config")):
            button.setMinimumHeight(28)
            button.setIcon(glyph(icon,"#3763a0"))
            button.setIconSize(QSize(18,18))
            row.addWidget(button,1)
        box.insertWidget(0,self.modes)
        r.history_button.hide()
        self.manual.modes.setContentsMargins(0,0,0,0)
        box.removeItem(self.manual.modes)
        self.manual_controls()
        self.recipe_controls()
        self.progress, progress=frame("progress",gap=11)
        line(progress)
        progress.setContentsMargins(0, 0, 0, 0)
        self.progress_heading=label("总进度","heading")
        self.manual_done = False
        self.percent=label("0%","number")
        self.count, self.timer_text = label("","key"), label("","key")
        self.finished_count = label("", "key")
        self.finished_count.hide()
        progress.addLayout(bar(self.progress_heading,None,self.finished_count,self.percent))
        self.area.progress.setFixedHeight(8)
        self.area.progress.setTextVisible(False)
        self.area.progress.setRange(0,100)
        progress.addWidget(self.area.progress)
        progress.addLayout(bar(self.count,None,self.timer_text))
        progress.addStretch()
        box.addWidget(self.progress)
        self.actions, actions = frame("controls",True,0,8)
        self.buttons=[*self.manual.starts,
                      r.start,r.pause,r.check_switch,r.back,r.show_report,self.area.stop]
        for b in self.buttons:
            b.setMinimumSize(0,36)
            b.setMaximumSize(16777215, 16777215)
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            actions.addWidget(b, 5 if b is self.area.stop else 6)
        for start in (*self.manual.starts, r.start):
            start.setIcon(glyph("start"))
        self.area.stop.setText("停止")
        self.area.stop.setIcon(glyph("stop","#ce3242"))
        r.pause.setIcon(glyph("pause"))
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
        v.addLayout(bar(label("设备控制","heading"),None,self.manual.status))
        self.axis=QComboBox()
        self.axis.addItems(["单色仪","样品台旋转","样品台平移","联动扫描","探测器旋转","样品角度"])
        grid_fields(v,[("扫描轴",self.axis),("信号来源",self.area.detectors)])
        self.target_text=label("目标位置","key")
        v.addWidget(self.target_text)
        self.hidden_axis=label("", "key")
        self.hidden_axis.setWordWrap(True)
        v.addWidget(self.hidden_axis)
        self.move_stack=QStackedWidget()
        self.move_stack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        for spin,move,home,unit in self.manual.moves:
            f, row = frame("target",True,0,6)
            self.spin(spin,unit)
            row.addWidget(spin,1)
            for b,title in ((move,"移动"),(home,"回零")):
                b.setMinimumSize(0,0)
                b.setMaximumSize(84,40)
                b.setIcon(glyph("move" if b is move else "home", "#28578f"))
                b.setFixedWidth(82)
                b.setText(title)
                row.addWidget(b)
            self.move_stack.addWidget(f)
        v.addWidget(self.move_stack)
        line(v)
        self.queue_link=push("指令队列",self.open_queue,"link")
        self.queue_link.setIcon(glyph("list", "#2166ff"))
        v.addLayout(bar(label("扫描参数","heading"),None,self.queue_link))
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
        line(v)
        self.auto=QCheckBox("自动保存")
        self.auto.setChecked(self.manual.autosave.isChecked())
        self.auto.toggled.connect(self.manual.autosave.setChecked)
        self.manual.autosave.toggled.connect(self.auto.setChecked)
        self.directory=push("选择目录",self.manual.directory.trigger,"link")
        self.directory.setIcon(glyph("folder", "#2166ff"))
        v.addLayout(bar(self.auto,None,self.directory))
        self.path=label("","key")
        self.path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        v.addWidget(self.path)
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
        spin.setSuffix(" "+unit)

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
                spin.setSuffix(" mm" if i==2 else " °")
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
        page, v=frame("setup",gap=19)
        self.recipe_stack.addWidget(page)
        v.addLayout(bar(label("新建测量","heading"),None,label("待开始","number")))
        grid_fields(v,[("样品编号",r.sample),("样品尺寸",r.sizebox),("批次编号",r.batch),("操作员",r.operator)])
        line(v)
        v.addLayout(bar(label("测量配方","heading"),None,push("管理配方",lambda:self.show_page(1),"link")))
        v.addWidget(r.pick)
        self.details=legend(v,["测试角度","偏振","扫描范围","测量轮数"])
        line(v)
        self.ready_text=label("","positive")
        v.addLayout(bar(label("测量准备","heading"),None,self.ready_text))
        v.addWidget(r.desc)
        v.addStretch()
        live,b=frame("live",gap=18)
        self.recipe_stack.addWidget(live)
        self.state = label("","positive")
        b.addLayout(bar(label("当前样品","heading"),None,self.state))
        self.sample=label("","headline")
        self.sample.setWordWrap(True)
        b.addWidget(self.sample)
        self.spec=legend(b,["测量配方","批次编号","样品尺寸","操作员"])
        line(b)
        self.step=label("","number")
        b.addLayout(bar(label("当前扫描","heading"),None,self.step))
        grid=QGridLayout()
        grid.setSpacing(12)
        self.info=[]
        for n,title in enumerate(("光路","偏振","测试角度","扫描波段","步长","滤片")):
            row,col=divmod(n,3)
            grid.addWidget(label(title,"key"),row*2,col)
            field=label("","datum")
            grid.addWidget(field,row*2+1,col)
            self.info.append(field)
        b.addLayout(grid)
        b.addWidget(r.notice)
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
        self.display.plot_layout.setContentsMargins(0,4,0,0)
        self.display.plot_layout.setSpacing(0)
        self.display.header.setContentsMargins(22,12,22,14)
        self.display.header.setSpacing(10)
        self.trace=label("","key")
        self.trace.setStyleSheet("font-size:14px; padding-left:14px; border-left:1px solid #dbe5f2;")
        self.display.header.insertWidget(1,self.trace)
        stats, row=frame("statistics",True,0,0)
        self.statistics = stats
        row.setContentsMargins(0,0,0,0)
        self.stats=[]
        self.units=[]
        for title in ("单色仪波长","实时电流","样品台角度","探测器角度","采集点数"):
            if self.stats:
                divider = QFrame()
                divider.setObjectName("rule")
                divider.setFixedSize(1, 42)
                row.addWidget(divider, 0, Qt.AlignVCenter)
            block, col=frame("stat",gap=5)
            col.setContentsMargins(16, 0, 4, 0)
            col.setAlignment(Qt.AlignVCenter)
            col.addWidget(label(title,"key"))
            v=label("—","electric" if title=="实时电流" else "measure")
            suffix=label("","key")
            values = bar(v,suffix,None)
            values.setSpacing(4)
            col.addLayout(values)
            self.units.append(suffix)
            self.stats.append(v)
            row.addWidget(block,1)
        self.point_label=self.stats[-1]
        self.display.readout.hide()
        self.display.clear_button.hide()
        self.display.plot_layout.addWidget(stats)
        self.display.plot_layout.setStretch(1,1)

    def records(self):
        r=self.r
        self.record_panel.layout.setContentsMargins(1,0,1,1)
        self.record_panel.layout.setSpacing(0)
        self.record_panel.title.hide()
        self.plan_bar, row=frame("planBar",True,0,10)
        row.setContentsMargins(22,18,20,18)
        row.addWidget(label("扫描计划","heading"))
        row.addWidget(r.summary,1)
        self.pol, self.band = QComboBox(), QComboBox()
        for cb in (self.pol,self.band):
            row.addWidget(cb)
            cb.currentIndexChanged.connect(self.filter_plan)
        self.record_panel.layout.insertWidget(0,self.plan_bar)
        self.run_bar, row=frame("runBar",True,0,8)
        row.setContentsMargins(20,0,20,0)
        self.scan_tab=push("扫描计划",lambda:self.show_log(False),"link")
        self.log_tab=push("运行日志",lambda:self.show_log(True),"link")
        self.scan_tab.setCheckable(True)
        self.log_tab.setCheckable(True)
        self.scan_tab.setChecked(True)
        row.addWidget(self.scan_tab)
        row.addWidget(self.log_tab)
        row.addStretch()
        row.addWidget(push("定位当前",self.locate,"link"))
        self.state_filter=QComboBox()
        self.state_filter.addItems(["全部状态","已核验","待测","采集中","待确认"])
        self.state_filter.currentIndexChanged.connect(self.filter_steps)
        row.addWidget(self.state_filter)
        self.record_panel.layout.insertWidget(1,self.run_bar)
        r.log.setMaximumHeight(16777215)
        r.plan_view.addWidget(r.log)
        for t in (r.plan,r.steps):
            stretch_table(t)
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
        actions.setContentsMargins(0,0,16,0)
        for button, icon in zip(self.record_panel.tools, ("calc", "save", "trash")):
            button.setIcon(glyph(icon, "#314e72"))
            actions.addWidget(button)
        self.record_panel.tabs.setCornerWidget(self.record_buttons)
        if len(self.record_panel.tables)>1:
            self.record_panel.tabs.setTabText(1,"数据记录" if len(self.record_panel.tables)==2 else "探测器 1")
        for t in self.record_panel.tables:
            stretch_table(t)
            t.verticalHeader().setDefaultSectionSize(48)
            t.setItemDelegateForColumn(7, StatusDelegate(t))
        self.record_panel.tabs.currentChanged.connect(self.queue_changed)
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
            cb.blockSignals(False)
        self.filter_plan()

    def set_mode(self):
        r=self.r
        recipe=self.display.run_mode
        running=recipe and r.session is not None
        self.recipe_stack.setCurrentIndex(1 if running else 0)
        self.area.graph.setVisible(not recipe or running)
        self.area.records.setVisible(recipe or self.area.show_records.isChecked())
        self.record_buttons.setVisible(not recipe)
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
        self.state.setText(STATE[state])
        self.sample.setText(run['sample'])
        for fld,value in zip(self.spec,[run["recipe"]["name"]+"   v"+str(run["recipe"]["version"]),
                run["batch"] or "—",run["size"],run["operator"]]):
            fld.setText(value)
        self.step.setText(f"{run['cursor']+1} / {len(run['plan'])}")
        role = ROLES[t["role"]]
        pol = t["pol"]+" 偏振"
        if "source_scan" in t:
            role += f" · Scan{t['source_scan']}"
            pol += f" {t['polarizer']:g}°"
        for fld,value in zip(self.info,[role,pol,f"{t['angle']:g}°",
                f"{t['start']:g}–{t['stop']:g} nm",f"{t['step']:g} nm",t["filter"]]):
            fld.setText(value)
        r.notice.setProperty("confirmed", state == "scanning" and not s.pausing)
        r.notice.style().polish(r.notice)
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
        if completed != self.manual_done:
            self.manual_done = completed
            self.progress_heading.setStyleSheet("font-size:14px;color:#008970;" if completed else "")
            self.area.progress.setStyleSheet("QProgressBar::chunk {background:#0ba58d;}" if completed else "")
            self.percent.setVisible(not completed)
            self.finished_count.setVisible(completed)
            self.count.setVisible(not completed)
        if s:
            from measurement.workflow import progress
            done, total, active = progress(s)
            percent = done * 100 / total
            self.count.setText(f"{done:,} / {total:,} 点")
            self.percent.setText(f"{percent:.1f}%")
            self.progress_heading.setText("总进度")
            r.progress.setValue(int(percent))
            self.scan_tab.setText(f"扫描计划  {len(s.run['plan'])}")
            n=s.run['cursor']
            if r.steps.item(n,6):
                r.steps.item(n,6).setText(f"{s.row['count'] if s.run['selected'][n] else active} / {s.row['count']}")
            self.display.title.setText("实时光谱")
            t = s.row
            if s.state in ("review","archived") and r.steps.currentRow()>=0:
                t=s.run["plan"][r.steps.currentRow()]
            elif s.points and s.run["attempts"] and s.run["attempts"][-1]["index"]!=n:
                t=s.run["plan"][s.run["attempts"][-1]["index"]]
            self.trace.setText(" ━   "+ROLES[t["role"]]+" · "+t["pol"]+" 偏振")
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
            self.trace.setText(("━   " + reading.title) if reading.title else "")
            self.display.title.setText("扫描曲线")
            count = target = reading.count
            last, unit = reading.last, reading.unit
            committed = self.area.progress.property("committedPoints") or 0
            if completed:
                self.finished_count.setText(f"{committed:,} / {committed:,} 点")
            else:
                self.count.setText(f"{count:,} 点" if count else "")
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

    def footer(self,outer):
        bottom,row=frame("bottom",True,0,15)
        bottom.setFixedHeight(38)
        row.setContentsMargins(19,0,19,0)
        self.machine,self.saved,self.clock_label=label(),label(),label()
        self.machine.setIndent(5)
        self.clock_label.setIndent(10)
        row.addWidget(self.machine)
        row.addStretch()
        row.addWidget(self.saved)
        row.addWidget(self.clock_label)
        outer.addWidget(bottom)

    def status(self):
        r=self.r
        now=datetime.now()
        self.clock_label.setText(now.strftime("%Y-%m-%d    %H:%M:%S"))
        self.source.setText("模拟模式" if self.r.view.simulated else ("待核验" if self.r.station.locked else "仪器模式"))
        from measurement.station import station_status
        self.machine.setText(station_status(r.station, r.view.simulated))
        self.machine.setToolTip(self.machine.text())
        warning = "试测归档待核查" if r.lib.recovery_errors else ""
        self.saved.setText(self.area.message() or ("停止后须核对位置" if r.station.locked else warning))
        self.saved.setToolTip("\n".join(r.lib.recovery_errors))
        directory = str(self.area.directory())
        self.path.setToolTip(directory)
        self.path.setText(directory)
        self.ready_text.setText("准备就绪" if r.start.isEnabled() else "待核对")
        busy=self.r.busy()
        self.axis_action.setEnabled(not busy and r.session is None and not self.r.view.refresh_positions)
        self.spectral_action.setEnabled(not busy and r.session is None and not self.display.run_mode)
        self.manual.autosave.setEnabled(not busy and r.session is None)
        self.manual.directory.setEnabled(not busy and r.session is None)
        self.sync_navigation(busy)
        for widget in (self.axis,self.auto,self.directory):
            widget.setDisabled(busy)
        if r.session:
            start=datetime.fromisoformat(r.session.run["started"])
            elapsed=datetime.now(start.tzinfo)-start
            self.timer_text.setText(str(elapsed).split(".")[0])
        else:
            self.timer_text.clear()
        if not self.active and not r.session:
            self.update_values()
