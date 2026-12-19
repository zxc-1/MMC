"""V4 Station details, independent profile copy editor, and 160.8 nm calibration hub (F01–F13)."""
from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from measurement.method import load
from measurement.station_devices import validated_steps
from utilities_qt.appearance import action_icon, artwork
from utilities_qt.profile_ui import ProfileDialog
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import PrismBanner, bar, dot, label, repolish, set_pill, tint_dot


DEVICES = (
    ("main", "单色仪控制器", "MP 789A-4", "主轴", "instrument-main"),
    ("rotation", "旋转控制器", "MP 792", "样品轴、探测器轴", "instrument-rotation"),
    ("meter", "皮安计", "KI 6485", "探测器 1", "instrument-meter"),
)


def _instrument_art(art_name):
    holder = QLabel()
    pix = artwork(art_name)
    scaled = pix.scaled(108, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    scaled.setDevicePixelRatio(2)
    holder.setPixmap(scaled)
    holder.setFixedSize(56, 36)
    holder.setAlignment(Qt.AlignCenter)
    return holder


def _button(text, slot, kind=""):
    btn = QPushButton(text)
    btn.setObjectName(kind)
    btn.setCursor(Qt.PointingHandCursor)
    btn.clicked.connect(slot)
    return btn


def _frame(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def _rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def _value(align_right=False):
    item = label("", "deviceStrong")
    item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    if align_right:
        item.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return item


class DevicePage(QWidget):
    """Edit an independent profile copy without mutating the live instrument connection."""

    def __init__(self, recipe):
        super().__init__()
        from utilities_qt import theme
        self.recipe = recipe
        self.view = recipe.view
        self.station = recipe.station
        self.editor = None
        self.hardware = {}
        self.ports = {}
        self.indicators = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)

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

        # Right Card Header ("机台与校准档案" + [副本] badge)
        self.right_header = _frame("deviceHeader")
        self.right_header.setFixedHeight(64)
        header = QHBoxLayout(self.right_header)
        header.setContentsMargins(24, 0, 24, 0)
        title = label("机台与校准档案", "heading")
        title.setStyleSheet("font-size:18.5px; font-weight:500;")
        self.badge = label("副本", "deviceBadge")
        self.badge.setFixedHeight(24)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.badge)
        self.body.addWidget(self.right_header)

        self.system_ports = _button("查看系统串口", self.list_ports)
        self.system_ports.setFixedHeight(34)
        self.system_ports.setMinimumWidth(132)

        # Right Card Footer
        self.footer = _frame("deviceFooter")
        self.footer.setFixedHeight(62)
        self.footer_row = QHBoxLayout(self.footer)
        self.footer_row.setContentsMargins(24, 0, 24, 0)
        self.footer_row.setSpacing(10)
        self.ini_button = _button("从 INI 预填", self.prefill_ini)
        self.save_button = _button("另存档案", self.save_profile)
        self.apply_button = _button("核验并载入", self.verify, "primary")
        self.ini_button.setMinimumWidth(132)
        self.save_button.setMinimumWidth(118)
        self.apply_button.setMinimumWidth(138)
        self.footer_row.addWidget(self.ini_button)
        self.footer_row.addWidget(self.save_button)
        self.footer_row.addWidget(self.apply_button)

        from utilities_qt.wavelength import WavelengthPanel
        self.wave = WavelengthPanel(self, recipe)
        self.body.addWidget(self.wave, 1)
        self.body.addWidget(self.footer)

        self._edit(self.station.profile, "当前档案" if self.station.profile else "空白档案")

        def _apply_device_theme():
            p = theme.palette()
            base = "" if self.parent() is not None else (font_rule() + theme.qss_main())
            self.setStyleSheet(base + theme.qss_device())
            action_icon(self.ini_button, "report", p["icon"])
            action_icon(self.save_button, "save", p["icon"])
            action_icon(self.apply_button, "shield_check", "#FFFFFF")
            action_icon(self.system_ports, "route", p["text1"])
            action_icon(self.load_button, "folder", p["accent"])
            action_icon(self.calibrate_button, "target", "#FFFFFF")
            action_icon(self.switch_button, "arrow_left_right", p["text1"])
            if hasattr(self, "conn_prism"):
                self.conn_prism.update()
            if hasattr(self, "wave"):
                self.wave.apply_theme()
            if self.ports:
                self.refresh()

        self._apply_theme = _apply_device_theme
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        self.refresh()

    def _summary(self):
        wrapper = QVBoxLayout(self.sidebar)
        wrapper.setContentsMargins(1, 1, 1, 1)
        wrapper.setSpacing(0)

        # 1. Top Flush PrismBanner (F01.png: 当前连接 / VUV-03 / ● 已连接 | 三轴已启用)
        self.conn_prism = PrismBanner(height=124, rounded_top=12)
        p_col = QVBoxLayout(self.conn_prism)
        p_col.setContentsMargins(22, 16, 22, 14)
        p_col.setSpacing(4)
        cap_conn = label("当前连接")
        cap_conn.setStyleSheet("color:#B8CCF0; font-size:12.5px; font-weight:400;")
        self.machine = label("模拟机台")
        self.machine.setStyleSheet("color:#FFFFFF; font-size:22px; font-weight:500;")
        self.conn_dot = dot("#5CE0BA", 7)
        self.mode = label("离线模拟")
        self.mode.setStyleSheet("color:#5CE0BA; font-size:13px; font-weight:500;")
        div_lbl = label("|")
        div_lbl.setStyleSheet("color:rgba(195,214,245,0.35); font-size:13px;")
        self.axes_mode = label("三轴模拟")
        self.axes_mode.setStyleSheet("color:#C5D6F5; font-size:13px; font-weight:400;")
        st_row = bar(self.conn_dot, self.mode, div_lbl, self.axes_mode, None)
        st_row.setSpacing(7)
        p_col.addWidget(cap_conn)
        p_col.addWidget(self.machine)
        p_col.addSpacing(2)
        p_col.addLayout(st_row)
        p_col.addStretch()
        wrapper.addWidget(self.conn_prism)

        # 2. Sidebar Body (当前档案 + 波长校准 + 切换机台)
        summary = QWidget()
        col = QVBoxLayout(summary)
        col.setContentsMargins(20, 18, 20, 18)
        col.setSpacing(14)

        self.load_button = _button("载入档案", self.load_profile, "deviceLink")
        col.addLayout(bar(label("当前档案", "heading"), None, self.load_button))

        info = QGridLayout()
        info.setContentsMargins(0, 2, 0, 2)
        info.setHorizontalSpacing(12)
        info.setVerticalSpacing(10)
        self.filename = apply_mono(_value(align_right=True))
        self.calibration = apply_mono(_value(align_right=True))
        self.purpose = label("待核验副本")
        self.purpose.setFixedHeight(22)
        set_pill(self.purpose, "accent")
        info.addWidget(label("档案名称", "deviceCaption"), 0, 0)
        info.addWidget(self.filename, 0, 1)
        info.addWidget(label("校准编号", "deviceCaption"), 1, 0)
        info.addWidget(self.calibration, 1, 1)
        info.addWidget(label("档案用途", "deviceCaption"), 2, 0)
        info.addWidget(self.purpose, 2, 1, Qt.AlignRight | Qt.AlignVCenter)
        info.setColumnStretch(1, 1)
        col.addLayout(info)

        col.addWidget(_rule())

        self.wave_status = label("● 待校准")
        self.wave_status.setFixedHeight(23)
        set_pill(self.wave_status, "warn")
        col.addLayout(bar(label("波长校准", "heading"), None, self.wave_status))

        self.peak_readout = label("160.8", "calWaveValue")
        peak_unit = label("nm", "deviceCaption")
        peak_unit.setStyleSheet("font-size:14px; font-weight:400;")
        peak_unit.setContentsMargins(0, 0, 0, 4)
        peak_row = bar(self.peak_readout, peak_unit, None)
        peak_row.setSpacing(6)
        peak_row.setAlignment(peak_unit, Qt.AlignBottom)
        col.addLayout(peak_row)

        cal_hint = label("放入滤光片 1，切至直通光。校准结果仅在本次连接期间有效。", "deviceCaption")
        cal_hint.setWordWrap(True)
        col.addWidget(cal_hint)

        self.calibrate_button = _button("波长校准", lambda: self.wave.start(), "primary")
        self.calibrate_button.setFixedHeight(42)
        col.addWidget(self.calibrate_button)

        col.addStretch()
        col.addWidget(_rule())

        self.note = label("", "deviceCaption")
        self.note.setWordWrap(True)
        col.addWidget(self.note)

        self.switch_button = _button("切换机台", self.switch)
        self.switch_button.setFixedHeight(38)
        col.addWidget(self.switch_button)

        # Keep legacy per-device indicators populated for programmatic status queries
        self._hidden_ind = QWidget(summary)
        self._hidden_ind.hide()
        for key, *_ in DEVICES:
            self.indicators[key] = QLabel(self._hidden_ind)

        wrapper.addWidget(self._scroll(summary), 1)

    @staticmethod
    def _scroll(page):
        scroll = QScrollArea()
        scroll.setObjectName("deviceForm")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _edit(self, profile, source):
        editor = ProfileDialog(self, deepcopy(profile))
        if self.editor is not None:
            try:
                editor.values()
            except (ValueError, TypeError, IndexError, KeyError):
                editor.deleteLater()
                raise
            if self.system_ports.parent() is not None:
                self.system_ports.setParent(self)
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
        self._set_footer_error("现场使用前需完成档案核验", tone="warn")

        if not profile:
            for fld in editor.fields.values():
                fld.textChanged.connect(editor.invalidate)
            editor.order.currentIndexChanged.connect(editor.invalidate)
            editor.axis.itemChanged.connect(editor.invalidate)
            editor.positions.table.itemChanged.connect(editor.invalidate)
            editor.positions.table.model().rowsRemoved.connect(editor.invalidate)

        self.filename.setText(source)
        self.filename.setToolTip(source)
        self.calibration.setText(editor.fields["calibration_id"].text() or "待填写")
        editor.fields["calibration_id"].textChanged.connect(
            lambda txt: self.calibration.setText(txt or "待填写")
        )
        self.purpose.setText("待核验副本" if profile else "离线编辑")
        set_pill(self.purpose, "accent")
        editor.enabled.toggled.connect(self._verification_changed)
        for item in editor.checks.values():
            item.toggled.connect(self._verification_changed)
        for key in self.ports:
            editor.fields[key].textChanged.connect(self.refresh)

    def _set_footer_error(self, text, tone="warn"):
        if self.editor is None:
            return
        self.editor.error.setObjectName("footerStatus")
        self.editor.error.setText(text)
        self.editor.error.setProperty("tone", tone)
        repolish(self.editor.error)

    def _verification_changed(self):
        self.purpose.setText("待核验副本")
        set_pill(self.purpose, "accent")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_ports()

    def _fit_ports(self):
        compact = self.height() < 735
        if hasattr(self, "port_form"):
            self.port_form.setContentsMargins(24, 10 if compact else 18, 24, 10 if compact else 14)
            self.port_form.setSpacing(10 if compact else 15)
        for row in getattr(self, "port_rows", ()):
            pad = 7 if compact else 12
            row.setContentsMargins(16, pad, 16, pad)

    def _ports_form(self):
        page = QWidget()
        box = QVBoxLayout(page)
        self.port_form = box
        self.port_rows = []
        self.ports.clear()
        self.hardware.clear()

        # Top 4-column Metadata Row (机台编号, 校准编号, 核验人, 有效至)
        form = QGridLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(6)
        for i, (key, title, hint) in enumerate((
            ("machine", "机台编号", "待填写"),
            ("calibration_id", "校准编号", "待填写"),
            ("verified_by", "核验人", "待填写"),
            ("valid_until", "有效至", "YYYY-MM-DD"),
        )):
            item = self.editor.fields[key]
            item.setPlaceholderText(hint)
            form.addWidget(label(title, "deviceCaption"), 0, i)
            form.addWidget(item, 1, i)
            form.setColumnStretch(i, 1)
        box.addLayout(form)

        # 串口配置 Section Header with [查看系统串口] on right (F01.png)
        ports_hdr = bar(
            label("串口配置", "heading"),
            None,
            label("仅列出系统登记的串口", "deviceCaption"),
            self.system_ports,
        )
        ports_hdr.setSpacing(10)
        box.addLayout(ports_hdr)

        grid = _frame("portsGrid")
        rows = QVBoxLayout(grid)
        rows.setContentsMargins(1, 1, 1, 1)
        rows.setSpacing(0)

        def add_row(fields, header=False):
            row = _frame("portsHead" if header else "deviceRow")
            line = QHBoxLayout(row)
            if header:
                line.setContentsMargins(16, 9, 16, 9)
            else:
                self.port_rows.append(line)
            line.setSpacing(0)
            for col, (control, stretch) in enumerate(zip(fields, (270, 175, 235, 195, 115))):
                if col == 3 and not header:
                    fld_lay = QHBoxLayout()
                    fld_lay.setContentsMargins(0, 0, 26, 0)
                    fld_lay.addWidget(control)
                    line.addLayout(fld_lay, stretch)
                elif col == 4 and not header:
                    st_lay = QHBoxLayout()
                    st_lay.setContentsMargins(0, 0, 0, 0)
                    st_lay.addWidget(control, 0, Qt.AlignLeft | Qt.AlignVCenter)
                    st_lay.addStretch()
                    line.addLayout(st_lay, stretch)
                else:
                    line.addWidget(control, stretch)
            rows.addWidget(row)

        add_row([label(t_h, "deviceCaption") for t_h in ("设备", "型号", "用途", "端口", "状态")], True)

        for key, title, model, role, art_name in DEVICES:
            dev_cell = QWidget()
            dev_row = QHBoxLayout(dev_cell)
            dev_row.setContentsMargins(0, 0, 8, 0)
            dev_row.setSpacing(12)
            dev_row.addWidget(_instrument_art(art_name))
            dev_row.addWidget(label(title, "deviceStrong"), 1)

            port = QComboBox()
            port.setEditable(True)
            port.setMinimumHeight(38)
            fld = self.editor.fields[key]
            original = fld.text()
            blocked = fld.blockSignals(True)
            port.setLineEdit(fld)
            port.setEditText(original)
            fld.blockSignals(blocked)
            fld.setPlaceholderText("选择串口")
            port.setInsertPolicy(QComboBox.NoInsert)
            self.ports[key] = port

            hw_pill = label("未连接")
            hw_pill.setFixedHeight(23)
            set_pill(hw_pill, "neutral")
            self.hardware[key] = hw_pill

            add_row((dev_cell, label(model), label(role), port, hw_pill))
        box.addWidget(grid)

        # Bottom 3-column Options Row (仪表序列号, 电流方向, 定位顺序) + Parallel Axes Checkbox
        opts = QGridLayout()
        opts.setHorizontalSpacing(16)
        opts.setVerticalSpacing(6)
        serial = self.editor.fields["meter_serial"]
        serial.setPlaceholderText("输入仪表序列号")
        sign = QComboBox()
        sign.addItems(["请选择", "+1", "-1"])
        self.sign_combo = sign
        raw = self.editor.fields["sign"]
        raw.setParent(self.editor)
        raw.hide()
        sign.setCurrentIndex({"1": 1, "-1": 2}.get(raw.text().strip(), 0))
        sign.currentIndexChanged.connect(lambda i: raw.setText(("", "1", "-1")[i]))

        def _sync_sign_combo(txt):
            idx = {"1": 1, "-1": 2}.get(txt.strip(), 0)
            if sign.currentIndex() != idx:
                prev = sign.blockSignals(True)
                sign.setCurrentIndex(idx)
                sign.blockSignals(prev)

        raw.textChanged.connect(_sync_sign_combo)
        for i, (title, item) in enumerate((
            ("仪表序列号", serial),
            ("电流方向", sign),
            ("定位顺序", self.editor.order),
        )):
            opts.addWidget(label(title, "deviceCaption"), 0, i)
            opts.addWidget(item, 1, i)
            opts.setColumnStretch(i, (34, 18, 48)[i])
        box.addLayout(opts)
        box.addWidget(self.editor.parallel)
        self._fit_ports()
        box.addStretch()
        return self._scroll(page)

    def refresh(self):
        """Read cached state only. Never reopen a connection while navigating."""
        active = self.station.profile or {}
        dummy = self.view.simulated
        locked = self.station.locked
        ready = bool(not locked and not dummy and self.station.bench and self.station.bench.ready)

        self.calibrate_button.setEnabled(bool((ready or dummy) and not locked and not self.wave.timer.isActive()))
        if not self.wave.timer.isActive():
            status = "模拟校准" if dummy else ("已校准" if self.station.calibration else "待校准")
            text = "请核实位置" if locked else status
            self.wave_status.setText(f"● {text}" if not text.startswith("●") else text)
            set_pill(self.wave_status, "warn" if locked or status == "待校准" else ("accent" if dummy else "ok"))

        self.machine.setText("模拟机台" if dummy else active.get("machine", "手动控制"))
        self.machine.setToolTip(self.machine.text())

        mode_txt = "请核实位置" if locked else ("离线模拟" if dummy else ("已连接" if ready else "手动模式"))
        self.mode.setText(mode_txt)
        dot_col = "#F6B458" if locked else "#5CE0BA"
        tint_dot(self.conn_dot, dot_col)
        self.mode.setStyleSheet(f"color:{dot_col}; font-size:13px; font-weight:500;")
        self.axes_mode.setText("待重新核验" if locked else ("三轴模拟" if dummy else ("三轴已启用" if ready else "手动直连")))

        self.badge.setText("模拟档案" if dummy else "副本")
        self.note.setText(
            "模拟模式不连接实际串口，退出后可在设备管理器切换机台。"
            if dummy else
            "切换机台需先确认设备静止，退出后重新进入设备管理器。"
        )

        port_diff = False
        for key, *_ in DEVICES:
            status = "未连接"
            if ready:
                status = "已连接" if self.ports[key].currentText() == active["ports"][key] else "端口不同"
            if status == "端口不同":
                port_diff = True
            self.hardware[key].setText(status)
            set_pill(self.hardware[key], "ok" if status == "已连接" else ("warn" if status == "端口不同" else "neutral"))

            indicator = self.indicators[key]
            if locked:
                indicator.setText("待核实")
            elif dummy:
                indicator.setText("模拟就绪")
            else:
                indicator.setText("已连接" if ready else "未绑定")

        if port_diff and self.editor is not None and self.purpose.text() != "已核验副本":
            self._set_footer_error("档案端口与当前连接不同，另存后重启载入。", tone="warn")

    def list_ports(self):
        from utilities.ports_finder import find_com_ports
        try:
            names = find_com_ports()
        except OSError as exc:
            self._set_footer_error(f"枚举串口失败 · {exc}", tone="warn")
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
        self._set_footer_error(
            "系统串口   " + "、".join(ports) if ports else "没有发现系统串口",
            tone="accent" if ports else "warn",
        )

    def load_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "载入档案副本", "", "机台档案 (*.json)")
        if not path:
            return
        try:
            source = load(Path(path))
            validated_steps(source)
            self._edit(source, Path(path).name)
        except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
            self._set_footer_error(f"档案未载入 · {exc}", tone="warn")
            return
        self.refresh()
        self._set_footer_error("已载入档案副本，当前连接保持原配置。", tone="accent")

    def prefill_ini(self):
        path, _ = QFileDialog.getOpenFileName(self, "从原始 INI 预填参考项", "", "配置文件 (*.ini *.csv)")
        if not path:
            return
        try:
            warnings = self.editor.prefill_from_ini(Path(path))
        except (OSError, ValueError, RuntimeError) as exc:
            self._set_footer_error(str(exc), tone="warn")
            return
        self.purpose.setText("待核验副本")
        set_pill(self.purpose, "accent")
        self.refresh()
        if warnings:
            self._set_footer_error("已从 INI 预填 · " + "；".join(warnings), tone="warn")
        else:
            self._set_footer_error("已从 INI 预填参考项，请补齐端口、限位与位置表后现场核验。", tone="accent")

    def verify(self):
        try:
            profile = self.editor.values()
        except ValueError as exc:
            self._set_footer_error(str(exc), tone="warn")
            return
        self.purpose.setText("已核验副本")
        set_pill(self.purpose, "ok")
        if (
            not self.station.locked and profile == self.station.profile
            and self.station.bench and self.station.bench.ready
        ):
            self._set_footer_error("档案核验通过，与当前机台一致。", tone="ok")
        else:
            self._set_footer_error("档案核验通过。请另存后重新启动，在设备管理器载入。", tone="ok")

    def save_profile(self):
        self.editor.export()

    def switch(self):
        self._set_footer_error("请先确认设备已停止，重新启动 MMC 后在设备管理器切换机台。", tone="warn")
