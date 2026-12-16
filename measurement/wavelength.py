"""A connection-local wavelength reference, measured with filter 1 in direct light."""
from contextlib import nullcontext
from decimal import Decimal
from math import exp, isfinite
from pathlib import Path
from uuid import uuid4

from measurement.method import now, require, save
from measurement.scan_grid import wavelengths
from measurement.station_devices import motion_path, validated_steps, shifted

GRID = tuple(wavelengths(158, 162, .2))
REFERENCE = 160.8
SETTINGS = dict(avg=1, instrument_avg=3, delay=0)


def peak(points):
    require(tuple(x for x, _ in points) == GRID, "校准曲线不完整")
    y = [v for _,v in points]
    require(all(map(isfinite,y)), "校准读数无效")
    high = max(y)
    i = y.index(high)
    require(0 < i < len(y)-1 and y.count(high)==1, "峰位在边缘或峰顶不唯一")
    # A second prominent maximum or weak contrast cannot justify changing the axis.
    baseline = min(y)
    span = high-baseline
    require(span > max(abs(high),abs(baseline))*0.01 and
            high-max(y[0],y[-1]) > span*.05, "峰值不明显，请检查直通光与滤光片")
    # Curvature is insensitive to a sloping background. Its median ignores
    # isolated outliers, including the peak itself.
    roughness = sorted(abs(y[j] - (y[j-1] + y[j+1])/2) for j in range(1, len(y)-1))
    noise = roughness[len(roughness)//2]
    require(span > 6*noise, "校准信号噪声过高，请检查直通光")
    shoulder = min(y[i-1], y[i+1])
    require(shoulder - baseline >= span*.15 and
            shoulder - max(y[0], y[-1]) > noise,
            "峰宽不足或峰形不连续，请检查直通光")
    for j in range(1,len(y)-1):
        if j != i and y[j] >= max(y[j-1],y[j+1]) and y[j] > baseline+span*.5:
            valley = min(y[min(i,j):max(i,j)+1])
            require(y[j]-valley < span*.1, "存在多个特征峰，请检查光路")
    return GRID[i]


def _check(cancel):
    if cancel.is_set():
        raise InterruptedError("已停止波长校准")


def _sweep(bench, correction, cancel, emit, number):
    targets = [dict(wave=shifted(nm,correction)) for nm in GRID]
    targets[0].update(sample=0,detector=180)
    if bench:
        steps = validated_steps(bench.profile,bench)
        for i,target in enumerate(targets):
            prev = steps["wave"]
            list(motion_path(bench.profile,steps,target))
            require(not i or steps["wave"]>prev,"校准步长小于电机分辨率")
    points = []
    with bench.operation() if bench else nullcontext():
        if bench:
            bench.prepare(SETTINGS)
        for nm,target in zip(GRID,targets):
            _check(cancel)
            if bench:
                bench.position(target, mechanical=True)
                value = bench.read_current(SETTINGS)
            else:
                cancel.wait(.025)
                value = 4 + 90*exp(-((target["wave"]-161)/.42)**2)
            _check(cancel)
            points.append([nm,value])
            if emit:
                emit((number,nm,value))
    return points


def measure(bench, root, cancel, operator="", emit=None):
    """At most one correction, verified by a fresh sweep before publication."""
    p = bench.profile if bench else None
    correction = bench.wave_shift if bench else 0.
    record = dict(id=uuid4().hex, started=now(), operator=operator, reference=REFERENCE,
                  machine=p["machine"] if p else "SIM", simulated=p is None,
                  calibration_id=p["calibration_id"] if p else None,
                  base_offset=p["axes"]["wave"]["offset"] if p else 0,
                  initial_correction=correction, filter=1, sample=0, detector=180,
                  sweeps=[], peaks=[])
    for attempt in (1,2):
        points = _sweep(bench,correction,cancel,emit,attempt)
        record["sweeps"].append(points)
        measured = peak(points)
        record["peaks"].append(measured)
        if measured == REFERENCE:
            break
        require(attempt == 1, f"复测峰位 {measured:g} nm，未通过校准，请核对光路")
        correction = float(Decimal(str(correction))+Decimal(str(measured))-Decimal(str(REFERENCE)))
    _check(cancel)
    record.update(correction=correction, completed=now())
    folder = Path(root)/"calibrations"
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/(record["id"]+".json"),record)
    _check(cancel)
    return record
