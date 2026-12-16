import importlib.util
import json
from report_reference import reference_report, LEGACY_HTML
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree


def fixture():
    recipe = dict(name="标准膜", version=4, angles=[15, 30], repeats=2,
                  bands=[[130, 132, 1, "A"], [132, 133, 0.5, "B"]])
    plan, curves = [], []
    for angle in recipe["angles"]:
        for repeat in (1, 2):
            for pol, baseline in [("P", 50), ("S", 30)]:
                for role in "BZF":
                    for band, (start, stop, step, _) in enumerate(recipe["bands"]):
                        plan.append(dict(angle=angle, repeat=repeat, band=band, pol=pol, role=role))
                        signal = dict(B=-10, Z=-110, F=-10-baseline-angle-repeat-band)[role]
                        curves.append([(start + i * step, signal) for i in range(3)])
    selected = [dict(id=f"ATT-{i}-2", index=i, state="valid", path=f"scan/{i}.csv", sha256="f"*64)
                for i in range(len(plan))]
    return dict(id="RUN-ab", sample="S014-A", size="2 inch", batch="B31", operator="操作员",
                created="2026-12-15T09:12:45+08:00", machine="02", mode="SIM",
                recipe=recipe, selected=selected, plan=plan), curves


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("measurement.reporting"), "尚缺少 Run 结果与报告模块")
        from measurement import reporting
        self.api = reporting
        self.run_info, self.curves = fixture()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_preview_observes_roles_repeats_and_endpoints(self):
        rows = self.api.results(self.run_info, self.curves)
        self.assertEqual(len(rows), 24)
        self.assertEqual(rows[2], (15, 1, 0, 132, 46, 66, 56))
        self.assertEqual(rows[3], (15, 1, 1, 132, 47, 67, 57))
        self.assertEqual(rows[-2], (30, 2, 1, 132.5, 63, 83, 73))

    def test_no_made_up_ave_for_bad_denominator(self):
        self.curves[2][1] = (131, -10)
        self.assertEqual(self.api.results(self.run_info, self.curves)[1][4:], (46, None, None))

    def test_reject_invalid_measurements(self):
        for change in ("missing", "empty", "grid", "duplicate", "nan", "short"):
            run, curves = fixture()
            if change == "missing":
                curves.pop()
            elif change == "empty":
                curves[0] = []
            elif change == "grid":
                curves[0][0] = (130.01, 10)
            elif change == "duplicate":
                run["plan"][2] = run["plan"][0]
            elif change == "nan":
                curves[0][0] = (130, float("nan"))
            elif change == "short":
                for series in curves:
                    series.pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.api.export_run(self.folder, run, curves)
        self.assertFalse(list(self.folder.rglob("*.html")))

    def test_export_is_new_and_traceable(self):
        original, second = [reference_report(self.folder, self.run_info, self.curves)
                            for _ in range(2)]
        self.assertNotEqual(original.parent, second.parent)
        self.assertTrue(original.exists())
        self.assertTrue(LEGACY_HTML.exists())
        text = original.read_text(encoding="utf-8")
        self.assertIn("ATT-1-2", text)
        self.assertIn("RUN-ab", text)
        self.assertNotRegex(text, r'<script[^>]+src\s*=')
        log, = original.parent.glob("*.txt")
        self.assertIn("模拟", log.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(list(original.parent.rglob("*_det-0_*.csv"))), 48)
        self.assertIn("20261215091245_det-0_47.csv",
                      [p.name for p in original.parent.rglob("*.csv")])

    def test_names_cannot_create_markup_or_invalid_paths(self):
        self.run_info.update(sample="</script><x-a>/?*", operator="C\n<script>test()")
        report = reference_report(self.folder, self.run_info, self.curves)
        self.assertNotIn("</script><x-a>", report.read_text(encoding="utf-8"))
        for file in self.folder.rglob("*"):
            self.assertNotRegex(file.name, r'[\\/:*?"<>|]')

    def test_misordered_or_rejected_attempts_cannot_be_published(self):
        for reason in ("swapped", "failed"):
            run, curves = fixture()
            selected = run["selected"]
            if reason == "swapped":
                selected[0], selected[1] = selected[1], selected[0]
            else:
                selected[1]["state"] = "failed"
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                self.api.export_run(self.folder, run, curves)

    @unittest.skipUnless(shutil.which("node"), "Node.js 仅用于兼容性验证")
    def test_legacy_txt_and_csv_round_trip(self):
        run, curves = self.run_info, self.curves
        run.update(mode="LIVE", source="file")
        run["recipe"]["bands"] = [[130, 220, 1, "A"], [220, 300, 1, "B"]]
        for i, step in enumerate(run["plan"]):
            lo, hi = run["recipe"]["bands"][step["band"]][:2]
            curves[i] = [(x, curves[i][0][1]) for x in range(lo, hi+1)]
        html = reference_report(self.folder, run, curves)
        program = r"""
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const html = fs.readFileSync(process.argv[1], 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
const entry = script.lastIndexOf('(() => {', script.indexOf('const state = {\n    logs:[]'));
vm.runInThisContext(script.slice(0,entry));
const dir = process.argv[2], names = fs.readdirSync(dir);
const read = name => fs.readFileSync(path.join(dir, name), 'utf8');
const name = names.find(n=>n.endsWith('.txt'));
const parsed = MMCFormat.parseLogs([{name, key:name, text:read(name)}],{bands:[[130,220],[220,300]]});
const curves = names.filter(n=>n.endsWith('.csv')).map(name=>({
  ...MMCFormat.fileInfo(name), name, key:name, curve:MMCFormat.readCurve(read(name)),
}));
const r = MMCEngine.analyze(parsed,curves);
if(r.issues.length || !r.sections.every(s=>s.complete)) throw Error(JSON.stringify(r.issues));
console.log(JSON.stringify(r.sections.map(s=>[s.angle,s.machine,s.points.length,s.points[0].AVE])));
"""
        check = subprocess.run(["node", "-e", program, str(LEGACY_HTML), str(html.parent)],
                               capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr[:1500])
        self.assertEqual(json.loads(check.stdout), [[15, "02", 172, 56], [15, "02", 172, 57],
                                                    [30, "02", 172, 71], [30, "02", 172, 72]])

    @unittest.skipUnless(shutil.which("node"), "Node.js 仅用于离线工作簿验证")
    def test_offline_engine_and_workbook(self):
        html = reference_report(self.folder, self.run_info, self.curves)
        # Execute the exact engine and adapter embedded in the standalone report.
        program = r"""
const fs = require('node:fs'), vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
const data = JSON.parse(scripts.find(s=>s[1].includes('run-data'))[2]);
const script = scripts.find(s=>s[2].includes('globalThis.MMCEngine ='))[2];
const marker = script.indexOf('const state = {\n    logs:[]');
const entry = script.lastIndexOf('(() => {', marker);
vm.runInThisContext(script.slice(0,entry));
vm.runInThisContext(scripts.find(s=>s[1].includes('run-adapter'))[2]);
const {parsed, report, logs} = MMCRunReport(data);
if(report.issues.length||report.sections.some(s=>!s.complete)) throw Error('未完成');
const xlsx = MMCWorkbook.build(report, {demo:true});
fs.writeFileSync(process.argv[2], xlsx);
console.log(JSON.stringify(report.sections.flatMap(section=>section.points.map(
 p=>[section.angle,section.repeat,p.band,p.nm,p.S.R,p.P.R,p.AVE]))));
"""
        check = subprocess.run(["node", "-e", program, str(html), str(self.folder/"out.xlsx")],
                               capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr[:1500])
        self.assertEqual(json.loads(check.stdout),
                         [list(row) for row in self.api.results(self.run_info, self.curves)])
        with zipfile.ZipFile(self.folder/"out.xlsx") as workbook:
            sheets = [item for item in workbook.namelist()
                      if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", item)]
            self.assertEqual(len(sheets), 4)
            for name in sheets:
                xml = workbook.read(name).decode("utf-8")
                self.assertIn("模拟数据", xml)
                self.assertIn("RUN-ab", xml)
                self.assertIn("<f>IF(", xml)
                self.assertEqual(xml.count("ATT-"), 12)
                ElementTree.fromstring(xml)
