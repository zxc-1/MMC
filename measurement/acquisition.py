#
# @file acquisition.py
# @author Mit Bailey (mitbailey@outlook.com)
# @brief
# @version See Git tags for version information.
# @date 2023.02.1
#
# @copyright Copyright (c) 2022
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
#

from contextlib import ExitStack
import datetime as dt
import math
import time
from measurement.scan_grid import wavelengths
from enum import Enum
from threading import Event

from dataclasses import dataclass
from typing import Callable, Optional, Protocol
from measurement.scan_output import ScanOutput, coordinates
from measurement.commands import Command, compile_queue, CODES
from measurement.engine import ScanEngine


class Cancelled(InterruptedError):
    """An operator stop. Never convert this into data completion."""


class ScanAxis(Enum):
    MAIN = 0
    SAMPLE = 1
    DETECTOR = 2
    MULTI = 3


class SampleScanType(Enum):
    ROTATION = 0
    TRANSLATION = 1
    THETA2THETA = 2


AXES = {
    'MDA': (ScanAxis.MAIN, None, 'main_drive_axis'),
    'SRA': (ScanAxis.SAMPLE, SampleScanType.ROTATION, 'sample_rotation_axis'),
    'STA': (ScanAxis.SAMPLE, SampleScanType.TRANSLATION, 'sample_translation_axis'),
    'DRA': (ScanAxis.DETECTOR, None, 'detector_rotation_axis'),
}


class Motor(Protocol):
    def move_to(self, position, block): ...
    def stop(self): ...
    def get_position(self): ...
    def get_steps_per_value(self): ...
    def short_name(self): ...


class Detector(Protocol):
    def detect(self): ...
    def short_name(self): ...


@dataclass(frozen=True)
class Equipment:
    main_drive_axis: Optional[Motor]
    sample_rotation_axis: Optional[Motor]
    sample_translation_axis: Optional[Motor]
    detector_rotation_axis: Optional[Motor]
    detectors: tuple[Detector, ...]


@dataclass(frozen=True)
class Settings:
    first_id: int
    which: int = 0
    sign: int = 1
    offset: float = 0
    delay: float = 0
    directory: Optional[str] = None
    simulated: bool = False
    hold: float = 1


def _ignore(*args):
    pass


@dataclass(frozen=True)
class Events:
    commit: Callable = _ignore
    status: Callable = _ignore
    progress: Callable = _ignore
    begin: Callable = _ignore
    point: Callable = _ignore
    controls: Callable = _ignore


def _program(lines):
    commands = compile_queue(lines)
    for command in commands:
        if command.op == "READ" or command.axis == "theta2theta":
            raise ValueError(f"Line {command.line} · Unsupported command on this device")
    return commands


def parse_queue(lines):
    commands = _program(lines)
    for command in commands:
        if command.op == "RUN":
            try:
                wavelengths(*command.args)
            except ValueError as exc:
                raise ValueError(f"Line {command.line} · {exc}") from exc
    return commands


class Acquisition:
    """Advance only after durable publication. Listeners receive one-way notifications."""
    def __init__(self, equipment, settings, events):
        self.equipment = equipment
        self.settings = settings
        self.events = events
        self.number = settings.first_id
        self.cancelled = Event()
        self.guard = None
        self._moving = None
        self.stop_requested = False
        self.success = False

    def supervise(self, heartbeat):
        self.guard = heartbeat.arm(self.cancelled, self._stop_moving)

    def _stop_moving(self):
        motor = self._moving
        if motor is not None:
            self.stop_requested = True
            if motor.stop() is False:
                raise RuntimeError("控制器拒绝停止")

    def _move(self, motor, target, refusal):
        self._moving = motor
        try:
            self._check()
            if motor.move_to(target, True) is False:
                raise RuntimeError(refusal)
        finally:
            self._moving = None
        self._check()

    def cancel(self):
        self.cancelled.set()

    def _check(self):
        if self.guard:
            self.guard.check()
        if self.cancelled.is_set():
            raise Cancelled()

    def _run(self, commands, queued):
        self.success = False
        port = OriginalPort(self, queued)
        try:
            for _ in ScanEngine(port, self.cancelled, self.guard).execute(commands):
                pass  # Original detector callbacks publish each channel separately.
            self.success = True
        except InterruptedError as exc:
            if self.cancelled.is_set():
                raise Cancelled() from exc
            raise

    def queue(self, lines):
        self._check()
        self._run(_program(lines), True)

    def execute(self, axis, sample_type, values, folder=None):
        self.series(axis, sample_type, values, folder=folder)

    def series(self, axis, sample_type, values, *, repeats=0, folder=None):
        if type(repeats) is not int or repeats < 0:
            raise ValueError("Invalid repeat count")
        if axis == ScanAxis.MAIN:
            key = "wave"
        elif axis == ScanAxis.DETECTOR:
            key = "detector"
        else:
            key = {SampleScanType.TRANSLATION: "translation",
                   SampleScanType.THETA2THETA: "theta2theta"}.get(sample_type, "sample")
        self._run((Command(1, "RUN", key, tuple(values), folder),) * (1 + repeats), False)


