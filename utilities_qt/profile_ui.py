"""Edit an independent calibration record. No hardware calls."""
from itertools import permutations
import json
import math
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog,QVBoxLayout,QGridLayout,QTabWidget,QLineEdit,QCheckBox,
    QComboBox,QTableWidget,QTableWidgetItem,QHeaderView,QPushButton,QFileDialog,QMessageBox)
from utilities_qt.widgets import label,bar,panel
from measurement.method import load,require
from measurement.station_devices import validated_steps,AXES,CHECKS
from utilities_qt.editor import Rows

NAMES=('单色仪','样品轴','探测器轴')
PARAMS=('axis','initial','steps','offset','minimum','maximum','velocity','backlash','max_move','timeout')
TITLES=('物理索引','参考起点','步数 / 单位','原点偏移','下限','上限','速度','回程补偿步数','单段最大位移','超时 s')
LABELS=('端口与接线','参考起点','波长校准','轴向与偏移','动作路径','回程与漂移','停止响应','稳定与时限','仪表与单位')


def field(value):
    return '' if value is None else str(value)


def numeric(value,title,integer=False):
    try:
        result=int(value) if integer else float(value)
        require(math.isfinite(result),f"{title} 需要有限数")
        return result
    except (ValueError,OverflowError) as exc:
        raise ValueError(f"请核对 {title}") from exc


