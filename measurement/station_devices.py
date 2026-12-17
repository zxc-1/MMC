"""Profile validation and motion planning for the verified station.

Protocol reference: MMC 0.9.7, Copyright (C) 2023 Mit Bailey, GPL-3.0-or-later.
Movement estimates start at manually witnessed references, never encoder values.
"""
import math
from decimal import Decimal
import re
from datetime import date

from measurement.method import grid, plan as compile_plan, require, require_verified_record


AXES = ("wave", "sample", "detector")
PARK = dict(wave=0., sample=0., detector=180.)
CHECKS = ("ports", "initial_reference", "wavelength", "axis_direction", "paths",
          "return_motion", "stop", "timing", "meter")


def number(v):
    return type(v) in (float, int) and math.isfinite(v)


def _hardware(p):
    require(p["enabled"] is True, "机台尚未验收，自动运动已禁用")
    for key in ("machine","calibration_id","verified_by","meter_serial"):
        v = p[key]
        require(isinstance(v,str) and v.strip() and v.strip()==v, f"待填写 {key}")
    require(date.fromisoformat(p["valid_until"])>=date.today(), "机台校准已到期")
    require(p["position_source"] == "verified_open_loop", "定位方式未经验证")
    for check in CHECKS:
        require(p["checks"][check] is True, "验收记录缺项 · " + check)
    ports = [p["ports"][k] for k in ("main", "rotation", "meter")]
    require(len(set(ports)) == 3 and all(re.fullmatch(r"COM[1-9][0-9]{0,3}",v) for v in ports),
            "三个控制器须分别指定独立的 COM 端口")
    require(number(p["sign"]) and p["sign"] in (1,-1), "请核对信号方向")
    require(type(p.get("parallel_axes", False)) is bool, "并行定位核验标志无效")
    require(sorted(p["order"])==sorted(AXES), "请核对三轴执行顺序")
    for name in AXES:
        a = p["axes"][name]
        idx = a["axis"]
        require(idx is None if name == "wave" else type(idx) is int and 0 <= idx <= 3,
                "轴索引无效 · "+name)
        for k in ("steps","minimum","maximum","offset","velocity","backlash","max_move","timeout"):
            require(number(a[k]),f"{name} 参数无效 · {k}")
        require(a["minimum"] < a["maximum"] and a["steps"]>0 and a["max_move"]>0 and
                type(a["velocity"]) is int and 0 < a["velocity"] <= 60000 and
                type(a["backlash"]) is int and 0 <= a["backlash"] and 0 < a["timeout"] <= 600,
                "核对行程、速度、回程、换算和时限 · "+name)
        require(_steps(a, a["minimum"]) < _steps(a, a["maximum"]),
                "行程内没有有效的步进区间 · " + name)
        _steps(a,p["initial"][name])
    require(p["axes"]["sample"]["axis"]!=p["axes"]["detector"]["axis"],"旋转轴重复")


def _steps(axis, value):
    require(number(value) and axis["minimum"] <= value <= axis["maximum"],
            f"机械位置未指定或越界 · {value}")
    n = (Decimal(str(value)) + Decimal(str(axis["offset"])))*Decimal(str(axis["steps"]))
    require(math.isfinite(n) and abs(n)<2**31, "换算结果超出范围")
    return int(n)


def _segments(axis, current, value):
    target = _steps(axis,value)
    segments = [target]
    if target < current and axis["backlash"]:
        segments.insert(0,target-axis["backlash"])
    for pos in segments:
        require(_steps(axis,axis["minimum"]) <= pos <= _steps(axis,axis["maximum"]),
                "回程补偿越界")
        delta = pos-current
        max_steps = Decimal(str(axis["max_move"])) * Decimal(str(axis["steps"]))
        require(abs(delta) <= max_steps and abs(delta)<2**31,
                "移动距离超过单次允许行程")
        if delta:
            yield pos, delta
        current = pos


