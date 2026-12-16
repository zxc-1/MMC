"""Read MMC measurement logs and detector files into a read-only report snapshot."""
import csv
import hashlib
import math
import re
import unicodedata
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from measurement.method import ROLES, grid, require
from measurement.runner import validate


_ROLES = {label: role for role, label in ROLES.items()}
_ROLES.update(直通光="Z", 背景噪声="B")
_ROLE = re.compile("|".join(_ROLES) + r"|(?<![a-z0-9])[ZFB](?![a-z0-9])", re.I)
_FILE = re.compile(r"(\d{14})_det-(-?\d+)_(\d+)\.csv", re.I)
_SIZE = re.compile(r'(.+?)[_\s]+(\d+(?:\.\d+)?)\s*(inch(?:es)?|in\.?|英寸|吋|["″]|mm|cm|毫米|厘米)', re.I)
_TRACE = re.compile(r"# (模拟数据|仪器测量|原始文件导入)( · 试测)? · Run (.+?) · (.+) v(\d+)")
_DATE = re.compile(r"(?:(?:(?:测试|测量|实验)?日期|date)[\s:_]*)?[\[(【]?(\d{8})[\])】]?", re.I)
_RANGE = re.compile(r"([+-]?\d+(?:\.\d+)?)\s*(?:nm|纳米)?\s*[-‐‑‒–—―−~〜至到]\s*(\d+(?:\.\d+)?)", re.I)


