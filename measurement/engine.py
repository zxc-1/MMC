"""Synchronous scan engine. Its caller owns the thread and the lifetime of the iterator."""
from typing import Protocol
from measurement.scan_grid import wavelengths


class ScanPort(Protocol):
    """A program is exclusive from preflight until commit or cancellation."""
    def operation(self): ...
    def preflight(self, commands, check): ...
    def waiting(self, seconds): ...
    def read(self): ...
    def begin(self, command, total): ...
    def move(self, command, value): ...
    def sample(self, command, index, value): ...
    def commit(self, command): ...


def scan_points(values, check, move, sample):
    """Common sequence for a manual scan and each optical step in a recipe."""
    for index, value in enumerate(values, 1):
        check()
        move(value)
        check()
        result = sample(index, value)
        check()
        if result is not None:
            yield result
    check()


class ScanEngine:
    def __init__(self, port: ScanPort, cancel, guard=None):
        self.port = port
        self.cancel = cancel
        self.guard = guard

    def check(self):
        if self.guard:
            self.guard.check()
        if self.cancel.is_set():
            raise InterruptedError("已取消设备操作")

    def execute(self, commands):
        if not commands:
            raise ValueError("队列没有可执行命令")
        with self.port.operation():
            self.check()
            checked = set()
            for command in commands:
                self.check()
                if command.op == "RUN":
                    if command.args in checked:
                        continue
                    checked.add(command.args)
                    try:
                        wavelengths(*command.args)
                    except ValueError as exc:
                        raise ValueError(f"Line {command.line} · {exc}") from exc
                elif command.op not in ("MOVE", "WAIT", "READ"):
                    raise ValueError(f"Line {command.line} · Invalid command")
            self.port.preflight(commands, self.check)
            for i, command in enumerate(commands):
                if i and self.guard and not self.guard.next_command():
                    raise InterruptedError("已取消设备操作")
                self.check()
                value = self._execute(command)
                if command.op == "RUN":
                    yield from value
                elif value is not None:
                    yield value
                if command.op == "WAIT":
                    self.cancel.wait(command.args[0])
                self.check()

    def _execute(self, command):
        if command.op == "MOVE":
            return self.port.move(command, command.args[0])
        if command.op == "READ":
            return self.port.read()
        if command.op == "WAIT":
            return self.port.waiting(command.args[0])
        return self._scan(command)

    def _scan(self, command):
        values = wavelengths(*command.args)
        self.check()
        event = self.port.begin(command, len(values))
        if event is not None:
            yield event
        yield from scan_points(values, self.check,
                               lambda value: self.port.move(command, value),
                               lambda i, value: self.port.sample(command, i, value))
        result = self.port.commit(command)
        if result is not None:
            yield result
