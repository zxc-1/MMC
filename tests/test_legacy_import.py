import hashlib
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

from measurement import reporting

if __package__:
    from .test_reports import fixture
else:
    from test_reports import fixture


class LegacyImportTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("measurement.legacy_import"), "缺少历史数据导入模块")
        from measurement.legacy_import import read_measurements
        self.read = read_measurements
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_exported_run_round_trip_without_changing_its_files(self):
        original, curves = fixture()
        folder = reporting.export_run(self.root, original, curves).parent
        log, = folder.glob("*.txt")
        before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
        run, series = self.read([log], folder)
        for field in ("sample", "machine", "size", "mode", "operator", "batch"):
            self.assertEqual(run[field], original[field])
        self.assertEqual(run["source"], "file")
        self.assertEqual(run["source_run"], original["id"])
        self.assertEqual(run["recipe"]["angles"], [15, 30])
        self.assertEqual(run["recipe"]["repeats"], 2)
        self.assertEqual(reporting.results(run, series), reporting.results(original, curves))
        for i, attempt in enumerate(run["selected"]):
            self.assertEqual(attempt["index"], i)
            self.assertEqual(attempt["log"], log.name)
            self.assertEqual(attempt["sha256"], hashlib.sha256(before[attempt["path"]]).hexdigest())
            self.assertEqual(attempt["id"], original["selected"][attempt["scan"]-1]["id"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()})
        self.assertTrue(reporting.export_run(self.root, run, series).is_file())

    def test_rejects_wrong_attempt_after_csv_swapped(self):
        original, curves = fixture()
        folder = reporting.export_run(self.root, original, curves).parent
        first = folder/"20261215091245_det-0_0.csv"
        first.write_bytes((folder/"20261215091245_det-0_2.csv").read_bytes())
        with self.assertRaisesRegex(ValueError, "Attempt"):
            self.read(list(folder.glob("*.txt")), folder)

    def test_renumbered_explicit_repeat_needs_review(self):
        original, curves = fixture()
        folder = reporting.export_run(self.root, original, curves).parent
        log, = folder.glob("*.txt")
        log.write_text(log.read_text(encoding="utf-8-sig").replace("# 第 2 次", "# 第 3 次"))
        with self.assertRaisesRegex(ValueError, "复测"):
            self.read([log], folder)

    def write_section(self, title, offset=0, *, share_p=False, encoding="utf-8", name=None):
        lines = [title]
        for pol, start in (("S", 0), ("P", 9)):
            for role, value, index in (("直通光", 110, 0), ("反射光", 70 if pol == "S" else 50, 3),
                                       ("背景噪声", 10, 6)):
                for band, (lo, hi) in enumerate(((130, 220), (220, 300), (300, 350))):
                    shared = share_p and pol == "P" and index == 0
                    number = (0 if shared else offset) + start + index + band
                    lines.append(f"Scan{number+1} 0° 180° {pol}态（90°） Entrance slit 0.2 mm "
                                 f"Exit Slit 0.2 mm {lo}-{hi} nm {role}")
                    if not shared:
                        path = self.root / f"20261123090000_det-1_{number}.csv"
                        path.write_text("# Position (nm),Mean Current(A)\n"
                                        f"{lo:.6e}, {value:.13e}\n{hi:.6e}, {value:.13e}\n")
        log = self.root / (name or f"记录{offset}.txt")
        log.write_text("\n".join(lines), encoding=encoding)
        return log

    def test_legacy_and_standard_share_only_explicitly_referenced_incident(self):
        first = self.write_section("S300-1-260801-3 2inch _7°\n\n测试日期：20261123", encoding="gb18030")
        other = self.write_section("20261123_02_S300-1-260801-3_2 inch_25°", 18, share_p=True)
        run, series = self.read([other, first], self.root)
        self.assertEqual((run["sample"], run["size"], run["machine"]), ("S300-1-260801-3", "2 inch", "02"))
        self.assertEqual(len(series), 36)
        self.assertEqual(len({a["path"] for a in run["selected"]}), 33)
        self.assertEqual(len({a["id"] for a in run["selected"]}), 36)
        rows = reporting.results(run, series)
        self.assertEqual(rows[0], (7, 1, 0, 130, 60, 40, 50))
        self.assertEqual(rows[-1], (25, 1, 2, 350, 60, 40, 50))
        self.assertTrue(reporting.export_run(self.root, run, series).exists())
        from measurement.native_report import build_xlsx
        with zipfile.ZipFile(build_xlsx(run, series, self.root/"历史.xlsx")) as book:
            sheet = book.read("xl/worksheets/sheet2.xml").decode()
            self.assertIn("20261123090000_det-1_9.csv", sheet)
            self.assertIn(other.name, sheet)
            self.assertIn("Scan 10", sheet)

    def test_legacy_header_and_near_nominal_measurements_keep_provenance(self):
        log = self.write_section("A 2 inch _7°20261123")
        csv = self.root / "20261123090000_det-1_0.csv"
        header = "# DATA RECORDED IN SOFTWARE VERSION: MMCv0.9.7# 2026-11-23 09:00:00 det#1\n"
        csv.write_text(header + "lambda_0 (nm): 0.0000\n# Position (nm),Mean Current(A)\n"
                       "1.300002e+02, 110\n2.200003e+02, 110\n")
        run, series = self.read([log], self.root)
        self.assertEqual(series[0], [(130, 110), (220, 110)])
        self.assertAlmostEqual(run["selected"][0]["max_nm_error"], .0003)
        self.assertEqual(run["selected"][0]["source_sha256"], hashlib.sha256(csv.read_bytes()).hexdigest())
        csv.write_text("130.02,110\n220,110\n")
        with self.assertRaisesRegex(ValueError, "波长"):
            self.read([log], self.root)

    def test_filename_suffix_and_explicit_role_codes(self):
        log = self.write_section("A 2inch _7°", name="03_A 2 inch_7°_20261123.txt")
        text = log.read_text().replace("直通光", "Z").replace("反射光", "F").replace("背景噪声", "B")
        log.write_text(text)
        run, series = self.read([log], self.root)
        self.assertEqual(run["machine"], "03")
        self.assertEqual(reporting.results(run, series)[0][4:], (60, 40, 50))

    def test_explicit_date_with_blank_machine_and_no_machine_keep_default_02(self):
        for title in ("20261123__A_2 inch_7°", "20261123_A_2 inch_7°", "A 2 inch _7°20261123"):
            with self.subTest(title=title):
                run, _ = self.read([self.write_section(title)], self.root)
                self.assertEqual((run["machine"], run["sample"]), ("02", "A"))

    def test_old_title_machine_from_matching_filename_and_repeated_angle(self):
        first = self.write_section("膜A 2 inch _7°（20261123）", name="261123_05_膜A_2inch_7°&15°.txt")
        second = self.write_section("20261123_05_膜A_2 inch_7°", 18)
        run, series = self.read([first, second], self.root)
        self.assertEqual(run["machine"], "05")
        self.assertEqual(run["recipe"]["repeats"], 2)
        self.assertEqual(reporting.results(run, series)[-1][:2], (7, 2))

    def test_missing_date_conflicts_and_unrecognized_scan_fail_closed(self):
        log = self.write_section("A 2 inch _7°20261123")
        text = log.read_text()
        for old, new, error in [("20261123", "", "日期"),
                                ("20261123", "20260229", "日期"),
                                ("A 2 inch", "20261124_02_A_2 inch", "日期"),
                                ("S态", "SP态", "偏振"),
                                ("S态", "S态/P", "偏振"),
                                ("S态", "S态 或 P", "偏振"),
                                ("Scan1 ", "Scan0 ", "编号"),
                                ("Scan1 ", "ScanX ", "编号"),
                                ("直通光", "背景光 直通光", "光路"),
                                ("直通光", "直通光 F", "光路"),
                                ("130-220", "-130-220", "波段"),
                                ("130-220", "130-220 nm 300-350", "波段")]:
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, error+".*请核对"):
                log.write_text(text.replace(old, new, 1))
                self.read([log], self.root)

    def test_missing_scan_cross_date_and_bad_grid_are_never_filled_in(self):
        log = self.write_section("A 2 inch _7°_20261123")
        text = log.read_text()
        log.write_text("\n".join(text.splitlines()[:-1]))
        with self.assertRaisesRegex(ValueError, "缺少.*背景"):
            self.read([log], self.root)
        log.write_text(text)
        csv = self.root / "20261123090000_det-1_0.csv"
        csv.rename(self.root / "20261124090000_det-1_0.csv")
        with self.assertRaisesRegex(ValueError, "Scan ?1.*20261123"):
            self.read([log], self.root)
        for data, reason in (("130,nan\n220,1", "数值"), ("130,10\n220,5\n220,1", "波长"),
                             ("130,1\n175,1\n220,1", "步长|网格"), ("130,1\n221,2", "波长")):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, reason):
                csv.write_text(data)
                self.read([log], self.root)

    def test_same_day_conflicts_and_mixed_detectors_are_rejected(self):
        log = self.write_section("A 2 inch _7°20261123")
        same = self.root / "20261123090000_det-1_0.csv"
        duplicate = self.root / "copy" / same.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(same.read_bytes())
        self.assertEqual(len(self.read([log], self.root)[1]), 18)
        duplicate.write_text("130,3\n220,1\n")
        with self.assertRaisesRegex(ValueError, "Scan ?1.*多"):
            self.read([log], self.root)
        duplicate.rename(self.root / "20261123090001_det-1_0.csv")
        with self.assertRaisesRegex(ValueError, "Scan ?1.*多"):
            self.read([log], self.root)
        same.rename(self.root / "20261124090000_det-1_0.csv")
        (self.root / "20261123090001_det-1_0.csv").rename(self.root / "20261123090001_det-0_0.csv")
        with self.assertRaisesRegex(ValueError, "探测器"):
            self.read([log], self.root)

    def test_reject_invalid_detector_timestamp_even_if_others_are_valid(self):
        log = self.write_section("A 2 inch _7°20261123")
        (self.root/"20261123090000_det-1_5.csv").rename(self.root/"20261123259000_det-1_5.csv")
        with self.assertRaisesRegex(ValueError, "时间"):
            self.read([log], self.root)

    def test_different_dates_on_title_and_next_line_are_not_silently_accepted(self):
        log = self.write_section("A 2 inch _7°20261123\n测试日期：20261124")
        with self.assertRaisesRegex(ValueError, "日期"):
            self.read([log], self.root)

    def test_never_reuse_reflection_or_mix_samples_or_machines(self):
        first = self.write_section("A 2 inch _7°20261123")
        second = self.write_section("20261123_02_A_2 inch_25°", 18)
        text = second.read_text()
        for old, new, error in [("Scan22 ", "Scan4 ", "复用"), ("Scan28 ", "Scan1 ", "复用"),
                                ("_A_", "_B_", "样品"), ("_02_", "_03_", "机台"),
                                ("20261123", "20261124", "日期")]:
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, error):
                second.write_text(text.replace(old, new, 1))
                self.read([first, second], self.root)


class UVComparisonTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("measurement.uv_compare"), "缺少原生 UV CSV 对比模块")
        from measurement.uv_compare import compare_csv
        self.compare = compare_csv
        self.snapshot, self.series = fixture()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"uv.csv"

    def test_cary_pairs_by_angle_and_exact_wavelength_without_interpolation(self):
        self.path.write_text(
            "Baseline 100%T,,S014-A 2inch S 15 30,,S014-A 2 inch P 15 30,,S014-A AVE 30 60,\n"
            "Wavelength,%T,Wavelength,%R,Wavelength,%R,Wavelength,%R\n"
            "132,100,132,40%,132,60%,132,70\n"
            "131.99,100,131.99,41,131.99,61,131.99,71\n"
            "130,100,130,42,130,62,130,72\n", encoding="utf-8-sig")
        rows = self.compare(self.snapshot, self.series, self.path)
        self.assertEqual([row[:7] for row in rows], reporting.results(self.snapshot, self.series))
        self.assertEqual(rows[0][7:], (42, 62, 52, 4))
        self.assertEqual(rows[1][7:], (None, None, None, None))
        self.assertEqual(rows[2][7:], (40, 60, 50, 6))
        self.assertEqual(rows[3][7:], (40, 60, 50, 7))
        self.assertEqual(rows[12][7:], (None, None, 72, -1))

    def test_shared_axis_blank_uv_and_bad_vuv_denominator(self):
        self.series[2][1] = (131, -10)
        self.path.write_text(",S014-A_S_15°,S014-A_P_15°\n波长(nm),反射率%,反射率%\n"
                             "130,50,\n131,51,41\n", encoding="gb18030")
        rows = self.compare(self.snapshot, self.series, self.path)
        self.assertEqual(rows[0][7:], (50, None, None, None))
        self.assertEqual(rows[1][7:], (51, 41, 46, None))
        self.assertEqual(rows[12][7:], (None, None, None, None))

    def test_cary_metadata_and_transmission_never_become_reflectance(self):
        text = ("Baseline 100%T,,S014-A S 15 30,,S014-A P 15 30,,S014-A 透射,\n"
                "Wavelength,%T,Wavelength,%R,Wavelength,%R,Wavelength,%T\n"
                "130,99,130,40,130,60,130,70\n"
                ",,,,,,,\nBaseline 100%T\nCollection Time: 11/21/2026 9:51:19 AM\n"
                "Operator Name:\nMethod Log\nSource change,350,320\n")
        for separator in (",", ";", "\t"):
            with self.subTest(separator=separator):
                self.path.write_text(text.replace(",", separator))
                rows = self.compare(self.snapshot, self.series, self.path)
                self.assertEqual(rows[0][7:], (40, 60, 50, 6))
                self.assertEqual(rows[1][7:], (None, None, None, None))

    def test_no_ave_from_mismatched_uv_reflection_angles(self):
        self.path.write_text("S014-A S 15 30,,S014-A P 15 60,\nWavelength,%R,Wavelength,%R\n"
                             "130,40,130,60\n")
        with self.assertRaisesRegex(ValueError, "反射角"):
            self.compare(self.snapshot, self.series, self.path)

    def test_mid_data_log_marker_cannot_hide_numeric_measurements(self):
        self.path.write_text("S014-A S 15,,S014-A P 15,\nWavelength,%R,Wavelength,%R\n"
                             "130,40,130,60\nMethod Log\n131,44,131,61\n")
        with self.assertRaisesRegex(ValueError, "第 4 行"):
            self.compare(self.snapshot, self.series, self.path)

    def test_reject_unresolved_wavelengths_units_and_sample_or_angle_mismatch(self):
        text = "S014-A S 15,,S014-A P 15,\nWavelength,%R,Wavelength,%R\n130,1,130,2\n131,3,131,4\n"
        for old, new, message in [
                ("S014-A", "S014-B", "样品"), (" 15", " 7", "角度"),
                ("S014-A P 15", "S014-A S 15", "重复"), ("%R", "%T", "%R"),
                ("131", "130", "重复波长"), (",3,", ",Nan,", "有限"),
                ("130,1,130,2\n131,3,131,4", "222,1,222,2", "同波长"),
                ("S014-A S 15", "S014-A SP 15", "偏振")]:
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, message+".*请核对"):
                self.path.write_text(text.replace(old, new))
                self.compare(self.snapshot, self.series, self.path)
