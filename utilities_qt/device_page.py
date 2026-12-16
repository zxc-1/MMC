"""Station details and an offline calibration editor in MMC's main window."""
from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

from measurement.method import load
from measurement.station_devices import validated_steps
from utilities_qt.profile_ui import ProfileDialog
from utilities_qt.widgets import bar, label

DEVICES = (
    ("main", "单色仪控制器", "MP 789A-4", "主轴"),
    ("rotation", "旋转控制器", "MP 792", "样品轴、探测器轴"),
    ("meter", "皮安计", "KI 6485", "探测器 1"),
)


def _instrument(key):
    image = QPixmap(120, 78)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2, 2)
    painter.setPen(QColor("#93aacc"))
    painter.setBrush(QColor("#dfebf8"))
    painter.drawRoundedRect(4, 6, 52, 26, 3, 3)
    painter.setBrush(QColor("#f7faff"))
    painter.drawRoundedRect(2, 11, 56, 21, 3, 3)
    painter.setPen(Qt.NoPen)
    for left in (7, 45):
        painter.fillRect(left, 32, 8, 2, QColor("#6d86a3"))
    if key == "rotation":
        for x in (9, 25, 41):
            painter.fillRect(x, 16, 10, 9, QColor("#274463"))
            painter.fillRect(x+2, 18, 6, 3, QColor("#80cfed"))
            painter.fillRect(x+2, 27, 6, 1, QColor("#8296b0"))
    else:
        painter.fillRect(8, 16, 28, 10, QColor("#193854"))
        for x in (11, 16, 21, 26, 31):
            painter.fillRect(x, 18, 3, 6, QColor("#7adcdf"))
            painter.fillRect(x+1, 19, 1, 4, QColor("#193854"))
        painter.setBrush(QColor("#6788a3"))
        if key == "main":
            painter.drawEllipse(41, 16, 10, 10)
            painter.fillRect(46, 17, 1, 4, QColor("#f4f9ff"))
        else:
            for x in (39, 44, 49):
                for y in (16, 21, 26):
                    painter.drawEllipse(x, y, 3, 3)
    painter.end()
    image.setDevicePixelRatio(2)
    icon = QLabel()
    icon.setPixmap(image)
    return icon


def _button(text, slot, kind=""):
    button = QPushButton(text)
    button.setObjectName(kind)
    button.clicked.connect(slot)
    return button