def decode_text(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def _date(text):
    match = _DATE.fullmatch(text.strip(" _"))
    require(match, f"日期格式有误，请核对 {text}")
    try:
        datetime.strptime(match[1], "%Y%m%d")
    except ValueError as exc:
        raise ValueError(f"测试日期无效 {match[1]}") from exc
    return match[1]


def _fields(value, suffix, reference=None, exported=False):
    """The detector number carries no information about the machine number."""
    prefix = re.fullmatch(r"(\d{8}|\d{6})_(.+)", value)
    day = suffix
    machine = ""
    if prefix:
        known = suffix or reference
        require(len(prefix[1]) == 8 or known, "六位日期缺少可核对的完整年月日")
        day = _date(prefix[1] if len(prefix[1]) == 8 else known[:2]+prefix[1])
        require(not suffix or suffix == day, "标题中的前后日期冲突")
        value = prefix[2]
    sized = _SIZE.fullmatch(value)
    if sized:
        value = sized[1].strip()
        unit = sized[3].lower()
        size = sized[2] + (" inch" if unit in ("inch", "inches", "in", "in.") else unit)
    elif exported and value.count("_") >= 2:
        value, size = value.rsplit("_", 1)
    else:
        raise ValueError("标题缺少可识别的样品尺寸")
    if "_" in value and (prefix or re.match(r"\d{2}_", value)):
        machine, value = value.split("_", 1)
    require(value.strip() and size.strip(), "样品名称或尺寸为空")
    return day, machine.strip(), value.strip(), size.strip()


def _title(text, path, next_date, exported):
    match = re.fullmatch(r"(.+?)[\s_:]+(\+?\d+(?:\.\d+)?)\s*[°度](.*)", text)
    require(match, "无法识别测量标题或 Scan 记录")
    angle = float(match[2])
    require(0 <= angle <= 90, "角度应在 0 至 90° 范围内")
    tail = match[3].strip() or next_date
    if next_date:
        require(_date(tail) == _date(next_date), "标题和下一行的日期冲突")
    body = re.sub(r"\s*_\s*", "_", match[1].strip())
    day, machine, sample, size = _fields(body, _date(tail) if tail else None, exported=exported)
    # A matching legacy filename may supply otherwise missing fields.
    if not (day and machine):
        filename = unicodedata.normalize("NFKC", path.stem)
        suffix = re.search(r"(?<=[°度])[\s_]*[\[(]?(\d{8})[\])]?$", filename)
        stem, _, angles = (filename[:suffix.start()] if suffix else filename).rpartition("_")
        parts = re.split(r"[\s&、,]+", angles)
        if (re.match(r"(?:\d{8}|\d{6}|\d{2})_", stem) and
                all(re.fullmatch(r"\d+(?:\.\d+)?[°度]?", x) for x in parts) and
                angle in [float(x.rstrip("°度")) for x in parts]):
            file_day, file_machine, name, dim = _fields(stem, _date(suffix[1]) if suffix else None, reference=day)
            if (name, dim) == (sample, size):
                require(not day or not file_day or day == file_day, "文件名与正文的日期冲突")
                require(not machine or not file_machine or machine == file_machine, "文件名与正文机台冲突")
                day, machine = day or file_day, machine or file_machine
    require(day, "标题缺少测试日期，无法按日期匹配 CSV")
    return (day, machine or "02", sample, size), angle


@dataclass
class _Scan:
    number: int
    pol: str
    band: tuple
    role: str
    log: str
    line: int
    attempt: str = ""


def _scan(text, path, line):
    number = re.match(r"scan\s*#?\s*(\d+)(?=$|[\s:])", text, re.I)
    require(number and int(number[1]) > 0, "Scan 编号必须为正整数")
    pols = re.findall(r"(?<![a-z])([sp]+)(?![a-z])\s*态?", text, re.I)
    require(len(pols) == 1 and pols[0].upper() in ("S", "P"), "请明确标记 S态 或 P态 偏振")
    roles = _ROLE.findall(text)
    require(len(roles) == 1, "请明确标记入射光、反射光或背景光光路")
    bands = list(_RANGE.finditer(text))
    require(len(bands) == 1 and re.match(r"\s*(nm|纳米)", text[bands[0].end():], re.I),
            "每条 Scan 需注明一个波段及 nm 单位")
    low, high = map(float, bands[0].groups())
    require(0 < low < high and math.isfinite(high), "波段范围无效")
    role = _ROLES.get(roles[0], roles[0].upper())
    return _Scan(int(number[1]), pols[0].upper(), (low, high), role, path.name, line)


def _read_log(path, *, text=None):
    if text is None:
        text = decode_text(path.read_bytes())
    lines = [(i, unicodedata.normalize("NFKC", row).strip())
             for i, row in enumerate(text.splitlines(), 1) if row.strip()]
    trace = None
    operator, batch = "未记录", ""
    sections, records = [], []
    skip_date = False
    repeat = None
    for i, (line, row) in enumerate(lines):
        try:
            if skip_date:
                skip_date = False
            elif _TRACE.fullmatch(row):
                require(not trace and not sections, "重复或错位的 Run 标记")
                trace = row
            elif row.startswith("# Attempt "):
                require(records and not records[-1].attempt, "Attempt 标记没有对应 Scan")
                records[-1].attempt = row[len("# Attempt "):]
            elif match := re.fullmatch(r"#\s*第\s*(\d+)\s*次", row):
                require(repeat is None, "复测序号重复")
                repeat = int(match[1])
            elif row.startswith("# 操作员 ") and " · 批次 " in row:
                operator, batch = row[len("# 操作员 "):].split(" · 批次 ", 1)
                if batch == "未填":
                    batch = ""
            elif row.startswith(("#", "//", "备注", "说明")):
                continue
            elif row.lower().startswith("scan"):
                require(sections, "Scan 之前缺少测量标题")
                records.append(_scan(row, path, line))
            else:
                next_row = lines[i+1][1] if i+1 < len(lines) else ""
                skip_date = bool(_DATE.fullmatch(next_row))
                identity, angle = _title(row, path, next_row if skip_date else "", trace)
                records = []
                sections.append((identity, angle, repeat, records))
                repeat = None
        except ValueError as exc:
            raise ValueError(f"{path.name} 第 {line} 行 · {exc}") from exc
    require(sections and repeat is None and all(s[-1] for s in sections), f"{path.name} 缺少 Scan 记录")
    return (trace, operator, batch), sections


def _files(folder, day, requested):
    require(folder.is_dir(), "请选择 det CSV 所在目录")
    candidates = defaultdict(list)
    for path in sorted(folder.rglob("*")):
        match = _FILE.fullmatch(path.name)
        if not match or not match[1].startswith(day) or not path.is_file():
            continue
        number = int(match[3]) + 1
        if number in requested:
            try:
                datetime.strptime(match[1], "%Y%m%d%H%M%S")
            except ValueError as exc:
                raise ValueError(f"{path.name} 的测量时间无效") from exc
            candidates[number].append(path)
    for number in requested:
        paths = candidates[number]
        require(paths, f"Scan {number} 缺少 {day} 当天序号为 {number-1} 的 CSV")
        first = paths[0]
        if len(paths) > 1:
            data = first.read_bytes()
            require(all(p.name == first.name and p.read_bytes() == data for p in paths[1:]),
                    f"Scan {number} 有多份不同的 CSV 候选，请核对时间及探测器")
    return {number: paths[0] for number, paths in candidates.items()}


def _curve(path, record, trace):
    raw = path.read_bytes()
    points = []
    csv_trace, attempt = None, ""
    for line, text in enumerate(decode_text(raw).splitlines(), 1):
        row = text.strip()
        if not row:
            continue
        if row.startswith("#"):
            if _TRACE.fullmatch(row):
                csv_trace = unicodedata.normalize("NFKC", row)
            elif row.startswith("# Attempt "):
                attempt = row[len("# Attempt "):]
            continue
        # MMC 0.9.7 could write the second half of its calibration header alone.
        if not points and re.fullmatch(r"lambda_0 \(nm\): [+-]?\d+\.\d+", row):
            continue
        try:
            x, y = map(float, next(csv.reader([row], strict=True)))
            require(math.isfinite(x) and math.isfinite(y), "非有限值")
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"{path.name} 第 {line} 行应有两列有限数值") from exc
        points.append((x, y))
    require((csv_trace, attempt) == (trace, record.attempt), f"{path.name} 的 Run 或 Attempt 与 TXT 不符")
    points.sort()
    low, high = (Decimal(str(n)) for n in record.band)
    require(len(points) >= 2, f"{path.name} 缺少波长数据")
    step = (high-low)/(len(points)-1)
    require(low + Decimal(str(float(step)))*(len(points)-1) == high, f"{path.name} 波长步长无效")
    row = dict(start=record.band[0], stop=record.band[1], step=float(step), count=len(points))
    try:
        validate(row, points)
    except ValueError as exc:
        raise ValueError(f"{path.name} 波长网格无效 · {exc}") from exc
    nominal = grid(row)
    deviation = max(abs(x-nm) for (x, _), nm in zip(points, nominal))
    aligned = [(nm, y) for nm, (_, y) in zip(nominal, points)]
    return aligned, row, hashlib.sha256(raw).hexdigest(), deviation


