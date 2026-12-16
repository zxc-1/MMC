"""Turn a text Scan sheet into an editable method without importing detector values."""
from itertools import permutations
from math import isfinite
from pathlib import Path
import re
import unicodedata

from measurement.method import plan, require, template
from measurement.filters import filter_for


_NUMBER = r"([+-]?\d+(?:\.\d+)?)"
_HEAD = re.compile(r"scan\s*#?\s*\d+[\s:]*" + _NUMBER + r"\s*[°度]\s*" +
                   _NUMBER + r"\s*[°度]\s*[PS]\s*态?\s*\(\s*" + _NUMBER + r"\s*[°度]\s*\)", re.I)
_SLITS = re.compile(r"Entrance\s+slit\s*" + _NUMBER + r"\s*mm\s+Exit\s+slit\s*" +
                    _NUMBER + r"\s*mm", re.I)


def _common(mapping, key, value, line, field):
    require(mapping.setdefault(key, value) == value, f"第 {line} 行 · {field}不一致")


_STEP = re.compile(r"(?:步长|\bstep(?:\s+size)?\b)\s*[:=]?\s*", re.I)
_VALUE = re.compile(r"(\d+(?:\.\d+)?)(?:\s*(?:nm|纳米))?(?=$|[\s,;，。()])", re.I)


def _step(text, line):
    marks = list(_STEP.finditer(text))
    if not marks:
        return None
    message = f"第 {line} 行 · 无法识别波长步长，请使用 nm"
    match = _VALUE.match(text, marks[0].end())
    require(len(marks) == 1 and match, message)
    tail = text[match.end():].lstrip()
    if not match[0].lower().endswith(("nm", "纳米")):
        require(not re.match(r"[a-zA-ZµμÅ%/]|毫米|微米|厘米|米", tail), message)
    value = float(match[1])
    require(isfinite(value) and value > 0, message)
    return value


def read_recipe(path):
    from measurement.legacy_import import decode_text, _read_log
    path = Path(path)
    require(path.suffix.lower() in (".txt", ".txtc"), "请选择 TXT 或 TXTC 测试记录")
    require(path.stat().st_size <= 4*1024*1024, "测试记录超过 4 MB")
    try:
        text = unicodedata.normalize("NFKC", decode_text(path.read_bytes()))
    except UnicodeError as exc:
        raise ValueError("无法解码文本，请使用 UTF-8、UTF-16 BOM 或 GB18030") from exc
    require("\0" not in text, "仅支持文本测试记录")
    lines = text.splitlines()
    _, sections = _read_log(path, text=text)
    identity = sections[0][0]
    day, _, sample, size = identity
    positions, polarizers, slit_values = {}, {}, {}
    numbers, keys = set(), set()
    steps, defaults = {}, {}
    for number, content in enumerate(lines, 1):
        head_line = content.lstrip("# \t")
        if re.match(r"scan\s*#?\s*\d+", head_line, re.I):
            break
        if _STEP.match(head_line):
            _common(defaults, "step", _step(head_line, number), number, "全局波长步长")
    records = []
    for name, angle, repeat, scans in sections:
        require(name == identity and repeat in (None, 1), "一次只导入同一样品的一轮完整测试")
        for scan in scans:
            line = scan.line
            require(scan.number not in numbers, f"第 {line} 行 · Scan 编号重复")
            numbers.add(scan.number)
            key = (angle, scan.pol, *scan.band, scan.role)
            require(key not in keys, f"第 {line} 行 · 同一测试条件重复")
            keys.add(key)
            content = lines[line-1].strip()
            value = _step(content, line)
            if value is not None:
                _common(steps, scan.band, value, line, "波长步长")
            head = _HEAD.match(content)
            slits = _SLITS.search(content)
            require(head, f"第 {line} 行 · 请注明样品轴、探测器轴及偏振器角度")
            require(slits, f"第 {line} 行 · 请注明入口和出口狭缝 (mm)")
            x, y, polarizer = map(float, head.groups())
            widths = list(map(float, slits.groups()))
            require(all(map(isfinite, (x,y,polarizer,*widths))) and min(widths)>0,
                    f"第 {line} 行 · 角度或狭缝无效")
            _common(positions, (angle, scan.role), [x,y], line, "光路位置")
            _common(polarizers, scan.pol, polarizer, line, "偏振器角度")
            _common(slit_values, "slits", widths, line, "狭缝宽度")
            records.append(dict(angle=angle, role=scan.role, pol=scan.pol, start=scan.band[0],
                                stop=scan.band[1], source_scan=scan.number, axes_deg=[x,y],
                                polarizer=polarizer))
    angles = list(dict.fromkeys(row["angle"] for row in records))
    pols = list(dict.fromkeys(row["pol"] for row in records))
    roles = list(dict.fromkeys(row["role"] for row in records))
    bands = sorted(set((row["start"],row["stop"]) for row in records))
    require(len(records) == len(angles)*len(bands)*6, "记录不完整，请核对每段 S、P 的入射、反射和背景光")
    recipe = template()
    title = " / ".join(f"{a:g}°" for a in angles)
    recipe.update(name=f"{sample} {size} · {title} · {day}", product=sample, angles=angles,
                  pols=pols, roles=roles, notes=f"来自 {path.name}　入口 / 出口狭缝 {widths[0]:g} / {widths[1]:g} mm",
                  bands=[[a,b,steps.get((a,b),defaults.get("step",1)),filter_for(a,b)] for a,b in bands])
    # Do not silently reorder Scan numbers, even if their numeric order looks natural.
    for order in permutations(recipe["order"]):
        recipe["order"] = list(order)
        if all(_key(a) == _key(b) for a,b in zip(plan(recipe), records)):
            break
    else:
        raise ValueError("记录行序与配方的分组顺序不一致，请核对原文件")
    recipe.update(record=dict(file=path.name, day=day, sample=sample, size=size,
                              slits=widths, rows=records), record_verified=False)
    return recipe


def _key(row):
    return tuple(row[k] for k in ("angle","pol","start","stop","role"))


def attach_record(record, rows):
    """Bind by measurement conditions, including after a sequence edit."""
    by_key = {_key(row): row for row in record["rows"]}
    for row in rows:
        src = by_key.get(_key(row))
        require(src, "导入记录没有该角度或波段，请核对原始范围")
        row.update(source_scan=src["source_scan"], axes_deg=list(src["axes_deg"]),
                   polarizer=src["polarizer"])
