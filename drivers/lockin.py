"""RS-232 transport shared by the Stanford Research lock-in drivers."""
import math
import re
from time import sleep

from utilities import safe_serial


class LockIn:
    TERMINATOR = b"\n"
    s = None
    cancelled = None

    def connect(self, port, timeout, cancelled):
        if not isinstance(port, str) or not port.strip():
            raise ValueError(f"Select a serial port for {self.short_name()}")
        self.port = port
        self.cancelled = cancelled
        self.check()
        self.s = safe_serial.SafeSerial(port, 9600, timeout=timeout)
        try:
            identity = self.query(b"*IDN?").split(b",")
            if (len(identity) != 4 or identity[:2] !=
                    [b"Stanford_Research_Systems", self.short_name().encode("ascii")]):
                raise RuntimeError(f"{port} did not identify as {self.short_name()}")
            self.configure()
            self.check()
        except Exception:
            self.close()
            raise

    def close(self):
        if self.s is not None:
            try:
                self.s.close()
            finally:
                self.s = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def check(self):
        if self.cancelled is not None and self.cancelled.is_set():
            raise InterruptedError("已取消连接")

    def query(self, command):
        self.check()
        if hasattr(self.s, "query") and type(self.s).__name__ == "_SafeSerial":
            raw = self.s.query(command, size=128, terminator=self.TERMINATOR).strip()
        else:
            self.s.write(command)
            raw = self.s.read(128).strip()
        self.check()
        if not raw:
            raise TimeoutError(f"{self.short_name()} {command.decode('ascii')} 无响应")
        return raw

    def settings(self, *commands):
        for command in commands:
            self.check()
            key, expected = command.split()
            self.s.write(command)
            if self.cancelled is not None:
                if self.cancelled.wait(.1):
                    raise InterruptedError("已取消连接")
            else:
                sleep(.1)
            actual = self.query(key + b"?")
            if actual != expected:
                raise RuntimeError(f"{self.short_name()} {command!r} verification failed ({actual!r})")

    def read_x(self, command):
        raw = self.query(command)
        if re.fullmatch(rb"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", raw):
            value = float(raw)
            if math.isfinite(value):
                return value
        raise ValueError(f"{self.short_name()} invalid X reading ({raw!r})")
