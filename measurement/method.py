"""Recipe revisions and immutable experiment snapshots."""
import json
import math
import os
import re
import uuid
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from itertools import product
from pathlib import Path

from measurement.filters import installed_filter, segments

ROLES = dict(Z="入射光", F="反射光", B="背景光")


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def save(path, value):
    path = Path(path)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def template():
    return dict(name="VUV 标准演示", product="模拟样品", version=1, notes="仅用于模拟试测",
                angles=[15.0], bands=segments(130,350),
                order=["angle", "pol", "band", "role"], pols=["S", "P"],
                roles=list(ROLES), repeats=1, settle=0, delay=0, avg=1, instrument_avg=3,
                placements=dict(Z="直通光路", F="样品反射位置", B="背景位置"),
                low=None, high=None)


def grid(row):
    from measurement.scan_grid import wavelengths
    points = wavelengths(row["start"], row["stop"], row["step"])
    require(len(points) == row["count"], "扫描点数与配方不一致")
    return points


def plan(r):
    require(r["name"].strip(), "请填写配方名称")
    for key, values in (("pols", ["S", "P"]), ("roles", list(ROLES)),
                        ("order", ["angle", "pol", "band", "role"])):
        require(sorted(r[key]) == sorted(values), f"步骤顺序不完整或重复 · {key}")
    require(all(r["placements"][k].strip() for k in ROLES), "请设置光路状态")
    for key in ("avg", "instrument_avg", "repeats"):
        require(type(r[key]) is int and 1 <= r[key] <= 1000, f"{key} 必须是 1 至 1000 的整数")
    for key in ("settle", "delay"):
        require(0 <= r[key] <= 3600, "等待时间须在 0 至 3600 秒之间")
    lo, hi = r["low"], r["high"]
    require(all(x is None or math.isfinite(x) for x in (lo, hi))
            and (lo is None or hi is None or lo <= hi), "请核对判定范围")
    a = r["angles"]
    require(a and len(a) == len(set(a)) and all(0 <= v <= 90 for v in a),
            "测试角度需在 0 至 90° 内，且不重复")
    from measurement.scan_grid import wavelengths
    counts, filters, end = [], [], 0
    for x, y, d, name in r["bands"]:
        require(name.strip() and end <= x < y and x > 0 and 0 < d <= y-x and math.isfinite(y),
                "请检查波段顺序、步长及滤片名，波段可以共用端点")
        filters.append(installed_filter(x, y, name))
        m = (Decimal(str(y)) - Decimal(str(x))) / Decimal(str(d))
        require(m == int(m), "步长须能整除波段长度")
        pts = wavelengths(x, y, d)
        counts.append(len(pts))
        end = y
    n = len(a) * r['repeats'] * 6
    require(counts and len(counts)*n <= 5000 and sum(counts)*n <= 2000000,
            "请设置波段，单次上限为 5000 条扫描、200 万点")
    choices = dict(angle=a, pol=r["pols"], role=r["roles"], band=range(len(counts)))
    order = r["order"]
    rows = []
    for repeat in range(1, r["repeats"]+1):
        for vals in product(*(choices[k] for k in order)):
            row = dict(zip(order, vals))
            band = row['band']
            x,y,d,name = r['bands'][band]
            row.update(repeat=repeat, start=x, stop=y, step=d, count=counts[band],
                       filter_id=filters[band][0], filter=filters[band][1],
                       placement=r["placements"][row["role"]])
            rows.append(row)
    if "record" in r:
        from measurement.record_recipe import attach_record
        attach_record(r["record"], rows)
    return rows


def require_verified_record(recipe):
    require("record" not in recipe or recipe.get("record_verified") is True,
            "请先核对导入配方的步长、滤片与狭缝")


