"""Run lifecycle shared by desktop controls and headless acceptance tests."""
from copy import deepcopy
from pathlib import Path

from measurement.method import plan, require
from measurement.records import open_record, export_session
from measurement.runner import Session
from measurement.run_task import RunTask


class Workflow:
    def __init__(self, library, station, operations, *, simulated, heartbeat=None, background=False):
        self.background = background
        self.heartbeat = heartbeat
        self.library = library
        self.station = station
        self.operations = operations
        self.simulated = simulated
        self.session = None
        self._claim = None

    def available(self, live):
        if self.operations.busy or self.operations.motion_blocked:
            return False
        if live:
            return bool(not self.simulated and not self.station.locked
                        and self.station.bench and self.station.bench.ready and self.station.calibration)
        return self.simulated

    def _verify(self, run, check, *, indices=None):
        require(check is not None, "须确认机台起点")
        rows = run.get("plan") or plan(run["recipe"])
        self.station.preflight(run["profile"], run["recipe"], rows, indices=indices)
        return check(deepcopy(run))

    def launch(self, index, fields, *, live, check):
        require(self.available(live), "等待当前操作结束并核对机台")
        claim = self.operations.claim("recipe")
        try:
            draft = self.library.new()
            require(type(index) is int and 0 <= index < len(self.library.items), "每个 Run 必须选择配方")
            self.library.pick(draft, index, self.library.items[index]["status"] == "draft")
            for name in ("sample", "batch", "size", "operator", "machine"):
                draft[name] = fields[name].strip()
            draft.update(mode="LIVE" if live else "SIM", source="serial" if live else "sim")
            if live:
                draft["profile"] = deepcopy(self.station.profile)
                draft["wavelength_calibration"] = self.station.calibration
                require(draft["machine"] == draft["profile"]["machine"], "机台编号与校准档案不符")
                if not self._verify(draft, check):
                    return False
            session = Session(self.library, self.library.start(draft))
            try:
                if live:
                    session.use_station(self.station, heartbeat=self.heartbeat)
                session.begin()
            except Exception:
                session.disconnect()
                raise
            self.session = RunTask(session) if self.background else session
            self._claim = claim
            return True
        finally:
            if self._claim is not claim:
                claim.release()

    def reopen(self, path):
        claim = self.operations.claim("recipe")
        try:
            session = open_record(self.library, Path(path))
            if session.state in ("review", "archived"):
                session.series()
            elif session.source == "serial" and session.state not in ("locked", "scanning", "stopping", "stopped"):
                run = session.run
                self.station.preflight(run["profile"], run["recipe"], run["plan"],
                                       indices=session._remaining_indices())
                previous = run.get("wavelength_calibration")
                calibration = self.station.calibration
                if run["attempts"]:
                    require(previous and calibration and previous["correction"] == calibration["correction"],
                            "波长校准已变化，请新建 Run")
            session.recover()
            self.session = RunTask(session) if self.background else session
            self._claim = claim
        except Exception:
            claim.release()
            raise

    def reset(self):
        if self.session:
            require(self.session.state not in ("scanning", "stopping"), "采集尚未停止")
            self.session.disconnect()
            self.session = None
        if self._claim:
            self._claim.release()
            self._claim = None

    def poll(self):
        if self.session and self.background:
            changed = self.session.poll()
            if changed is not None and self.simulated and self.session.points:
                self.station.sim_position["wave"] = self.session.points[-1][0]
            return changed

    def tick(self):
        session = self.session
        if not session or session.state not in ("scanning", "stopping"):
            return None
        previous = session.state, session.run["cursor"]
        session.tick(12 if session.source == "sim" else 256)
        return previous != (session.state, session.run["cursor"])

    def proceed(self, *, path=None, verified=False, check=None):
        session = self.session
        if session.state == "file":
            require(path, "请选择原 MMC 扫描结果")
            session.bind(Path(path))
        elif session.state in ("paused", "fault"):
            require(verified, "请重新核对样品、设备和当前光路")
            session.resume()
        else:
            require(session.state == "confirm", "当前无需确认")
            if session.source == "serial" and session.device is None:
                if not self._verify(session.run, check, indices=session._remaining_indices()):
                    return
                session.use_station(self.station, heartbeat=self.heartbeat)
            session.confirm()

    def attempts(self, row):
        return [a for a in self.session.run["attempts"] if a["state"] == "valid" and a["index"] == row]

    def can_retest(self, session):
        if session.source == "serial" and self.simulated:
            return False
        try:
            session.check_retest(self.station)
        except ValueError:
            return False
        return True

    def retest(self, index, reason):
        require(self.session.source != "serial" or not self.simulated, "请在已连接设备的工作台复测")
        self.session.retest(index, reason, station=self.station)

    def archive(self):
        self.session.archive()
        self.reset()

    def export(self, session=None, comparison=None):
        target = session or self.session
        require(target and target.state in ("archived", "review"), "测量尚未完成")
        return export_session(target, comparison)


def progress(session):
    """Point counts for both the live Run and the last worker snapshot."""
    plan = session.run["plan"]
    active = len(session.points) if session.state == "scanning" else 0
    complete = sum(row["count"] for i, (row, entry) in enumerate(zip(plan, session.run["selected"]))
                   if entry and i != session.run.get("retest_index"))
    return complete + active, sum(row["count"] for row in plan), active
