"""Serial adapter for MP 789A-4 / MP 792 / KI 6485; no I/O on import.

Protocol reference: MMC 0.9.7, Copyright (C) 2023 Mit Bailey, GPL-3.0-or-later.
Movement estimates start at manually witnessed references, never encoder values.
"""
import re
from time import monotonic
from contextlib import contextmanager
from copy import deepcopy
from datetime import date
from threading import Lock, get_ident

from drivers.status_monitor import HANDSHAKE_RE
from measurement.recipe_scan import RecipePort
from measurement.method import plan as compile_plan, require, require_verified_record
from measurement.station_devices import AXES, number, motion_path, _path, validated_steps, apply_shift


def _answer(raw, command):
    value = raw.strip().removesuffix(b"#").strip()
    return value.removeprefix(command).strip()


class Bench:
    """Own all three serial ports on a single worker. UI cancellation uses Event."""

    def __init__(self, profile, cancel, serial_factory=None):
        from middleware import Detector
        self.profile = deepcopy(profile)
        self.cancel = cancel
        self.factory = serial_factory
        self.ports = {}
        self.ready = False
        self.wave_shift = 0.
        self.confirmed = False
        self._reference = None
        self._owner = None
        self.lock = Lock()
        self.pos = {}
        self.detector=Detector.from_ki_transport(self._exchange)

    def confirm_reference(self):
        require(not self.ready, "已启用三轴，不能重复确认起点")
        if self.ports:
            require(len(self.ports) == 3 and self._reference == self.profile, "请先完成机台检查")
        else:
            self._reference = deepcopy(self.profile)
        self.confirmed = True

    def _cancelled(self):
        if self.cancel.is_set():
            raise InterruptedError("已取消设备操作")

    def _wait(self, seconds):
        if self.cancel.wait(seconds):
            self._cancelled()

    def _send(self, name, cmd, stopping=False):
        if not stopping:
            self._cancelled()
        wire = cmd+b"\r\n"
        if self.ports[name].write(wire) != len(wire):
            raise OSError(f"{name} 串口未完整写入")

    def _exchange(self, name, cmd, stopping=False):
        port = self.ports[name]
        if not stopping and hasattr(port, "reset_input_buffer"):
            port.reset_input_buffer()
        self._send(name, cmd, stopping)
        if not stopping:
            self._cancelled()
        # The 6485 reports one line per query. Motion controllers append a prompt.
        if name == "meter" and hasattr(port, "read_until"):
            data = port.read_until(b"\n", size=256)
            if not data.endswith(b"\n"):
                raise TimeoutError("KI 6485 应答不完整")
        elif name in ("main", "rotation") and hasattr(port, "read_until"):
            data = port.read_until(b"#\r\n", size=128)
        else:
            data = port.read(128)
        if not stopping:
            self._cancelled()
        if not data:
            raise TimeoutError(f"{name} 串口等待应答超时")
        return data

    def open(self):
        require(self.confirmed and not self.ports, "请先核对并确认三轴起点")
        require(self._reference == self.profile, "机台档案发生变化，请重新确认起点")
        self.probe()
        try:
            self.activate()
        except Exception:
            self.close()
            raise

    def probe(self):
        """Identify the devices and check status, without assigning axis positions."""
        require(not self.ports and not self.ready, "设备已连接")
        p = self.profile
        validated_steps(p)
        self._reference = deepcopy(p)
        if self.factory is None:
            from serial import Serial
            self.factory=Serial
        try:
            for name in ("meter","main","rotation"):
                self._cancelled()
                self.ports[name] = self.factory(p["ports"][name], baudrate=9600,
                                                timeout=2.0 if name=="meter" else .3,
                                                write_timeout=.3)
                if name=="meter":
                    try:
                        fields=self._exchange(name,b"*IDN?").decode("ascii").strip().split(",")
                    except UnicodeDecodeError as exc:
                        raise ValueError("KI 6485 身份应答编码无效") from exc
                    require(len(fields)>=3 and fields[:3]==[
                        "KEITHLEY INSTRUMENTS INC.","MODEL 6485",p["meter_serial"]
                    ], "KI 6485 型号或序列号不符")
                else:
                    require(bool(HANDSHAKE_RE.match(self._exchange(name,b" "))),
                            f"McPherson 设备握手失败 · {name}")
            self._all_idle()
        except Exception:
            self.close()
            raise

    def activate(self):
        """An operator has verified the physical starting positions on this connection."""
        require(not self.ready and len(self.ports) == 3, "请先检查设备连接")
        require(self.confirmed, "请先确认三轴起点")
        self.confirmed = False
        require(self.profile == self._reference, "机台档案发生变化，请重新连接")
        self._cancelled()
        initial = validated_steps(self.profile)
        self._all_idle()
        self._cancelled()
        self.pos = initial
        self.ready = True

    def _command(self, key, cmd, stopping=False):
        name = "main" if key=="wave" else "rotation"
        if name=="rotation":
            from middleware import mp792
            select = mp792.MP_792.select_command(self.profile["axes"][key]["axis"])
            ack=self._exchange(name,select,stopping)
            require(ack.strip().endswith(b"#") and not _answer(ack,select), "旋转轴选择未确认")
        raw = self._exchange(name,cmd,stopping)
        require(raw.strip().endswith(b"#"),f"{key} 控制器应答不完整")
        value = _answer(raw,cmd)
        if cmd not in (b"^",b"]"):
            require(not value,f"{key} 控制器未确认指令")
        return value

    def _idle(self,key,stopping=False):
        from middleware import mp789
        state=self._command(key,b"^",stopping)
        require(re.fullmatch(rb"[+-]?\d+",state), f"{key} 运动状态无效")
        return mp789.MP_789A_4.status_idle(state)

    def _clear(self,key):
        # Unknown flags and any active end stop require manual inspection.
        require(self._command(key,b"]")==b"0",f"{key} 限位或状态异常")

    def _all_idle(self):
        for key in AXES:
            require(self._idle(key),f"{key} 仍在运动")
            self._clear(key)

    def close(self):
        require(self.lock.acquire(blocking=False), "任务运行中，请先停止再断开")
        try:
            self._close_ports()
        finally:
            self.lock.release()

    def _close_ports(self):
        self.ready=False
        self.wave_shift=0.
        self.confirmed=False
        self._reference = None
        self.pos = {}
        errors=[]
        remaining={}
        while self.ports:
            key,port=self.ports.popitem()
            try:
                port.close()
            except Exception as exc:
                remaining[key]=port
                errors.append(f"{key} {exc}")
        self.ports.update(remaining)
        if errors:
            raise OSError("关闭串口失败 · "+", ".join(errors))

    def _meter(self, recipe):
        # Do not reset or zero the meter. Check its state before requesting a read.
        avg = recipe["instrument_avg"]
        require(type(avg) is int and 2 <= avg <= 20, "KI 6485 平均次数超出范围")
        port = self.ports["meter"]
        if hasattr(port, "timeout"):
            try:
                port.timeout = max(2.0, 0.25 * avg + 1.0)
            except Exception:
                pass
        try:
            zch = float(self._exchange("meter", b"SYST:ZCH?"))
        except ValueError as exc:
            raise ValueError("仪表零点检查状态应答无效") from exc
        require(zch == 0, "仪表处于零点检查状态")
        for cmd in (b"AVER ON", b"AVER:TCON REP", b"AVER:COUN %d" % avg):
            self._send("meter", cmd)
        try:
            aver_on = float(self._exchange("meter", b"AVER?"))
            aver_cnt = int(self._exchange("meter", b"AVER:COUN?"))
            aver_tcon = self._exchange("meter", b"AVER:TCON?").strip()
        except ValueError as exc:
            raise ValueError("仪表平均设置应答无效") from exc
        require(aver_on == 1 and aver_cnt == avg and aver_tcon in (b"REP", b"REPEAT"),
                "仪表平均设置未确认")
        try:
            err_code = int(self._exchange("meter", b"SYST:ERR?").split(b",")[0])
        except ValueError as exc:
            raise ValueError("仪表错误队列应答无效") from exc
        require(err_code == 0, "仪表错误队列非空，请现场核对")

    def _halt(self,key):
        # The selected MP 792 axis is never changed during a move. Stop it first,
        # without a preceding select, even after a lost movement acknowledgement.
        name="main" if key=="wave" else "rotation"
        port=self.ports[name]
        errors=[]
        for _ in range(3):
            try:
                self._send(name,b"@",stopping=True)
                if hasattr(port, "read_until"):
                    port.read_until(b"#\r\n", size=128)
                else:
                    port.read(128)
            except Exception as exc:
                errors.append(str(exc))
        try:
            if not all(self._idle(key,stopping=True) for _ in range(2)):
                raise RuntimeError("控制器仍报告运动")
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError(f"停止未确认 · {key} · " + " / ".join(errors))

    def _move(self,key,target,delta):
        from middleware import MotionController
        self._cancelled()
        MotionController.move_checked(self,key,target,delta)

    @contextmanager
    def operation(self):
        """Keep an entire manual queue or Recipe scan exclusive, including waits."""
        require(self.lock.acquire(blocking=False), "设备已有任务占用")
        try:
            require(self.ready, "设备未就绪，请重新核实三轴起点")
            self._cancelled()
            validated_steps(self.profile, self)
            self._owner = get_ident()
            yield
        except (Exception, GeneratorExit):
            self.ready = False
            self.pos = {}
            raise
        finally:
            self._owner = None
            self.lock.release()

    def _active(self):
        require(self.ready and self._owner == get_ident(), "当前线程没有设备任务")
        self._cancelled()
        require(self.profile == self._reference, "机台档案发生变化，请重新确认起点")
        require(date.fromisoformat(self.profile["valid_until"]) >= date.today(), "机台校准已到期")

    def prepare(self, settings=None):
        """Check static state before each operation and configure KI only for reads."""
        self._active()
        self._all_idle()
        if settings is not None:
            self._meter(settings)

    def _halt_group(self, active):
        # Issue a bare stop to the currently selected rotation axis before switching,
        # then stop and verify every active axis.
        errors = []
        if any(key != "wave" for key in active) and "rotation" in self.ports:
            try:
                port = self.ports["rotation"]
                self._send("rotation", b"@", stopping=True)
                if hasattr(port, "read_until"):
                    port.read_until(b"#\r\n", size=128)
                else:
                    port.read(128)
            except Exception as exc:
                errors.append(f"rotation · {exc}")
        for _ in range(3):
            for key in reversed(active):
                try:
                    self._command(key, b"@", stopping=True)
                except Exception as exc:
                    errors.append(f"{key} · {exc}")
        for key in active:
            try:
                require(all(self._idle(key, stopping=True) for _ in range(2)), "仍在运动")
            except Exception as exc:
                errors.append(f"{key} · {exc}")
        if errors:
            raise RuntimeError("停止未确认 · " + " / ".join(errors))

    def _overlap(self, segments):
        """One owner addresses the shared port. No sampling until all axes settle."""
        from middleware import mp789
        self._all_idle()
        for key in segments:
            self._command(key, b"V%d" % self.profile["axes"][key]["velocity"])
        active = {}
        settled = dict.fromkeys(segments, 0)

        def check_deadlines():
            for key, deadline in active.items():
                if monotonic() >= deadline:
                    raise TimeoutError(f"{key} movement timed out")

        try:
            for key, (pos, delta) in segments.items():
                check_deadlines()
                active[key] = monotonic() + self.profile["axes"][key]["timeout"]
                self._command(key, mp789.MP_789A_4.relative_command(delta))
            while active:
                self._wait(.05)
                for key in tuple(active):
                    check_deadlines()
                    settled[key] = settled[key] + 1 if self._idle(key) else 0
                    self._clear(key)
                    check_deadlines()
                    if settled[key] == 2:
                        self.pos[key] = segments[key][0]
                        del active[key]
        except Exception:
            self._halt_group(active)
            raise

    def _position_moves(self, moves):
        if not self.profile.get("parallel_axes") or len({k for k, _, _ in moves}) < 2:
            for key, pos, delta in moves:
                self._move(key, pos, delta)
            return
        # Backlash correction is a separate phase, never concurrent on the same axis.
        phases = {}
        for key, pos, delta in moves:
            phases.setdefault(key, []).append((pos, delta))
        while phases:
            self._overlap({key: path.pop(0) for key, path in phases.items()})
            phases = {key: path for key, path in phases.items() if path}

    def position(self, targets, *, mechanical=False):
        self._active()
        if not mechanical:
            targets = apply_shift(targets,self.wave_shift)
        moves = list(motion_path(self.profile, self.pos.copy(), targets))
        self._position_moves(moves)

    def read_current(self, settings):
        self._active()
        self._wait(settings["delay"])
        self.detector.per_detection_averages = settings["avg"]
        current = self.detector.detect()
        self._cancelled()
        require(number(current), "探测器读数无效")
        return self.profile["sign"] * current

    def prepare_row(self, row, recipe):
        self._active()
        require_verified_record(recipe)
        require(row in compile_plan(recipe), "此扫描不在配方中")
        moves = list(_path(self.profile, row, self.pos.copy(), self.wave_shift))
        self.prepare(recipe)
        self._position_moves(moves)
        self._wait(recipe["settle"])

    def scan(self, row, recipe):
        yield from RecipePort(row, recipe, self).points(self.cancel)