def _frame(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def _value():
    item = label()
    item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return item


class DevicePage(QWidget):
    """Edit an independent profile. Binding devices stays with the startup manager."""

    def __init__(self, recipe):
        super().__init__()
        self.recipe = recipe
        self.view = recipe.view
        self.station = recipe.station
        self.editor = None
        self.hardware = {}
        self.ports = {}
        self.indicators = {}
        self.setStyleSheet("""
            QFrame#panel { background:white; border:1px solid #d8e1ef; border-radius:7px; }
            QTabBar::tab { background:white; color:#536786; padding:12px 14px; border-bottom:2px solid #e6ebf4; }
            QTabBar::tab:selected { color:#2063ec; border-bottom:2px solid #2063ec; font-weight:600; }
            QFrame#machineRow { background:#f2f7ff; border-radius:6px; }
            QFrame#machineRow QLabel { color:#215ed0; font-weight:600; }
            QFrame#deviceRow { background:white; border-bottom:1px solid #e3ebf6; }
            QFrame#deviceFooter { background:#f8fafd; border-top:1px solid #e0e8f3; }
            QFrame#portsGrid { border:1px solid #dde6f2; border-radius:6px; }
            QFrame#portsHead { background:#f4f7fc; }
            QLabel#deviceCaption { font-size:13px; color:#56708e; }
            QLabel#deviceStrong { font-size:14px; font-weight:600; color:#142b49; }
            QLabel#deviceBadge { background:#edf4ff; color:#1c5fd7; padding:4px 7px; border-radius:4px; }
            QPushButton#deviceLink { color:#185eef; background:transparent; border:none; padding:3px 0; }
            QPushButton#deviceLink:hover { color:#123f9e; }
            QComboBox, QLineEdit { min-height:32px; }
            QPushButton { min-height:28px; }
            QComboBox QLineEdit {border:none; padding:0; min-height:0;}
            QTabBar::tab {padding:18px 15px;}
            QScrollArea#deviceForm { border:0; background:white; }
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.sidebar = _frame("panel")
        self.sidebar.setMinimumWidth(300)
        self.sidebar.setMaximumWidth(390)
        layout.addWidget(self.sidebar, 28)
        self._summary()
        main = _frame("panel")
        layout.addWidget(main, 72)
        self.body = QVBoxLayout(main)
        self.body.setContentsMargins(1, 1, 1, 1)
        self.body.setSpacing(0)
        self.badge = label("", "deviceBadge")
        title = label("机台与校准档案", "heading")
        title.setStyleSheet("font-size:20px; font-weight:600;")
        self.system_ports = _button("查看系统串口", self.list_ports)
        header = bar(title, self.badge, None, self.system_ports)
        header.setContentsMargins(22, 20, 22, 18)
        self.body.addLayout(header)
        self.footer = _frame("deviceFooter")
        self.footer_row = QHBoxLayout(self.footer)
        self.footer_row.setContentsMargins(22, 18, 22, 18)
        self.save_button = _button("另存档案", self.save_profile)
        self.apply_button = _button("核验并载入", self.verify, "primary")
        from utilities_qt.appearance import glyph
        self.save_button.setIcon(glyph("save", "#304e75"))
        self.apply_button.setIcon(glyph("check"))
        self.system_ports.setIcon(glyph("ports", "#304e75"))
        self.load_button.setIcon(glyph("folder", "#185eef"))
        self.footer_row.addWidget(self.save_button)
        self.footer_row.addWidget(self.apply_button)
        from utilities_qt.wavelength import WavelengthPanel
        self.wave = WavelengthPanel(self,recipe)
        self.body.addWidget(self.wave,1)
        self.body.addWidget(self.footer)
        self._edit(self.station.profile, "当前档案" if self.station.profile else "空白档案")
        self.refresh()

    def _summary(self):
        wrapper = QVBoxLayout(self.sidebar)
        wrapper.setContentsMargins(1, 1, 1, 1)
        wrapper.setSpacing(0)
        summary = QWidget()
        layout = QVBoxLayout(summary)
        layout.setContentsMargins(22, 18, 22, 12)
        layout.setSpacing(12)
        layout.addLayout(bar(label("设备管理", "heading"), None, _button("切换机台", self.switch)))
        header = _frame("machineRow")
        row = QHBoxLayout(header)
        row.setContentsMargins(14, 18, 14, 18)
        self.machine = _value()
        self.mode = label()
        row.addWidget(self.machine, 1)
        row.addWidget(self.mode)
        layout.addWidget(header)
        self.wave_status = label("待校准", "deviceCaption")
        self.calibrate_button = _button("波长校准", lambda: self.wave.start(), "primary")
        for key, title, model, _ in DEVICES:
            item = _frame("deviceRow")
            row = QHBoxLayout(item)
            row.setContentsMargins(0, 25, 0, 25)
            row.setSpacing(13)
            row.addWidget(_instrument(key))
            text = QVBoxLayout()
            text.setSpacing(5)
            text.addWidget(label(title, "deviceStrong"))
            text.addWidget(label(model, "deviceCaption"))
            row.addLayout(text, 1)
            self.indicators[key] = label()
            row.addWidget(self.indicators[key])
            layout.addWidget(item)
        self.load_button = _button("载入档案", self.load_profile, "deviceLink")
        layout.addLayout(bar(label("当前档案", "heading"), None, self.load_button))
        info = QGridLayout()
        info.setHorizontalSpacing(18)
        info.setVerticalSpacing(10)
        self.filename, self.calibration, self.purpose = _value(), _value(), _value()
        for i, (caption, value) in enumerate((("档案名称", self.filename), ("校准编号", self.calibration),
                                              ("档案用途", self.purpose))):
            info.addWidget(label(caption, "deviceCaption"), i, 0)
            info.addWidget(value, i, 1)
        info.setColumnStretch(1, 1)
        layout.addLayout(info)
        layout.addStretch()
        layout.addLayout(bar(self.wave_status, None, self.calibrate_button))
        layout.addWidget(label("开始前放入滤光片 1，切至直通光", "deviceCaption"))
        wrapper.addWidget(self._scroll(summary), 1)
        bottom = _frame("deviceFooter")
        line = QHBoxLayout(bottom)
        line.setContentsMargins(20, 14, 20, 14)
        bottom.setMinimumHeight(75)
        self.note = label("", "deviceCaption")
        self.note.setWordWrap(True)
        line.addWidget(self.note)
        wrapper.addWidget(bottom)

    @staticmethod
    def _scroll(page):
        scroll = QScrollArea()
        scroll.setObjectName("deviceForm")
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        return scroll

    def _edit(self, profile, source):
        # Keep the existing editor as the single owner of validation and export.
        editor = ProfileDialog(self, deepcopy(profile))
        if self.editor is not None:
            try:
                editor.values()
            except (ValueError, TypeError, IndexError, KeyError):
                editor.deleteLater()
                raise
            for widget in (self.editor.error, self.editor.tabs, self.editor):
                widget.hide()
                widget.deleteLater()
        self.editor = editor
        old = editor.tabs.widget(0)
        editor.tabs.removeTab(0)
        editor.tabs.insertTab(0, self._ports_form(), "设备与端口")
        old.deleteLater()
        editor.tabs.setCurrentIndex(0)
        self.body.insertWidget(1, editor.tabs, 1)
        self.footer_row.insertWidget(0, editor.error, 1)
        editor.error.setText("现场使用前需完成档案核验")
        if not profile:
            for field in editor.fields.values():
                field.textChanged.connect(editor.invalidate)
            editor.order.currentIndexChanged.connect(editor.invalidate)
            editor.axis.itemChanged.connect(editor.invalidate)
            editor.positions.table.itemChanged.connect(editor.invalidate)
            editor.positions.table.model().rowsRemoved.connect(editor.invalidate)
        self.filename.setText(source)
        self.filename.setToolTip(source)
        self.calibration.setText(editor.fields["calibration_id"].text() or "待填写")
        editor.fields["calibration_id"].textChanged.connect(self.calibration.setText)
        self.purpose.setText("待核验副本" if profile else "离线编辑")
        editor.enabled.toggled.connect(self._verification_changed)
        for item in editor.checks.values():
            item.toggled.connect(self._verification_changed)
        for key in self.ports:
            editor.fields[key].textChanged.connect(self.refresh)

    def _verification_changed(self):
        self.purpose.setText("待核验副本")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_ports()

    def _fit_ports(self):
        compact = self.height() < 755
        self.port_form.setContentsMargins(24, 8 if compact else 24, 24, 8 if compact else 14)
        self.port_form.setSpacing(8 if compact else 20)
        for row in self.port_rows:
            pad = 5 if compact else 11
            row.setContentsMargins(14, pad, 14, pad)

    def _ports_form(self):
        page = QWidget()
        box = QVBoxLayout(page)
        self.port_form = box
        self.port_rows = []
        box.addWidget(label("基本信息", "heading"))
        form = QGridLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(7)
        for i, (key, title, hint) in enumerate((
                ("machine", "机台编号", "待填写"), ("calibration_id", "校准编号", "待填写"),
                ("verified_by", "核验人", "待填写"), ("valid_until", "有效至", "YYYY-MM-DD"))):
            item = self.editor.fields[key]
            item.setPlaceholderText(hint)
            form.addWidget(label(title, "deviceCaption"), 0, i)
            form.addWidget(item, 1, i)
            form.setColumnStretch(i, 1)
        box.addLayout(form)
        box.addSpacing(5)
        box.addLayout(bar(label("串口配置", "heading"), None,
                          label("参数修改仅适用于副本", "deviceCaption")))
        grid = _frame("portsGrid")
        rows = QVBoxLayout(grid)
        rows.setContentsMargins(1, 1, 1, 1)
        rows.setSpacing(0)

        def add_row(fields, header=False):
            row = _frame("portsHead" if header else "deviceRow")
            line = QHBoxLayout(row)
            if header:
                line.setContentsMargins(14, 9, 14, 9)
            else:
                self.port_rows.append(line)
            for control, stretch in zip(fields, (20, 16, 24, 18, 14)):
                line.addWidget(control, stretch)
            rows.addWidget(row)
        add_row([label(title, "deviceCaption") for title in ("设备", "型号", "用途", "串口", "硬件状态")], True)
        for key, title, model, role in DEVICES:
            port = QComboBox()
            port.setEditable(True)
            field = self.editor.fields[key]
            original = field.text()
            blocked = field.blockSignals(True)
            port.setLineEdit(field)
            port.setEditText(original)
            field.blockSignals(blocked)
            field.setPlaceholderText("选择串口")
            port.setInsertPolicy(QComboBox.NoInsert)
            self.ports[key] = port
            self.hardware[key] = label("", "deviceCaption")
            add_row((label(title), label(model), label(role), port, self.hardware[key]))
        box.addWidget(grid)
        options = QGridLayout()
        options.setHorizontalSpacing(16)
        options.setVerticalSpacing(8)
        serial = self.editor.fields["meter_serial"]
        serial.setPlaceholderText("输入仪表序列号")
        sign = QComboBox()
        sign.addItems(["请选择", "+1", "-1"])
        raw = self.editor.fields["sign"]
        raw.setParent(self.editor)
        raw.hide()
        sign.setCurrentIndex({"1": 1, "-1": 2}.get(raw.text(), 0))
        sign.currentIndexChanged.connect(lambda i: raw.setText(("", "1", "-1")[i]))
        for i, (title, item) in enumerate((("仪表序列号", serial), ("电流方向", sign),
                                          ("定位顺序", self.editor.order))):
            options.addWidget(label(title, "deviceCaption"), 0, i)
            options.addWidget(item, 1, i)
            options.setColumnStretch(i, (3, 2, 5)[i])
        box.addLayout(options)
        box.addWidget(self.editor.parallel)
        self._fit_ports()
        box.addStretch()
        return self._scroll(page)

    def refresh(self):
        """Read cached state only. Never reopen a connection while navigating."""
        active = self.station.profile or {}
        dummy = self.view.simulated
        locked = self.station.locked
        ready = not locked and not dummy and self.station.bench and self.station.bench.ready
        self.calibrate_button.setEnabled(bool((ready or dummy) and not locked and not self.wave.timer.isActive()))
        if not self.wave.timer.isActive():
            status = "模拟校准" if dummy else "已校准" if self.station.calibration else "待校准"
            self.wave_status.setText("请核实位置" if locked else status)
        self.machine.setText("模拟机台" if dummy else active.get("machine", "手动控制"))
        self.machine.setToolTip(self.machine.text())
        self.mode.setText("请核实位置" if locked else ("离线模拟" if dummy else ("已连接" if ready else "手动模式")))
        self.badge.setText("模拟档案" if dummy else "档案副本")
        self.note.setText("模拟模式不连接实际串口。" if dummy else "当前连接保持原配置。切换机台需重新启动。")
        for key, *_ in DEVICES:
            status = "未连接"
            if ready:
                status = "已连接" if self.ports[key].currentText() == active["ports"][key] else "端口不同"
            self.hardware[key].setText(status)
            indicator = self.indicators[key]
            if locked:
                indicator.setText("待核实")
            elif dummy:
                indicator.setText("模拟就绪")
            else:
                indicator.setText("已连接" if ready else "未绑定")
            indicator.setStyleSheet("color:#008578;" if not locked and (ready or dummy) else "color:#71624a;")

    def list_ports(self):
        from utilities.ports_finder import find_com_ports
        try:
            names = find_com_ports()
        except OSError as exc:
            self.editor.error.setText(f"枚举串口失败 · {exc}")
            return
        ports = [entry.split()[0] for entry in names if entry.strip()]
        for box in self.ports.values():
            selected = box.currentText()
            line = box.lineEdit()
            blocked = line.blockSignals(True)
            box.clear()
            box.addItems(ports)
            box.setCurrentIndex(-1)
            box.setEditText(selected)
            line.blockSignals(blocked)
        self.editor.error.setText("系统串口　" + "、".join(ports) if ports else "没有发现系统串口")

    def load_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "载入档案副本", "", "机台档案 (*.json)")
        if not path:
            return
        try:
            source = load(Path(path))
            validated_steps(source)
            self._edit(source, Path(path).name)
        except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
            self.editor.error.setText(f"档案未载入 · {exc}")
            return
        self.refresh()
        self.editor.error.setText("已载入档案副本，当前连接保持原配置。")

    def verify(self):
        try:
            profile = self.editor.values()
        except ValueError as exc:
            self.editor.error.setText(str(exc))
            return
        self.purpose.setText("已核验副本")
        if (not self.station.locked and profile == self.station.profile and self.station.bench
                and self.station.bench.ready):
            self.editor.error.setText("档案核验通过，与当前机台一致。")
        else:
            self.editor.error.setText("档案核验通过。请另存后重新启动，在设备管理器载入。")

    def save_profile(self):
        self.editor.export()

    def switch(self):
        self.editor.error.setText("请先确认设备已停止，重新启动 MMC 后在设备管理器切换机台。")
