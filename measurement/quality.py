"""Screening flags shared by Run review and the native workbook."""
from math import isfinite

# Provisional screening thresholds. The current ratio is unit independent.
MIN_RELATIVE_SIGNAL = 1e-4
BOUNDARY_TOLERANCE_PP = 2.0


def reflectance(z, f, b):
    denominator = z-b
    if (not isfinite(denominator) or
            abs(denominator) <= MIN_RELATIVE_SIGNAL * max(abs(z), abs(f), abs(b))):
        return None
    value = (f-b)/denominator*100
    return value if isfinite(value) else None


def boundary_checks(rows):
    """Compare paired endpoints separately by angle, repetition and polarization."""
    previous = {}
    for row in rows:
        nm = row[3]
        if nm not in (220, 300):
            continue
        key = row[0], row[1], nm
        prior = previous.get(key)
        previous[key] = row
        if not prior or prior[2]+1 != row[2]:
            continue
        details, review = [], False
        for name, a, b in zip(("S", "P", "AVE"), prior[4:7], row[4:7]):
            if a is None or b is None:
                details.append(f"{name} 缺测")
                review = True
            else:
                diff = abs(a-b)
                review |= diff > BOUNDARY_TOLERANCE_PP
                details.append(f"{name} {diff:.2f}")
        status = "需复核" if review else "一致"
        label = f"{nm:g} nm 交界 · {status} · 差值（百分点） " + " / ".join(details)
        yield nm, review, label


def summary(rows, recipe):
    values = [row[6] for row in rows if row[6] is not None]
    lo, hi = recipe["low"], recipe["high"]
    text = f"AVE 有效 {len(values)} / {len(rows)} 点"
    if values:
        text += f"    {min(values):.3f}% 至 {max(values):.3f}%"
    if lo is not None or hi is not None:
        bad = sum((lo is not None and x < lo) or (hi is not None and x > hi) for x in values)
        text += f"    超出规格 {bad} 点"
    flagged = sum(review for _, review, _ in boundary_checks(rows))
    if flagged:
        text += f"    {flagged} 处交界需复核"
    return text
