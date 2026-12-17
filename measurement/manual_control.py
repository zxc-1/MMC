"""Manual operation and the original MMC text queue, independent of the GUI.

Based on utilities_qt/scan.py, Copyright (C) 2022 Mit Bailey, GPL-3.0-or-later.
"""
import math
from decimal import Decimal
from contextlib import nullcontext
from copy import deepcopy
from measurement.commands import compile_rows, parse_queue
from measurement.engine import ScanEngine

from measurement.method import require
from measurement.recipe_scan import simulated
from measurement.scan_grid import wavelengths
from measurement.station_devices import AXES, PARK, apply_shift, motion_path, number, validated_steps


def positions(bench, *, mechanical=False):
    """Return estimated physical units, never the unadjusted step counters."""
    steps = bench.pos.copy() if bench is not None else {}
    require(steps and bench.ready, "位置未确认，请重新核实三轴起点")
    axes = bench.profile["axes"]
    values = {k: steps[k] / axes[k]["steps"] - axes[k]["offset"] for k in AXES}
    if not mechanical:
        values["wave"] -= getattr(bench,"wave_shift",0)
    return values


def position_summary(bench, *, mechanical=False):
    try:
        p = positions(bench, mechanical=mechanical)
    except ValueError:
        return "位置未确认，请重新核实三轴起点"
    return (f"开环估算 · 波长 {p['wave']:g} nm　样品 {p['sample']:g}°　"
            f"探测器 {p['detector']:g}°")


def _targets(axis, value):
    if axis == "theta2theta":
        require(number(2 * value), "探测器位置超出范围")
        return {"sample": value, "detector": 2 * value}
    return {axis: value}


def _sim_positions(settings):
    pos = settings.get("positions", PARK)
    require(isinstance(pos, dict) and all(number(pos.get(k)) for k in AXES), "模拟起点无效")
    return pos.copy()


def _sampling(settings):
    for key, low, high in (("avg", 1, 1000), ("instrument_avg", 2, 20)):
        value = settings.get(key)
        require(type(value) is int and low <= value <= high,
                f"{key} 必须为 {low} 至 {high} 的整数")
    for key in ("settle", "delay"):
        value = settings.get(key)
        require(number(value) and 0 <= value <= 3600, f"{key} 等待时间须在 0 至 3600 秒之间")


def validate_commands(commands, settings, profile=None, bench=None, *, cancel=None):
    """Offline preflight shares the same limits as execution."""
    def check():
        if cancel is not None and cancel.is_set():
            raise InterruptedError("已取消设备操作")
    _validate(compile_rows(commands), settings, profile, bench, check)


def _validate(commands, settings, profile, bench, check):
    require(isinstance(settings, dict), "请检查采样设置")
    if profile is None and bench is not None:
        profile = bench.profile
    if profile is None:
        _sim_positions(settings)
        settings = dict({"avg": 1, "instrument_avg": 3, "delay": 0, "settle": 0}, **settings)
    else:
        steps = validated_steps(profile, bench)
    for cmd in commands:
        check()
        try:
            if cmd.op in ("READ", "RUN"):
                _sampling(settings)
            if cmd.op not in ("MOVE", "RUN"):
                continue
            values = cmd.args if cmd.op == "MOVE" else wavelengths(*cmd.args)
            if profile is None:
                continue
            if cmd.op == "RUN" and not cmd.fixed:
                for key, delta in _targets(cmd.axis, abs(cmd.args[2])).items():
                    require(Decimal(str(delta)) * Decimal(str(profile["axes"][key]["steps"])) >= 1,
                            f"{key} 扫描步长小于一个电机步")
            for index, value in enumerate(values):
                check()
                targets = apply_shift(_targets(cmd.axis, value),getattr(bench,"wave_shift",0))
                before = steps.copy()
                list(motion_path(profile, steps, targets))
                if index:
                    require(all(steps[k] != before[k] for k in targets),
                            "步进分辨率不足，存在重复位置")
                if cmd.fixed:
                    break
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"第 {cmd.line} 条命令 · {exc}") from exc


class StationPort:
    """Verified devices or the explicitly selected in-memory station."""
    def __init__(self, bench, settings, cancel):
        if bench is not None:
            require(cancel is bench.cancel, "实机任务必须使用同一停止信号")
        self.bench = bench
        self.cancel = cancel
        self.settings = deepcopy(settings)

    def operation(self):
        return self.bench.operation() if self.bench is not None else nullcontext()

    def preflight(self, commands, check):
        _validate(commands, self.settings, None, self.bench, check)
        if self.bench is None:
            self.sim = _sim_positions(self.settings)

    def _event(self, kind, **fields):
        if self.cancel.is_set():
            raise InterruptedError("已取消设备操作")
        pos = positions(self.bench) if self.bench is not None else self.sim.copy()
        return dict(kind=kind, positions=pos, **fields)

    def _wait(self, key):
        if self.cancel.wait(self.settings.get(key, 0)):
            raise InterruptedError("已取消设备操作")

    def _current(self):
        if self.bench is not None:
            return self.bench.read_current(self.settings)
        self._wait("delay")
        signal = simulated(dict(band=0, pol="S", role="F", angle=self.sim["sample"]), self.sim["wave"])
        return signal * math.cos(math.radians(self.sim["detector"])) ** 2

    def read(self):
        if self.bench is not None:
            self.bench.prepare(self.settings)
        self._wait("settle")
        return self._event("read", current=self._current())

    def waiting(self, seconds):
        return self._event("wait", seconds=seconds)

    def begin(self, command, total):
        self.scan = dict(axis=command.axis, total=total, directory=command.directory, fixed=command.fixed)
        if command.fixed:
            self.scan["fixed_position"] = command.args[0]
        self.first = True
        return self._event("begin", **self.scan)

    def move(self, command, value):
        targets = _targets(command.axis, value)
        if self.bench is not None:
            if command.op == "MOVE":
                self.bench.prepare()
            elif self.first:
                self.bench.prepare(self.settings)
                self.first = False
            self.bench.position(targets)
        else:
            self.sim.update(targets)
        if command.op == "MOVE":
            return self._event("move", axis=command.axis, value=value)

    def sample(self, command, index, value):
        if index == 1:
            self._wait("settle")
        return self._event("point", index=index, value=value, x=index-1 if command.fixed else value,
                           current=self._current(), **self.scan)

    def commit(self, command):
        return self._event("end", **self.scan)


def execute(bench, commands, settings, cancel, *, guard=None):
    port = StationPort(bench, settings, cancel)
    yield from ScanEngine(port, cancel, guard).execute(compile_rows(commands))
