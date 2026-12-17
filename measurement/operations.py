"""One exclusive operation per MMC workspace, including modal confirmation."""
from dataclasses import dataclass
from threading import Event, Lock

from measurement.connection import ConnectionLifecycle
from measurement.control import DeviceControl
from measurement.exports import CsvExports
from measurement.watchdog import Heartbeat


class Claim:
    def __init__(self, operations, kind):
        self._operations = operations
        self.kind = kind

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()

    def release(self):
        self._operations._release(self)


class Operations:
    def __init__(self):
        self._lock = Lock()
        self._current = None
        self.motion_blocked = False

    @property
    def owner(self):
        with self._lock:
            return self._current.kind if self._current else None

    @property
    def busy(self):
        return self.owner is not None

    def claim(self, kind):
        with self._lock:
            if self.motion_blocked and kind in ("motion", "queue", "manual", "recipe"):
                raise RuntimeError("停止未确认，请核实设备和各轴位置后重新连接")
            if self._current is not None:
                raise RuntimeError("等待当前测量或移动结束")
            self._current = Claim(self, kind)
            return self._current

    def _release(self, claim):
        with self._lock:
            if claim is self._current:
                self._current = None


def stop_axes(axes):
    """Attempt every assigned axis, even if a previous stop failed."""
    failures = []
    for name, device in tuple(axes):
        try:
            if device.stop() is False:
                raise RuntimeError("控制器拒绝停止")
        except Exception as exc:
            failures.append(f"{name} · {exc}")
    if failures:
        raise RuntimeError("\n".join(failures))



class Motion:
    """Protect a direct motion until a fresh, successful idle observation."""
    def __init__(self, operations, heartbeat):
        self.operations = operations
        self.heartbeat = heartbeat
        self.claim = self.guard = None
        self._axes = []
        self.moving = self.homing = False
        self.errors = ()

    def set_moving(self, moving):
        self.moving = moving

    def _begin(self):
        claim = self.operations.claim("motion")
        axes = []
        try:
            self.guard = self.heartbeat.arm(Event(), lambda: stop_axes(axes))
        except Exception:
            claim.release()
            raise
        self.claim, self._axes = claim, axes

    def _rollback(self):
        guard, self.guard = self.guard, None
        claim, self.claim = self.claim, None
        self._axes = []
        if guard is not None:
            if guard.expired:
                self.operations.motion_blocked = True
            guard.close()
        if claim is not None:
            claim.release()

    def move(self, axis, target):
        self._begin()
        try:
            self._axes.append(("move", axis))
            if self.guard.check() and axis.move_to(target, False) is False:
                raise RuntimeError("Axis refused move")
        except Exception:
            self._rollback()
            raise

    def home(self, axes):
        if not axes:
            raise ValueError("请先分配控制器")
        self._begin()
        started = []
        try:
            for key, device in axes:
                self._axes.append((key, device))
                if not self.guard.check():
                    return
                if device.home() is False:
                    raise RuntimeError(f"{key} 控制器拒绝回零")
                started.append((key, device))
        except Exception:
            if not started:
                self._rollback()
            else:
                self._axes = started
                try:
                    self.stop(started)
                except Exception:
                    pass
                self._rollback()
                self.operations.motion_blocked = True
            raise

    def stop(self, axes=None):
        if self.guard:
            if self.guard.expired:
                return  # The watchdog already owns the stop callback.
            self.guard.cancel.set()
        try:
            stop_axes(self._axes if axes is None else axes)
        except RuntimeError:
            self.operations.motion_blocked = True
            self.homing = False
            self._rollback()
            raise

    def observe(self, frame=None):
        idle = frame is not None and frame.idle
        if self.guard and (idle or self.guard.expired):
            if not self.guard.try_close():
                return "正在请求停止，请核实设备状态"
            guard, self.guard = self.guard, None
            if guard.expired:
                self.operations.motion_blocked = True
                self.homing = False
        else:
            guard = None
        if (idle or (guard and guard.expired)) and self.claim:
            self.claim.release()
            self.claim = None
            self._axes = []
        if guard and guard.expired:
            return guard.message
        return None


@dataclass(frozen=True)
class PositionUpdate:
    positions: tuple
    errors: tuple
    home_finished: bool
    warning: str | None


class Runtime:
    """One set of interlocks and one cancellation domain per MMC workspace."""
    def __init__(self, station):
        self.station = station
        self.operations = Operations()
        self.exports = CsvExports()
        self.heartbeat = Heartbeat()
        self.motion = Motion(self.operations, self.heartbeat)
        self.control = DeviceControl(self.operations, self.motion, station)
        self.link = ConnectionLifecycle(station, self.operations, self.control)

    def scanning(self):
        return self.operations.owner in ("manual", "queue")

    def manual_busy(self):
        return self.operations.owner in ("manual", "queue", "motion") or self.motion.moving

    def pulse(self, scan):
        self.heartbeat.beat()
        if self.motion.guard:
            return self.motion.observe()
        if self.operations.owner in ("manual", "queue"):
            scan.report_timeout()

    def observe(self, frame):
        motion = self.motion
        motion.moving = not frame.idle
        warning = motion.observe(frame)
        finished = frame.idle and motion.homing and motion.claim is None
        if finished:
            motion.homing = False
        errors = tuple(filter(None, frame.errors))
        changed = errors != motion.errors
        motion.errors = errors
        positions = tuple(axis.position if axis else None for axis in frame.axes)
        return PositionUpdate(positions, errors if changed else (), finished, warning)

    @property
    def close_blocker(self):
        session = self.control.session
        if session is not None and session.state in ("scanning", "stopping"):
            return "Run active", "Stop the measurement before closing MMC."
        if self.exports.busy:
            return "Save CSV", "请等待 CSV 保存完成，再关闭 MMC。"
        if self.operations.owner in ("queue", "manual", "motion", "connect"):
            return "设备使用中", "请先停止测量并等待设备静止，再关闭 MMC。"
        return None

    @property
    def can_close(self):
        return self.close_blocker is None

    def release_run(self):
        if self.close_blocker:
            raise RuntimeError(self.close_blocker[1])
        if self.control.session is not None:
            self.control.workflow.reset()
