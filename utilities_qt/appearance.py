"""Presentation of the original Designer forms. No instrument access here."""
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLayout,
                             QPushButton, QSizePolicy, QSpinBox, QDoubleSpinBox)
from utilities_qt.typography import font_rule


STYLE = """
QMainWindow, QDialog, QWidget#centralwidget {background:#eef3f8;}
QWidget {color:#193248; font-size:14px; font-style:normal;}
QFrame#frame_11, QFrame#frame_12, QFrame#table_frame {border:none;}
QFrame#frame_2, QFrame#frame_9, QFrame#frame_10 {
    background:white; border:1px solid #d6e0ea; border-radius:8px;
}
QLabel {background:transparent; border:none;}
QMenuBar {background:#ffffff; padding:2px 6px; border-bottom:1px solid #d9e3ed;}
QMenuBar::item {padding:4px 12px; background:transparent; font-size:13px;}
QMenuBar::item:selected, QMenu::item:selected {background:#e3eff9; color:#115685;}
QMenu {background:white; border:1px solid #c7d4e1; padding:4px;}
QMenu::item {padding:6px 18px;}
QStatusBar {background:#eef3f8; color:#536980;}
QStatusBar::item {border:none;}
QStatusBar QLabel {color:#60758a; font-size:12px;}
QLabel#plotTitle, QLabel#label_13, QLabel#heading {font-weight:600; font-size:16px; color:#132f48;}
QLabel#label_8, QLabel#label_9, QLabel#label_10, QLabel#label_11 {font-weight:600; font-size:15px;}
QLabel#plotReadout, QLabel#hint {font-size:13px; color:#506a81;}
QLabel#plotReadout {padding:9px; background:#f1f6fa; border-radius:5px;}
QLabel#runStep {font-size:17px; font-weight:600; color:#153951;}
QLabel#runHint {background:#e9f5fb; padding:9px; color:#0e587e; border-radius:5px;}
QLabel#runHint[attention="true"] {background:#fff2d8; color:#7e4305;}
QLabel#status_label {color:#056684; font-weight:600;}
QGroupBox {border:1px solid #dce6ee; border-radius:6px; margin-top:10px;
    padding-top:12px; font-weight:600; font-size:13px; background:#ffffff;}
QGroupBox::title {subcontrol-origin:margin; left:8px; padding:0 5px; color:#526a80;}
QComboBox::drop-down {width:24px; border:0; border-left:1px solid #d7e2ec;}
QGroupBox#recipeControls {border:none; margin:0; padding:0;}
QScrollBar:vertical {background:#f1f5f8; width:9px; margin:0;}
QScrollBar::handle:vertical {background:#c5d3df; border-radius:4px; min-height:26px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:none;}
QScrollArea, QScrollArea > QWidget > QWidget {background:white; border:0;}
QSplitter::handle {background:transparent;}
QSplitter::handle:hover {background:#b4cfdf;}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background:white; color:#132c44; border:1px solid #bdcddb; border-radius:4px;
    min-height:26px; padding:2px 6px; selection-background-color:#10689a;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {border-color:#007daf;}
QComboBox:disabled, QLineEdit:read-only {color:#4b6377; background:#f3f6fa;}
QComboBox QAbstractItemView {background:white; selection-background-color:#e3eff9; selection-color:#16435c;}
QPlainTextEdit {background:#f6f9fc; border:1px solid #dfe8ee; color:#4b6277; font-size:13px; border-radius:4px;}
QPushButton {
    border:1px solid #c6d4df; border-radius:5px; padding:4px 11px;
    min-height:22px; color:#21435e; background:white; font-weight:500;
}
QPushButton:hover {background:#eaf4fa; border-color:#88b3c9;}
QPushButton:focus {border-color:#128ac2;}
QPushButton:pressed {background:#d6eaf6;}
QPushButton#manualMode, QPushButton#recipeMode {font-weight:600; min-width:76px;}
QPushButton:checked, QPushButton#primary, QPushButton#begin_scan_button,
QPushButton#begin_scan_button_3, QPushButton#begin_scan_button_4, QPushButton#acc_button {
    background:#09699a; border-color:#09699a; color:white; font-weight:600;
}
QPushButton#primary:hover, QPushButton#begin_scan_button:hover, QPushButton#acc_button:hover {
    background:#055580; border-color:#055580;
}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#begin_scan_button:disabled,
QPushButton#acc_button:disabled {background:#edf2f6; color:#6a8093; border-color:#e1e9ef;}
QPushButton:checked:disabled {background:#175e80; color:white; border-color:#175e80;}
QPushButton#delete_data_button {color:#a83239;}
QPushButton[disclosure="true"] {border:none; background:#edf4fa; color:#285674; min-height:18px; padding:1px 7px;}
QPushButton[disclosure="true"]:hover {background:#d1e8f5;}
QFrame#commandBar {background:#142e46; border:0; border-radius:7px;}
QFrame#commandBar QPushButton {
    color:#eef7ff; background:#203f59; border:1px solid #37576f;
    min-height:22px; padding:4px 11px;
}
QFrame#commandBar QPushButton:hover {background:#345b79;}
QFrame#commandBar QPushButton:disabled {color:#9fb5c9; background:#18354e;}
QFrame#commandBar QPushButton#master_stop_button {background:#be333f; color:white; border:1px solid #e1616b; font-weight:600; min-width:66px;}
QFrame#commandBar QPushButton#master_stop_button:hover {background:#a02832;}
QLabel#brand {color:white; font-size:19px; font-weight:bold;}
QLabel#brandCaption {color:#cedeea; font-size:14px; font-weight:500;}
QLabel#signal {background:#d8f1f1; color:#096065; border-radius:4px; padding:4px 9px; font-size:13px;}
QLabel#offline {background:#ffeac1; color:#734309; border-radius:4px; padding:4px 9px; font-size:13px;}
QTabWidget::pane {border:0; background:white;}
QTabBar::tab {padding:6px 14px; margin-right:3px; color:#51687a; background:white; border-bottom:2px solid #ebf0f4;}
QTabBar::tab:selected {background:#eef7ff; border-bottom-color:#1075aa; color:#095788; font-weight:600;}
QTableView {background:white; alternate-background-color:#f6f9fc; border:none; color:#1c344c;
    gridline-color:#e1e9ef; selection-background-color:#d8edff; selection-color:#074c78;}
QHeaderView::section, QTableCornerButton::section {color:#4a6177; font-size:13px; font-weight:600;
    background:#edf3f8; border:none; padding:6px 4px; border-bottom:1px solid #dbe4ed;}
QTableView QLineEdit {border:none; padding:1px; min-height:20px; background:transparent;}
QToolBar {background:white; border:none; spacing:3px;}
QToolButton {background:white; border:none; border-radius:4px; padding:3px;}
QToolButton:hover, QToolButton:checked {background:#deedf9;}
QProgressBar {border:0; background:#d9e5ee; color:#162e42; border-radius:4px; text-align:center;}
QProgressBar::chunk {background:#0786a9; border-radius:4px;}
QLabel#deviceTitle {color:#172f48; font-size:21px; font-weight:600;}
QLabel#emptyPlot {font-size:18px; font-weight:600; color:#5b7185;}
QLabel#axisValue {color:#0c496e; font-weight:600; font-size:17px;}
QLabel#axisCaption {font-size:12px; color:#536c80;}
"""


