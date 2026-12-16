"""Manual switch requirements shared by the plan preview, runner and Qt dialog."""


def _same_sample(before, row, profile, bench=None):
    if not before or row["role"] != "B" or before["angle"] != row["angle"]:
        return False
    if profile is None:
        return "axes_deg" not in row or row["axes_deg"][0] == before["axes_deg"][0]
    from measurement.station_devices import _targets, _steps
    current = _targets(profile, before)
    target = _targets(profile, row)
    if current["sample"] != target["sample"]:
        return False
    if bench is not None:
        # A different actual step count would make the background path move the sample.
        return bench.ready and bench.pos.get("sample") == _steps(profile["axes"]["sample"], target["sample"])
    return True


def detector_only(before, row, profile=None, bench=None):
    return (_same_sample(before, row, profile, bench) and
            all(row[key] == before[key] for key in ("filter", "pol")))


def next_reference(before, row, profile=None, bench=None):
    # Measuring the background does not mean the operator changed the sample.
    if _same_sample(before, row, profile, bench):
        return dict(row, role=before["role"], placement=before["placement"])
    return row.copy()


def count_checks(rows, profile=None):
    before = {}
    checks = 0
    for row in rows:
        if not detector_only(before, row, profile):
            checks += 1
            before = next_reference(before, row, profile)
    return checks