def _targets(p, row):
    matches = [v for v in p["positions"] if v["angle"]==row["angle"]]
    require(len(matches)==1, f"请核对 {row['angle']}° 的唯一位置表")
    s, d = matches[0][row["role"]]
    if "axes_deg" in row:
        require([s,d] == row["axes_deg"], f"Scan{row['source_scan']} 与核验机台位置表不符")
    return dict(wave=row["start"], sample=s, detector=d)


def motion_path(p, prev, targets):
    """Plan each requested axis in approved order. Only advance a planning copy."""
    require(targets and all(key in AXES for key in targets), "机台未配置指定轴")
    for key in p["order"]:
        if key not in targets:
            continue
        axis = p["axes"][key]
        for pos,delta in _segments(axis,prev[key],targets[key]):
            yield key,pos,delta
            prev[key]=pos


def shifted(value, correction):
    return float(Decimal(str(value))+Decimal(str(correction))) if correction else value


def apply_shift(targets, correction):
    if correction and "wave" in targets:
        return dict(targets, wave=shifted(targets["wave"],correction))
    return targets


def _path(p,row,prev,correction=0):
    targets = apply_shift(_targets(p,row),correction)
    wave = p["axes"]["wave"]
    step_steps = Decimal(str(row["step"])) * Decimal(str(wave["steps"]))
    max_steps = Decimal(str(wave["max_move"])) * Decimal(str(wave["steps"]))
    require(step_steps >= 1,"波长步长小于一个电机步")
    yield from motion_path(p, prev, targets)
    last=prev["wave"]
    for nm in grid(row)[1:]:
        target=_steps(wave,shifted(nm,correction))
        require(target>last,"主轴步进分辨率不足，存在重复位置")
        require(target-last <= max_steps and target-last < 2**31,
                "波长步长超过允许行程")
        last=target


def _initial(p):
    return {key:_steps(p["axes"][key],p["initial"][key]) for key in AXES}


def validated_steps(profile, bench=None):
    """Validate hardware offline and snapshot the session's current motor steps."""
    try:
        _hardware(profile)
        if bench is None:
            return _initial(profile)
        require(bench.ready and bench.profile == profile == bench._reference,
                "机台档案与已连接设备不一致或位置未确认")
        steps = bench.pos.copy()
        for key in AXES:
            axis = profile["axes"][key]
            require(type(steps.get(key)) is int and _steps(axis, axis["minimum"]) <= steps[key]
                    <= _steps(axis, axis["maximum"]), "开环位置无效 · " + key)
        return steps
    except (KeyError, IndexError, AttributeError, TypeError, OverflowError) as exc:
        raise ValueError("机台配置缺失或格式错误 · "+str(exc)) from exc


def validate_profile(profile,recipe,plan,bench=None,*,indices=None):
    """Verify the operator's profile, immutable plan, turnaround and scan limits offline."""
    try:
        require_verified_record(recipe)
        prev = validated_steps(profile, bench)
        require(2 <= recipe["instrument_avg"] <= 20,"KI 6485 的平均次数须为 2 至 20")
        require(compile_plan(recipe)==plan, "实际计划与配方不一致")
        correction = getattr(bench,"wave_shift",0)
        if indices is None:
            rows = plan
        else:
            rows = [plan[i] for i in indices]
        for row in rows:
            list(_path(profile,row,prev,correction))
            prev["wave"] = _steps(profile["axes"]["wave"],shifted(row["stop"],correction))
    except (KeyError, IndexError, AttributeError, TypeError, OverflowError) as exc:
        raise ValueError("机台配置缺失或格式错误 · "+str(exc)) from exc


def position_summary(profile):
    ref = profile["initial"]
    return (f"机台 {profile['machine']} · 校准 {profile['calibration_id']} · 已验收开环定位\n"
            f"起始波长 {ref['wave']} nm　样品 {ref['sample']}°　探测器 {ref['detector']}°\n"
            "须人工核实三轴起点及静止状态，运行位置为开环估算，不具备编码器回读。")


def target_summary(profile,row):
    tg = _targets(profile,row)
    return (f"样品轴 {tg['sample']}°　探测器轴 {tg['detector']}°　"
            f"主轴 {tg['wave']} 至 {row['stop']} nm")
