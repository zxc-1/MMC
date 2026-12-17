"""Presentation of the original Designer forms. No instrument access here."""
from pathlib import Path
from functools import lru_cache

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QHBoxLayout, QSizePolicy
from utilities_qt.typography import font_rule


ART = Path(__file__).resolve().parents[1] / "res" / "workspace"


@lru_cache(maxsize=192)
def _tinted(shape, color, gap):
    """Color the transparent 2x symbol without stretching its strokes."""
    mask = QPixmap(str(ART / (shape + ".png")))
    if mask.isNull():
        raise FileNotFoundError(ART / (shape + ".png"))
    image = QPixmap(mask.width()+2*gap, mask.height())
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.drawPixmap(0, 0, mask)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor(color))
    painter.end()
    return image


def glyph(shape, color="#ffffff", gap=0):
    if shape in ("back", "forward", "backward"):
        icon = QPixmap(36,36)
        icon.fill(Qt.transparent)
        painter = QPainter(icon)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(color), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        tip, end = (29,7) if shape == "forward" else (7,29)
        painter.drawLine(tip,18,end,18)
        painter.drawLine(tip,18,18,7)
        painter.drawLine(tip,18,18,29)
        painter.end()
        return QIcon(icon)
    pix = _tinted(shape, color, gap)
    icon = QIcon(pix)
    icon.addPixmap(pix, QIcon.Active)
    icon.addPixmap(_tinted(shape, "#90a3bc", gap), QIcon.Disabled)
    return icon


def action_icon(button, name, color=None, gap=5):
    """Qt adds two pixels between an icon and its caption."""
    from utilities_qt import theme
    color = color or theme.palette()["icon"]
    size = _tinted(name, color, gap).size()
    button.setIcon(glyph(name, color, gap))
    button.setIconSize(QSize(size.width()//2, size.height()//2))


def artwork(name):
    pix = QPixmap(str(ART / (name + ".png")))
    if pix.isNull():
        raise FileNotFoundError(ART / (name + ".png"))
    pix.setDevicePixelRatio(2)
    return pix


def fit(button, title):
    button.setMinimumSize(0,0)
    button.setMaximumSize(16777215,16777215)
    button.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Fixed)
    button.setText(title)
    button.setAccessibleName(title)


def device_manager(w):
    from utilities_qt import theme
    d = w.dmw
    d.setStyleSheet(font_rule() + theme.qss_dialog())
    d.label_3.setPixmap(glyph("wave", theme.palette()["accent"]).pixmap(34, 34))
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
        button.setFixedSize(32,32)
    d.loading_bar.setFixedHeight(6)
    d.loading_bar.setTextVisible(False)
    d.layout().setContentsMargins(24,20,24,20)
    d.layout().setSpacing(12)
    d.setMinimumSize(730,490)
    d.resize(826,560)
    for scroller in (d.scrollArea_2,d.scrollArea):
        scroller.setMinimumHeight(58)
        scroller.widget().setMinimumHeight(0)
        scroller.widget().layout().setContentsMargins(4,2,4,2)
    d.acc_button.setFocus()


def main_window(w):
    from utilities_qt import theme
    w.setStyleSheet(font_rule() + theme.qss_main())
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
