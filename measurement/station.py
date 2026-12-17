"""Exclusive command ownership for the MMC device set. No Qt, no port discovery."""
from copy import deepcopy
from contextlib import nullcontext
from threading import Event, Lock
from measurement.station_devices import PARK, motion_path, validated_steps, _steps
from measurement.method import require, save, now
from measurement.faults import record_failure


class Station:
    def __init__(self, factory=None, *, root=None):
        self.factory = factory
        self._calibration = None
        self.bench = self.owner = self.profile = None
        self.cancel = Event()
        self.marker = root/'station-active.json' if root else None
        self.locked = bool(self.marker and self.marker.exists())
        self._mutex = Lock()
        self._ticket = None
        self.sim_position = PARK.copy()

    def claim(self, owner):
        with self._mutex:
            require(self.owner is None, "设备正在使用，请等待任务退出")
            require(not self.locked, "位置未确认，请先核验设备")
            if self.cancel.is_set() and self.bench is not None:
                self.locked = True
                raise ValueError("停止未确认，请断开并核验设备")
            if owner == "manual" and getattr(self.bench, "wave_shift", 0):
                require(self.calibration, "波长补偿与校准记录不符，请重新校准")
            self.cancel.clear()
            self.owner = owner
            self._ticket = object()
            return self._ticket

    def request_cancel(self, owner, ticket=None):
        """A queued UI stop must never cross a release/claim boundary."""
        with self._mutex:
            if self.owner != owner or self._ticket is None:
                return False
            if ticket is not None and ticket is not self._ticket:
                return False
            self.cancel.set()
            return True

    def connect(self, profile):
        self.claim('connect')
        self.open_claimed(profile)

    def open_claimed(self, profile, *, verify=None):
        require(self.owner == 'connect', "设备连接未预约")
        try:
            require(self.bench is None, "已连接，请勿重复连接")
            if self.cancel.is_set():
                raise InterruptedError("连接已取消")
            require(self.factory is not None, "未配置机台连接方式")
            instrument = self.factory(profile, self.cancel)
            try:
                if self.marker:
                    save(self.marker,dict(machine=profile['machine'],connected=now()))
                if verify is None:
                    instrument.confirm_reference()
                    instrument.open()
                else:
                    instrument.probe()
                    self.bench = instrument
                    if self.cancel.is_set() or not verify() or self.cancel.is_set():
                        raise InterruptedError("未确认起点，已断开设备")
                    instrument.confirm_reference()
                    instrument.activate()
                require(instrument.ready and not self.cancel.is_set(), "连接已取消")
            except InterruptedError:
                if self.bench is not None:
                    self._close()
                else:
                    instrument.close()
                    if self.marker:
                        self.marker.unlink(missing_ok=True)
                raise
            except Exception:
                self.locked = True
                try:
                    instrument.close()
                finally:
                    if not getattr(instrument, "ports", None):
                        self.bench = None
                    else:
                        self.bench = instrument
                raise
            self.bench = instrument
            self.profile = deepcopy(profile)
        except Exception as error:
            if self.marker:
                record_failure(self.marker.parent, self, "connect", profile, error)
            raise
        finally:
            self.release('connect')

    @property
    def calibration(self):
        if (self.locked or self.cancel.is_set() or not self.bench or not self.bench.ready or not self._calibration
                or self.bench.profile != self.profile or self.bench.wave_shift != self._calibration["correction"]):
            return None
        return deepcopy(self._calibration)

    def calibrate(self, root):
        self.claim("calibrate")
        return self.calibrate_claimed(root)

    def calibrate_claimed(self, root, *, simulated=False, heartbeat=None, operator="", emit=None):
        from measurement.wavelength import measure
        require(self.owner == "calibrate", "尚未预约波长校准")
        try:
            if simulated:
                require(self.bench is None, "已连接机台不能使用模拟校准")
            else:
                require(self.bench and self.bench.ready and self.bench.profile == self.profile,
                        "请先连接机台并核实三轴起点")
            self._calibration = None
            with heartbeat.arm(self.cancel) if heartbeat else nullcontext():
                record = measure(self.bench, root, self.cancel, operator, emit)
            if self.cancel.is_set():
                raise InterruptedError("已停止波长校准")
            if not simulated:
                self.bench.wave_shift = record["correction"]
                self._calibration = deepcopy(record)
            return record
        finally:
            if not simulated and self.bench and self._calibration is None:
                self.bench.wave_shift = 0.
            self.release("calibrate")

    def preflight(self, profile, recipe, rows, *, indices=None):
        from measurement.station_devices import validate_profile
        require(self.bench and self.bench.ready and not self.locked, "请先连接设备并核实三轴位置")
        require(profile == self.bench.profile == self.profile, "连接的机台与本次校准快照不符")
        require(self.calibration, "请先完成本次连接的波长校准")
        validate_profile(profile, recipe, rows, bench=self.bench, indices=indices)

    def release(self, owner):
        with self._mutex:
            require(self.owner == owner, "设备占用状态不一致")
            self._ticket = None
            if not self.bench or (not self.cancel.is_set() and self.bench.ready):
                self.owner = None
                return
            self.locked = True
        # Keep ownership during I/O without blocking a late stop in Qt.
        try:
            self._close()
        finally:
            with self._mutex:
                self.owner = None

    def _close(self, *, clear_cancel=False):
        self._calibration = None
        if self.bench:
            self.cancel.set()
            try:
                self.bench.close()
            except Exception:
                self.locked = True
                raise
            self.bench = None
            if self.marker and not self.locked:
                self.marker.unlink(missing_ok=True)
        if clear_cancel and not self.locked:
            self.cancel.clear()

    def needs_park(self):
        if self.locked or self.cancel.is_set() or not self.bench or not self.bench.ready:
            return False
        try:
            return any(self.bench.pos.get(k) != _steps(self.profile["axes"][k], v)
                       for k, v in PARK.items())
        except ValueError:
            return True  # Still offer exit without movement if a target is out of range.

    def park(self, heartbeat=None):
        """Return to the exit coordinates, never search for a hardware home switch."""
        self.claim("park")
        self.park_claimed(heartbeat)

    def park_claimed(self, heartbeat):
        require(self.owner == "park", "未预约回位")
        guard = None
        try:
            require(self.bench and self.profile == self.bench.profile, "请先核对机台")
            steps = validated_steps(self.profile, self.bench)
            list(motion_path(self.profile, steps, PARK))
            if heartbeat:
                guard = heartbeat.arm(self.cancel)
            with guard or nullcontext(), self.bench.operation():
                self.bench.prepare()
                self.bench.position(PARK, mechanical=True)
                self.bench.prepare()
                require(self.bench.pos == steps, "回位未完成，请核对三轴")
        finally:
            self.release("park")

    def disconnect(self):
        with self._mutex:
            require(self.owner is None, "任务尚未退出，不能断开串口")
            self._close(clear_cancel=True)

    def acknowledge_stop(self):
        with self._mutex:
            require(self.locked and self.owner is None and self.bench is None, "请先结束操作并断开设备")
            if self.marker:
                self.marker.unlink(missing_ok=True)
            self.locked = False
            self.cancel.clear()


def station_status(station, simulated):
    """Describe verified state only. Open-loop coordinates are never read back."""
    if simulated:
        return "离线模拟   |   三轴模拟   |   模拟校准"
    profile = station.profile or {}
    machine = profile.get("machine", "手动机台")
    if station.locked or station.cancel.is_set():
        return f"{machine}   |   待核验   |   三轴已锁定   |   校准无效"
    if station.bench is None:
        if not profile:
            return "手动连接   |   三轴见读数   |   无机台校准"
        return f"{machine}   |   已断开   |   三轴未启用   |   未校准"
    if not station.bench.ready:
        return f"{machine}   |   三轴待核验   |   未校准"
    cal = station.calibration
    state = "校准中" if station.owner == "calibrate" else "未校准"
    if cal:
        state = f"已校准   {cal['correction']:+g} nm"
    return f"{machine}   |   已连接   |   三轴已启用   |   {state}"
