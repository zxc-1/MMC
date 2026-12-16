"""Reference math for manual scans. Operates on numbers, never table widgets."""
from dataclasses import dataclass
from math import isclose, isfinite
from operator import add, mul, sub, truediv

from measurement.method import require


def _values(data):
    require(data is not None, "请先选择参考数据")
    x, y = tuple(map(float, data["x"])), tuple(map(float, data["y"]))
    require(x and len(x) == len(y), "参考曲线的坐标与读数不完整")
    require(all(map(isfinite, x)) and all(map(isfinite, y)), "参考曲线含无效数据")
    return x, y


@dataclass(frozen=True)
class Reference:
    x: tuple
    y: tuple
    operation: int
    channels: tuple = ()
    reference_first: bool = False

    @classmethod
    def simple(cls, data, operation, *, reference_first=False):
        x, y = _values(data)
        require(operation in range(4), "请选择参考运算")
        if operation == 1 and not reference_first:
            require(all(y), "参考曲线含零分母")
        return cls(x, y, operation, reference_first=reference_first)

    @classmethod
    def dual(cls, sample, reference, sample_id, reference_id):
        require(sample_id >= 0 and reference_id >= 0 and sample_id != reference_id, "请选择两个不同的探测器")
        x, a = _values(sample)
        other, b = _values(reference)
        require(len(x) == len(other) and all(map(isclose, x, other)), "两条参考曲线坐标不一致")
        require(all(b), "参考曲线含零分母")
        ratios = tuple(map(truediv, a, b))
        require(all(ratios) and all(map(isfinite, ratios)), "参考比值无效")
        return cls(x, ratios, 1, (sample_id, reference_id))

    def scan(self):
        return ReferenceScan(self)


class ReferenceScan:
    def __init__(self, reference):
        self.reference = reference
        self.counts = {}
        self.pending = {}

    def point(self, detector, x, y):
        ref = self.reference
        if ref.channels and detector not in ref.channels:
            return None
        index = self.counts.get(detector, 0)
        require(index < len(ref.x), "扫描点数超过参考曲线")
        require(isclose(x, ref.x[index]), f"第 {index + 1} 点与参考坐标不符")
        self.counts[detector] = index + 1
        divisor = ref.y[index]
        if ref.channels:
            pair = self.pending.setdefault(index, {})
            pair[detector] = y
            if len(pair) < 2:
                return None
            del self.pending[index]
            detector, channel = ref.channels
            y, divisor = pair[detector], pair[channel] * divisor
        elif ref.reference_first:
            y, divisor = divisor, y
        if ref.operation == 1:
            require(divisor and isfinite(divisor), f"第 {index + 1} 点分母无效")
        result = (mul, truediv, add, sub)[ref.operation](y, divisor)
        require(isfinite(result), f"第 {index + 1} 点运算结果无效")
        return detector, x, result
