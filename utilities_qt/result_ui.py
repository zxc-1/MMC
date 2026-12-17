"""On-screen review and spreadsheet publication without a browser or Office."""
from pathlib import Path
from PyQt5.QtWidgets import QDialog,QVBoxLayout,QComboBox,QFileDialog,QPlainTextEdit,QSpinBox
from PyQt5.QtCore import Qt
from measurement.method import require,load
from utilities_qt.widgets import label,bar,table,fill,open_file
from utilities_qt.plot import MplCanvas
from measurement.reporting import results
from measurement.calibration_trace import csv_line
from measurement.quality import boundary_checks
from measurement.manual_log import read_scan,reference
from measurement.scan_output import coordinates
from utilities.scan_files import publish_csv


def display(v):
    return '—' if v is None else f'{v:.6g}'


class PlotReview(QDialog):
    """Temporarily move the main canvas and its toolbar into a modal review."""
    def __init__(self, host):
        super().__init__(host)
        from utilities_qt import theme
        from utilities_qt.typography import font_rule
        self.display = host.view.display
        self.plot: MplCanvas = self.display.canvas
        self._apply_theme = lambda: self.setStyleSheet(font_rule() + theme.qss_dialog())
        self._apply_theme()
        theme.bind(self, self._apply_theme)

    def exec(self):
        panel = self.display
        panel.borrow("dialog", self.layout(), self.tools, index=self.plot_index)
        try:
            self.redraw()
            return super().exec()
        finally:
            from utilities_qt import theme
            theme.unsubscribe(self._apply_theme)
            panel.release("dialog")
            self.deleteLater()


