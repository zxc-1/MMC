"""Station details and an offline calibration editor in MMC's main window."""
from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt
from utilities_qt.appearance import action_icon
from PyQt5.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

from measurement.method import load
from measurement.station_devices import validated_steps
from utilities_qt.profile_ui import ProfileDialog
from utilities_qt.widgets import bar, label, set_pill

DEVICES = (
    ("main", "单色仪控制器", "MP 789A-4", "主轴"),
    ("rotation", "旋转控制器", "MP 792", "样品轴、探测器轴"),
    ("meter", "皮安计", "KI 6485", "探测器 1"),
)


def _instrument(key):
    from utilities_qt.appearance import glyph
    from utilities_qt import theme
    p = theme.palette()
    shape = {"main": "wave", "rotation": "config", "meter": "pulse"}.get(key, "ports")
    box = QFrame()
    box.setObjectName("instBadge")
    box.setFixedSize(42, 42)
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    icon = QLabel()
    icon.setAlignment(Qt.AlignCenter)
    icon.setPixmap(glyph(shape, p["accent"]).pixmap(20, 20))
    lay.addWidget(icon)
    box._icon = icon
    box._shape = shape
    return box


def _button(text, slot, kind=""):
    button = QPushButton(text)
    button.setObjectName(kind)
    button.setCursor(Qt.PointingHandCursor)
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
        from utilities_qt import theme
        self._inst_badges = []
        def _apply_device_theme():
            from utilities_qt.appearance import glyph
            from utilities_qt.workbench import retint_icon
            p = theme.palette()
            self.setStyleSheet(theme.qss_device())
            for badge in self._inst_badges:
                badge._icon.setPixmap(glyph(badge._shape, p["accent"]).pixmap(20, 20))
            for icon_w, col in (
                (getattr(self, "_monitor_icon", None), p["accent"]),
                (getattr(self, "_shield_icon", None), p["icon"]),
                (getattr(self, "_info_icon", None), p["icon"]),
            ):
                if icon_w is not None:
                    retint_icon(icon_w, col)
            for icon_w in getattr(self, "ready_icons", {}).values():
                retint_icon(icon_w, p["ok"])
            for icon_w in getattr(self, "disconnected", {}).values():
                retint_icon(icon_w, p["text3"])
            if hasattr(self, "save_button"):
                action_icon(self.save_button, "save", p["icon"])
                action_icon(self.apply_button, "verify", "#ffffff")
                action_icon(self.system_ports, "ports", p["icon"])
                action_icon(self.load_button, "folder", p["accent"])
            if hasattr(self, "switch_button"):
                action_icon(self.switch_button, "switch", p["icon"])
            if self.ports:
                self.refresh()
        self._apply_theme = _apply_device_theme
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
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
        title.setStyleSheet("font-size:19px; font-weight:600;")
        self.system_ports = _button("查看系统串口", self.list_ports)
        self.badge.setFixedHeight(22)
        header = bar(title, self.badge, None, self.system_ports)
        header.setContentsMargins(24, 19, 24, 19)
        self.body.addLayout(header)
        self.footer = _frame("deviceFooter")
        self.footer_row = QHBoxLayout(self.footer)
        self.footer_row.setContentsMargins(24, 20, 24, 20)
        self.save_button = _button("另存档案", self.save_profile)
        self.apply_button = _button("核验并载入", self.verify, "primary")
        p = theme.palette()
        action_icon(self.save_button, "save", p["icon"])
        action_icon(self.apply_button, "verify", "#ffffff")
        action_icon(self.system_ports, "ports", p["icon"])
        self.system_ports.setMinimumWidth(140)
        action_icon(self.load_button, "folder", p["accent"])
        self.footer_row.setSpacing(12)
        self.save_button.setMinimumWidth(112)
        self.apply_button.setMinimumWidth(126)
        from utilities_qt.workbench import icon_label
        self._shield_icon = icon_label("shield", p["icon"], 18)
        self.footer_row.addWidget(self._shield_icon)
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
        from utilities_qt.workbench import icon_label
        self.switch_button = _button("切换机台", self.switch)
        action_icon(self.switch_button, "switch")
        self.switch_button.setStyleSheet("min-height:22px;")
        layout.addLayout(bar(label("设备管理", "heading"), None, self.switch_button))
        layout.addSpacing(15)
        from utilities_qt import theme
        p = theme.palette()
        header = _frame("machineRow")
        row = QHBoxLayout(header)
        header.setFixedHeight(56)
        row.setContentsMargins(16, 0, 16, 0)
        self._monitor_icon = icon_label("monitor", p["accent"], 22)
        row.addWidget(self._monitor_icon)
        self.machine = _value()
        self.mode = label("", "deviceBadge")
        self.mode.setFixedHeight(22)
        row.addWidget(self.machine, 1)
        row.addWidget(self.mode)
        layout.addWidget(header)
        self.wave_status = label("待校准", "deviceCaption")
        self.wave_status.setFixedHeight(22)
        self.wave_status.setAlignment(Qt.AlignCenter)
        self.calibrate_button = _button("波长校准", lambda: self.wave.start(), "primary")
        self.ready_icons = {}
        instruments = QVBoxLayout()
        instruments.setSpacing(0)
        layout.addSpacing(4)
        layout.addLayout(instruments)
        for key, title, model, _ in DEVICES:
            item = _frame("deviceRow")
            row = QHBoxLayout(item)
            item.setFixedHeight(86)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(14)
            badge = _instrument(key)
            self._inst_badges.append(badge)
            row.addWidget(badge)
            text = QVBoxLayout()
            text.setSpacing(8)
            text.setAlignment(Qt.AlignVCenter)
            text.addWidget(label(title, "deviceStrong"))
            text.addWidget(label(model, "deviceCaption"))
            row.addLayout(text, 1)
            self.indicators[key] = label()
            ready = self.ready_icons[key] = icon_label("check", p["ok"])
            row.addLayout(bar(ready, self.indicators[key]))
            instruments.addWidget(item)
        layout.addSpacing(10)
        self.load_button = _button("载入档案", self.load_profile, "deviceLink")
        layout.addLayout(bar(label("当前档案", "heading"), None, self.load_button))
        layout.addSpacing(4)
        spec_card = _frame("summaryCard")
        info = QGridLayout(spec_card)
        info.setContentsMargins(14, 12, 14, 12)
        info.setHorizontalSpacing(22)
        info.setVerticalSpacing(10)
        self.filename, self.calibration, self.purpose = _value(), _value(), _value()
        for i, (caption, value) in enumerate((("档案名称", self.filename), ("校准编号", self.calibration),
                                              ("档案用途", self.purpose))):
            info.addWidget(label(caption, "deviceCaption"), i, 0)
            info.addWidget(value, i, 1)
        info.setColumnStretch(1, 1)
        layout.addWidget(spec_card)
        layout.addStretch()
        cal_card = _frame("calCard")
        cal_box = QVBoxLayout(cal_card)
        cal_box.setContentsMargins(14, 11, 14, 11)
        cal_box.setSpacing(8)
        cal_box.addLayout(bar(label("160.8 nm 波长校准", "calTitle"), None, self.wave_status))
        cal_hint = label("放入滤光片 1，切至直通光", "deviceCaption")
        cal_hint.setWordWrap(True)
        cal_row = bar(cal_hint, self.calibrate_button)
        cal_row.setStretch(0, 1)
        cal_box.addLayout(cal_row)
        layout.addWidget(cal_card)
        wrapper.addWidget(self._scroll(summary), 1)
        bottom = _frame("deviceFooter")
        line = QHBoxLayout(bottom)
        line.setContentsMargins(20, 14, 20, 14)
        bottom.setMinimumHeight(56)
        self._info_icon = icon_label("info", p["icon"], 18)
        line.addWidget(self._info_icon)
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
        self.footer_row.insertWidget(1, editor.error, 1)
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
        self.port_form.setSpacing(8 if compact else 18)
        for row in self.port_rows:
            pad = 5 if compact else 12
            row.setContentsMargins(17, pad, 17, pad)

    def _ports_form(self):
        page = QWidget()
        box = QVBoxLayout(page)
        self.port_form = box
        self.port_rows = []
        self.disconnected = {}
        box.addWidget(label("基本信息", "heading"))
        form = QGridLayout()
        form.setHorizontalSpacing(20)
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
                line.setContentsMargins(17, 9, 17, 9)
            else:
                self.port_rows.append(line)
            line.setSpacing(0)
            for col, (control, stretch) in enumerate(zip(fields, (232,207,258,178,101))):
                if col == 3:
                    field = QHBoxLayout()
                    field.setContentsMargins(0,0,42,0)
                    field.addWidget(control)
                    line.addLayout(field, stretch)
                else:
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
            from utilities_qt import theme
            from utilities_qt.workbench import icon_label
            indicator = self.disconnected[key] = icon_label("disconnect", theme.palette()["text3"])
            status = QWidget()
            status_line = bar(indicator, self.hardware[key])
            status_line.setContentsMargins(0,0,0,0)
            status_line.setSpacing(6)
            status_line.setStretch(1,1)
            status.setLayout(status_line)
            add_row((label(title), label(model), label(role), port, status))
        box.addWidget(grid)
        options = QGridLayout()
        options.setHorizontalSpacing(20)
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
            options.setColumnStretch(i, (35, 15, 47)[i])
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
            text = "请核实位置" if locked else status
            self.wave_status.setText(text)
            set_pill(self.wave_status, "warn" if locked or text == "待校准" else ("accent" if dummy else "ok"))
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
            self.disconnected[key].setVisible(status == "未连接")
            indicator = self.indicators[key]
            if locked:
                indicator.setText("待核实")
            elif dummy:
                indicator.setText("模拟就绪")
            else:
                indicator.setText("已连接" if ready else "未绑定")
            from utilities_qt import theme
            p = theme.palette()
            self.ready_icons[key].setVisible(not locked and (ready or dummy))
            indicator.setStyleSheet(f"color:{p['ok']}; font-weight:500;" if not locked and (ready or dummy) else f"color:{p['warn']};")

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
