"""The original text queues and the form commands share one validated representation."""
from dataclasses import dataclass
from threading import TIMEOUT_MAX
from typing import Optional

from measurement.method import require
from measurement.station_devices import number


AXIS_CODES = {"STA": "translation", "MDA": "wave", "SRA": "sample", "DRA": "detector", "T2T": "theta2theta"}


STATION = {k: v for k, v in AXIS_CODES.items() if k != "STA"}
CODES = {v: k for k, v in AXIS_CODES.items()}


def _parse_line(line, axes):
    words = line.split()
    op = words[0].upper()
    if op == "SAVENEXT" and len(words) >= 2:
        # Preserve Windows backslashes, spaces and UNC paths.
        directory = line.split(None, 1)[1]
        if directory[0] in ("'", '"'):
            require(len(directory) > 1 and directory.endswith(directory[0]), "目录的引号未闭合")
            directory = directory[1:-1]
        return dict(op=op, directory=directory)
    if op == "WAIT" and len(words) == 2:
        return dict(op=op, seconds=float(words[1]))
    if op == "READ" and len(words) == 1:
        return dict(op=op)
    if op in ("MOVE", "RUN") and len(words) == (3 if op == "MOVE" else 5):
        code = words[1].upper()
        require(code in axes, f"未配置的轴 · {code}")
        axis = AXIS_CODES[code]
        if op == "MOVE":
            return dict(op=op, axis=axis, value=float(words[2]))
        start, stop, step = map(float, words[2:])
        return dict(op=op, axis=axis, start=start, stop=stop, step=step)
    raise ValueError("无效的队列命令 · " + line)


def check(command, pending_save, axes=STATION):
    """Validate text and UI commands identically, including SAVENEXT pairing."""
    require(isinstance(command, dict), "命令格式错误")
    op = command.get("op")
    if op in ("MOVE", "RUN"):
        require(command.get("axis") in axes.values(), "轴未配置")
        if op == "RUN":
            require(all(number(command.get(k)) for k in ("start", "stop", "step"))
                    and command["step"] != 0, "范围须为有限数，步长不能为零")
            return False
        require(number(command.get("value")), "目标位置无效")
    elif op == "SAVENEXT":
        path = command.get("directory")
        require(isinstance(path, str) and path.strip() and "\0" not in path, "保存目录无效")
        require(not pending_save, "重复的 SAVENEXT，请先执行 RUN")
        return True
    elif op == "WAIT":
        seconds = command.get("seconds")
        require(number(seconds) and 0 <= seconds <= TIMEOUT_MAX, "等待时长无效")
    else:
        require(op == "READ", "无效的队列命令")
    return pending_save


def _lines(lines, axes):
    found = False
    pending = False
    for n, raw in enumerate(lines, 1):
        line = raw.removeprefix("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        try:
            command = _parse_line(line, axes)
            pending = check(command, pending, axes)
            found = True
            yield n, command
        except ValueError as exc:
            raise ValueError(f"Line {n} · 第 {n} 行 · {exc}") from exc
    require(found, "队列没有可执行命令")
    require(not pending, "SAVENEXT 后缺少 RUN")


@dataclass(frozen=True)
class Command:
    line: int
    op: str
    axis: str
    args: tuple
    directory: Optional[str] = None

    @property
    def fixed(self):
        return self.op == "RUN" and self.args[0] == self.args[1]


def parse_queue(text):
    """The station log retains the original unbound SAVENEXT rows."""
    return [row for _, row in _lines(text.splitlines(), STATION)]


def _compile(rows):
    commands = []
    folder = None
    fields = {"WAIT": ("seconds",), "RUN": ("start", "stop", "step"),
              "MOVE": ("value",), "READ": ()}
    for line, row in rows:
        op = row["op"]
        if op == "SAVENEXT":
            folder = row["directory"]
            continue
        args = tuple(row[key] for key in fields[op])
        commands.append(Command(line, op, row.get("axis", ""), args,
                                folder if op == "RUN" else None))
        if op == "RUN":
            folder = None
    return tuple(commands)


def compile_queue(lines, axes=AXIS_CODES):
    return _compile(_lines(lines, axes))


def compile_rows(rows):
    require(isinstance(rows, (tuple, list)) and rows, "队列没有可执行命令")
    pending = False
    for line, row in enumerate(rows, 1):
        try:
            pending = check(row, pending)
        except ValueError as exc:
            raise ValueError(f"第 {line} 条命令 · {exc}") from exc
    require(not pending, "SAVENEXT 后缺少 RUN")
    return _compile(enumerate(rows, 1))


def read_queue(path):
    return path.read_text(encoding="utf-8-sig").splitlines()