class ResultDialog(PlotReview):
    def __init__(self, host, run, series, publish):
        super().__init__(host)
        self.host,self.run,self.series,self.publish=host,run,series,publish
        self.comparison=None
        self.data=results(run,series)
        self.setWindowTitle("MMC   /   结果复核")
        self.resize(1060,715)
        box=QVBoxLayout(self)
        button=host.button
        self.pick=QComboBox()
        for angle,rep in sorted(set((v[0],v[1]) for v in self.data)):
            self.pick.addItem(f"{angle:g}°   ·   第 {rep} 轮",(angle,rep))
        origin="模拟" if run['mode']=='SIM' else ("旧数据" if run.get('source')=='file' else "仪器")
        box.addLayout(bar(label(f"{run['sample']}    /    {run['recipe']['name']}","heading"),
                          label(origin,"signal"),None,self.pick,button("对比 UV",self.load_uv)))
        self.summary=label("","hint")
        box.addWidget(self.summary)
        self.plot_index = box.count()
        self.metric = QComboBox()
        self.metric.addItems(["平均反射率 AVE", "S 偏振", "P 偏振", "叠加 AVE / S / P"])
        self.metric.currentIndexChanged.connect(self.refresh)
        self.page=QSpinBox()
        self.page.setPrefix('页 ')
        self.page.setMinimum(1)
        self.page.valueChanged.connect(self.fill_page)
        self.tools=bar(None,self.metric,self.page)
        box.addLayout(self.tools)
        self.rows=table(['角度 °','轮次','波段','波长 nm','S %','P %','AVE %'],3)
        box.addWidget(self.rows,4)
        self.location=label("","hint")
        self.location.setWordWrap(True)
        self.folder=button("查看文件",lambda:open_file(self.saved.parent))
        self.folder.hide()
        self.export_button = button("导出 Excel", self.save, "primary")
        self.exporting = False
        box.addLayout(bar(self.location,None,self.folder,self.export_button,
                          button("关闭",self.accept)))
        self.pick.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def redraw(self):
        self.refresh()

    def load_uv(self):
        from measurement.uv_compare import compare_csv
        path,_=QFileDialog.getOpenFileName(self,"选择 UV 光谱","","光谱文件 (*.csv)")
        if path:
            self.comparison=compare_csv(self.run,self.series,Path(path))
            # Loading UV compares the currently chosen polarization only.
            if self.metric.currentIndex() == 3:
                self.metric.setCurrentIndex(0)
            self.rows.setColumnCount(11)
            self.rows.setHorizontalHeaderLabels(['角度 °','轮次','波段','波长 nm','S %','P %','AVE %',
                                                 'UV S','UV P','UV AVE','差值 / 百分点'])
            self.location.setText(Path(path).name)
            self.folder.hide()
            self.refresh()

    def refresh(self):
        key=self.pick.currentData()
        data=self.comparison or self.data
        self.visible_rows=[r for r in data if tuple(r[:2])==key]
        traces=[]
        metrics = [(6,'AVE'), (4,'S'), (5,'P')]
        choice = self.metric.currentIndex()
        selected = metrics if choice == 3 else [metrics[choice]]
        if self.comparison and choice != 3:
            idx, title = selected[0]
            if any(row[idx+3] is not None for row in self.visible_rows):
                selected.append((idx+3, "UV " + title))
        for idx, title in selected:
            x,y=[],[]
            last=None
            for row in self.visible_rows:
                if last is not None and row[2]!=last:
                    x.append(float('nan'))
                    y.append(float('nan'))
                x.append(row[3])
                y.append(row[idx] if row[idx] is not None else float('nan'))
                last=row[2]
            traces.append((x,y,title,("result",idx)))
        if self.display.reviewing:
            self.plot.xlabel = "Wavelength (nm)"
            self.plot.ylabel = "Reflectance (%)"
            self.plot.update_plots(traces)
        valid=sum(r[6] is not None for r in self.visible_rows)
        summary=f"有效 AVE   {valid} / {len(self.visible_rows)} 点     ·     共用边界按波段保留"
        if self.comparison:
            summary+=f"     ·     UV 对齐 {sum(r[10] is not None for r in self.visible_rows)} 点     ·     差值为 VUV − UV"
        checks = list(boundary_checks(self.visible_rows))
        if any(review for _, review, _ in checks):
            summary += "   ·   交界需复核"
        self.summary.setToolTip("\n".join(line for _, _, line in checks))
        self.summary.setText(summary)
        self.page.setMaximum(max(1,(len(self.visible_rows)+999)//1000))
        self.page.setVisible(self.page.maximum()>1)
        self.page.setValue(1)
        self.fill_page()

    def fill_page(self):
        start=(self.page.value()-1)*1000
        fill(self.rows, [[display(a),rep,band+1,*map(display,values)]
                         for a,rep,band,*values in self.visible_rows[start:start+1000]])

    def save(self):
        self.publish(False, comparison=self.comparison, finished=self.export_done)
        self.export_button.setEnabled(False)
        self.folder.hide()
        self.exporting = True
        self.location.setText("正在导出 Excel…")

    def done(self, result):
        if not self.exporting:
            super().done(result)

    def export_done(self, job):
        self.export_button.setEnabled(True)
        self.exporting = False
        if job.error:
            self.location.setText("未能导出，请检查后重试")
            return
        self.saved = job.saved
        self.folder.show()
        self.location.setText(f"已保存   {self.saved}")


class ScanDialog(PlotReview):
    def __init__(self,host,path):
        super().__init__(host)
        self.path=path
        self.record=load(path)
        self.setWindowTitle("手动采集   /   "+path.parent.name)
        self.resize(910,590)
        b=QVBoxLayout(self)
        self.curves,self.reference,self.op=QComboBox(),QComboBox(),QComboBox()
        self.reference.addItem('无参考',None)
        self.op.addItems(['/','*','+','-'])
        for i,scan in enumerate(self.record['scans']):
            name=f"{i+1}   {scan['axis']}   ·   {scan['total']} 点"
            self.curves.addItem(name,i)
            self.reference.addItem(name,i)
        self.other=host.button('选择参考记录',self.load_reference)
        self.external=None
        b.addLayout(bar(label('当前曲线'),self.curves,self.op,self.reference,self.other,None,
                         host.button("计算",self.show_curve,'primary')))
        self.plot_index = b.count()
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(116)
        self.log.setPlainText(self.record['started']+"   "+self.record['mode']+"   "+self.record.get('message','')+
            "\n"+'\n'.join(map(str,self.record['commands']+self.record['events'])))
        b.addWidget(self.log)
        self.output=[]
        self.tools=bar(None,host.button('导出当前曲线',self.export),host.button('关闭',self.accept))
        b.addLayout(self.tools)
        self.curves.currentIndexChanged.connect(lambda:host.guard(self.show_curve))
    def redraw(self):
        if self.curves.count():
            self.show_curve()
        else:
            self.plot.pts = []

    def load_reference(self):
        path,_=QFileDialog.getOpenFileName(self,'选择手动扫描记录',str(self.path.parent.parent),'扫描记录 (manual.json)')
        if not path:
            return
        self.external=Path(path)
        self.reference.clear()
        self.reference.addItem('无参考',None)
        for i,scan in enumerate(load(self.external)['scans']):
            self.reference.addItem(f"参考 {i+1} · {scan['axis']}",i)
        self.reference.setCurrentIndex(1)

    def show_curve(self):
        i=self.curves.currentData()
        require(i is not None,"记录中没有完整扫描")
        scan,pts=read_scan(self.path,i)
        idx=self.reference.currentData()
        if idx is not None:
            src=self.external or self.path
            require(load(src)['mode']==self.record['mode'],"模拟曲线和实测曲线不可混用")
            base,points=read_scan(src,idx)
            require(base['axis']==scan['axis'] and base.get('fixed')==scan.get('fixed'),"参考轴不一致")
            if scan.get('fixed'):
                require(base['positions']==scan['positions'],"参考曲线定点位置不一致")
            pts=reference(pts,points,self.op.currentText())
        self.plot.xlabel = "Sample index" if scan.get("fixed") else (
            "Wavelength (nm)" if scan["axis"] == "wave" else "Angle (deg)")
        self.plot.ylabel = "Signal (pA)" if idx is None else "Result"
        self.plot.pts=self.output=pts

    def export(self):
        self.show_curve()
        dest,_=QFileDialog.getSaveFileName(self,"导出当前曲线",str(self.path.parent/'curve.csv'),"CSV (*.csv)")
        if dest:
            header = f"# MMC {self.record['mode']} {self.record['id']}\n"
            scan = self.record["scans"][self.curves.currentData()]
            unit = coordinates(scan["axis"], scan.get("fixed", False))["x_unit"]
            label = "Signal (pA)" if self.reference.currentData() is None else "Result"
            header += f"# {scan['axis']} ({unit}),{label}\n"
            publish_csv(Path(dest), header + csv_line(self.record.get("wavelength_calibration")), self.output)
