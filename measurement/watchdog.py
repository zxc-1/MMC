"""Supervise desktop operations without depending on a GUI event loop."""
from threading import Condition, Thread
from time import monotonic


class ControlLost(RuntimeError):
    """The window did not dispatch events before the deadline."""


class Heartbeat:
    """One window, one exclusive operation. Only the window may send pulses."""
    def __init__(self, timeout=2.0, clock=monotonic):
        self.timeout = timeout
        self.clock = clock
        self.condition = Condition()
        self._current = None

    def arm(self, cancel, stop=None):
        with self.condition:
            if self._current is not None:
                raise RuntimeError("上次操作尚未结束")
            guard = _Guard(self, cancel, stop)
            guard.thread.start()
            self._current = guard
            return guard

    def beat(self):
        with self.condition:
            guard = self._current
            now = self.clock()
            if guard and guard.active(now):
                guard.deadline = now + self.timeout
                guard.sequence += 1
                self.condition.notify_all()


class _Guard:
    def __init__(self, source, cancel, stop):
        self.source = source
        self.cancel = cancel
        self.stop = stop
        self.expired = self.closed = False
        self.stop_error = None
        self.sequence = 0
        self.deadline = source.clock() + source.timeout
        self.thread = Thread(target=self._watch, name="MMC-watchdog", daemon=True)

    def active(self, now):
        # Called under the condition lock, including before accepting a late pulse.
        if self.closed or self.cancel.is_set():
            return False
        if now >= self.deadline:
            self.expired = True
            self.cancel.set()
            self.source.condition.notify_all()
            return False
        return True

    def _watch(self):
        with self.source.condition:
            while self.active(self.source.clock()):
                self.source.condition.wait(self.deadline - self.source.clock())
        # Never call a driver under the condition lock or on the pulse sender.
        if self.expired and self.stop:
            try:
                self.stop()
            except Exception as exc:
                self.stop_error = exc

    @property
    def message(self):
        message = f"界面连续 {self.source.timeout:g} 秒无响应，已取消任务。请核实停机和各轴位置，再重新连接设备。"
        if self.stop_error:
            message += f" 停止未确认 · {self.stop_error}"
        return message

    def check(self):
        with self.source.condition:
            running = self.active(self.source.clock())
            if self.expired:
                raise ControlLost(self.message)
            return running

    def next_command(self):
        """Require a new dispatch after the previous command, even for short waits."""
        with self.source.condition:
            before = self.sequence
            while self.check():
                if self.sequence != before:
                    return True
                self.source.condition.wait(.05)
            return False

    def try_close(self):
        """A GUI callback must not join a thread stuck in a driver stop."""
        with self.source.condition:
            self.active(self.source.clock())
            if self.expired and self.stop and self.thread.is_alive():
                return False
            self.closed = True
        self.close()
        return True

    def close(self):
        with self.source.condition:
            self.active(self.source.clock())
            self.closed = True
            self.source.condition.notify_all()
        # Do not reuse a cancellation event or device until its callback has left.
        self.thread.join()
        with self.source.condition:
            if self.source._current is self:
                self.source._current = None

    def __enter__(self):
        return self

    def __exit__(self, kind, error, tb):
        self.close()
        # A driver may have raised its own cancellation or stop failure first.
        if self.expired:
            if error and str(error) and not isinstance(error, (InterruptedError, ControlLost)):
                raise ControlLost(f"{self.message} · {error}") from error
            raise ControlLost(self.message) from error
