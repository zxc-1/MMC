"""Wavelength metadata captured at acquisition, independent of later connections."""


def describe(record):
    base = record["base_offset"]
    correction = record["correction"]
    peaks = " → ".join(f"{v:g}" for v in record["peaks"])
    return (f"波长校准 {record['id']} · {record['completed']} · 峰位 {peaks} nm · "
            f"基础 offset {base:g} nm · 补偿 {correction:+g} nm · 有效 offset {base+correction:g} nm")


def for_attempt(run, attempt):
    key = attempt.get("calibration_id")
    if not key:
        return run.get("wavelength_calibration")
    cal = run.get("calibrations", {}).get(key)
    if not cal or cal["id"] != key:
        raise ValueError("缺少本条扫描对应的波长校准记录")
    return cal


def manual_metadata(axis, profile, cal):
    base = profile["axes"][axis]["offset"] if profile else 0
    return dict(lam_0=base + (cal["correction"] if axis == "wave" and cal else 0),
                wavelength_calibration=cal)


def csv_line(cal):
    return "# " + describe(cal) + "\n" if cal else ""
