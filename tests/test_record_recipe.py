from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from measurement.method import Library, plan
from measurement.optics import count_checks
from measurement.station_devices import validate_profile
from test_instruments import synthetic_profile

SOURCE = Path(__file__).resolve().parents[1]/"documentation"/"demo-scan.txtc"
NUMBERS = [101,104,107,102,105,108,103,106,109,201,204,207,202,205,208,203,206,209]


class TestRecordRecipe(TestCase):
    def setUp(self):
        from measurement.record_recipe import read_recipe
        self.read = read_recipe
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_import_row_order_slits_angles_and_identity_survive_draft(self):
        recipe = self.read(SOURCE)
        library = Library(self.root)
        i = library.draft(recipe)
        item = Library(self.root).items[i]
        self.assertEqual(item["status"], "draft")
        self.assertEqual(recipe["product"], "Demo")
        self.assertEqual(recipe["record"]["size"], "2 inch")
        self.assertEqual(recipe["record"]["slits"], [0.4,0.6])
        rows = plan(item["recipe"])
        self.assertEqual([r["source_scan"] for r in rows], NUMBERS)
        self.assertEqual([r["polarizer"] for r in rows], [90]*9+[0]*9)
        self.assertEqual([r["axes_deg"] for r in rows], [[0,180],[24,48],[24,66]]*6)
        self.assertEqual(sum(r["count"] for r in rows), 378)
        self.assertEqual(count_checks(rows),12)
        self.assertEqual(rows[9]["pol"],"S")

    def test_step_annotation_precedes_default_and_maps_filter_ranges(self):
        normal = self.read(SOURCE)
        self.assertEqual([band[2:] for band in normal["bands"]],
                         [[1,"滤光片 1"],[1,"滤光片 2"],[1,"滤光片 3"]])
        path = self.root/"step.txt"
        text = SOURCE.read_text(encoding="utf8").replace("140-160 nm", "120-220 nm 步长 0.2 nm")
        path.write_text(text,encoding="utf8")
        self.assertEqual(self.read(path)["bands"][0],[120,220,.2,"滤光片 1"])
        path.write_text(text.replace("步长 0.2","步长 0.5",1),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"步长"):
            self.read(path)

    def test_missing_duplicate_inconsistent_and_binary_inputs(self):
        data = SOURCE.read_text(encoding="utf8")
        file = self.root/"record.txtc"
        for text, msg in [(data.rsplit("Scan209",1)[0],"完整"), (data.replace("Scan104 ", "Scan101 "), "编号"),
                          (data.replace("24° 48°","24° 49°",1),"位置"),
                          (data.replace("90°","89°",1),"偏振"),
                          (data.replace("0.4 mm","0.3 mm",1),"狭缝"),
                          ("\0\0\1abc","文本")]:
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg):
                file.write_text(text, encoding="utf8")
                self.read(file)

    def test_gb18030_txt_and_role_major_sequence(self):
        head, *lines = SOURCE.read_text(encoding="utf8").splitlines()[1:]
        scans = [line for line in lines if line]
        path = self.root/"测量.TXT"
        path.write_bytes("\n".join([head]+[scans[i] for p in (0,9) for k in range(3)
                                          for i in range(p+k,p+9,3)]).encode("gb18030"))
        r = self.read(path)
        self.assertEqual([s["source_scan"] for s in plan(r)][:9],list(range(101,110)))
        r["bands"][0][2]=.5
        self.assertEqual(plan(r)[0]["count"],41)

    def test_no_implicit_publish_or_motion_with_ambiguous_parameters(self):
        r = self.read(SOURCE)
        p = synthetic_profile()
        p["axes"]["wave"].update(maximum=400, max_move=400)
        lib = Library(self.root)
        i = lib.draft(r)
        lib.items[i]["tested"] = "SIM"
        with self.assertRaisesRegex(ValueError, "步长"):
            lib.publish(i)
        with self.assertRaisesRegex(ValueError, "步长"):
            validate_profile(p,r,plan(r))
        r["record_verified"] = True
        with self.assertRaisesRegex(ValueError, "位置表"):
            validate_profile(p,r,plan(r))
        p["positions"] = [dict(angle=24, Z=[0,180], F=[24,48], B=[24,66])]
        validate_profile(p,r,plan(r))
        self.assertEqual(p["initial"]["wave"],129)
