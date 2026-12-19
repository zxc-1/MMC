"""Edit an independent machine & calibration profile (F02–F04, A11–A14). No hardware calls."""
from itertools import permutations
import json
import math
from pathlib import Path
import sys

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtGui import QColor, QFont, QPainter
from PyQt5.QtWidgets import (
    QAbstractButton, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLineEdit, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from measurement.method import load, require
from measurement.station_devices import AXES, CHECKS, validated_steps
from utilities_qt.appearance import glyph
from utilities_qt.editor import Rows
from utilities_qt.typography import apply_mono, font_rule
from utilities_qt.widgets import bar, label, panel, repolish


NAMES = ("单色仪", "样品轴", "探测器轴")
PARAMS = ("axis", "initial", "steps", "offset", "minimum", "maximum", "velocity", "backlash", "max_move", "timeout")
TITLES = ("物理索引", "参考起点", "步数 / 单位", "原点偏移", "下限", "上限", "速度", "回程补偿步数", "单段最大位移", "超时 (s)")
LABELS = ("端口与接线", "参考起点", "波长校准", "轴向与偏移", "动作路径", "回程与漂移", "停止响应", "稳定与时限", "仪表与单位")


def field(value):
    return "" if value is None else str(value)


def numeric(value, title, integer=False):
    try:
        result = int(value) if integer else float(value)
        require(math.isfinite(result), f"{title} 需要有限数")
        return result
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"请核对 {title}") from exc


def _banner(icon_name, text, tone="accent"):
    from utilities_qt import theme
    p = theme.palette()
    card = QFrame()
    card.setObjectName("infoBanner")
    card.setProperty("tone", tone)
    row = QHBoxLayout(card)
    row.setContentsMargins(14, 10, 14, 10)
    row.setSpacing(9)
    col = p["warn"] if tone == "warn" else (p["ok"] if tone == "ok" else p["accent"])
    ic = label()
    ic._glyph_name = icon_name
    ic._glyph_size = 16
    ic.setPixmap(glyph(icon_name, col).pixmap(16, 16))
    ic.setFixedSize(16, 16)
    txt = label(text)
    txt.setWordWrap(True)
    row.addWidget(ic, 0, Qt.AlignVCenter)
    row.addWidget(txt, 1)
    card._icon = ic
    card._text = txt
    return card


class _CornerLabelFilter(QObject):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self._text = text

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Paint:
            from utilities_qt import theme
            pal = theme.palette()
            painter = QPainter(obj)
            painter.fillRect(obj.rect(), QColor(pal["elevated"]))
            painter.setPen(QColor(pal["border"]))
            painter.drawLine(0, obj.height() - 1, obj.width(), obj.height() - 1)
            font = QFont(obj.font())
            font.setPixelSize(12)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(pal["text2"]))
            painter.drawText(obj.rect().adjusted(14, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter, self._text)
            painter.end()
            return True
        return False


def _resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]