class Library:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True, parents=True)
        self.path = self.root / 'recipes.json'
        if not self.path.exists():
            save(self.path, [dict(recipe=template(), status='published', demo=True)])
        self.items = load(self.path)
        self.recovery_errors = []
        for pending in sorted(self.root.glob("*/trial-pending.json")):
            try:
                self.finish_trial(pending)
            except (ValueError, OSError, KeyError, IndexError, TypeError) as exc:
                self.recovery_errors.append(f"{pending.parent.name} · {exc}")

    def finish_trial(self, pending):
        """Replay only a durable approval, never promote a review in progress."""
        marker = load(pending)
        run = load(pending.parent / "run.json")
        require(run["id"] == pending.parent.name == marker["id"] and run["trial"],
                "试测归档记录不匹配")
        if run["state"] == "archived":
            index = run["idx"]
            item = self.items[index]
            require(item["recipe"] == run["recipe"], "配方版本已变化")
            if item.get("tested") == marker.get("previous") and item["status"] == "draft":
                from measurement.records import open_record
                open_record(self, pending.parent / "run.json").series()
                items = deepcopy(self.items)
                items[index]["tested"] = run["id"]
                self._commit(items)
        pending.unlink()

    def plan_size(self, index):
        """A retired or invalid legacy recipe must not block access to the library."""
        try:
            return len(plan(self.items[index]["recipe"]))
        except ValueError:
            return None

    def new(self):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-')
        return dict(id=stamp + uuid.uuid4().hex[:8], recipe=None, created=now(),
                    sample="", size="", batch="", operator="", machine="SIM", mode="SIM")

    def pick(self, draft, index, trial=False):
        require(type(index) is int and 0 <= index < len(self.items), "请先选择配方")
        item = self.items[index]
        require(item["status"] == ('draft' if trial else 'published'), "配方状态不可用")
        draft.update(recipe=deepcopy(item['recipe']), idx=index, trial=trial)

    def start(self, draft):
        require(draft["recipe"] is not None, "每个 Run 必须选择配方")
        run = deepcopy(draft)
        i = run['idx']
        item = self.items[i]
        require(item['recipe'] == run['recipe'] and item['status'] ==
                ('draft' if run['trial'] else 'published'), "配方已变更或停用")
        for key in ('sample','size','operator','machine'):
            require(run[key].strip() and not re.search(r'[\r\n<>:"/\\|?*]', run[key]),
                    "请填写样品、尺寸、操作员和机台，避免文件名特殊字符")
        require(run['mode'] in ('SIM','LIVE'), '采集来源无效')
        require(run['mode'] == 'SIM' or (not item.get('demo') and run.get('source') in ('file','serial')),
                '演示配方仅用于模拟，请另建实际方法')
        if run['mode'] == 'LIVE':
            require_verified_record(run['recipe'])
        rows = plan(run['recipe'])
        folder = self.root / run['id']
        require(not folder.exists(), "本 Run 已经启动")
        folder.mkdir()
        run.update(plan=rows, attempts=[], selected=[None]*len(rows), state='ready',
                   events=[], cursor=0, started=now(), reports=[])
        save(folder/'run.json', run)
        return run

    def draft(self, recipe):
        r = deepcopy(recipe)
        plan(r)
        r['name'] = r['name'].strip()
        r['version'] = 1 + max([x['recipe']['version'] for x in self.items
                                if x['recipe']['name']==r['name']], default=0)
        self._commit(self.items + [dict(recipe=r,status='draft',created=now())])
        return len(self.items)-1

    def _commit(self, items):
        save(self.path, items)
        self.items = items

    def publish(self, index):
        items = deepcopy(self.items)
        item = items[index]
        require(item['status']=='draft' and item.get('tested'), "先完成试测和复核")
        plan(item["recipe"])
        require_verified_record(item["recipe"])
        self._verify_trial(index, item)
        item.update(status="published", published=now())
        self._commit(items)

    def _verify_trial(self, index, item):
        from measurement.records import open_record
        trial_id = item["tested"]
        require(isinstance(trial_id, str) and Path(trial_id).name == trial_id and trial_id != "..",
                "试测编号无效")
        try:
            session = open_record(self, self.root / trial_id / "run.json")
            run = session.run
            require(run["trial"] is True and run["state"] == "archived", "试测尚未复核归档")
            require(type(run["idx"]) is int and run["idx"] == index and run["recipe"] == item["recipe"],
                    "试测与当前配方版本不一致")
            session.series()
        except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ValueError(f"试测 {trial_id} 校验失败，请核对归档或重新试测 · {exc}") from exc

    def retire(self, index):
        items = deepcopy(self.items)
        items[index]['status'] = 'retired'
        self._commit(items)


def _optics(recipe):
    if "record" not in recipe:
        return {}
    try:
        rows = plan(recipe)
    except ValueError:
        return {}
    # Ignore unused source rows and repeated scans of the same conditions.
    return {(r["angle"], r["pol"], r["start"], r["stop"], r["role"]):
            (*r["axes_deg"], r["polarizer"]) for r in rows if r["repeat"] == 1}


def _optics_changes(old, current):
    def value(x, unit):
        return "未指定" if x is None else str(x).removesuffix(".0") + unit

    def changes(labels, before, after, unit):
        return [f"{label} {value(a, unit)} → {value(b, unit)}"
                for label, a, b in zip(labels, before, after) if a != b]

    left = old.get("record", {}).get("slits", (None, None))
    right = current.get("record", {}).get("slits", (None, None))
    yield from changes(("入口狭缝", "出口狭缝"), left, right, " mm")
    before, after = _optics(old), _optics(current)
    missing = (None, None, None)
    for key in sorted(before.keys() | after.keys()):
        diff = changes(("样品轴", "探测器轴", "偏振器"), before.get(key, missing),
                       after.get(key, missing), "°")
        if diff:
            angle, pol, start, stop, role = key
            yield f"{angle:g}° {pol}态 {start:g}–{stop:g} nm {ROLES[role]}    " + "，".join(diff)


def revision_text(items,index):
    current=items[index]['recipe']
    earlier=[i['recipe'] for i in items if i['recipe']['name']==current['name']
             and i['recipe']['version']<current['version']]
    require(earlier, "当前为首个版本")
    old=max(earlier,key=lambda r:r['version'])
    labels=dict(product='适用产品',notes='修订说明',angles='角度',bands='波段与滤片',pols='偏振',
                order='分组顺序',roles='光路顺序',repeats='重复次数',settle='稳定时间',delay='点延时',
                avg='软件平均',instrument_avg='仪表平均',placements='装样要求',low='下限',high='上限')
    changes=[f"{title}    {old[key]} → {current[key]}" for key,title in labels.items() if old[key]!=current[key]]
    changes.extend(_optics_changes(old, current))
    return f"v{old['version']} → v{current['version']}\n\n"+("\n\n".join(changes) or "条件相同")