class OriginalPort:
    """Adapter for original MMC motors, channel selection and multi-file publication."""
    def __init__(self, job, queued):
        self.job = job
        self.motors = job.equipment
        self.settings = job.settings
        self.events = job.events
        self.queued = queued
        self.stack = ExitStack()

    def operation(self):
        return self.stack

    def _motor(self, key):
        code = "SRA" if key == "theta2theta" else CODES[key]
        return getattr(self.motors, AXES[code][2])

    def _preposition(self, cmd):
        return 0 if "KST" in self._motor(cmd.axis).short_name() else cmd.args[0] * .85

    def _check_targets(self, cmd):
        # The engine has already validated a monotone grid reaching both limits.
        targets = cmd.args if cmd.op == "MOVE" else (self._preposition(cmd), *cmd.args[:2])
        axes = [(self._motor(cmd.axis), 1)]
        if cmd.axis == "theta2theta":
            axes.append((self._motor("detector"), 2))
        for motor, scale in axes:
            validate = getattr(motor, "validate_target", None)
            if validate is not None:
                for value in targets:
                    try:
                        validate(scale * value)
                    except ValueError as exc:
                        raise ValueError(f"Line {cmd.line} · {exc}") from exc

    def preflight(self, commands, check):
        for cmd in commands:
            check()
            if cmd.axis and (self._motor(cmd.axis) is None or
                             cmd.axis == "theta2theta" and self._motor("detector") is None):
                raise ValueError(f"Line {cmd.line} · No axis assigned for {CODES[cmd.axis]}")
            if cmd.op in ("RUN", "MOVE"):
                self._check_targets(cmd)
            if cmd.op == "RUN":
                detectors = self.motors.detectors
                if not detectors or not 0 <= self.settings.which <= len(detectors):
                    raise ValueError("No detector selected")

    def waiting(self, seconds):
        self.events.status("HOLDING")

    def read(self):
        raise ValueError("Standalone READ requires a station profile")

    def move(self, command, value):
        if command.op == "MOVE":
            self.job._move(self._motor(command.axis), value, f"Line {command.line} · Axis refused move")
            return
        self.events.status("MOVING")
        self._position(value)

    def _position(self, target):
        self.job._move(self.motor, target, "Axis refused move")
        if self.dual:
            self.job._move(self._motor("detector"), 2 * target, "Detector axis refused move")

    def begin(self, command, total):
        self.job.success = False
        self.total = total
        self.motor = self._motor(command.axis)
        self.dual = command.axis == "theta2theta"
        self.which = self.settings.which
        self.detectors = list(enumerate(self.motors.detectors))
        if self.which:
            self.detectors = [self.detectors[self.which - 1]]
        if self.queued:
            self.events.controls(CODES[command.axis], command.args)
        self.events.status("PREPARING")
        get_offset = getattr(self.motor, "get_offset", None)
        self.offset = get_offset() if get_offset else (self.settings.offset if command.axis == "wave" else 0)
        metadata = dict(tstamp=dt.datetime.now(), steps_per_value=self.motor.get_steps_per_value(),
                        mm_per_nm=0, lam_0=self.offset, scan_id=self.job.number,
                        axis=command.axis, fixed_position=command.args[0] if command.fixed else None,
                        **coordinates(command.axis, command.fixed))
        self.output = self.stack.enter_context(ScanOutput())
        self.output.prepare(metadata, self.detectors, self.settings, command.directory)
        self.events.status("ZEROING")
        self._position(self._preposition(command))
        self.events.status("HOLDING")
        self.job.cancelled.wait(self.settings.hold + self.settings.delay)
        self.job._check()
        for index, _ in self.detectors:
            self.events.begin(self.which, index, self.job.number, metadata)
        self.began = time.monotonic()

    def sample(self, command, index, value):
        self.events.status("SAMPLING")
        count = len(self.detectors)
        self.job._check()
        pos = self.motor.get_position()
        angle = self._motor("detector").get_position() if self.dual else None
        if not math.isfinite(pos) or (self.dual and not math.isfinite(angle)):
            raise ValueError("Invalid position")
        x = index - 1 if command.fixed else pos
        for j, (channel, detector) in enumerate(self.detectors):
            self.job._check()
            signal = self.settings.sign * detector.detect()
            self.job._check()
            if not math.isfinite(signal):
                raise ValueError(f"Invalid detector reading at point {index}")
            self.output.point(channel, pos, self.offset, x, signal, angle)
            self.events.point(self.which, self.job.number, channel, x, signal)
            pct = ((index - 1) * count + j + 1) / (self.total * count)
            self.events.progress(int(pct*100), (time.monotonic() - self.began) * (1/pct-1))

    def commit(self, command):
        self.output.commit(self.job._check)
        self.stack.close()
        number = self.job.number
        self.job.number += 1
        kind = {"wave": "main", "detector": "detector"}.get(command.axis, "sample")
        self.events.commit(self.which, number, kind, command.directory or self.settings.directory)
