"""Exercise the historical reader with synthetic manual files and round-tripped reports."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from measurement.legacy_import import read_measurements
from measurement.records import export_import, load_import, store_import
from measurement.reporting import export_run
from measurement.scan_output import export_trace
from test_reports import fixture


class ImportIntegrity(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.log = self.source / "test.txt"
        self.paths = []
        lines = ["Sample 2 inch _15° 20240123"]
        for pol in "SP":
            for role, value in (("入射光", 110), ("反射光", 70), ("背景光", 10)):
                n = len(self.paths)
                lines.append(f"Scan{n+1} {pol}态 130-132 nm {role}")
                path = self.source / f"20240123090000_det-0_{n}.csv"
                self.paths.append(path)
                meta = dict(tstamp=datetime(2024, 1, 23, 9), steps_per_value=100, mm_per_nm=0)
                export_trace(path, meta, 0, [130, 131, 132], [value]*3, simulated=True)
        self.text = "\n".join(lines)
        self.log.write_text(self.text, encoding="utf8")

    def read(self, text):
        self.log.write_text(text, encoding="utf8")
        return read_measurements([self.log], self.source)[0]

    def test_manual_simulation_stays_marked_in_snapshot_and_workbook(self):
        for prefix in ("# SIM · offline simulation", "# MMC SIM · simulated-run"):
            with self.subTest(prefix=prefix):
                for p in self.paths:
                    data = p.read_text(encoding="utf8").replace("# SIM · offline simulation", prefix)
                    p.write_text(data, encoding="utf8")
                path = store_import(self.root, [self.log], self.source)
                run, _ = load_import(path)
                self.assertEqual(run["mode"], "SIM")
                report = export_import(path, None)
                self.assertEqual(report.name, "模拟报告.xlsx")
                with ZipFile(report) as book:
                    self.assertIn("模拟", book.read("xl/worksheets/sheet1.xml").decode())

    def test_reject_mixed_sources_and_conflicting_headers(self):
        last = self.paths[-1]
        data = last.read_text(encoding="utf8")
        for mark in ("", "# MMC LIVE · measurement", "# MMC LIVE · measurement\n# SIM"):
            with self.subTest(mark=mark), self.assertRaisesRegex(ValueError, "模拟"):
                last.write_text(data.replace("# SIM · offline simulation", mark), encoding="utf8")
                self.read(self.text)

    def test_reject_explicit_non_wavelength_axes_and_allow_legacy_nm(self):
        first = self.paths[0]
        data = first.read_text(encoding="utf8")
        for label in ("Position (deg)", "Position (mm)", "Position (index)", "sample (deg)",
                      "detector (deg)", "wave (index)", "theta2theta (deg)"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "波长"):
                first.write_text(data.replace("Position (nm)", label), encoding="utf8")
                self.read(self.text)
        first.write_text(data.replace("Position (nm)", "wave (nm)"), encoding="utf8")
        self.assertEqual(self.read(self.text)["mode"], "SIM")
        for p in self.paths:
            p.write_text("# Steps/mm: 12\n# Position (nm),Mean Current(A)\n130,1\n131,2\n132,3\n")
        self.assertEqual(self.read(self.text)["mode"], "LIVE")

    def test_reject_coarsened_grid_even_if_all_files_agree(self):
        for text in ("# 步长 0.2 nm\n" + self.text,
                     self.text.replace("132 nm", "132 nm Step 0.5 nm", 1)):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "步长"):
                self.read(text)

    def test_inline_step_overrides_global_for_its_whole_band(self):
        self.assertEqual({a["step_source"] for a in self.read(self.text)["selected"]}, {"inferred"})
        text = "# 步长 0.2 nm\n" + self.text.replace("132 nm", "132 nm Step 1 nm", 1)
        self.assertEqual({a["step_source"] for a in self.read(text)["selected"]}, {"declared"})
        self.assertEqual({r["step"] for r in self.read(text)["plan"]}, {1})
        for bad in ("# 步长 1 mm\n" + self.text, "# Step 1 nm\n# Step 0.2 nm\n" + self.text,
                    text.replace("132 nm 反射光", "132 nm 步长 0.2 nm 反射光", 1)):
            with self.subTest(text=bad), self.assertRaisesRegex(ValueError, "步长"):
                self.read(bad)

    def test_exported_grid_cannot_be_silently_decimated(self):
        report = export_run(self.root, *fixture())
        for path in report.parent.glob("*.csv"):
            lines = path.read_text(encoding="utf8").splitlines()
            del lines[-2]
            path.write_text("\n".join(lines), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "步长"):
            read_measurements(list(report.parent.glob("*.txt")), report.parent)

    def test_structured_identity_preserves_underscores_and_fullwidth_text(self):
        run, series = fixture()
        run.update(machine="VUV_02", sample="Ｓ_０５", size="12_mm")
        folder = export_run(self.root, run, series).parent
        log, = folder.glob("*.txt")
        snapshot = store_import(self.root, [log], folder)
        back, _ = load_import(snapshot)
        for key in ("machine", "sample", "size"):
            self.assertEqual(back[key], run[key])

    def test_inconsistent_exported_title_is_rejected(self):
        report = export_run(self.root, *fixture())
        log, = report.parent.glob("*.txt")
        original = log.read_text(encoding="utf-8-sig")
        log.write_text(original.replace("_02_S014-A_", "_03_S014-A_"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "标题"):
            read_measurements([log], report.parent)
