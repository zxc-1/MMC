"""Run controls embedded in the Designer Device Control area of MMC_Main."""
from pathlib import Path
from copy import deepcopy
from PyQt5.QtCore import QTimer,Qt
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,QGroupBox,QToolButton, QLineEdit, QPushButton,
    QComboBox,QMessageBox,QStackedWidget,QInputDialog,QFileDialog,
    QPlainTextEdit,QDialog,QStyle,QAction)
from measurement.method import Library, plan, template, ROLES, load, require, now
from measurement.workflow import Workflow, progress
from measurement.records import (MODE, SOURCES, STATE, history_entries, open_record, report_files, store_import, load_import)
from utilities_qt.widgets import label, bar, table, panel, fill, ask, open_file
from utilities_qt.result_ui import ResultDialog,ScanDialog
from measurement import reporting
from utilities_qt.report_export import ReportExport
from measurement.quality import summary

class RecipeControls(QGroupBox):
    IDLE_TIMER_MS = 250
    ACTIVE_TIMER_MS = 50

    def __init__(self, view, root, runtime):
        self.preview_valid = False
        super().__init__("Recipe / Run", view.parent)
        self.view = view
        self.station = runtime.station
        self.busy = runtime.manual_busy
        self.lib = Library(root)
        self.exports = ReportExport(self)
        self.workflow = Workflow(self.lib, self.station, runtime.operations, simulated=view.simulated,
                                 heartbeat=runtime.heartbeat, background=True)
        self.result_rows = []
        self.stack = QStackedWidget()
        QVBoxLayout(self).addWidget(self.stack)
        self.setup_measure()
        self.setup_live()
        view.records.tabs.currentChanged.connect(self.sync_record_actions)
        for table_widget in view.records.tables:
            table_widget.itemSelectionChanged.connect(self.sync_record_actions)
        self.setup_library()
        self.setup_history()
        view.layout.addWidget(self, 1)
        self.setObjectName("recipeControls")
        self.setTitle("")
        self.hide()
        view.recipe_action.toggled.connect(self.expand)
        self.manual = QPushButton("手动扫描", checkable=True, checked=True)
        self.manual.setObjectName("manualMode")
        self.manual.clicked.connect(lambda: view.recipe_action.setChecked(False))
        self.manual.clicked.connect(lambda: self.manual.setChecked(not view.recipe_action.isChecked()))
        self.run_mode = QPushButton("配方测量", checkable=True)
        self.run_mode.setObjectName("recipeMode")
        self.run_mode.clicked.connect(lambda: view.recipe_action.setChecked(True))
        self.run_mode.clicked.connect(lambda: self.run_mode.setChecked(view.recipe_action.isChecked()))
        view.modes.insertWidget(0, self.manual)
        view.modes.insertWidget(1, self.run_mode)
        menu = view.menu
        self.library_action = menu.addAction("配方库…", self.library_dialog.exec)
        self.history_action = menu.addAction("历史与报告…", self.open_history)
        self.history_button = self.button("历史与报告", self.open_history)
        view.modes.addWidget(self.history_button)
        self.reset()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_timer)
        self.timer.start(self.IDLE_TIMER_MS)

    def on_timer(self):
        want = self.ACTIVE_TIMER_MS if self.session is not None else self.IDLE_TIMER_MS
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        if self.session is None:
            self.tick()
            return
        self.guard(self.tick)

    def setup_appearance(self):
        self.title.setObjectName("hint")
        self.current.setObjectName("runStep")
        self.notice.setObjectName("runHint")
        self.summary.setObjectName("hint")
        self.desc.setObjectName("hint")
        self.start.setObjectName("primary")
        self.start.setText("开始测量")
        from utilities_qt.appearance import glyph
        self.start.setIcon(glyph("start"))
        self.layout().setContentsMargins(0,2,0,0)
        self.setFlat(True)

    def expand(self, visible):
        tabs = self.view.records.tabs
        self.manual.setChecked(not visible)
        self.run_mode.setChecked(visible)
        self.view.show_manual(not visible)
        self.setVisible(visible)
        if visible:
            self.view.display.set_mode(True)
            tabs.addTab(self.plan_view, "Run")
            tabs.setCurrentWidget(self.plan_view)
            if self.session is None:
                self.preview()
        elif tabs.indexOf(self.plan_view) >= 0:
            tabs.removeTab(tabs.indexOf(self.plan_view))
            tabs.setCurrentIndex(self.view.display.state.table)
            self.view.display.set_mode(False)
        self.sync_record_actions()
        if hasattr(self,"workspace"):
            self.workspace.set_mode()

    def set_mode_enabled(self, enabled):
        self.manual.setEnabled(enabled)
        self.run_mode.setEnabled(enabled)
        self.view.recipe_action.setEnabled(enabled)
        self.history_button.setEnabled(enabled)
        self.library_action.setEnabled(enabled)
        self.history_action.setEnabled(enabled)

    def sync_record_actions(self):
        records = self.view.records
        records.refresh(self.session is not None or self.busy() or records.tabs.currentWidget() is self.plan_view)

    def open_history(self):
        if hasattr(self,"workspace"):
            return self.workspace.show_page(2)
        self.history_filter()
        self.history_dialog.exec()

    def dialog(self, title):
        dlg = QDialog(self.view.parent)
        dlg.resize(980, 520)
        dlg.setWindowTitle(title)
        return dlg, QVBoxLayout(dlg)

    def guard(self,func):
        timer = getattr(self, "timer", None)
        was_active = bool(timer and timer.isActive())
        prev_interval = timer.interval() if was_active else self.IDLE_TIMER_MS
        if was_active:
            timer.stop()
        try:
            func()
        except Exception as exc:
            self.view.message(str(exc))
            QMessageBox.warning(self,"操作未完成",f"{exc}")
            if self.session and self.session.state not in ("review","archived"):
                self.refresh()
        finally:
            if was_active and timer is not None:
                try:
                    timer.start(self.ACTIVE_TIMER_MS if self.session is not None else prev_interval)
                except RuntimeError:
                    pass

    def button(self,text,callback,kind='',icon=None):
        b=QPushButton(text)
        b.setObjectName(kind)
        if icon is not None:
            b.setIcon(self.style().standardIcon(icon))
        b.clicked.connect(lambda:self.guard(callback))
        return b

    def setup_measure(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0,0,0,0)
        self.stack.addWidget(page)
        self.mode = QComboBox()
        self.mode.addItems(MODE)
        self.mode.setCurrentIndex(0 if self.view.simulated else 1)
        self.mode.setEnabled(False)
        self.sample, self.sizebox, self.operator, self.batch, self.machine = [QLineEdit() for _ in range(5)]
        self.sample.setPlaceholderText("输入编号或样品名")
        self.sizebox.setPlaceholderText("例如 2 inch")
        self.operator.setPlaceholderText("填写姓名")
        self.batch.setPlaceholderText("选填")
        self.pick = QComboBox()
        self.pick.setMinimumContentsLength(10)
        self.pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(9)
        for i, (name, field) in enumerate((("样品编号",self.sample), ("样品尺寸",self.sizebox),
                                          ("操作员",self.operator), ("批次",self.batch))):
            row,col=divmod(i,2)
            form.addWidget(label(name),row,2*col)
            form.addWidget(field,row,2*col+1)
            form.setColumnStretch(2*col+1,1)
        form.addWidget(label("测量配方"),2,0)
        form.addWidget(self.pick,2,1,1,2)
        form.addWidget(self.button("管理配方",lambda:self.library_dialog.exec()),2,3)
        box.addLayout(form)
        self.machine.setParent(self)
        self.mode.setParent(self)
        self.machine.hide()
        self.mode.hide()
        self.desc = label()
        self.desc.setWordWrap(True)
        self.summary = label()
        box.addWidget(self.summary)
        self.plan = table(['序号','角度','偏振','波段 (nm)','滤片','光路','点数','光路位置'],3)
        self.plan_view = QStackedWidget()
        empty = label("尚未选择配方")
        empty.setAlignment(Qt.AlignCenter)
        self.plan_view.addWidget(empty)
        self.plan_view.addWidget(self.plan)
        self.plan_view.setMinimumHeight(94)
        self.plan_view.setParent(self)
        self.plan_view.hide()
        self.start = self.button("开始 Run", self.launch, icon=QStyle.SP_MediaPlay)
        self.start.setMinimumWidth(135)
        row = bar(self.desc, self.start)
        row.setStretch(0,1)
        box.addLayout(row)
        self.mode.currentIndexChanged.connect(self.change_mode)
        for field in [self.sample,self.sizebox,self.operator,self.machine]:
            field.textChanged.connect(self.ready)
            field.setMaxLength(60)
        self.pick.currentIndexChanged.connect(self.preview)

    def setup_live(self):
        page = QWidget()
        b = QVBoxLayout(page)
        b.setContentsMargins(0,0,0,0)
        self.stack.addWidget(page)
        self.title = label()
        self.title.setWordWrap(True)
        self.progress = self.view.progress
        b.addWidget(self.title)
        self.steps = table(['序号','角度','偏振','波段 (nm)','滤片','光路','采集点数','状态'],3)
        self.steps.setMinimumHeight(102)
        self.steps.itemSelectionChanged.connect(lambda:self.guard(self.preview_selected))
        self.plan_view.addWidget(self.steps)
        self.current = label()
        self.current.setWordWrap(True)
        self.notice = label()
        self.notice.setWordWrap(True)
        b.addWidget(self.current)
        b.addWidget(self.notice)
        self.plot = self.view.display.canvas
        self.readout = self.view.display.readout
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumHeight(68)
        b.addWidget(self.log)
        from utilities_qt.switch_dialog import SwitchDialog
        self.switch_dialog = SwitchDialog(self)
        self.confirm = self.switch_dialog.confirm
        self.check_switch = self.button("核对切换",self.request_confirmation,"primary")
        self.pause=self.button("暂停",self.pause_run,icon=QStyle.SP_MediaPause)
        self.stop=self.view.stop
        self.show_report=self.button("查看结果与导出",self.show_results,"primary")
        self.save_run=self.button("复核归档",self.approve)
        self.retest=self.button("复测选中项",self.repeat)
        self.change=self.button("选用记录",self.select)
        self.back=self.button("返回测量",self.reset)
        b.addLayout(bar(self.pause,self.back,None,self.check_switch))
        b.addLayout(bar(self.change,self.retest,self.save_run,self.show_report))

    def setup_library(self):
        self.library_dialog,b=self.dialog("配方库")
        b.addLayout(bar(label("配方库","heading"),None,
                         self.button("新建配方",lambda:self.edit(True),"primary"),
                         self.button("复制修订",self.edit),
                         self.button("版本对比",self.compare_versions),
                         self.button("模拟试测",self.trial),
                         self.button("发布",self.publish),self.button("停用",self.retire)))
        self.recipes=table(['名称','版本','状态','适用产品','角度','扫描数','试测记录'])
        self.recipes.doubleClicked.connect(lambda:self.guard(self.edit))
        b.addWidget(self.recipes)
        self.detail=label("","hint")
        self.detail.setWordWrap(True)
        self.recipes.itemSelectionChanged.connect(self.details)
        b.addWidget(self.detail)

    def setup_history(self):
        self.history_dialog,b=self.dialog("历史与报告")
        self.query=QLineEdit()
        self.query.setPlaceholderText("查询样品、批次、日期、配方或 Run 编号")
        self.query.textChanged.connect(self.history_filter)
        b.addLayout(bar(self.query,self.button("导入旧测量",self.import_measurements),
                        self.button("打开数据目录",lambda:open_file(self.lib.root),icon=QStyle.SP_DirOpenIcon)))
        self.history=table(["开始时间","样品","配方","来源","状态","已采集","Run"],1)
        b.addWidget(self.history)
        self.history.doubleClicked.connect(lambda:self.guard(self.reopen))
        b.addLayout(bar(self.button("查看原始文件",lambda:open_file(self.selected_path().parent)),
                        self.button("结果与报告",self.reexport),self.button("导出记录",self.previous_reports),None,
                        self.button("查看与恢复",self.reopen,'primary')))

    @property
    def session(self):
        return self.workflow.session

    def reset(self):
        self.workflow.reset()
        self.view.display.state.run_points = ()
        self.switch_dialog.hide()
        if hasattr(self,"workspace"):
            self.workspace.set_mode()
        self.stack.setCurrentIndex(0)
        self.set_mode_enabled(True)
        if self.view.display.run_mode:
            self.view.status("CHECK POSITION" if self.station.locked else "IDLE")
            self.progress.setValue(0)
            self.view.interlock(False)
            self.view.display.restore()
        self.sample.clear()
        self.batch.clear()
        self.sizebox.clear()
        self.reload()
        if self.isVisible():
            self.sample.setFocus()

    def reload(self):
        rows=[]
        for index, entry in enumerate(self.lib.items):
            r=entry['recipe']
            status={'draft':'草稿','published':'已发布','retired':'已停用'}[entry['status']]
            rows.append([r['name'],r['version'],status,r["product"],
                         ' / '.join(f"{a:g}°" for a in r['angles']),self.lib.plan_size(index) or "请修订",entry.get("tested","")])
        fill(self.recipes,rows)
        self.recipes.selectRow(len(rows)-1)
        self.change_mode()
        self.history_filter()

    def details(self):
        i=self.recipes.currentRow()
        if 0<=i<len(self.lib.items):
            r=self.lib.items[i]['recipe']
            self.detail.setText("   ·   ".join([r["notes"],"波段 "+'  /  '.join(
                f"{x:g}–{y:g} nm · {z:g} nm · {a}" for x,y,z,a in r["bands"]),
                f"软件平均 {r['avg']} 次，仪表平均 {r['instrument_avg']} 次"]))

    def chosen(self):
        i=self.recipes.currentRow()
        require(i>=0,"请选择配方")
        return i

    def edit(self,new=False):
        from utilities_qt.editor import RecipeEditor
        recipe=deepcopy(template() if new else self.lib.items[self.chosen()]['recipe'])
        if new:
            recipe.update(name="",product="",notes="")
        dlg=RecipeEditor(recipe,self)
        if dlg.exec()==QDialog.Accepted:
            self.lib.draft(dlg.value)
            self.reload()

    def revision_text(self):
        from measurement.method import revision_text
        return revision_text(self.lib.items,self.chosen())

    def compare_versions(self):
        QMessageBox.information(self,"与上一版本比较",self.revision_text())

    def publish(self):
        i=self.chosen()
        if ask("请核对试测结果和测试条件。确认发布此版本？"):
            self.lib.publish(i)
            self.reload()

    def retire(self):
        i=self.chosen()
        if ask("确认停用当前版本？历史记录将保留。"):
            self.lib.retire(i)
            self.reload()

    def trial(self):
        i=self.chosen()
        require(self.lib.items[i]["status"]=="draft","只有草稿需要试测")
        require(not self.station.bench,"试测前请先断开仪器")
        self.mode.setCurrentIndex(0)
        self.change_mode()
        self.pick.addItem("试测  /  "+self.lib.items[i]["recipe"]["name"],i)
        self.pick.setCurrentIndex(self.pick.count()-1)
        record = self.lib.items[i]["recipe"].get("record")
        if record:
            self.sample.setText(record["sample"])
            self.sizebox.setText(record["size"])
        self.library_dialog.accept()
        self.view.recipe_action.setChecked(True)

    def change_mode(self):
        m=self.mode.currentIndex()
        self.machine.setReadOnly(True)
        self.machine.setText((self.station.profile or {}).get("machine","") if m else "SIM")
        self.pick.clear()
        self.pick.addItem("请选择配方",None)
        for i,e in enumerate(self.lib.items):
            if (e['status']=='published' and not (m and e.get("demo"))
                    and self.lib.plan_size(i)):
                self.pick.addItem(f"{e['recipe']['name']}    v{e['recipe']['version']}",i)
        self.preview()

    def preview(self):
        self.preview_valid = False
        i=self.pick.currentData()
        rows=[]
        if i is not None:
            try:
                rows = plan(self.lib.items[i]["recipe"])
            except ValueError as exc:
                self.summary.setText(f"请修订配方 · {exc}")
                self.start.setEnabled(False)
                fill(self.plan, [])
                return
        self.plan_view.setCurrentIndex(1 if rows else 0)
        if self.view.display.run_mode and self.session is None:
            text = "等待采集"
            if rows:
                t = rows[0]
                text = f"等待采集\n首条　{t['start']:g}–{t['stop']:g} nm　·　{ROLES[t['role']]}"
            self.view.display.empty_state.setText(text)
        fill(self.plan, [[n+1,f"{r['angle']:g}°",r['pol'],f"{r['start']:g}–{r['stop']:g}",
                          r['filter'],ROLES[r['role']],r['count'],r['placement']] for n,r in enumerate(rows)])
        from measurement.optics import count_checks
        try:
            checks=count_checks(rows, self.station.profile if self.mode.currentIndex()==1 else None)
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            self.summary.setText(f"请核对机台位置表 · {exc}")
            self.start.setEnabled(False)
            return
        self.preview_valid = bool(rows)
        self.summary.setText(f"{sum(r['count'] for r in rows):,} 个点   ·   {checks} 次人工核对" if rows else "")
        self.summary.setWordWrap(True)
        self.ready()

    def ready(self):
        live = self.mode.currentIndex()==1
        available = bool(self.station.bench and self.station.bench.ready)
        if self.busy():
            hint = "原扫描、队列或移动正在进行"
        elif live and self.station.locked:
            hint = "停止后须核实位置并重新连接"
        elif live and available and not self.station.calibration:
            hint = "请先在「设备与校准」完成波长校准。"
        elif live and available:
            hint = self.station.profile['machine']+"   ·   波长已校准"
        elif live:
            hint = "请在设备管理器中载入已验收的机台档案"
        else:
            hint = "模拟采集期间不会连接实机。"
        if self.desc.text() != hint:
            self.desc.setText(hint)
        valid = self.workflow.available(live)
        can_start = bool(valid and self.preview_valid and not self.session and not self.busy()
                         and self.pick.currentData() is not None and
                         all(w.text().strip() for w in (self.sample,self.operator,self.sizebox,self.machine)))
        if self.start.isEnabled() != can_start:
            self.start.setEnabled(can_start)

    def launch(self):
        self.ready()
        require(self.start.isEnabled(),"请先完成样品、配方和设备检查")
        fields = dict(sample=self.sample.text(), batch=self.batch.text(), size=self.sizebox.text(),
                      operator=self.operator.text(), machine=self.machine.text())
        if not self.workflow.launch(self.pick.currentData(), fields, live=self.mode.currentIndex() == 1,
                                    check=self.check_reference):
            return
        self.show_run()
        self.refresh()

    def check_reference(self,run):
        from measurement.manual_control import position_summary
        return ask(f"{run['sample']}    ·    {run['recipe']['name']}    ·    {run['machine']}\n"
                   +position_summary(self.station.bench)+"\n设备已静止、位置与现场一致、运动区域无人？")

    def show_run(self):
        self.history_dialog.accept()
        self.library_action.setEnabled(False)
        self.history_action.setEnabled(False)
        self.view.interlock(True)
        self.sync_record_actions()
        self.set_mode_enabled(False)
        s=self.session
        r=s.run
        self.title.setText(f"{SOURCES[s.source]}   ·   {r['sample']}   /   {r['recipe']['name']}  v{r['recipe']['version']}     ·     "
                           +("试测   ·   " if r['trial'] else "")+r['id'])
        self.result_rows=[]
        fill(self.steps,[[n+1,f"{t['angle']:g}°",t['pol'],f"{t['start']:g}–{t['stop']:g}",
                          t["filter"],ROLES[t['role']],f"0 / {t['count']}","待测"] for n,t in enumerate(r["plan"])])
        # Toggling the mode synchronously restores the plot and reads the plan.
        self.steps.selectRow(r["cursor"])
        self.view.recipe_action.setChecked(True)
        self.stack.setCurrentIndex(1)
        self.plan_view.setCurrentWidget(self.steps)
        self.view.records.tabs.setCurrentWidget(self.plan_view)
        self.draw_run([])
        self.view.display.empty_state.setText("等待采集")
        self.readout.clear()
        if hasattr(self,"workspace"):
            self.workspace.set_mode()

    def tick(self):
        if not self.session and self.isVisible():
            self.ready()
        changed = self.workflow.poll()
        if changed:
            self.refresh()
        elif changed is False:
            self.refresh_curve()

    def restore_curve(self):
        if not self.session:
            return
        if self.session.state in ("review", "archived") and self.steps.currentRow() >= 0:
            self.plot.ylabel = "Signal" if self.session.source == "file" else "Signal (pA)"
            self.preview_selected()
        else:
            self.refresh()

    def draw_run(self, points):
        self.view.display.state.run_points = points
        if not self.view.display.reviewing:
            self.plot.pts = points

    def refresh_curve(self):
        s=self.session
        pts=s.points
        if s.source=='serial' and self.view.refresh_positions:
            self.view.refresh_positions()
        if pts and s.source=='sim':
            self.view.wavelength.setText(f'{pts[-1][0]:.4f}')
        self.plot.ylabel="Signal" if s.source=="file" else "Signal (pA)"
        self.draw_run(pts)
        if s.state=="scanning" and s.row["start"]!=s.row["stop"]:
            self.plot.axes.set_xlim(s.row["start"],s.row["stop"])
        self.readout.hide()
        if pts:
            last=s.run['attempts'][-1]
            line=""
            if last['index']!=s.run['cursor']:
                prev=s.run['plan'][last['index']]
                line=f"上一条  {last['index']+1}   ·   {prev['angle']:g}°   {prev['pol']} 态   {ROLES[prev['role']]}\n"
            self.readout.setText(line+f"波长  {pts[-1][0]:g} nm       信号  {pts[-1][1]:.7g} "
                                 +("（原文件单位）" if s.source=='file' else "pA")
                                 +f"       {len(pts)} 点")
        else:
            self.readout.setText("")
        done, total, _ = progress(s)
        self.progress.setValue(int(self.progress.maximum()*done/total))
        if hasattr(self,"workspace"):
            self.workspace.update_values()

    def refresh(self):
        s=self.session
        r=s.run
        i=r['cursor']
        t=s.row
        state=s.state
        review=state=='review'
        self.current.setText(f"{i+1} / {len(r['plan'])}    {t['angle']:g}°   {t['pol']} 态   {t['start']:g}–{t['stop']:g} nm   {ROLES[t['role']]}")
        text=STATE[state]
        if state=='confirm':
            text="请确认    "+(s.prompt or f"{t['placement']}   {t['filter']}   {t['pol']} 态")
            if s.source=='serial':
                from measurement import station_devices as instruments
                text+="\n"+instruments.target_summary(r["profile"],t)
        elif state=='file':
            text='请核对当前光路、偏振和波段，选择对应的 det CSV'
        elif state=='scanning':
            text='暂停中，本条采集结束后暂停' if s.pausing else f"采集中    ·    本条预计 {t['count']} 点"
        elif state in ('stopping','locked','fault','stopped'):
            text+='    '+r['events'][-1]['message']
        elif state in ('review','archived'):
            self.result_rows=reporting.results(r,s.series())
            text += "    " + summary(self.result_rows, r["recipe"])
        if s.source=='serial' and self.station.bench:
            from measurement.manual_control import position_summary
            text+='\n'+position_summary(self.station.bench)
        self.view.status("Run · " + STATE[state])
        self.plot.toolbar.setEnabled(state not in ('scanning','stopping'))
        self.notice.setText(text)
        self.check_switch.setVisible(state in ('confirm','paused','fault','file'))
        self.check_switch.setText(dict(paused="继续",fault="重新核对",file="选取 CSV").get(state,'核对切换'))
        self.pause.setVisible(state in ('confirm','scanning'))
        self.pause.setEnabled(not s.pausing)
        self.back.setVisible(state in ('stopped','locked','archived','review'))
        self.notice.setProperty('attention',state in ('confirm','fault','locked'))
        self.notice.style().polish(self.notice)
        self.retest.setVisible(review)
        self.retest.setEnabled(review and self.workflow.can_retest(s))
        self.change.setVisible(review)
        self.save_run.setVisible(review)
        self.show_report.setVisible(review or state=='archived')
        self.log.setPlainText('\n'.join(f"{e['time'][11:19]}   {e['step']:02d}    {e['message']}" for e in r['events'][-30:]))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        for n,a in enumerate(r['selected']):
            count=r["plan"][n]["count"]
            if n == r.get("retest_index"):
                self.steps.item(n,6).setText(f"{len(s.points) if state == 'scanning' else 0} / {count}")
                self.steps.item(n,7).setText("复测 · " + STATE[state])
                continue
            self.steps.item(n,6).setText(f"{count if a else 0} / {count}")
            self.steps.item(n,7).setText("已核验" if a else (STATE[state] if i==n else "待测"))
        self.steps.selectRow(i)
        self.refresh_curve()

        self.preview_selected()
        if hasattr(self,"workspace"):
            self.workspace.live()
            self.workspace.status()
        self.switch_dialog.sync()

    def request_confirmation(self):
        if self.session.state == "confirm":
            self.switch_dialog.sync(reopen=True)
        else:
            self.proceed()

    def preview_selected(self):
        s=self.session
        i=self.steps.currentRow()
        if s and s.state in ('review','archived') and i>=0:
            chosen=s.run['selected'][i]
            pts=s.read(chosen)
            t=s.run['plan'][i]
            self.current.setText(f"{i+1} / {len(s.run['plan'])}   {t['angle']:g}°   {t['pol']} 态   {t['start']:g}–{t['stop']:g} nm   {ROLES[t['role']]}")
            self.draw_run(pts)
            self.readout.hide()
            self.readout.setText(f"第 {t['repeat']} 轮   ·   {len(pts)} 点   ·   {chosen['started']}   ·   {chosen['id'][:8]}")

    def proceed(self):
        path, verified = None, False
        if self.session.state == 'file':
            path, _ = QFileDialog.getOpenFileName(self, "选择原 MMC 扫描结果", "", "探测器文件 (*_det-*.csv)")
            if not path:
                return
        elif self.session.state in ('paused', 'fault'):
            verified = ask("已重新核对样品、设备和当前光路？")
            if not verified:
                return
        self.workflow.proceed(path=path, verified=verified, check=self.check_reference)
        self.refresh()

    def pause_run(self):
        self.session.pause()
        self.refresh()

    def stop_run(self):
        self.view.stop_measurement()

    def repeat(self):
        self.exports.check(self.session.folder/"run.json")
        i=self.steps.currentRow()
        require(i>=0,"选择要重新采集的曲线")
        reason,ok=QInputDialog.getText(self,"复测",f"第 {i+1} 条的复测原因")
        if ok:
            self.workflow.retest(i,reason)
            self.refresh()

    def select(self):
        self.exports.check(self.session.folder/"run.json")
        s=self.session
        items = self.workflow.attempts(self.steps.currentRow())
        require(len(items)>1,'此条只有一次有效采集')
        names=[a['started']+'   '+a['id'][:8] for a in items]
        item,ok=QInputDialog.getItem(self,"复测记录","选择采集时间与编号",names,0,False)
        if ok:
            reason,ok=QInputDialog.getText(self,"数据复核","选用原因")
            if ok:
                s.select(items[names.index(item)]['id'],reason)
                self.refresh()

    def approve(self):
        if ask("已复核采集结果并完成归档？归档后不能修改所选曲线。"):
            self.archive()

    def archive(self):
        self.exports.check(self.session.folder/"run.json")
        self.workflow.archive()
        self.reset()

    def show_results(self):
        s=self.session
        require(s and s.state in ('review','archived'),"请先完成测量")
        if hasattr(self,"workspace"):
            return self.workspace.show_page(2)
        ResultDialog(self,s.run,s.series(),self.export).exec()

    def export(self, show=True, session=None, *, comparison=None, finished=None):
        s = session or self.session
        require(s.state in ("archived", "review"), "测量尚未完成")
        if finished:
            return self.exports.start(s.folder/"run.json", s, comparison, finished)
        self.exports.check()
        path = self.workflow.export(s, comparison)
        if show:
            self.view.message(f"已生成 {path}")
        return path

    def import_measurements(self):
        paths,_=QFileDialog.getOpenFileNames(self,"选择同一样品的测量记录","","记录文件 (*.txt)")
        if not paths:
            return
        source=QFileDialog.getExistingDirectory(self,"选择对应的探测器 CSV 目录",str(Path(paths[0]).parent))
        if not source:
            return
        path=store_import(self.lib.root,paths,Path(source))
        self.query.clear()
        self.history_filter()
        self.history.selectRow(self.paths.index(path))
        self.review_import(path)

    def review_import(self,path):
        run,curves=load_import(path)
        def publish(show=False, *, comparison=None, finished):
            self.exports.start(path, None, comparison, finished)
        ResultDialog(self,run,curves,publish).exec()

    def history_filter(self):
        self.entries = list(history_entries(self.lib.root, self.query.text()))
        self.paths = [path for path, _, _ in self.entries]
        fill(self.history, [row for _, row, _ in self.entries])

    def selected_path(self):
        i=self.history.currentRow()
        require(i>=0,"请先选择一条记录")
        return self.paths[i]

    def historical(self):
        return open_record(self.lib,self.selected_path())

    def reopen(self):
        require(not self.busy(), '等待当前扫描或移动结束')
        path=self.selected_path()
        if path.name=='import.json':
            self.review_import(path)
            return
        if path.name=='manual.json':
            ScanDialog(self,path).exec()
            return
        self.workflow.reopen(path)
        self.show_run()
        self.refresh()

    def previous_reports(self):
        path=self.selected_path()
        rows=report_files(path.parent,load(path).get('reports',[]))
        require(rows,"此记录尚无报告")
        names=[f"{i+1}    {at}    {file.name}    {status}" for i,(at,file,status) in enumerate(rows)]
        item,ok=QInputDialog.getItem(self,"导出记录","选择版本并查看保存目录",names,len(rows)-1,False)
        if ok:
            open_file(rows[names.index(item)][1].parent)

    def reexport(self):
        if self.selected_path().name!='run.json':
            self.reopen()
            return
        s=self.historical()
        require(s.state in ('archived','review'),"测量尚未完成")
        def publish(show=False, *, comparison=None, finished):
            self.export(show, s, comparison=comparison, finished=finished)
        ResultDialog(self,s.run,s.series(),publish).exec()
