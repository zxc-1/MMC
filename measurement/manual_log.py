"""Durable records for direct scans. A failed write stops the queue before the next command."""
import csv
import math
import operator
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from measurement.method import load, now, require, save
from measurement.runner import digest
from measurement.calibration_trace import manual_metadata, csv_line
from utilities.scan_files import publish_csv
from measurement.scan_output import coordinates, filename, header


def reference(signal, baseline, op):
    require(len(signal)==len(baseline)>0, "参考曲线点数不一致")
    calculate={'+':operator.add, '-':operator.sub, '*':operator.mul, '/':operator.truediv}[op]
    output=[]
    for (x,y),(x0,y0) in zip(signal,baseline):
        require(math.isclose(x,x0,rel_tol=0,abs_tol=1e-9), "参考曲线横坐标不符")
        require(op!='/' or y0!=0, f"参考信号为零 · {x:g}")
        value=calculate(y,y0)
        require(math.isfinite(value),"参考计算溢出")
        output.append((x,value))
    return output


def read_scan(path,index):
    record=load(path)
    scan=record['scans'][index]
    csv_path=(path.parent/scan['path']).resolve()
    require(csv_path.parent==path.parent.resolve() and digest(csv_path)==scan['sha256'],"手动扫描文件校验失败")
    points = []
    with csv_path.open(encoding='utf-8') as f:
        for row in csv.reader(line for line in f if not line.startswith('#')):
            if scan.get("point_positions"):
                sample, detector, x, y = map(float, row)
                require(math.isfinite(sample) and math.isfinite(detector), "手动扫描角度无效")
            else:  # Includes pre-existing two-column theta2theta archives.
                x, y = map(float, row)
            points.append((x, y))
    require(len(points)==scan['total'] and all(math.isfinite(x) and math.isfinite(y)
            for x,y in points), "手动扫描数据不完整")
    return scan,points


class ScanLog:
    def __init__(self, root, profile, settings, commands, *, output=None, first_id=0, calibration=None):
        self.output = Path(output) if output is not None else None
        self.first_id = first_id
        key=datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid4().hex[:8]
        self.folder=Path(root)/key
        self.folder.mkdir()
        self.path=self.folder/'manual.json'
        self.record=dict(id=key,started=now(),mode='LIVE' if profile else 'SIM',
                         profile=profile,wavelength_calibration=calibration,settings=settings,commands=commands,
                         state='running',scans=[],events=[])
        self.file=None
        save(self.path,self.record)

    def __enter__(self):
        return self

    def accept(self,event):
        kind=event['kind']
        if kind=='begin':
            require(self.file is None,"上一条仍未提交")
            self.started = datetime.now()
            stamp = self.started.strftime('%Y%m%d%H%M%S')
            self.dest=self.folder/f"{stamp}_det-0_{len(self.record['scans'])}.csv"
            self.file=self.dest.with_suffix('.part').open('x',encoding='utf8',newline='')
            self.coordinates = coordinates(event['axis'], event.get('fixed', False))
            self.header=(f"# MMC {self.record['mode']} · {self.record['id']}\n"
                         f"# {event['axis']} ({self.coordinates['x_unit']}),Signal (pA)\n")
            self.header += csv_line(self.record["wavelength_calibration"])
            self.dual = self.coordinates["theta2theta"]
            if self.dual:
                self.file.write(f"# MMC {self.record['mode']} · {self.record['id']}\n"
                                f"# Sample (deg),Detector (deg),Position ({self.coordinates['x_unit']}),Signal (pA)\n"
                                + csv_line(self.record["wavelength_calibration"]))
            else:
                self.file.write(self.header)
            self.points=[]
            self.axis=event['axis']
            self.total=event['total']
        elif kind=='point':
            x,y=event['x'],event['current']
            require(self.file and math.isfinite(x) and math.isfinite(y) and
                    len(self.points)+1==event['index'],"扫描数据异常")
            if self.dual:
                pos = event["positions"]
                sample, detector = pos["sample"], pos["detector"]
                require(math.isfinite(sample) and math.isfinite(detector), "手动扫描角度无效")
                self.file.write(f"{sample},{detector},")
            self.file.write(f"{x},{y}\n")
            self.points.append((x,y))
        elif kind=='end':
            require(self.file and len(self.points)==self.total==event['total'] and
                    self.axis==event['axis'],"手动扫描点数或轴不符")
            self.file.flush()
            os.fsync(self.file.fileno())
            self.file.close()
            self.file=None
            self.dest.with_suffix('.part').rename(self.dest)
            scan=dict(path=self.dest.name,total=self.total,axis=self.axis,
                      sha256=digest(self.dest),fixed=event.get('fixed',False),positions=event['positions'])
            if self.dual:
                scan["point_positions"] = ["sample", "detector"]
            self.record['scans'].append(scan)
            save(self.path,self.record)
            require(read_scan(self.path,-1)[1]==self.points,"复读不一致")
            if event.get('directory'):
                target=Path(event['directory'])/self.dest.name
                if target.exists():
                    target = target.with_name(f"{self.dest.stem}_{uuid4().hex[:6]}{self.dest.suffix}")
                publish_csv(target,self.header,self.points)
                scan['copy']=str(target)
            if self.output is not None:
                key = "sample" if self.axis == "theta2theta" else self.axis
                profile = self.record["profile"]
                axis = profile["axes"][key] if profile else {"steps": 1, "offset": 0}
                metadata = dict(tstamp=self.started, steps_per_value=axis["steps"], mm_per_nm=0,
                                scan_id=self.first_id+len(self.record["scans"])-1,
                                **self.coordinates, **manual_metadata(key, profile, self.record["wavelength_calibration"]))
                target = self.output / filename(metadata, 0)
                if not scan.get("copy") or Path(scan["copy"]).resolve() != target.resolve():
                    publish_csv(target, header(metadata, 0, not profile), self.points)
                scan["autosave"] = str(target)
        else:
            self.record['events'].append(dict(event,time=now()))
            save(self.path,self.record)

    def __exit__(self,kind,error,tb):
        incomplete=self.file is not None
        if self.file:
            try:
                self.file.close()
            except OSError:
                pass
            self.file = None
        self.record.update(ended=now(),state='interrupted' if error or incomplete else 'saved',
                           message=str(error or ("未完成" if incomplete else "")))
        try:
            save(self.path,self.record)
        except OSError:
            if error is None:
                raise