class ProfileDialog(QDialog):
    def __init__(self,parent,profile):
        super().__init__(parent)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        p=profile or load(Path(__file__).resolve().parents[1]/'measurement'/'example-machine.json')
        self.setWindowTitle("MMC  ·  机台与校准档案")
        self.resize(900,640)
        self._apply_theme = lambda: self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._apply_theme()
        theme.subscribe(self._apply_theme)
        self.destroyed.connect(lambda: theme.unsubscribe(self._apply_theme))
        box=QVBoxLayout(self)
        self.tabs=QTabWidget()
        box.addWidget(self.tabs)
        page,b=panel()
        self.tabs.addTab(page,"设备与端口")
        g=QGridLayout()
        b.addLayout(g)
        self.fields={}
        for i,(key,title) in enumerate([('machine','机台编号'),('calibration_id','校准编号'),
                ('verified_by','核验人'),('valid_until','有效至  YYYY-MM-DD'),
                ('main','MP 789A-4  端口'),('rotation','MP 792  端口'),
                ('meter','KI 6485  端口'),('meter_serial','仪表序列号'),('sign','电流方向  1 或 -1')]):
            entry=QLineEdit(field(p['ports'].get(key,p.get(key))))
            self.fields[key]=entry
            g.addWidget(label(title),i//2,(i%2)*2)
            g.addWidget(entry,i//2,(i%2)*2+1)
        self.port_list=label("只列出系统登记的端口，不自动绑定。","hint")
        self.port_list.setWordWrap(True)
        ports=QPushButton("查看系统串口")
        ports.clicked.connect(self.list_ports)
        b.addLayout(bar(ports,self.port_list,None))
        self.order=QComboBox()
        self.order.addItem("请选择已确认的定位顺序",None)
        for keys in permutations(AXES):
            self.order.addItem(' → '.join(NAMES[AXES.index(k)] for k in keys),list(keys))
            if list(keys)==p["order"]:
                self.order.setCurrentIndex(self.order.count()-1)
        g.addWidget(label('定位顺序'),5,0)
        g.addWidget(self.order,5,1,1,3)
        self.parallel=QCheckBox("启用三轴并行定位（已核验 MP 792 可同时运动、逐轴停止及交叉路径）")
        self.parallel.setChecked(p.get("parallel_axes") is True)
        b.addWidget(self.parallel)
        self.parallel.toggled.connect(self.invalidate)
        b.addWidget(label("位置来源为人工确认的开环参考点。请按现场校准凭证填写。","warning"))
        b.addStretch()
        page,b=panel()
        self.tabs.addTab(page,'轴与限位')
        b.addWidget(label("单色仪使用 nm，样品与探测器使用度。旋转轴索引为 0 至 3。","hint"))
        self.axis=QTableWidget(len(PARAMS),3)
        self.axis.setHorizontalHeaderLabels(NAMES)
        self.axis.setVerticalHeaderLabels(TITLES)
        self.axis.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.axis.verticalHeader().setDefaultSectionSize(34)
        for j,name in enumerate(AXES):
            for i,key in enumerate(PARAMS):
                v=p['initial'][name] if key=='initial' else p['axes'][name][key]
                item=QTableWidgetItem(field(v))
                if i==j==0:
                    item.setText('独立主轴')
                    item.setFlags(Qt.ItemIsEnabled)
                self.axis.setItem(i,j,item)
        b.addWidget(self.axis)
        page,b=panel()
        self.tabs.addTab(page,'光路位置表')
        values=[[field(d['angle'])]+[field(x) for role in 'ZFB' for x in d[role]] for d in p['positions']]
        self.positions=Rows("各角度的实际目标  °",['角度','入射 样品','入射 探测器','反射 样品',
                                          '反射 探测器','背景 样品','背景 探测器'],values)
        b.addWidget(self.positions)
        b.addWidget(label("光路必须逐项验证，不能直接由测试角度推算。","hint"))
        page,b=panel()
        self.tabs.addTab(page,'核验记录')
        self.checks={}
        b.addWidget(label("请按机台负责人的现场验收记录逐项核对。","warning"))
        for k,title in zip(CHECKS,LABELS):
            w=QCheckBox(title)
            w.setChecked(p['checks'][k] is True)
            b.addWidget(w)
            self.checks[k]=w
        self.enabled=QCheckBox("已获准使用此档案进行现场验收")
        self.enabled.setChecked(p['enabled'] is True)
        b.addWidget(self.enabled)
        b.addStretch()
        self.error=label("创建副本不会修改原文件，也不会连接设备。","hint")
        self.error.setWordWrap(True)
        export=QPushButton("另存档案")
        export.clicked.connect(self.export)
        apply=QPushButton("核验并载入")
        apply.setObjectName("primary")
        apply.clicked.connect(self.apply)
        cancel=QPushButton("取消")
        cancel.clicked.connect(self.reject)
        box.addLayout(bar(self.error,None,cancel,export,apply))
        if profile:
            for entry in self.fields.values():
                entry.textChanged.connect(self.invalidate)
            self.order.currentIndexChanged.connect(self.invalidate)
            self.axis.itemChanged.connect(self.invalidate)
            self.positions.table.itemChanged.connect(self.invalidate)
            self.positions.table.model().rowsRemoved.connect(self.invalidate)

    def list_ports(self):
        from utilities.ports_finder import find_com_ports
        try:
            self.port_list.setText("\n".join(find_com_ports()) or "没有发现系统串口")
        except OSError as exc:
            self.port_list.setText(f"枚举串口失败 · {exc}")

    def invalidate(self,*args):
        for c in self.checks.values():
            c.setChecked(False)
        self.enabled.setChecked(False)
        self.error.setText("参数已改变，请重新核验。")

    def values(self):
        p={k:v.text().strip() for k,v in self.fields.items()}
        p['ports']={k:p.pop(k).upper() for k in ('main','rotation','meter')}
        p['sign']=numeric(p['sign'],'电流方向',True)
        p.update(order=self.order.currentData(),enabled=self.enabled.isChecked(),
                 position_source="verified_open_loop",initial={},axes={},positions=[],
                 checks={key:c.isChecked() for key,c in self.checks.items()})
        if self.parallel.isChecked():
            p["parallel_axes"]=True
        for j,name in enumerate(AXES):
            axis=p['axes'][name]={}
            for i,key in enumerate(PARAMS):
                if i==j==0:
                    axis['axis']=None
                    continue
                value=numeric(self.axis.item(i,j).text(),NAMES[j]+' · '+TITLES[i],
                              key in ('axis','velocity','backlash'))
                if key=='initial':
                    p['initial'][name]=value
                else:
                    axis[key]=value
        for row in self.positions.values():
            a,*v=[numeric(x,'光路位置表') for x in row]
            require(0<=a<=90 and not any(d['angle']==a for d in p['positions']),"测试角度无效或重复")
            for k,x in enumerate(v):
                limits=p['axes']['detector' if k%2 else 'sample']
                require(limits['minimum']<=x<=limits['maximum'],"光路目标超出对应轴限位")
            p['positions'].append(dict(angle=a,Z=v[:2],F=v[2:4],B=v[4:]))
        require(p['positions'],"缺少光路位置")
        validated_steps(p)
        return p

    def apply(self):
        try:
            self.profile=self.values()
            self.accept()
        except ValueError as exc:
            self.error.setText(str(exc))

    def export(self):
        try:
            p=self.values()
            path,_=QFileDialog.getSaveFileName(self,"保存新档案","machine.json","机台档案 (*.json)")
            if path:
                with Path(path).open('x',encoding='utf-8') as f:
                    json.dump(p,f,ensure_ascii=False,allow_nan=False,indent=2)
                self.error.setText("已另存独立档案")
        except (OSError,ValueError) as exc:
            self.error.setText(str(exc))