def _assemble(sections, metadata, folder):
    trace, operator, batch = metadata
    identity = sections[0][0]
    day, machine, sample, size = identity
    counts = Counter()
    bands = sorted({r.band for _, _, _, records in sections for r in records})
    require(all(a[1] <= b[0] for a, b in zip(bands, bands[1:])), "波段范围重叠")
    used = {}
    for key, angle, repeat, records in sections:
        require(key == identity, "请按相同日期、机台、样品和尺寸分批导入")
        counts[angle] += 1
        require(repeat is None or repeat == counts[angle], f"{angle:g}° 复测序号与记录顺序不符")
        slots = set()
        for r in records:
            slot = r.band, r.pol, r.role
            require(slot not in slots, f"{r.log} 第 {r.line} 行光路重复，请为复测另写标题")
            slots.add(slot)
            if r.number in used:
                require(r.role == "Z" and used[r.number] == slot,
                        f"Scan {r.number} 仅可复用同偏振、同波段的入射光")
            used[r.number] = slot
        for band in bands:
            for pol in "SP":
                for role, label in ROLES.items():
                    require((band, pol, role) in slots, f"{angle:g}° 缺少 {pol} 态 {band[0]:g}-{band[1]:g} nm {label}")
    require(len(set(counts.values())) == 1, "各角度复测次数不一致，请分批导入")
    require(len(sections)*len(bands)*6 <= 5000, "超过单次 5000 条扫描上限")
    files = _files(folder, day, used)
    plan, selected, series = [], [], []
    steps, repeats = {}, Counter()
    total = 0
    for _, angle, _, records in sections:
        repeats[angle] += 1
        detectors = {int(_FILE.fullmatch(files[r.number].name)[2]) for r in records}
        require(len(detectors) == 1, f"{angle:g}° 同一组记录混用了多个探测器")
        for r in records:
            index = len(plan)
            path = files[r.number]
            points, row, digest, deviation = _curve(path, r, trace)
            step = row["step"]
            total += len(points)
            require(total <= 2000000, "超过单次 200 万点上限")
            require(steps.setdefault(r.band, step) == step, f"{path.name} 同一波段的波长网格步长不一致")
            plan.append(dict(angle=angle, repeat=repeats[angle], band=bands.index(r.band),
                             pol=r.pol, role=r.role, **row))
            selected.append(dict(id=r.attempt or f"TXT-{index+1}-Scan{r.number}", index=index,
                                 state="valid", path=path.relative_to(folder).as_posix(),
                                 original=path.name, source_sha256=digest, sha256=digest, max_nm_error=deviation,
                                 scan=r.number, log=r.log, line=r.line, detector=next(iter(detectors))))
            series.append(points)
    require(len({a["id"] for a in selected}) == len(plan), "重复的 Attempt 标记")
    stamp = datetime.strptime(min(p.name[:14] for p in files.values()), "%Y%m%d%H%M%S")
    source = _TRACE.fullmatch(trace) if trace else None
    recipe = dict(name=source[4] if source else "历史测量", version=int(source[5]) if source else 1,
                  angles=sorted(counts), repeats=max(counts.values()), low=None, high=None,
                  bands=[[*band, steps[band], "未记录"] for band in bands])
    run = dict(id="import-"+uuid.uuid4().hex[:12], source_run=source[3] if source else None,
               source="file", legacy=True, mode="SIM" if source and source[1] == "模拟数据" else "LIVE",
               trial=bool(source and source[2]), created=stamp.isoformat(), started=stamp.isoformat(),
               sample=sample, size=size, machine=machine, operator=operator, batch=batch,
               recipe=recipe, plan=plan, selected=selected)
    return run, series


def read_measurements(txt_paths: list[Path], directory: Path):
    """Load a single sample without opening a session, writing files or importing Qt."""
    try:
        require(txt_paths, "请先选择测量记录 TXT")
        sections, metadata = [], None
        for path in txt_paths:
            source, blocks = _read_log(Path(path))
            require(not metadata or metadata == source, "不同 Run 或操作记录请分批导入")
            metadata = source
            sections.extend(blocks)
        return _assemble(sections, metadata, Path(directory))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{exc}。请核对原记录的日期、机台和 Scan 编号后重新选择。") from exc
