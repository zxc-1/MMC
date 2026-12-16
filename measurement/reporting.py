"""Export one frozen run to an independent, offline MMC-Reflectance report."""
from utilities.scan_files import publish_csv
from measurement.quality import reflectance
import json
import math
import re
import tempfile
import uuid
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path


ROLE = {"Z": "入射光", "F": "反射光", "B": "背景光"}


def _curves(run, series):
    recipe = run["recipe"]
    plan = run["plan"]
    bands = recipe["bands"]
    if len(series) != len(plan) or not series:
        raise ValueError("扫描条数与计划不符")
    curves = {}
    for step, curve in zip(plan, series):
        band = step["band"]
        key = step["angle"], step["repeat"], band, step["pol"], step["role"]
        if key in curves or not 0 <= band < len(bands):
            raise ValueError("光路重复或波段无效")
        a, b, d = (Decimal(str(x)) for x in bands[band][:3])
        if not curve or not 0 < a < b or d <= 0 or a + d * (len(curve)-1) != b:
            raise ValueError("点数或首尾波长不符合配方")
        for i, (nm, signal) in enumerate(curve):
            if not math.isfinite(signal) or not math.isclose(
                    nm, float(a+d*i), rel_tol=0, abs_tol=1e-9):
                raise ValueError(f"第 {i+1} 点波长或信号无效")
        curves[key] = curve
    expected = {(angle, repeat, band, pol, role)
                for angle in recipe["angles"] for repeat in range(1, recipe["repeats"]+1)
                for band in range(len(bands)) for pol in "SP" for role in ROLE}
    if curves.keys() != expected:
        raise ValueError("缺少必需的角度、偏振、波段或光路")
    return curves


def results(run, series):
    """Small desktop preview, verified against the embedded JS engine."""
    curves = _curves(run, series)
    rows = []
    for key in sorted({k[:3] for k in curves}):
        grid = curves[key + ("S", "Z")]
        for i, (nm, _) in enumerate(grid):
            s, p = (reflectance(*(curves[key+(pol, r)][i][1] for r in "ZFB")) for pol in "SP")
            ave = None
            if s is not None and p is not None:
                ave = (s+p)/2 if math.isfinite(s+p) else s/2+p/2
            rows.append((*key, nm, s, p, ave))
    return rows


def _one_line(value):
    return re.sub(r'[\x00-\x1f\x7f]+', " ", str(value)).strip()


def _plain(value):
    return format(Decimal(str(value)).normalize(), "f")


def _payload(run, series):
    _curves(run, series)
    selected = run["selected"]
    if len(selected) != len(series) or any(not a or not a.get("id") for a in selected):
        raise ValueError("存在尚未确认的扫描")
    if len({a["id"] for a in selected}) != len(selected):
        raise ValueError("有效尝试编号重复")
    if any(a.get("index", i) != i or a.get("state", "valid") != "valid"
           for i, a in enumerate(selected)):
        raise ValueError("选定的采集记录与当前计划不匹配，或采集未成功")
    r = run["recipe"]
    stamp = datetime.fromisoformat(run.get("started", run["created"])).strftime("%Y%m%d%H%M%S")
    date = stamp[:8]
    simulated = run["mode"] == "SIM"
    kind = "模拟数据" if simulated else ("原始文件导入" if run.get("source") == "file" else "仪器测量")
    if run.get("trial"):
        kind += " · 试测"
    trace = _one_line(f"{kind} · Run {run['id']} · {r['name']} v{r['version']}")
    sample, size, machine = (_one_line(run[k]) for k in ("sample", "size", "machine"))
    identity = (date, machine, sample, size)
    title = "_".join(identity)
    angles = "&".join(_plain(a)+"°" for a in sorted(r["angles"]))
    short = re.sub(r'[<>:"/\\|?*]', "_", f"{title}_{angles}")[:95].rstrip(". ")
    operation = _one_line(f"操作员 {run['operator']} · 批次 {run.get('batch') or '未填'}")
    lines = ["# " + trace, "# " + operation, "# MMC Identity " + json.dumps(identity, ensure_ascii=True)]
    scans, sections = [], defaultdict(list)
    for i, (step, points, chosen) in enumerate(zip(run["plan"], series, selected)):
        scan = {key:step[key] for key in ("angle", "repeat", "pol", "band", "role")}
        start, stop, delta = r["bands"][scan["band"]][:3]
        raw = (f"Scan{i+1}  {scan['pol']}态  {_plain(start)}-{_plain(stop)} nm  "
               f"{ROLE[scan['role']]}  步长 {_plain(delta)} nm")
        scan.update(name=f"{stamp}_det-0_{i}.csv", raw=raw, points=points,
                    attempt=chosen["id"], sha256=chosen["sha256"])
        scans.append(scan)
        sections[scan["angle"], scan["repeat"]].append(scan)
    for (angle, repeat), records in sorted(sections.items()):
        lines.extend(("", f"# 第 {repeat} 次", f"{title}_{_plain(angle)}°"))
        for record in records:
            lines.append(record["raw"])
            record["line"] = len(lines)
            lines.append("# Attempt " + _one_line(record["attempt"]))
    return dict(trace=trace, run=run["id"], kind=kind, simulated=simulated,
                operation=operation, sample=sample, size=size, machine=machine, date=date,
                logName=short+".txt", log="\n".join(lines)+"\n", scans=scans,
                bands=[b[:2] for b in r["bands"]],
                tolerance=min(1e-8, min(b[2] for b in r["bands"])/4))


def export_run(folder, run, series, *, workbook=True, comparison=None):
    """Publish a complete revision by renaming the staging directory once."""
    data = _payload(run, series)
    if not workbook:
        raise ValueError("Only native Excel reports are supported")
    base = Path(folder)/"reports"
    base.mkdir(parents=True, exist_ok=True)
    dest = base/(datetime.now().strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8])
    name = ("模拟报告" if data["simulated"] else "测量报告") + ("-UV" if comparison is not None else "") + ".xlsx"
    with tempfile.TemporaryDirectory(dir=base, prefix=".tmp-") as staging:
        out = Path(staging)/"report"
        out.mkdir()
        (out/data["logName"]).write_text(data["log"], encoding="utf-8-sig")
        for scan in data["scans"]:
            header = ("# "+data["trace"]+"\n# Attempt "+_one_line(scan["attempt"])+
                      "\n# Position (nm),Signal\n")
            publish_csv(out/scan["name"], header, scan["points"])
        from measurement.native_report import build_xlsx
        build_xlsx(run,series,out/name,comparison=comparison)
        out.rename(dest)
    return dest/name
