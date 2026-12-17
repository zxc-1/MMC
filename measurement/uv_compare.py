"""Exact-wavelength VUV / UV comparison for Cary-style reflectance CSV files."""
import csv
import io
import math
import re
import unicodedata
from pathlib import Path

from measurement.legacy_import import decode_text
from measurement.method import require
from measurement.reporting import results


_AXIS = re.compile(r"(?:wave\s*length|波长)(?:\s*\(?\s*/?\s*nm\s*\)?)?", re.I)
_TITLE = re.compile(r"(.+?)[\s_]+(AVE|S|P)(?:态)?[\s_]+(\d+(?:\.\d+)?)\s*[°度]?"
                    r"(?:[\s_]+(\d+(?:\.\d+)?)\s*[°度]?)?", re.I)
_FOOTER = re.compile(r"^(?:Collection Time|Operator Name|Scan Version|Parameter List|Method Log)\b", re.I)


def _normalize(name):
    name = unicodedata.normalize("NFKC", name).strip().casefold()
    name = re.sub(r"[\s_]+", " ", name)
    return re.sub(r"(\d)\s*inch$", r"\1 inch", name)


def _columns(run, titles, headings):
    axes = [i for i, text in enumerate(headings) if _AXIS.fullmatch(text)]
    require(axes and not any(headings[:axes[0]]), "需要 Wavelength 和 %R 列头")
    samples = {_normalize(run["sample"]), _normalize(run["sample"]+" "+run["size"])}
    columns, geometry = {}, {}
    for x, end in zip(axes, axes[1:]+[len(headings)]):
        signals = [i for i in range(x+1, end) if headings[i]]
        require(signals, f"第 {x+1} 列波长缺少 %R 测量列")
        for y in signals:
            title = titles[y] or (titles[x] if y == x+1 else "")
            if re.match(r"^(baseline\b|基线)", title, re.I):
                continue
            unit = re.sub(r"[\s()]", "", headings[y]).upper()
            if unit in ("%T", "T%", "TRANSMITTANCE%", "透射率%"):
                continue
            require(unit in ("%R", "R%", "REFLECTANCE%", "反射率%"), f"第 {y+1} 列需要反射率 %R")
            match = _TITLE.fullmatch(title)
            require(match, f"标题「{title}」需含样品、偏振 S/P/AVE 和角度")
            sample, pol, angle = _normalize(match[1]), match[2].upper(), float(match[3])
            require(sample in samples, f"UV 样品或尺寸与测量记录不符 · {title}")
            require(angle in run["recipe"]["angles"], f"UV 角度与测量记录不符 · {title}")
            require((angle, pol) not in columns, f"UV 角度和偏振重复 · {title}")
            reflection = float(match[4]) if match[4] else None
            require(geometry.setdefault(angle, reflection) == reflection, f"UV 反射角不一致 · {title}")
            columns[angle, pol] = x, y
    require(columns, "UV 文件缺少样品反射率 %R 曲线")
    return columns


def _number(text, row, col):
    try:
        number = float(text)
        require(math.isfinite(number), "非有限值")
        return number
    except ValueError as exc:
        raise ValueError(f"第 {row} 行第 {col+1} 列应为有限数值") from exc


def _spectra(run, path):
    text = decode_text(path.read_bytes())
    header = next(
        (row for row in text.splitlines()
         if re.search(r'(?:^|[;,\t])\s*"?(?:wave\s*length|波长)(?:\s*\(?\s*/?\s*nm\s*\)?)?"?(?:$|[;,\t])',
                      unicodedata.normalize("NFKC", row), re.I)),
        "",
    )
    separator = next((c for c in (";", "\t", ",") if c in header), ",")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator, strict=True)
    titles = []
    for fields in reader:
        row = [unicodedata.normalize("NFKC", s).strip() for s in fields]
        if any(_AXIS.fullmatch(text) for text in row):
            columns = _columns(run, titles + [""]*len(row), row)
            width = len(row)
            break
        titles = row
    else:
        raise ValueError("未找到 Wavelength 和 %R 列头")
    curves = {key: {} for key in columns}
    footer = None
    for fields in reader:
        line = reader.line_num
        row = [unicodedata.normalize("NFKC", s).strip() for s in fields]
        if not any(row):
            continue
        # Cary repeats the sample title, then appends instrument settings. A
        # later spectral row means this was a malformed data row, not a footer.
        if len(row) == 1 and (_FOOTER.match(row[0]) or row[0] in titles):
            footer = footer or line
        if footer:
            numeric_pair = False
            for _, (x, y) in columns.items():
                if x < len(row) and y < len(row) and row[x] and row[y]:
                    try:
                        float(row[x])
                        float(row[y].removesuffix("%"))
                        numeric_pair = True
                        break
                    except ValueError:
                        pass
            require(not numeric_pair, f"第 {footer} 行仪器日志打断测量数据")
            continue
        require(not any(row[width:]), f"第 {line} 行超出列头范围")
        row.extend([""]*(width-len(row)))
        for key, (x, y) in columns.items():
            if not row[x] and not row[y]:
                continue
            nm = _number(row[x], line, x)
            require(nm > 0, f"第 {line} 行波长必须大于零")
            require(nm not in curves[key], f"第 {line} 行重复波长 {nm:g} nm")
            value = _number(row[y].removesuffix("%"), line, y) if row[y] else None
            curves[key][nm] = value
    return curves


def compare_csv(run, series, path):
    """Append UV S, P, AVE (%) and VUV−UV AVE (percentage points) to results rows."""
    path = Path(path)
    try:
        curves = _spectra(run, path)
        rows, matched = [], False
        for row in results(run, series):
            angle, _, _, nm, _, _, vuv = row
            s, p, ave = (curves.get((angle, key), {}).get(nm) for key in ("S", "P", "AVE"))
            if (angle, "AVE") not in curves and s is not None and p is not None:
                ave = s/2 + p/2
            if any(x is not None for x in (s, p, ave)):
                matched = True
            delta = None if ave is None or vuv is None else vuv-ave
            require(delta is None or math.isfinite(delta), f"{nm:g} nm 反射率差值超限")
            rows.append((*row, s, p, ave, delta))
        require(matched, "UV 与 VUV 没有同波长的有效测量值")
        return rows
    except (OSError, ValueError, csv.Error) as exc:
        raise ValueError(f"{path.name} · {exc}。请核对样品、尺寸、角度及 %R 列后重新选择。") from exc
