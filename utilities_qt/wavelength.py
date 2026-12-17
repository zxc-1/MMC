"""Inline station calibration. The existing plot returns to the workspace on leave."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QFrame, QMessageBox, QPushButton, QVBoxLayout

from measurement.tasks import StationTasks
from measurement.wavelength import GRID, REFERENCE
from utilities_qt.widgets import bar, label


class WavelengthPanel(QFrame):
    def __init__(self, page, recipe):
        super().__init__(page)
        self.page, self.recipe = page, recipe
        self.active = False
        self.jobs = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(22,12,22,16)
        self.stage = label("波长校准", "heading")
        self.tools = bar(self.stage, None)
        self.layout_box.addLayout(self.tools)
        self.layout_box.addWidget(label("滤光片 1    ·    直通光    ·    样品台 0°    ·    探测器 180°", "hint"))
        self.chart = QVBoxLayout()
        self.layout_box.addLayout(self.chart,1)
        self.detail = label("", "hint")
        self.detail.setWordWrap(True)
        self.stop = QPushButton("停止校准")
        self.stop.setObjectName("cancelRun")
        self.stop.clicked.connect(self.cancel)
        self.back = QPushButton("返回档案")
        self.back.setObjectName("primary")
        self.back.clicked.connect(self.leave)
        controls = bar(self.detail, self.stop, self.back)
        controls.setStretch(0,1)
        self.layout_box.addLayout(controls)
        self.hide()

    def start(self):
        if self.timer.isActive():
            return
        r = self.recipe
        if r.busy() or r.session:
            self.page.wave_status.setText("请先结束当前任务")
            return
        if not self.active:
            r.view.display.borrow("wavelength",self.chart,self.tools)
            self.active = True
        self.page.editor.tabs.hide()
        self.page.footer.hide()
        self.page.load_button.setEnabled(False)
        self.page.system_ports.setEnabled(False)
        self.show()
        self.stop.show()
        self.stop.setEnabled(True)
        self.back.hide()
        self.page.calibrate_button.setEnabled(False)
        self.page.wave_status.setText("校准中")
        self.stage.setText("波长校准")
        self.detail.setText("158–162 nm    ·    步长 0.2 nm    ·    参考峰 160.8 nm")
        self.canvas = r.view.display.canvas
        self.canvas.xlabel,self.canvas.ylabel = "Wavelength (nm)", "Signal (pA)"
        self.canvas.pts = []
        r.view.display.empty_state.setText("正在准备校准")
        self.canvas.toolbar.setEnabled(False)
        self.points, self.current, self.cancelled = [], 0, False
        flow = r.workflow
        self.jobs = StationTasks(r.station,r.lib.root,heartbeat=flow.heartbeat,operations=flow.operations)
        try:
            self.jobs.calibrate(simulated=r.view.simulated, operator=r.operator.text().strip())
        except Exception as exc:
            self.finish(str(exc))
            return
        self.timer.start(45)

    def cancel(self):
        if not self.jobs.cancel():
            return
        self.cancelled = True
        self.stop.setEnabled(False)
        self.stage.setText("正在停止")

    def receive(self, event):
        sweep, nm, value = event
        if sweep != self.current:
            self.points = []
            self.current = sweep
        self.points.append((nm,value))

    def poll(self):
        previous = self.current,len(self.points)
        done = self.jobs.poll(self.receive)
        if self.points and previous != (self.current,len(self.points)):
            self.canvas.pts = list(self.points)
            self.detail.setText(f"参考峰 160.8 nm　　{len(self.points)} / 21 点")
        if done:
            self.timer.stop()
            error = self.jobs.error
            stopped = self.cancelled or self.recipe.station.cancel.is_set()
            self.finish(str(error) if error else "已停止校准" if stopped else "")

    def finish(self, error):
        self.stop.hide()
        self.back.show()
        self.canvas.toolbar.setEnabled(True)
        if self.recipe.view.refresh_positions:
            self.recipe.view.refresh_positions()
        self.page.refresh()
        self.recipe.ready()
        if error:
            self.stage.setText("校准未通过")
            self.detail.setText(error)
            return
        self.stage.setText("波长校准")
        self.canvas.spectrum.select(GRID.index(REFERENCE))
        self.detail.setText("峰位 160.8 nm　　21 / 21 点")
        QMessageBox.information(self,"MMC","校准完成")

    def leave(self):
        if self.active and not self.timer.isActive():
            self.recipe.view.display.release("wavelength")
            self.active = False
            self.hide()
            self.page.editor.tabs.show()
            self.page.footer.show()
            self.page.load_button.setEnabled(True)
            self.page.system_ports.setEnabled(True)