class ProfileDialog(QDialog):
    def __init__(self, parent, profile):
        super().__init__(parent)
        from utilities_qt import theme
        p = profile or load(_resource_root() / "measurement" / "example-machine.json")
        self.setWindowTitle("MMC  ·  机台与校准档案")
        self.resize(920, 650)

        def _apply():
            pal = theme.palette()
            self.setStyleSheet(font_rule() + theme.qss_dialog() + theme.qss_device())
            for banner_w, shape, tone in (
                (getattr(self, "_axis_banner", None), "info", "accent"),
                (getattr(self, "_pos_banner", None), "alert", "warn"),
            ):
                if banner_w is not None:
                    c = pal["warn"] if tone == "warn" else pal["accent"]
                    banner_w._icon.setPixmap(glyph(shape, c).pixmap(16, 16))
            self._sync_verify_banner()

        self._apply_theme = _apply
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 18, 22, 18)
        box.setSpacing(14)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        box.addWidget(self.tabs, 1)

        # Tab 0: 设备与端口 (standalone fallback; DevicePage replaces Tab 0 with _ports_form)
        page0, b0 = panel()
        b0.setContentsMargins(24, 18, 24, 16)
        self.tabs.addTab(page0, "设备与端口")
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(10)
        b0.addLayout(g)
        self.fields = {}
        for i, (key, title) in enumerate([
            ("machine", "机台编号"),
            ("calibration_id", "校准编号"),
            ("verified_by", "核验人"),
            ("valid_until", "有效至  YYYY-MM-DD"),
            ("main", "MP 789A-4  端口"),
            ("rotation", "MP 792  端口"),
            ("meter", "KI 6485  端口"),
            ("meter_serial", "仪表序列号"),
            ("sign", "电流方向  1 或 -1"),
        ]):
            entry = QLineEdit(field(p["ports"].get(key, p.get(key))))
            self.fields[key] = entry
            g.addWidget(label(title, "deviceCaption"), i // 2, (i % 2) * 2)
            g.addWidget(entry, i // 2, (i % 2) * 2 + 1)

        self.port_list = label("只列出系统登记的端口，不自动绑定。", "hint")
        self.port_list.setWordWrap(True)
        ports = QPushButton("查看系统串口")
        ports.clicked.connect(self.list_ports)
        b0.addLayout(bar(ports, self.port_list, None))

        self.order = QComboBox()
        self.order.addItem("请选择已确认的定位顺序", None)
        for keys in permutations(AXES):
            self.order.addItem(" → ".join(NAMES[AXES.index(k)] for k in keys), list(keys))
            if list(keys) == p["order"]:
                self.order.setCurrentIndex(self.order.count() - 1)
        g.addWidget(label("定位顺序", "deviceCaption"), 5, 0)
        g.addWidget(self.order, 5, 1, 1, 3)

        self.parallel = QCheckBox("启用三轴并行定位，已现场核验并行运动、逐轴停止及交叉路径")
        self.parallel.setChecked(p.get("parallel_axes") is True)
        b0.addWidget(self.parallel)
        self.parallel.toggled.connect(self.invalidate)
        b0.addWidget(_banner("alert", "位置来源为人工确认的开环参考点。请按现场校准凭证填写。", "warn"))
        b0.addStretch()

        # Tab 1: 轴与限位 (F02.png)
        page1 = QWidget()
        b1 = QVBoxLayout(page1)
        b1.setContentsMargins(24, 18, 24, 16)
        b1.setSpacing(14)
        self.tabs.addTab(page1, "轴与限位")
        self._axis_banner = _banner("info", "单色仪使用 nm，样品轴和探测器轴使用度。旋转轴物理索引为 0 至 3。", "accent")
        b1.addWidget(self._axis_banner)

        self.axis = QTableWidget(len(PARAMS), 3)
        self.axis.setWordWrap(False)
        self.axis.setHorizontalHeaderLabels(NAMES)
        self.axis.setVerticalHeaderLabels(TITLES)
        for col_i, h_title in enumerate(NAMES):
            h_item = QTableWidgetItem(h_title)
            h_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self.axis.setHorizontalHeaderItem(col_i, h_item)
        for row_i, v_title in enumerate(TITLES):
            v_item = QTableWidgetItem(v_title)
            v_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self.axis.setVerticalHeaderItem(row_i, v_item)
        self.axis.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.axis.horizontalHeader().setFixedHeight(36)
        self.axis.verticalHeader().setDefaultSectionSize(39)
        self.axis.verticalHeader().setFixedWidth(138)
        self.axis.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.axis.setMaximumHeight(36 + len(PARAMS) * 39 + 2)
        self.axis.setShowGrid(True)
        corner_btn = self.axis.findChild(QAbstractButton)
        if corner_btn is not None:
            self._corner_filter = _CornerLabelFilter("参数", corner_btn)
            corner_btn.installEventFilter(self._corner_filter)
        for j, name in enumerate(AXES):
            for i, key in enumerate(PARAMS):
                v = p["initial"][name] if key == "initial" else p["axes"][name][key]
                item = QTableWidgetItem(field(v))
                if i == j == 0:
                    item.setText("独立主轴")
                    item.setFlags(Qt.ItemIsEnabled)
                self.axis.setItem(i, j, item)
        b1.addWidget(self.axis, 10)
        b1.addStretch(1)

        # Tab 2: 光路位置表 (F03.png)
        page2 = QWidget()
        b2 = QVBoxLayout(page2)
        b2.setContentsMargins(24, 18, 24, 16)
        b2.setSpacing(14)
        self.tabs.addTab(page2, "光路位置表")
        values = [
            [field(d["angle"])] + [field(x) for role in "ZFB" for x in d[role]]
            for d in p["positions"]
        ]
        self.positions = Rows(
            "各角度的实际目标",
            ["角度", "入射 · 样品", "入射 · 探测器", "反射 · 样品", "反射 · 探测器", "背景 · 样品", "背景 · 探测器"],
            values,
            unit_hint="单位  °",
            dark_heading=True,
        )
        self.positions.table.verticalHeader().hide()
        self.positions.table.verticalHeader().setDefaultSectionSize(42)
        self.positions.table.setShowGrid(False)
        b2.addWidget(self.positions, 1)
        self._pos_banner = _banner("alert", "请逐项核验光路目标。实际位置需以现场验收记录为准，不能直接由测试角度推算。", "warn")
        b2.addWidget(self._pos_banner)

        # Tab 3: 核验记录 (F04.png: 3x3 numbered verification cards + approval checkbox + live status banner)
        page3 = QWidget()
        b3 = QVBoxLayout(page3)
        b3.setContentsMargins(24, 18, 24, 16)
        b3.setSpacing(14)
        self.tabs.addTab(page3, "核验记录")
        b3.addWidget(label("现场验收项目", "heading"))
        b3.addWidget(label("请与机台负责人的验收记录逐项核对。", "hint"))

        cards_grid = QGridLayout()
        cards_grid.setHorizontalSpacing(14)
        cards_grid.setVerticalSpacing(12)
        self.checks = {}
        self.check_cards = []
        for idx_c, (k, title) in enumerate(zip(CHECKS, LABELS)):
            card_f = QFrame()
            card_f.setObjectName("checkCard")
            card_f.setFixedHeight(52)
            c_row = QHBoxLayout(card_f)
            c_row.setContentsMargins(16, 0, 16, 0)
            chk = QCheckBox(title)
            chk.setChecked(p["checks"][k] is True)
            num_lbl = label(f"{idx_c + 1:02d}", "checkIdx")
            apply_mono(num_lbl)
            c_row.addWidget(chk, 1)
            c_row.addWidget(num_lbl, 0)
            r_idx, c_idx = divmod(idx_c, 3)
            cards_grid.addWidget(card_f, r_idx, c_idx)
            cards_grid.setColumnStretch(c_idx, 1)
            self.checks[k] = chk
            self.check_cards.append(card_f)
            chk.toggled.connect(self._sync_verify_banner)
        b3.addLayout(cards_grid)

        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        b3.addWidget(rule)

        self.enabled = QCheckBox("已获准使用此档案进行现场验收")
        self.enabled.setChecked(p["enabled"] is True)
        self.enabled.toggled.connect(self._sync_verify_banner)
        b3.addWidget(self.enabled)

        self._verify_banner = _banner("alert", "", "warn")
        b3.addWidget(self._verify_banner)
        b3.addStretch()

        # Standalone dialog footer
        self.error = label("创建副本不会修改原文件，也不会连接设备。", "hint")
        self.error.setWordWrap(True)
        self.ini_button = QPushButton("从 INI 预填")
        self.ini_button.clicked.connect(self.prefill_ini)
        export = QPushButton("另存档案")
        export.clicked.connect(self.export)
        apply_btn = QPushButton("核验并载入")
        apply_btn.setObjectName("primary")
        apply_btn.clicked.connect(self.apply)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        box.addLayout(bar(self.error, None, cancel, self.ini_button, export, apply_btn))

        if profile:
            for entry in self.fields.values():
                entry.textChanged.connect(self.invalidate)
            self.order.currentIndexChanged.connect(self.invalidate)
            self.axis.itemChanged.connect(self.invalidate)
            self.positions.table.itemChanged.connect(self.invalidate)
            self.positions.table.model().rowsRemoved.connect(self.invalidate)

        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))

    def _sync_verify_banner(self):
        from utilities_qt import theme
        if not hasattr(self, "_verify_banner"):
            return
        pal = theme.palette()
        missing = [title for (_, chk), title in zip(self.checks.items(), LABELS) if not chk.isChecked()]
        approved = self.enabled.isChecked()
        if not missing and approved:
            tone = "ok"
            msg = "全部 9 项现场验收项目及使用授权均已核对完成。"
            shape = "check_circle"
        else:
            tone = "warn"
            if missing:
                names = "、".join(missing[:3]) + (" 等" if len(missing) > 3 else "")
                msg = f"尚有 {len(missing)} 项需要核验。请核对{names}" + ("" if approved else "，并确认授权。")
            else:
                msg = "9 项现场验收项目已核对，请勾选使用授权后载入。"
            shape = "alert"
        if self._verify_banner.property("tone") != tone:
            self._verify_banner.setProperty("tone", tone)
            repolish(self._verify_banner)
        self._verify_banner._text.setText(msg)
        self._verify_banner._icon.setPixmap(glyph(shape, pal["ok"] if tone == "ok" else pal["warn"]).pixmap(16, 16))

    def list_ports(self):
        from utilities.ports_finder import find_com_ports
        try:
            self.port_list.setText("\n".join(find_com_ports()) or "没有发现系统串口")
        except OSError as exc:
            self.port_list.setText(f"枚举串口失败 · {exc}")

    def invalidate(self, *args):
        for c in self.checks.values():
            c.setChecked(False)
        self.enabled.setChecked(False)
        self.error.setText("参数已改变，请重新核验。")
        self.error.setProperty("tone", "warn")
        repolish(self.error)
        self._sync_verify_banner()

    def prefill_from_ini(self, path):
        from measurement.calibration import draft_from_ini
        draft = draft_from_ini(Path(path))
        self.fields["sign"].setText(str(draft["sign"]))
        for col_idx, axis_name in enumerate(AXES):
            for param_key, val in draft["axes"].get(axis_name, {}).items():
                row_idx = PARAMS.index(param_key)
                text = str(int(val)) if param_key == "axis" else f"{val:.12g}"
                self.axis.item(row_idx, col_idx).setText(text)
        self.invalidate()
        warnings = draft["warnings"]
        if warnings:
            self.error.setText("已从 INI 预填 · " + "；".join(warnings))
            self.error.setProperty("tone", "warn")
        else:
            self.error.setText("已从 INI 预填参考项，请补齐其余参数并逐项现场核验。")
            self.error.setProperty("tone", "accent")
        repolish(self.error)
        return warnings

    def prefill_ini(self):
        path, _ = QFileDialog.getOpenFileName(self, "从原始 INI 预填参考项", "", "配置文件 (*.ini *.csv)")
        if not path:
            return
        try:
            self.prefill_from_ini(Path(path))
        except (OSError, ValueError, RuntimeError) as exc:
            self.error.setText(str(exc))
            self.error.setProperty("tone", "warn")
            repolish(self.error)

    def values(self):
        p = {k: v.text().strip() for k, v in self.fields.items()}
        p["ports"] = {k: p.pop(k).upper() for k in ("main", "rotation", "meter")}
        p["sign"] = numeric(p["sign"], "电流方向", True)
        p.update(
            order=self.order.currentData(),
            enabled=self.enabled.isChecked(),
            position_source="verified_open_loop",
            initial={},
            axes={},
            positions=[],
            checks={key: c.isChecked() for key, c in self.checks.items()},
        )
        if self.parallel.isChecked():
            p["parallel_axes"] = True
        for j, name in enumerate(AXES):
            axis = p["axes"][name] = {}
            for i, key in enumerate(PARAMS):
                if i == j == 0:
                    axis["axis"] = None
                    continue
                value = numeric(
                    self.axis.item(i, j).text(),
                    NAMES[j] + " · " + TITLES[i],
                    key in ("axis", "velocity", "backlash"),
                )
                if key == "initial":
                    p["initial"][name] = value
                else:
                    axis[key] = value
        for row in self.positions.values():
            a, *v = [numeric(x, "光路位置表") for x in row]
            require(0 <= a <= 90 and not any(d["angle"] == a for d in p["positions"]), "测试角度无效或重复")
            for k, x in enumerate(v):
                limits = p["axes"]["detector" if k % 2 else "sample"]
                require(limits["minimum"] <= x <= limits["maximum"], "光路目标超出对应轴限位")
            p["positions"].append(dict(angle=a, Z=v[:2], F=v[2:4], B=v[4:]))
        require(p["positions"], "缺少光路位置")
        validated_steps(p)
        return p

    def apply(self):
        try:
            self.profile = self.values()
            self.accept()
        except ValueError as exc:
            self.error.setText(str(exc))
            self.error.setProperty("tone", "warn")
            repolish(self.error)

    def export(self):
        try:
            p = self.values()
            path, _ = QFileDialog.getSaveFileName(self, "保存新档案", "machine.json", "机台档案 (*.json)")
            if path:
                with Path(path).open("x", encoding="utf-8") as f:
                    json.dump(p, f, ensure_ascii=False, allow_nan=False, indent=2)
                self.error.setText("已另存独立档案")
                self.error.setProperty("tone", "ok")
                repolish(self.error)
        except (OSError, ValueError) as exc:
            self.error.setText(str(exc))
            self.error.setProperty("tone", "warn")
            repolish(self.error)
