"""Run history, integrity checks and report revisions. No Qt or instrument calls."""
from measurement.method import load, now, plan, require, save
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil
from measurement.runner import Session, digest
from measurement import reporting


def open_record(library,path):
    require(path.name=='run.json',"手动采集请使用「查看与恢复」")
    record=load(path)
    expected = plan(record["recipe"])
    if all("filter_id" not in row for row in record["plan"]):
        # Verify RC15's original labels before translating a legacy in-memory plan.
        original = [{k:v for k,v in row.items() if k != "filter_id"} for row in expected]
        for row in original:
            row["filter"] = record["recipe"]["bands"][row["band"]][3]
        require(record["plan"] == original, "运行记录与配方不一致")
        record["plan"] = expected
    require(record['id']==path.parent.name and record['plan']==expected,
            "运行记录与目录或配方不一致")
    require(record['mode'] in ('LIVE','SIM') and
            ((record['mode']=='SIM' and record.get('source','sim')=='sim') or
             (record['mode']=='LIVE' and record['source'] in ('serial','file'))),
            "记录的仪器来源不一致")
    if record.get('source')=='serial':
        require(record['profile']['machine']==record['machine'],"机台编号与校准档案不符")
    return Session(library,record)


def report_files(folder,reports):
    rows=[]
    for entry in reports:
        relative=entry['path']
        file=(folder/relative).resolve()
        require(file.is_relative_to(folder.resolve()),"报告文件位置无效")
        status='缺失'
        if file.is_file():
            status='旧版未记录校验值' if 'sha256' not in entry else (
                '已核验' if digest(file)==entry['sha256'] else '校验失败')
        rows.append((entry['at'],file,status))
    return rows


def export_session(session,comparison=None):
    s=session
    require(s.state in ('archived','review'),"测量尚未完成")
    try:
        path=reporting.export_run(s.folder,s.run,s.series(),workbook=True,comparison=comparison)
        report=dict(at=now(),path=path.relative_to(s.folder).as_posix(),
                    ids=[a['id'] for a in s.run['selected']],sha256=digest(path))
    except Exception as exc:
        try:
            s.set_state(s.state,'报告待生成 · '+str(exc))
        except OSError:
            pass
        raise
    events_before = len(s.run['events'])
    s.run['reports'].append(report)
    try:
        s.set_state(s.state,'生成报告 '+path.name)
    except Exception:
        s.run['reports'].pop()
        del s.run['events'][events_before:]
        raise
    return path


def store_import(root,txt_paths,directory):
    """Snapshot only files participating in this import. Never create an executable Run."""
    from measurement.legacy_import import read_measurements
    inputs=list(map(Path,txt_paths))
    run,_=read_measurements(inputs,directory)
    dest=Path(root)/run['id']
    with TemporaryDirectory(dir=root,prefix='.import-') as scratch:
        folder=Path(scratch)/'snapshot'
        folder.mkdir()
        paths={}
        for index,src in enumerate(inputs):
            paths[f"logs/{index}/{src.name}"]=src
        for choice in run['selected']:
            rel=choice['path']
            paths['signals/'+rel]=Path(directory)/rel
        checks={}
        for rel,src in paths.items():
            target=folder/rel
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,target)
            checks[rel]=digest(target)
        info=dict(id=run['id'],started=run['started'],sample=run['sample'],batch=run['batch'],
                  mode=run['mode'],count=len(run['selected']),checks=checks,imported=now(),reports=[])
        save(folder/'import.json',info)
        copied,_=load_import(folder/'import.json')
        require(copied['selected']==run['selected'] and copied['plan']==run['plan']
                and copied['sample']==run['sample'], "复制过程中来源发生变化")
        folder.rename(dest)
    return dest/'import.json'


def load_import(path):
    from measurement.legacy_import import read_measurements
    info=load(path)
    logs=[]
    for rel,sha in info['checks'].items():
        src=(path.parent/rel).resolve()
        require(src.is_relative_to(path.parent.resolve()) and src.is_file() and digest(src)==sha,
                f"导入文件校验失败 · {rel}")
        if rel.startswith('logs/'):
            logs.append(src)
    run,curves=read_measurements(logs,path.parent/'signals')
    require(all(info['checks'].get('signals/'+a['path'])==a['sha256'] for a in run['selected']),
            "来源文件校验失败")
    run['id']=info['id']
    run['reports']=info['reports']
    return run,curves


def export_import(path,comparison):
    run,curves=load_import(path)
    target=reporting.export_run(path.parent,run,curves,workbook=True,comparison=comparison)
    info=load(path)
    info['reports'].append(dict(at=now(),path=target.relative_to(path.parent).as_posix(),
                                sha256=digest(target),ids=[a['id'] for a in run['selected']]))
    save(path,info)
    return target


STATE=dict(ready='待启动',confirm='待确认', scanning='采集中', saved='已保存', file='待选文件',
           paused='已暂停',stopping='正在停止',locked='停止未确认',review='待复核',archived='已归档',
           fault='异常中断',stopped='已终止')
MODE=['模拟采集','现场仪器']
SOURCES={'sim':MODE[0],'serial':MODE[1],'file':'历史文件'}


_HISTORY_CACHE = {}


def _load_history_entry(p: Path):
    st = p.stat()
    sig = (st.st_mtime_ns, st.st_size)
    cached = _HISTORY_CACHE.get(p)
    if cached is not None and cached[0] == sig:
        return cached[1]
    r = load(p)
    batch = str(r.get("batch", ""))
    stamp = r['started'][:19].replace('T', ' ')
    if p.name == 'import.json':
        row = [stamp, r['sample'], '导入测量', '模拟导入' if r['mode'] == 'SIM' else '旧文件',
               '只读', str(r['count']), r['id']]
    elif p.name == 'manual.json':
        source = MODE[r['mode'] == 'LIVE']
        status = {'saved': '已保存', 'running': '异常中断', 'interrupted': '未完成'}[r['state']]
        row = [stamp, '调机', '手动采集', source, status, str(len(r['scans'])), r['id']]
    else:
        source = SOURCES[r.get('source', 'sim' if r['mode'] == 'SIM' else 'file')]
        row = [stamp, r['sample'], r['recipe']['name'] + ' v' + str(r['recipe']['version']),
               source + (' 试测' if r['trial'] else ''), STATE[r['state']],
               f"{sum(bool(a) for a in r['selected'])} / {len(r['plan'])}", r['id']]
    entry = (tuple(row), batch)
    if len(_HISTORY_CACHE) > 2048:
        _HISTORY_CACHE.clear()
    _HISTORY_CACHE[p] = (sig, entry)
    return entry


def history_entries(root, query=""):
    """Read each summary once (cached by mtime+size), retaining invalid rows for diagnosis."""
    key = query.strip().casefold()
    paths = []
    if Path(root).is_dir():
        with os.scandir(root) as it:
            for entry in it:
                if entry.is_dir(follow_symlinks=False):
                    sub = Path(entry.path)
                    for fname in ("run.json", "manual.json", "import.json"):
                        cand = sub / fname
                        if cand.is_file():
                            paths.append(cand)
    for p in sorted(paths, reverse=True):
        try:
            row_tuple, batch = _load_history_entry(p)
            row = list(row_tuple)
            if key not in (" ".join(row) + " " + batch).casefold():
                continue
        except (KeyError, TypeError, ValueError, OSError) as e:
            _HISTORY_CACHE.pop(p, None)
            batch = ""
            row = ["异常", str(e), "", "", "损坏", "", p.parent.name]
            if key not in " ".join(row).casefold():
                continue
        yield p, row, batch
