"""Read the native file as Excel would, both with and without recalculation."""
import importlib.util
import inspect
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from measurement import reporting

if __package__:
    from .test_reports import fixture
else:
    from test_reports import fixture


class NativeWorkbookTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("measurement.native_report"), "缺少原生 Excel 导出")
        from measurement.native_report import build_xlsx
        self.write = build_xlsx
        self.run_info, self.series = fixture()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dest = Path(temp.name) / "样品 01 & 02.xlsx"

    def book(self, cached=False):
        if importlib.util.find_spec("openpyxl") is None:
            self.skipTest("openpyxl 仅用于测试工作簿回读")
        import openpyxl
        workbook = openpyxl.load_workbook(self.dest, data_only=cached)
        self.addCleanup(workbook.close)
        return workbook

    def test_writes_a_complete_excel_package_without_overwrite(self):
        self.assertEqual(self.write(self.run_info, self.series, self.dest), self.dest)
        with zipfile.ZipFile(self.dest) as package:
            self.assertIsNone(package.testzip())
            for name in package.namelist():
                ElementTree.fromstring(package.read(name))
            self.assertEqual(len([s for s in package.namelist() if s.startswith("xl/charts/chart")]), 12)
        with self.assertRaises(FileExistsError):
            self.write(self.run_info, self.series, self.dest)
        self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])
        self.assertTrue(zipfile.is_zipfile(self.dest))

    def test_only_verified_selected_scans_can_be_published(self):
        for issue in ("missing", "swapped", "rejected", "duplicate", "wrong-grid", "no-digest"):
            run, series = fixture()
            records = run["selected"]
            if issue == "missing":
                records[0] = None
            elif issue == "swapped":
                records[0], records[1] = records[1], records[0]
            elif issue == "rejected":
                records[1]["state"] = "failed"
            elif issue == "duplicate":
                records[1]["id"] = records[0]["id"]
            elif issue == "wrong-grid":
                series[-1][0] = (132.01, 5)
            else:
                del records[1]["sha256"]
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                self.write(run, series, self.dest)
        self.assertFalse(list(self.dest.parent.iterdir()))

    def test_angles_repeats_and_shared_endpoints_match_preview(self):
        self.write(self.run_info, self.series, self.dest)
        workbook = self.book(cached=True)
        self.assertEqual(len(workbook.worksheets), 4)
        actual = []
        for sheet, (angle, repeat) in zip(workbook, [(15, 1), (15, 2), (30, 1), (30, 2)]):
            self.assertIn(f"{angle}°", sheet.title)
            for row in range(6, 12):
                nm, s, p, ave = (sheet[f"{col}{row}"].value for col in "AFNR")
                self.assertEqual([sheet[f"{col}{row}"].value for col in "EIMQ"], [nm]*4)
                actual.append((angle, repeat, (row-6)//3, nm, s, p, ave))
        self.assertEqual(actual, reporting.results(self.run_info, self.series))
        self.assertEqual([workbook.active[f"{c}6"].value for c in "BCDJKL"],
                         [-110, -56, -10, -110, -76, -10])

    def test_formula_columns_follow_the_existing_vuv_layout(self):
        self.write(self.run_info, self.series, self.dest)
        workbook = self.book()
        self.assertEqual(workbook.calculation.calcMode, "auto")
        for sheet in workbook:
            self.assertIn("(C6-D6)/(B6-D6)*100", sheet["F6"].value)
            self.assertIn("(K6-L6)/(J6-L6)*100", sheet["N6"].value)
            self.assertIn("COUNT(F6,N6)", sheet["R6"].value)
            self.assertIn("(F6+N6)/2", sheet["R6"].value)

    def test_chart_references_true_wavelengths_and_has_a_cache_per_band(self):
        self.write(self.run_info, self.series, self.dest)
        for sheet in self.book():
            self.assertEqual(len(sheet._charts), 3)
            for chart, x, y in zip(sheet._charts, "EMQ", "FNR"):
                self.assertEqual(chart.tagname, "scatterChart")
                self.assertEqual(len(chart.series), 2)
                second = chart.series[1]
                self.assertEqual(second.xVal.numRef.f, f"'{sheet.title}'!${x}$9:${x}$11")
                self.assertEqual(second.yVal.numRef.f, f"'{sheet.title}'!${y}$9:${y}$11")
                self.assertEqual([p.v for p in second.xVal.numRef.numCache.pt], [132, 132.5, 133])

    def test_invalid_denominator_is_a_gap_even_in_chart_cache(self):
        self.series[2][1] = (131, -10)
        self.write(self.run_info, self.series, self.dest)
        sheet = self.book(cached=True).active
        self.assertEqual([sheet[f"{c}7"].value for c in "FNR"], [46, None, None])
        for chart in sheet._charts[1:]:
            self.assertEqual(chart.display_blanks, "gap")
            self.assertEqual([p.idx for p in chart.series[0].yVal.numRef.numCache.pt], [0, 2])
        self.assertIsNone(self.book().active["R7"].value)

    def test_traceability_of_simulated_trial_and_each_selected_attempt(self):
        self.run_info.update(trial=True, sample="=1+1 样品 & <膜>", operator="王工")
        self.write(self.run_info, self.series, self.dest)
        for i, sheet in enumerate(self.book()):
            text = "\n".join(str(c.value) for row in sheet for c in row if c.data_type == "s")
            for item in ("模拟数据", "试测", "VUV", "机台 02", "B31", "王工", "标准膜 v4",
                         "=1+1 样品 & <膜>", "2 inch", "RUN-ab", "2026-12-15", "f"*64):
                self.assertIn(item, text)
            for index, selected in enumerate(self.run_info["selected"]):
                self.assertEqual(selected["id"] in text, index//12 == i)

    def test_live_and_imported_scans_keep_distinct_origins_and_units(self):
        run = self.run_info
        run.update(mode="LIVE", source="serial", profile={"calibration_id": "CAL-009"})
        self.write(run, self.series, self.dest)
        live = " ".join(str(c.value) for row in self.book().active for c in row)
        self.assertIn("仪器测量", live)
        self.assertIn("CAL-009", live)
        self.assertIn("pA", live)
        self.assertNotIn("模拟数据", live)
        run.update(source="file", profile={})
        run["selected"][0].update(original="20261214153519_det-0_0.csv", source_sha256="e"*64,
                                  log="历史记录.txt", line=12, scan=24)
        self.dest = self.dest.with_name("导入.xlsx")
        self.write(run, self.series, self.dest)
        imported = " ".join(str(c.value) for row in self.book().active for c in row)
        self.assertIn("原始文件导入", imported)
        self.assertIn("20261214153519_det-0_0.csv", imported)
        self.assertIn("历史记录.txt", imported)
        self.assertIn("Scan 24", imported)
        self.assertIn("e"*64, imported)
        self.assertNotIn("pA", imported)

    def comparison(self):
        self.assertIn("comparison", inspect.signature(self.write).parameters, "缺少 UV 对比导出")
        from measurement.uv_compare import compare_csv
        path = self.dest.with_name("UV-对比.csv")
        path.write_text(",S014-A S 15°,S014-A P 15°,S014-A AVE 30°\n"
                        "Wavelength,%R,%R,%R\n130,42,62,72\n132,40,60,70\n", encoding="utf8")
        return compare_csv(self.run_info, self.series, path)

    def test_uv_comparison_links_each_angle_and_repeat_to_its_vuv_sheet(self):
        rows = self.comparison()
        self.write(self.run_info, self.series, self.dest, comparison=rows)
        workbook = self.book(cached=True)
        self.assertEqual(len(workbook.worksheets), 8)
        values = [tuple(sheet[f"{col}{row}"].value for col in "ABJRCKST")
                  for sheet in workbook.worksheets[4:] for row in range(6, 12)]
        self.assertEqual(values, [row[3:] for row in rows])
        self.assertEqual([workbook.worksheets[4][f"{col}6"].value for col in "DLT"], [4, 4, 4])
        self.assertEqual([workbook.worksheets[6][f"{col}6"].value for col in "DLT"], [None, None, -1])
        formulas = self.book()
        for original, comparison in zip(formulas.worksheets[:4], formulas.worksheets[4:]):
            self.assertIn("UV", comparison.title)
            self.assertIn("模拟数据", comparison["A1"].value)
            self.assertIn(f"'{original.title}'!R6", comparison["R6"].value)
            self.assertIn("R6-S6", comparison["T6"].value)
            self.assertIsNone(comparison["T7"].value)
            self.assertIsNone(comparison["S7"].value)

    def test_uv_delta_scatter_preserves_gaps_and_band_boundaries(self):
        self.write(self.run_info, self.series, self.dest, comparison=self.comparison())
        sheet = self.book().worksheets[4]
        self.assertIn("百分点", sheet["T5"].value)
        chart = sheet._charts[-1]
        self.assertEqual(chart.tagname, "scatterChart")
        first, second = chart.series
        self.assertEqual(first.xVal.numRef.f, f"'{sheet.title}'!$Q$6:$Q$8")
        self.assertEqual(first.yVal.numRef.f, f"'{sheet.title}'!$T$6:$T$8")
        self.assertEqual([(p.idx, p.v) for p in first.yVal.numRef.numCache.pt], [(0, 4), (2, 6)])
        self.assertEqual(second.yVal.numRef.numCache.pt[0].v, 7)

    def test_rejects_comparison_for_another_selection_or_inconsistent_delta(self):
        rows = self.comparison()
        for invalid in (rows[:-1], rows[::-1], [(*rows[0][:-1], 100)] + rows[1:],
                        [(*rows[0][:7], float("nan"), *rows[0][8:])] + rows[1:]):
            with self.assertRaisesRegex(ValueError, "UV"):
                self.write(self.run_info, self.series, self.dest, comparison=invalid)
            self.assertFalse(self.dest.exists())

    def test_trial_label_survives_printing_later_pages_and_copying_charts(self):
        self.run_info["trial"] = True
        self.write(self.run_info, self.series, self.dest, comparison=self.comparison())
        for sheet in self.book():
            self.assertEqual(sheet.print_title_rows, "$5:$5")
            self.assertIn("RUN-ab", sheet.oddFooter.center.text or "")
            for flag in ("模拟数据", "试测"):
                self.assertIn(flag, sheet.oddFooter.left.text)
                for chart in sheet._charts:
                    self.assertIn(flag, chart.title.tx.rich.p[0].r[0].t)

    def test_long_decimal_angles_do_not_exceed_excel_sheet_name_limit(self):
        self.run_info["recipe"]["angles"] = [1.2345678901234568e-12, 30]
        for step in self.run_info["plan"]:
            if step["angle"] == 15:
                step["angle"] = self.run_info["recipe"]["angles"][0]
        rows = [(*row, None, None, 50, row[-1]-50)
                for row in reporting.results(self.run_info, self.series)]
        self.write(self.run_info, self.series, self.dest, comparison=rows)
        with zipfile.ZipFile(self.dest) as package:
            workbook = ElementTree.fromstring(package.read("xl/workbook.xml"))
            names = [tab.attrib["name"] for tab in workbook.findall(".//{*}sheet")]
        self.assertEqual(len(set(names)), 8)
        self.assertLessEqual(max(map(len, names)), 31)

    def test_rejects_overlong_metadata_instead_of_creating_a_damaged_report(self):
        self.run_info["batch"] = "A"*32767
        with self.assertRaisesRegex(ValueError, "Excel"):
            self.write(self.run_info, self.series, self.dest)
        self.assertFalse(list(self.dest.parent.iterdir()))

    def test_imported_report_retains_source_run_and_grid_deviation(self):
        self.run_info.update(source="file", legacy=True, source_run="ORIGINAL-1902")
        self.run_info["selected"][0].update(original="原始.csv", max_nm_error=0.0003)
        self.write(self.run_info, self.series, self.dest)
        sheet = self.book().active
        self.assertIn("来源 Run ORIGINAL-1902", sheet["I3"].value)
        self.assertTrue(any("最大波长偏差 0.0003 nm" in str(c.value) for c in sheet["A"]))
