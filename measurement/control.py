"""Application device commands. Backends receive values, never widgets."""
from dataclasses import dataclass
from typing import Protocol

from measurement.acquisition import ScanAxis, SampleScanType
from measurement.manual_control import parse_queue
from measurement.method import require
from measurement.positions import AXIS_NAMES


@dataclass(frozen=True)
class ManualRequest:
    first_id: int
    output: object
    averages: int
    delay: float
    settle: float
    axis: ScanAxis = ScanAxis.MAIN
    mode: int = 0
    grid: tuple = ()
    repeats: int = 0
    lines: tuple | None = None


class ControlPort(Protocol):
    def move(self, key, value, request): ...
    def home(self, key): ...
    def start(self, request): ...
    def stop(self): ...


class DeviceControl:
    def __init__(self, operations, motion, station=None):
        self.operations, self.motion = operations, motion
        self.station = station
        self.port = self.workflow = None

    def bind(self, port: ControlPort, workflow):
        if self.operations.busy:
            raise RuntimeError("设备使用中，无法更换连接")
        self.port, self.workflow = port, workflow

    def unbind(self):
        self.port = self.workflow = None

    def _ready(self):
        if self.port is None:
            raise RuntimeError("请先连接设备")
        if self.operations.busy or self.motion.moving or self.operations.motion_blocked:
            raise RuntimeError("请先核对设备静止状态")

    def move(self, key, value, request):
        self._ready()
        return self.port.move(key, value, request)

    def home(self, key):
        self._ready()
        return self.port.home(key)

    def start(self, request):
        self._ready()
        return self.port.start(request)

    @property
    def session(self):
        return self.workflow.session if self.workflow else None

    def stop(self):
        session = self.session
        if self.station and self.station.owner == "calibrate":
            self.station.request_cancel("calibrate")
            return "manual"
        if session is not None:
            if session.state not in ("stopped", "locked", "stopping", "review", "archived"):
                session.stop()
            return "recipe"
        if self.port is not None:
            self.port.stop()
        return "manual"


class DriverPort:
    """Direct motors require fresh position feedback after each command."""
    AXES = {"mda": "main_drive_axis", "sra": "sample_rotation_axis",
            "saa": "sample_angle_axis", "sta": "sample_translation_axis",
            "dra": "detector_rotation_axis"}

    def __init__(self, motion, controllers, scan, refresh):
        self.motion, self.controllers = motion, controllers
        self.scan, self.refresh = scan, refresh

    def move(self, key, value, request):
        motor = getattr(self.controllers, self.AXES[key])
        require(motor is not None, "请先为该轴分配控制器")
        try:
            self.motion.move(motor, value)
        finally:
            self.refresh(self.controllers)
        return (key,)

    def home(self, key):
        axes = [(code, getattr(self.controllers, attr)) for code, attr in self.AXES.items()
                if key is None or key == code]
        axes = [(code, motor) for code, motor in axes if motor is not None]
        require(axes, "请先分配控制器")
        try:
            self.motion.home(axes)
            self.motion.homing = True
        finally:
            self.refresh(self.controllers)
        return tuple(code for code, _ in axes)

    def start(self, request):
        self.scan.start(request.axis, queue=request.lines, form=request)

    def stop(self):
        self.scan.cancel()
        axes = [(key, getattr(self.controllers, key, None)) for key in AXIS_NAMES]
        self.motion.stop([(key, motor) for key, motor in axes if motor is not None])


class VerifiedPort:
    """Only the station task may operate the verified serial connection."""
    AXES = {"mda": "wave", "sra": "sample", "dra": "detector"}
    SCANS = {ScanAxis.MAIN: "wave", ScanAxis.SAMPLE: "sample", ScanAxis.DETECTOR: "detector"}

    def __init__(self, jobs, started):
        self.jobs, self.started = jobs, started

    def _submit(self, request, commands):
        station = self.jobs.station
        require(station.bench and not station.locked, "请核实停机并重新连接")
        settings = dict(avg=request.averages, instrument_avg=3, delay=request.delay,
                        settle=request.settle)
        self.jobs.manual(commands, settings, first_id=request.first_id,
                         queued=request.lines is not None, output=request.output)
        self.started()

    def move(self, key, value, request):
        require(key in self.AXES, "当前机台未核验该轴")
        self._submit(request, [dict(op="MOVE", axis=self.AXES[key], value=value)])
        return ()

    def home(self, key):
        raise ValueError("核验机台禁止回零，请断开并重新核验起点")

    def start(self, request):
        if request.lines is not None:
            commands = parse_queue("\n".join(request.lines))
        else:
            axis = self.SCANS[request.axis]
            if request.axis == ScanAxis.SAMPLE:
                mode = SampleScanType(request.mode)
                require(mode != SampleScanType.TRANSLATION, "当前档案未核验平移轴")
                if mode == SampleScanType.THETA2THETA:
                    axis = "theta2theta"
            start, stop, step = request.grid
            commands = [dict(op="RUN", axis=axis, start=start, stop=stop, step=step)
                        for _ in range(1 + request.repeats)]
        self._submit(request, commands)

    def stop(self):
        self.jobs.cancel()