def glyph(shape, color="#ffffff"):
    """Small line icons drawn using Qt on all platforms."""
    paths = {
        "history": [[(3,10),(4,6),(9,3),(16,4),(21,9),(20,16),(15,21),(8,20),(5,17)],
                    [(1,5),(3,10),(8,9)],[(12,6),(12,12),(16,14)]],
        "stop": [[(5,5),(19,5),(19,19),(5,19),(5,5)]],
        "pause": [[(6,4),(10,4),(10,20),(6,20),(6,4)],[(15,4),(19,4),(19,20),(15,20),(15,4)]],
        "layers": [[(2,7),(12,2),(22,7),(12,12),(2,7)],[(2,12),(12,17),(22,12)],[(2,17),(12,22),(22,17)]],
        "ports": [[(3,4),(3,8),(9,8),(9,4)],[(6,2),(6,4)],[(6,8),(6,18),(9,21),(12,18),(12,7),(15,4),(18,7),(18,16)],[(15,20),(15,16),(21,16),(21,20)],[(18,20),(18,22)]],
        "move": [[(2,12),(22,12)],[(7,7),(2,12),(7,17)],[(17,7),(22,12),(17,17)]],
        "list": [[(3,y),(5,y)] for y in (5,12,19)]+[[(9,y),(21,y)] for y in (5,12,19)],
        "save": [[(4,3),(16,3),(21,8),(21,21),(3,21),(3,3),(4,3)],[(8,3),(8,9),(15,9),(15,3)],[(7,21),(7,14),(17,14),(17,21)]],
        "trash": [[(2,6),(22,6)],[(8,6),(9,3),(15,3),(16,6)],[(5,6),(6,21),(18,21),(19,6)],[(10,10),(10,17)],[(14,10),(14,17)]],
        "calc": [[(4,2),(20,2),(20,22),(4,22),(4,2)],[(8,6),(16,6)]]+[
            [(x,y),(x+1,y)] for x in (8,12,16) for y in (11,15,19)],
        "help": [[(9,9),(10,7),(14,7),(15,9),(15,11),(12,13),(12,14)],[(12,17),(12,18)]],
        "back": [[(19,12),(4,12),(10,6)],[(4,12),(10,18)]],
        "forward": [[(5,12),(20,12),(14,6)],[(20,12),(14,18)]],
        "pan": [[(8,13),(8,4),(10,3),(11,4),(11,11),(11,2),(13,2),(14,3),(14,11),(14,4),(16,4),(17,5),(17,12),(17,7),(20,7),(20,16),(17,21),(10,21),(3,12),(4,10),(8,13)]],
        "zoom": [[(15,15),(21,21)],[(7,10),(13,10)],[(10,7),(10,13)]],
        "download": [[(3,15),(3,20),(21,20),(21,15)],[(12,3),(12,15)],[(7,10),(12,15),(17,10)]],
        "fit": [[(3,9),(3,3),(9,3)],[(15,3),(21,3),(21,9)],[(3,15),(3,21),(9,21)],[(15,21),(21,21),(21,15)]],
        "check": [[(7,12),(10,15),(17,8)]],
        "copy": [[(7,7),(21,7),(21,21),(7,21),(7,7)],[(3,16),(3,3),(16,3)]],
        "wave": [[(3,3),(3,21),(22,21)],[(6,15),(10,9),(14,13),(21,5)]],
        "home": [[(2,11),(12,3),(22,11)],[(5,9),(5,21),(10,21),(10,14),(14,14),(14,21),(19,21),(19,9)]],
        "start": [[(6,4),(20,12),(6,20),(6,4)]],
        "folder": [[(2,6),(9,6),(12,9),(22,9),(22,20),(2,20),(2,6)]],
        "config": [[(3,6),(9,6)],[(13,6),(21,6)],[(9,4),(13,4),(13,8),(9,8),(9,4)],
                   [(3,17),(13,17)],[(17,17),(21,17)],[(13,15),(17,15),(17,19),(13,19),(13,15)]],
    }
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2,2)
    painter.setPen(QPen(QColor(color),1.6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if shape in ("help", "check"):
        painter.drawEllipse(2,2,20,20)
    elif shape == "zoom":
        painter.drawEllipse(3,3,14,14)
    for path in paths[shape]:
        for a,b in zip(path,path[1:]):
            painter.drawLine(*a,*b)
    painter.end()
    return QIcon(pix)


def fit(button, title):
    button.setMinimumSize(0,0)
    button.setMaximumSize(16777215,16777215)
    button.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Fixed)
    button.setText(title)
    button.setAccessibleName(title)


def device_manager(w):
    d=w.dmw
    d.setStyleSheet(font_rule() + STYLE)
    d.label_3.setPixmap(glyph("wave","#09699a").pixmap(36,36))
    d.label_4.setObjectName("deviceTitle")
    d.label_4.setText("MMC   设备管理器")
    d.label.setText("选择探测器和运动控制器。使用机台档案时，端口和型号需与档案一致。")
    d.label_2.setText("离线试用请勾选模拟模式，无需连接仪器。")
    d.label_2.setObjectName("hint")
    d.groupBox_3.setTitle("探测器")
    d.groupBox_4.setTitle("运动控制器")
    d.dum_checkbox.setText("模拟模式")
    fit(d.acc_button,"进入主界面")
    fit(d.cancel_button,"取消连接")
    for name in ("d_add","mc_add","d_sub","mc_sub"):
        button=getattr(d,name)
        button.setFixedSize(34,34)
    d.loading_bar.setFixedHeight(7)
    d.loading_bar.setTextVisible(False)
    d.layout().setContentsMargins(22,18,22,18)
    d.layout().setSpacing(10)
    d.setMinimumSize(730,490)
    d.resize(826,560)
    for scroller in (d.scrollArea_2,d.scrollArea):
        scroller.setMinimumHeight(58)
        scroller.widget().setMinimumHeight(0)
        scroller.widget().layout().setContentsMargins(4,2,4,2)
    d.acc_button.setFocus()


def command_bar(w):
    strip = QFrame(w.centralwidget)
    strip.setObjectName("commandBar")
    layout = QHBoxLayout(strip)
    layout.setContentsMargins(16,9,12,9)
    layout.setSpacing(9)
    logo = QLabel()
    logo.setPixmap(glyph("wave","#67d4e6").pixmap(29,29))
    layout.addWidget(logo)
    for text, name in (("MMC","brand"),("光谱测量","brandCaption"),
                       ("模拟模式" if w.dummy else "仪器已连接","offline" if w.dummy else "signal")):
        title = QLabel(text)
        title.setObjectName(name)
        layout.addWidget(title)
    layout.addStretch()
    for button,title,shape in ((w.open_queue_file_button,"打开队列","folder"),
                               (w.begin_queue_button,"执行队列","start"),
                               (w.home_all_axes,"全部回零","home"),
                               (w.save_config_button,"机台设置","config"),
                               (w.master_stop_button,"停止","stop")):
        fit(button,title)
        button.setIcon(glyph(shape))
        button.setIconSize(QSize(17,17))
        layout.addWidget(button)
    for item in (w.line_3,w.line_5,w.settings,w.begin_scan_top,w.stop_scan_button,
                 w.stop_scan_button_3,w.stop_scan_button_4):
        item.hide()
    w.verticalLayout_6.insertWidget(0,strip)


def main_window(w):
    w.setStyleSheet(font_rule() + STYLE)
    for item in (w.begin_scan_top,w.stop_scan_button,w.stop_scan_button_3,w.stop_scan_button_4):
        item.hide()
    w.verticalLayout_6.setContentsMargins(12,9,12,0)
    w.verticalLayout_6.setSpacing(9)
    for layout in (w.horizontalLayout,w.gridLayout_2,w.gridLayout,w.verticalLayout_28):
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
    for layout in (w.verticalLayout_5,w.verticalLayout_8,w.plotLayout):
        layout.setContentsMargins(14,12,14,10)
        layout.setSpacing(9)
    w.verticalLayout_14.setContentsMargins(2,2,6,2)
    w.verticalLayout_14.setSpacing(5)
    w.frame_11.setMinimumWidth(450)
    w.frame_11.setMaximumWidth(16777215)
    w.frame_2.setMinimumWidth(340)
    w.splitter_2.setSizes([665,685])
    w.line_3.setFixedHeight(0)
    w.line_5.setFixedHeight(0)
    for gap in (w.verticalLayout_27,w.verticalLayout_32):
        gap.setContentsMargins(0,0,0,0)
        while gap.count():
            gap.takeAt(0)
    w.gridLayout.setRowMinimumHeight(0,0)
    w.splitter.setSizes([430,232])
    w.frame_9.setMinimumHeight(302)
    w.verticalLayout_16.setSpacing(4)
    w.horizontalLayout_35.setSpacing(6)
    w.verticalLayout_16.setContentsMargins(0,0,0,0)
    w.verticalLayout_7.setSpacing(6)
    for layout in (w.verticalLayout_12,w.verticalLayout_7):
        layout.setContentsMargins(10,4,10,7)
    w.main_drive_area_collap.setText("收起")
    for rule in (w.line_2,w.line_7,w.line_9):
        rule.setStyleSheet("color:#dce6ee;")
    for splitter in (w.splitter,w.splitter_2):
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
    for menu,title in ((w.menuFile,"文件"),(w.menuEdit,"编辑"),(w.menuView,"视图"),
                       (w.menuHelp,"帮助"),(w.menuAbout,"关于")):
        menu.setTitle(title)
    for action, title in (
        (w.actionExport,"保存选中记录"), (w.actionExport_Config,"导出配置"),
        (w.actionImport_Config,"导入配置"), (w.actionSave_Current_Config,"保存当前配置"),
        (w.machine_configuration,"机台设置"), (w.invert_mes,"反转信号"),
        (w.autosave_data,"自动保存扫描数据"), (w.autosave_dir_prompt,"选择自动保存目录"),
        (w.actionSource_Code,"源代码"), (w.actionLicensing,"许可协议"),
        (w.actionManual_2,"本版使用说明"), (w.actionShow_Main_Drive,"单色仪"),
        (w.actionShow_Filter_Wheel,"滤光轮"), (w.actionShow_Sample_Movement,"样品台"),
        (w.actionShow_Detector_Rotation,"探测器"), (w.actionShow_Data_Table,"数据记录")
    ):
        action.setText(title)
    w.actionExport.triggered.connect(w.save_data_button.click)
    for action, button, section in (
        (w.actionShow_Main_Drive, w.main_drive_area_collap, w.main_drive_area),
        (w.actionShow_Filter_Wheel, w.filter_wheel_area_collap, w.filter_wheel_area),
        (w.actionShow_Sample_Movement, w.sample_area_collap, w.sample_area),
        (w.actionShow_Detector_Rotation, w.detector_area_collap, w.detector_area),
    ):
        action.setVisible(button.isEnabled())
        action.setChecked(not section.isHidden())
        action.triggered.connect(button.click)
        button.clicked.connect(lambda _, a=action, area=section: a.setChecked(not area.isHidden()))
    w.actionShow_Data_Table.triggered.connect(w.frame_10.setVisible)
    w.preferences.setVisible(False)
    w.enabled_detectors.setVisible(len(w.table_list) > 1)
    w.enabled_detectors.setToolTip("选择本次参与采集的探测器，在下方数据记录切换显示")
    w.line.hide()
    w.label_13.setText("数据记录")
    w.label_13.setMinimumWidth(85)
    w.label_13.setMaximumWidth(150)
    w.label_2.setText("测量状态")
    w.scan_status_update("HOMING" if w.homing_started else "IDLE")
    w.enabled_detectors.setItemText(0,"全部探测器")
    for i in range(len(w.table_list)):
        w.enabled_detectors.setItemText(i+1,f"探测器 {i+1}")
    for i,table in enumerate([w.table_result]+w.table_list):
        w.table_tabs.setTabText(i, "计算结果" if not i else f"探测器 {i}")
        w.table_tabs.widget(i).layout().setContentsMargins(0,5,0,0)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setDefaultSectionSize(32)
    w.table_tabs.setCurrentIndex(1 if w.table_list else 0)
    w.frame_2.layout().setContentsMargins(0,0,0,0)
    w.frame_2.layout().setSpacing(0)
    footer = QHBoxLayout()
    w.plotLayout.removeWidget(w.display.readout)
    footer.addWidget(w.display.readout, 1)
    footer.addWidget(w.clear_plots_button)
    w.plotLayout.addLayout(footer)
    fit(w.clear_plots_button,"清空显示")
    w.plotLayout.setStretch(1,1)
    for button,title in ((w.save_data_button,"保存"),(w.delete_data_button,"删除"),
                         (w.ref_collap,"参考运算"),(w.home_button,"回零"),(w.move_pos_button,"移动")):
        fit(button,title)
    for i in ("","_3","_4"):
        fit(getattr(w,"begin_scan_button"+i),"开始扫描")
    for i in ("","_2","_3"):
        for field,text in zip(("start","end","step"),("起点","终点","步长")):
            getattr(w,field+"_set_label"+i).setText(text)
    w.pos_set_label.setText("目标位置")
    w.mancon_groupbox.setTitle("手动定位   nm")
    w.scancon_groupbox.setTitle("扫描参数   nm")
    for i, title in ((6,"重复次数"),(8,"单色仪"),(9,"滤光轮"),(10,"样品台"),
                     (11,"探测器"),(16,"重复次数"),(19,"重复次数")):
        getattr(w,f"label_{i}").setText(title)
    for button in (w.main_drive_area_collap,w.filter_wheel_area_collap,
                   w.sample_area_collap,w.detector_area_collap):
        button.setFixedSize(51,25)
        button.setProperty("disclosure", True)
    if not w.filter_wheel_area_collap.isEnabled():
        for item in (w.label_9,w.line_4,w.filter_wheel_area_collap):
            item.hide()
    w.horizontalLayout_35.setStretch(1,1)
    w.horizontalLayout_35.setStretch(4,0)
    w.recipe.setup_appearance()
    w.recipe.sync_record_actions()
    for i in range(1,7):
        getattr(w,f"pframe_{i}").hide()
    for item in (w.label_2,w.scan_time):
        item.hide()
    from utilities_qt.view_bindings import attach_workbench
    attach_workbench(w)


def position_bar(w):
    for i,(name,title,reading) in enumerate((("label_23","主轴","currpos_nm"),
            ("label_26","滤光轮","fwa_pos"),("label_33","样品旋转","sra_pos"),
            ("label_43","样品角度","saa_pos"),("label_51","样品平移","sta_pos"),
            ("label_39","探测器旋转","dra_pos")),1):
        frame = getattr(w,f"pframe_{i}")
        frame.setFrameShape(QFrame.NoFrame)
        frame.setMinimumSize(0,0)
        frame.setMaximumSize(235,32)
        value = getattr(w,reading)
        caption = getattr(w,name)
        unit = getattr(w,("label","label_20","label_34","label_44","label_52","label_40")[i-1])
        original = frame.layout()
        line = original.itemAt(1).layout()
        line.insertWidget(0,caption)
        line.setSpacing(6)
        caption.setMinimumSize(0,0)
        caption.setMaximumSize(16777215,22)
        value.setMinimumSize(102,0)
        value.setMaximumSize(16777215,26)
        value.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        value.setStyleSheet("font-size:17px; font-weight:600; color:#115375")
        caption.setStyleSheet("font-size:13px; color:#546e83")
        unit.setMinimumWidth(0)
        unit.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        frame.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Fixed)
        frame.layout().setContentsMargins(2,0,6,0)
        frame.layout().setSpacing(1)
        caption.setText(title)
        caption.setObjectName("axisCaption")
        value.setObjectName("axisValue")
        if value.text().startswith("-888"):
            value.setText("—")
    w.verticalLayout_28.setSpacing(6)
    w.horizontalLayout_4.setContentsMargins(4,2,4,0)
    w.horizontalLayout_4.setSpacing(14)
    w.horizontalLayout_32.setSpacing(12)
    if sum(not getattr(w, f"pframe_{i}").isHidden() for i in range(1,7)) <= 1:
        w.verticalLayout_28.removeItem(w.horizontalLayout_4)
        w.horizontalLayout_4.takeAt(6)
        w.horizontalLayout_32.insertLayout(0,w.horizontalLayout_4)
    w.label_2.setMinimumWidth(64)
    w.label_2.setMaximumWidth(78)
    w.status_label.setMinimumWidth(136)
    w.status_label.setMaximumWidth(176)
    w.progressbar.setFixedHeight(8)
    w.progressbar.setTextVisible(False)
    w.progressbar.setRange(0,100)
    w.progressbar.setValue(0)
    w.progress_percent=QLabel("0%")
    w.progress_percent.setMinimumWidth(40)
    w.progressbar.valueChanged.connect(lambda v:w.progress_percent.setText(f"{max(v,0)}%"))
    w.horizontalLayout_32.addWidget(w.progress_percent)
    w.horizontalLayout_32.setContentsMargins(4,0,4,0)
    w.scan_time.setMinimumWidth(0)
