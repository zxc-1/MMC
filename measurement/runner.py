"""One persistent scan attempt at a time. UI drives simulated ticks."""
import csv
import hashlib
import math
import os
import uuid
import queue
import re
import threading
from copy import deepcopy
from pathlib import Path
from measurement.watchdog import ControlLost
from measurement.recipe_scan import simulate_scan, simulated
from measurement.method import ROLES, grid, now, require, save


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(row, pts):
    require(len(pts)==row["count"],"点数与配方不符")
    for expected,(x,y) in zip(grid(row),pts):
        require(math.isfinite(y) and abs(expected-x) <= min(.01, row['step']/3),
                f"数据异常或波长不匹配，应为 {expected:g} nm")


class Session:
    def __init__(self, library, record):
        self.lib = library
        self.run = record
        self.folder = library.root/record['id']
        self.points = []
        self.file = None
        self.prompt = ""
        self.before = {}
        self.active = None
        self.pausing = False
        self.source = 'sim' if record['mode']=='SIM' else record['source']
        self.station = None
        self.calibration_id = None
        self.device = None
        self.worker = None
        self.cancel = threading.Event()
        self.inbox = queue.Queue()
        self.heartbeat = self.guard = None
        self.driver_error = None
        self.autonomous = False
        self.pause_requested = threading.Event()

    def _remaining_indices(self):
        if "retest_index" in self.run:
            return [self.run["retest_index"]]
        selected = self.run.get("selected", ())
        remaining = [i for i, item in enumerate(selected) if not item]
        return remaining if remaining else None

    def use_station(self, station, *, heartbeat=None):
        require(self.device is None and self.source == 'serial' and
                self.state in ('ready','fault','paused','confirm','review'), "当前不能接管设备")
        station.claim('run')
        try:
            station.preflight(self.run['profile'], self.run['recipe'], self.run['plan'],
                              indices=self._remaining_indices())
            calibration = station.calibration
            previous = self.run.get("wavelength_calibration")
            if self.run["attempts"]:
                require(previous and previous["correction"] == calibration["correction"],
                        "波长校准已变化，请新建 Run")
            else:
                self.run["wavelength_calibration"] = calibration
            records = self.run.setdefault("calibrations", {})
            if previous and previous.get("id"):
                records.setdefault(previous["id"], previous)
                # Bind both copies in a pre-RC16 run before continuing it.
                for item in self.run["attempts"] + self.run.get("selected", []):
                    if item:
                        item.setdefault("calibration_id", previous["id"])
            self.calibration_id = calibration.get("id")
            if self.calibration_id:
                records[self.calibration_id] = calibration
        except Exception:
            station.release('run')
            raise
        self.station, self.device = station, station.bench
        self.cancel = station.cancel
        self.heartbeat = heartbeat

    def stream(self, row, attempt_id):
        try:
            if not self.cancel.is_set():
                for pt in self.device.scan(row,self.run["recipe"]):
                    self.inbox.put((attempt_id,'point',pt))
            self.inbox.put((attempt_id,'end',None))
        except Exception as exc:
            self.driver_error = exc
            self.inbox.put((attempt_id,'error',exc))

    def _close_guard(self):
        if self.guard:
            self.guard.close()
            self.guard = None

    def disconnect(self):
        require(not self.worker or not self.worker.is_alive(), "采集线程尚未退出")
        self._close_guard()
        if self.station:
            station, self.station = self.station, None
            self.device, self.cancel = None, threading.Event()
            station.release('run')

    def bind(self, path):
        from measurement.legacy_import import csv_header_mode, decode_text
        require(self.state=='file' and self.source=='file','当前未等待文件')
        match=re.fullmatch(r'(\d{14})_det-(\d+)_(\d+)\.csv',path.name,re.I)
        require(match,'请选择原版 MMC 的 det CSV')
        buf=path.read_bytes()
        sha=hashlib.sha256(buf).hexdigest()
        require(not any(a.get('original')==path.name or a.get('source_sha256')==sha
                        for a in self.run['attempts'] if a['state']=='valid'), '本 Run 已使用此文件')
        require(self.run.get('detector',match[2])==match[2], "同一次测量须使用同一探测器")
        pts=[]
        for line in decode_text(buf).splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith('#'):
                csv_header_mode(stripped, "LIVE")
                continue
            if not pts and re.fullmatch(r"lambda_0 \(nm\): [+-]?\d+\.\d+", stripped):
                continue
            x,y=map(float,stripped.split(','))
            pts.append((x,y))
        validate(self.row,pts)
        nominal=grid(self.row)
        deviation=max(abs(x-y) for (x,_),y in zip(pts,nominal))
        pts=[(x,y) for x,(_,y) in zip(nominal,pts)]
        previous_detector = self.run.get('detector')
        try:
            self.begin_file()
            self.run['detector']=match[2]
            origin=self.active['id']+'.source.csv'
            origin_path = self.folder / origin
            with origin_path.open('wb') as raw_out:
                raw_out.write(buf)
                raw_out.flush()
                os.fsync(raw_out.fileno())
            require(digest(origin_path)==sha, "来源文件复读校验失败")
            self.active.update(original=path.name,source_sha256=sha,source_file=origin,
                               max_nm_error=deviation)
            self.points=pts
            for x,y in pts:
                self.file.write(f'{x},{y}\n')
            self.finish()
        except Exception as exc:
            if previous_detector is None:
                self.run.pop('detector', None)
            else:
                self.run['detector'] = previous_detector
            self.abort('fault', str(exc))
            raise

    @property
    def state(self):
        return self.run['state']

    @property
    def row(self):
        return self.run["plan"][self.run["cursor"]]

    def set_state(self, state, message):
        self.run["state"] = state
        event = dict(time=now(), step=self.run["cursor"]+1, state=state,
                     message=message, operator=self.run['operator'])
        if state in ("fault", "stopping", "locked", "stopped", "paused"):
            last = self.run["attempts"][-1] if self.run["attempts"] else {}
            points = self.points if last.get("index") == self.run["cursor"] else []
            remaining = next((i+1 for i, a in enumerate(self.run["selected"]) if not a), None)
            if "retest_index" in self.run:
                remaining = self.run["retest_index"] + 1
            event.update(points=len(points), last_nm=points[-1][0] if points else None,
                         attempt=last.get("id"), calibration_id=self.calibration_id,
                         resume_step=remaining if state in ("fault", "paused") else None,
                         machine=self.run.get("machine"), role=self.row["role"],
                         band=self.row["band"]+1, pol=self.row["pol"])
        self.run["events"].append(event)
        save(self.folder/'run.json',self.run)

    def begin(self):
        require(self.state=='ready', "本次任务已启动")
        self.prepare()

    def prepare(self, retest_reason=None):
        from measurement.optics import detector_only, next_reference
        r = self.row
        profile = self.run.get("profile") if self.source == "serial" else None
        self.automatic_background = self.source != "file" and detector_only(
            self.before, r, profile, self.device)
        if self.automatic_background:
            self.prompt = ""
            self._start_scan()
            return
        self.manual_target = (r.copy() if self.source == "file" else
                              next_reference(self.before, r, profile, self.device))
        r = self.manual_target
        labels = {'pol':'偏振','filter':'滤片','placement':'光路','angle':'测试角度'}
        self.prompt = '    ·    '.join((str(r[k]) if str(r[k]).startswith(label) else f'{label}  {r[k]}') + ('°' if k=='angle' else '')
                                        for k,label in labels.items() if self.before.get(k)!=r[k])
        if self.before.get("role") != r["role"]:
            self.prompt = "    ·    ".join(filter(None, (self.prompt, ROLES[r["role"]])))
        prefix = f"复测 · {retest_reason}    " if retest_reason else ""
        self.set_state("confirm", prefix+"待确认    "+(self.prompt or ROLES[r["role"]]))

    def _has_complete_selection(self):
        selected = self.run.get("selected", ())
        plan = self.run.get("plan", ())
        return bool(selected) and len(selected) == len(plan) and None not in selected

    def _restore_retest_review(self, message):
        index = self.run.pop("retest_index")
        previous = self.state
        count = len(self.run["events"])
        try:
            self.abort("review", message)
        except Exception:
            self.run["retest_index"] = index
            self.run["state"] = previous
            del self.run["events"][count:]
            raise
        self.pausing = False
        self.pause_requested.clear()

    def accept_switch(self):
        require(self.state=='confirm', "当前无需确认")
        require(self.source!='serial' or self.device is not None, "当前设备尚未接入")
        if "retest_index" in self.run and self.source == "serial":
            self._check_retest_station(self.station)
        self.before = self.manual_target
        self.points = []
        self.pausing = False
        self.pause_requested.clear()
        if self.source != "file":
            self._reserve()

    def confirm(self):
        self.accept_switch()
        self._start_scan()

    def _start_scan(self):
        self.points = []
        if self.source=='file':
            self.set_state('file',self.prompt or '光路已确认')
            return
        try:
            if self.source == 'serial' and self.heartbeat:
                self.guard = self.heartbeat.arm(self.cancel)
            self.begin_file()
            if self.source == "sim":
                self._simulation = simulate_scan(self.row, self.cancel)
            if self.source=='serial':
                self.driver_error = None
                if self.guard:
                    self.guard.check()
                self.worker=threading.Thread(target=self.stream,args=(self.row,self.active['id']))
                self.worker.start()
        except Exception as exc:
            self._close_guard()
            if isinstance(exc, ControlLost):
                self.disconnect()
                if "retest_index" in self.run and self._has_complete_selection():
                    self._restore_retest_review(f"{exc} · 复测中断，机台已锁定待核验，已保留原选用结果")
                else:
                    self.abort('locked', str(exc))
            else:
                self.abort('fault',str(exc))
            raise

    def _reserve(self):
        key = uuid.uuid4().hex
        self.active = dict(id=key, index=self.run['cursor'], started=now(),
                           path=key+'.part', state="pending")
        if self.calibration_id:
            self.active["calibration_id"] = self.calibration_id
        self.run['attempts'].append(self.active)
        self.run["state"] = "scanning"

    def begin_file(self):
        self.grid = grid(self.row)
        if not self.active:
            self._reserve()
        self.set_state("scanning", "背景光自动采集 · 保持样品位置" if self.automatic_background
                       else ('已确认    '+self.prompt if self.prompt else '采集开始'))
        self.file=(self.folder/self.active['path']).open('x', encoding='utf8',newline='')
        self.file.write('# '+ self.run['mode']+(' nm,original signal\n' if self.source=='file' else ' nm,pA\n'))

    def tick(self, count):
        if self.state=='stopping':
            if not self.worker or not self.worker.is_alive():
                message = self.run['events'][-1]['message']
                if (self.driver_error and not isinstance(self.driver_error, InterruptedError)
                        and str(self.driver_error) not in message):
                    message += f" · {self.driver_error}"
                self.disconnect()
                if "retest_index" in self.run and self._has_complete_selection():
                    self._restore_retest_review(message + ' · 复测已中止，机台已锁定待核验，已保留原选用结果')
                else:
                    self.set_state('locked', message + ' · 停止未确认，请核查现场设备')
            return
        if self.state!='scanning':
            return
        try:
            self.advance(count)
        except ControlLost as exc:
            self.cancel.set()
            self._close_guard()
            self.abort('stopping', str(exc))
        except InterruptedError:
            if self.autonomous and self.cancel.is_set():
                self.stop()
                return
            if self.source == "serial":
                self.cancel.set()
                self._close_guard()
                self.abort("stopping", "设备操作中断")
            else:
                self.abort("fault", "采集中断")
            raise
        except Exception as exc:
            if self.source=='serial':
                self.cancel.set()
                self._close_guard()
                self.abort('stopping',str(exc))
            else:
                self.abort("fault",str(exc))
            raise

    def advance(self, count):
        if self.source=='serial':
            for _ in range(count):
                if self.guard:
                    self.guard.check()
                try:
                    attempt_id,kind,data=self.inbox.get_nowait()
                except queue.Empty:
                    return
                if attempt_id!=self.active['id']:
                    self.set_state(self.state,"忽略已过期采集事件 · "+str(attempt_id))
                    continue
                if kind=='error':
                    raise data
                if kind=='end':
                    self.worker.join()
                    if self.guard:
                        self.guard.check()
                        if self.autonomous and not self.guard.next_command():
                            raise InterruptedError("已取消设备操作")
                    self.finish()
                    return
                x,y=data
                require(len(self.points) < len(self.grid), "仪器点数超出计划")
                require(math.isfinite(y) and abs(x-self.grid[len(self.points)])<1e-9,"仪器数据异常")
                self.file.write(f'{x},{y}\n')
                self.points.append((x,y))
            return
        require(self.source=='sim',"无效采集模式")
        for _ in range(min(count, len(self.grid) - len(self.points))):
            x, y = next(self._simulation)
            self.file.write(f'{x},{y}\n')
            self.points.append((x,y))
        if len(self.points)==len(self.grid):
            require(next(self._simulation, None) is None, "模拟采集点数异常")
            self.finish()

    def _check_commit(self):
        if self.guard:
            self.guard.check()
        if self.autonomous and self.cancel.is_set():
            raise InterruptedError("采集已中止")

    def finish(self):
        self._check_commit()
        validate(self.row, self.points)
        self.file.flush()
        os.fsync(self.file.fileno())
        self.file.close()
        self.file = None
        self._check_commit()
        old = self.folder/self.active['path']
        target = old.with_suffix('.csv')
        old.rename(target)
        self.active["path"] = target.name
        attempt = dict(self.active, sha256=digest(target), state='valid', ended=now())
        require(self.read(attempt)==self.points, "落盘复读不一致")
        self._check_commit()
        self.active.update(attempt)
        i = self.run['cursor']
        previous = self.run["selected"][i]
        retest = "retest_index" in self.run
        if not retest:
            self.run['selected'][i] = self.active.copy()
        try:
            self.set_state("saved", '曲线已核验')
            self._check_commit()
            if self.guard:
                self.guard.close()
                self.guard.check()
                self.guard = None
            if retest:
                # Commit the replacement and the return to review in the same snapshot.
                self.run["selected"][i] = self.active.copy()
                del self.run["retest_index"]
                self.set_state("review", "复测完成，待复核")
        except Exception:
            self.run["selected"][i] = previous
            if retest:
                self.run["retest_index"] = i
            raise
        self.active = None
        if retest:
            return
        if None in self.run['selected']:
            self.run['cursor']=self.run['selected'].index(None)
            if self.pausing or self.pause_requested.is_set():
                self.pausing = True
                self.set_state("paused","已在扫描间暂停")
            else:
                self.prepare()
        else:
            self.set_state("review", "采集结束，待复核")

    def read(self, attempt):
        root = self.folder.resolve()
        if 'source_file' in attempt:
            origin=(self.folder/attempt['source_file']).resolve()
            require(origin.parent==root and digest(origin)==attempt['source_sha256'],
                    "来源文件校验失败")
        path = (self.folder/attempt['path']).resolve()
        require(path.parent==root and digest(path)==attempt['sha256'],"原始文件校验失败")
        with path.open(encoding='utf8') as f:
            points = [(float(x),float(y)) for x,y in csv.reader(t for t in f if not t.startswith('#'))]
        validate(self.run['plan'][attempt['index']],points)
        return points

    def series(self):
        series = []
        valid={a["id"]:a for a in self.run['attempts'] if a['state']=='valid'}
        require(len(self.run['selected'])==len(self.run['plan']), "选用记录与计划长度不符")
        for i,a in enumerate(self.run['selected']):
            require(a and a['index']==i and a['state']=='valid', "尚缺有效扫描")
            require(a==valid.get(a['id']), "选用记录未登记或已变化")
            series.append(self.read(a))
        return series

    def archive(self):
        require(self.state=='review', "请先复核结果")
        self.series()
        self.disconnect()
        pending = self.folder / "trial-pending.json"
        if self.run["trial"]:
            item = self.lib.items[self.run["idx"]]
            require(item["recipe"] == self.run["recipe"] and item["status"] == "draft",
                    "配方版本已变化")
            save(pending, dict(id=self.run["id"], previous=item.get("tested")))
        try:
            self.set_state("archived", "已复核并归档")
        except Exception:
            self.run["state"] = "review"
            self.run["events"].pop()
            raise
        if self.run["trial"]:
            self.lib.finish_trial(pending)

    def pause(self):
        require(self.state in ('confirm','scanning'),"当前不可暂停")
        if self.state=='confirm':
            self.set_state('paused','已暂停')
        else:
            self.pausing=True

    def abort(self,state,message):
        self.run['state']=state
        if self.active:
            self.active.update(state='interrupted', ended=now(), reason=message, count=len(self.points))
            self.active=None
        if self.file:
            self.file.close()
            self.file=None
        self.set_state(state,message)

    def stop(self):
        require(self.state not in ('archived','stopped'),"已经结束")
        retest = "retest_index" in self.run
        if not retest or self.state == "scanning":
            self.cancel.set()
        if self.guard:
            guard = self.guard
            self._close_guard()
            if guard.expired:
                self.abort('stopping', guard.message)
                return
        if self.state in ('locked','stopping'):
            return
        if self.device and self.state=='scanning':
            self.abort('stopping','停止中，等待现场核验')
            return
        self.disconnect()
        if retest:
            index = self.run.pop("retest_index")
            previous = self.state
            self.cancel.clear()
            count = len(self.run["events"])
            try:
                self.abort("review", "复测已取消，保留原选用结果")
            except Exception:
                self.run["retest_index"] = index
                self.run["state"] = "fault" if previous == "scanning" else previous
                del self.run["events"][count:]
                raise
            self.pausing = False
            self.pause_requested.clear()
            return
        self.abort('stopped','操作员终止本次测量')

    def resume(self):
        require(self.state in ('paused','fault'),"此状态不能继续")
        for a in self.run['selected']:
            if a:
                self.read(a)
        if "retest_index" in self.run:
            self.run["cursor"] = self.run["retest_index"]
        elif None not in self.run['selected']:
            self.set_state('review','全部文件已核验')
            return
        self.before={}
        self.pausing=False
        self.pause_requested.clear()
        self.prepare()

    def recover(self):
        if self.state in ('archived','stopped','review','locked'):
            return
        if self.source=='serial' and self.state in ('stopping','scanning'):
            for a in self.run['attempts']:
                if a['state']=='pending':
                    a.update(state='interrupted', ended=now())
            if "retest_index" in self.run and self._has_complete_selection():
                self.run.pop("retest_index", None)
                self.pausing = False
                self.pause_requested.clear()
                self.set_state('review','上次实机复测意外中断，已保留原选用结果；继续操作前必须重新核验机台位置')
                return
            self.set_state('locked','上次实机控制意外中断，必须重新核验位置')
            return
        for a in self.run['attempts']:
            if a['state']=='pending':
                a.update(state='interrupted', ended=now())
        if "retest_index" in self.run:
            self.run["cursor"] = self.run["retest_index"]
        elif None in self.run['selected']:
            self.run['cursor']=self.run['selected'].index(None)
        self.set_state('fault','中断后重新打开，请重新核对设备和样品')

    def check_retest(self, station=None, index=None):
        require(self.state == "review", "请先完成采集")
        if self.source == "serial":
            self._check_retest_station(self.station or station, index=index)

    def _check_retest_station(self, station, index=None):
        require(station is not None, "请先连接设备并核实三轴位置")
        target = index if index is not None else self.run.get("retest_index")
        indices = [target] if target is not None else None
        station.preflight(self.run["profile"], self.run["recipe"], self.run["plan"], indices=indices)
        previous = self.run.get("wavelength_calibration")
        calibration = station.calibration
        require(previous and calibration and previous["correction"] == calibration["correction"],
                "波长校准已变化，请新建 Run")

    def retest(self, index, reason, *, station=None):
        require(type(index) is int and 0 <= index < len(self.run["plan"]), "请选择要复测的扫描")
        self.check_retest(station, index=index)
        require(reason.strip(),"请填写复测原因")
        self.series()
        previous = self.run["cursor"]
        count = len(self.run["events"])
        self.run['cursor']=index
        self.run["retest_index"] = index
        self.before={}
        self.pausing=False
        self.pause_requested.clear()
        try:
            self.prepare(retest_reason=reason)
        except Exception:
            self.run.pop("retest_index")
            self.run.update(cursor=previous, state="review")
            del self.run["events"][count:]
            raise

    def select(self, key, reason):
        require(self.state=='review' and reason.strip(),"请填写改选原因")
        a=next((a for a in self.run['attempts'] if a['id']==key and a['state']=='valid'),None)
        require(a,"采集编号无效")
        self.read(a)
        self.run['selected'][a['index']]=a.copy()
        self.set_state('review',f"选用 {key} · {reason}")
