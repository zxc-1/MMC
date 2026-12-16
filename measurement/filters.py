"""The three installed filters. A shared endpoint is acquired with both filters."""
import re
from unicodedata import normalize
from math import isfinite

RANGES = ((120,220,"滤光片 1"), (220,300,"滤光片 2"), (300,350,"滤光片 3"))


def segments(start, stop, step=1):
    if not (isfinite(start) and isfinite(stop) and 120 <= start < stop <= 350):
        raise ValueError("请在 120–350 nm 范围内设置起止波长")
    return [[max(start,low),min(stop,high),step,name]
            for low,high,name in RANGES if start < high and stop > low]


def filter_for(start, stop):
    parts = segments(start,stop)
    if len(parts) != 1:
        raise ValueError("波段跨越滤光片范围，请在 220 或 300 nm 处分段")
    return parts[0][3]


def installed_filter(start, stop, label):
    """Resolve old labels against the installed slot, independent of spacing."""
    expected = filter_for(start, stop)
    index = next(i for i, entry in enumerate(RANGES, 1) if entry[2] == expected)
    alias = re.fullmatch(r"(?:滤光片|滤片|filter|f)?\s*([123ABC])", normalize("NFKC", label).strip(), re.I)
    if alias:
        slot = "123ABC".index(alias[1].upper()) % 3 + 1
        if slot != index:
            raise ValueError("滤光片与波段不匹配")
    else:
        raise ValueError("无法识别滤光片编号")
    return index, expected
