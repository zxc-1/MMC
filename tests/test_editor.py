"""Exercise the recipe editor with Qt's offscreen platform and the real planner."""
from copy import deepcopy
from importlib.util import find_spec
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def example():
    return {
        "name": "VUV 标准", "product": "2 inch", "version": 2, "notes": "试测",
        "angles": [30.0],
        "bands": [[130, 220, 1, "A"], [220, 300, 1, "B"], [300, 350, 1, "C"]],
        "pols": ["S", "P"], "roles": ["Z", "F", "B"],
        "order": ["angle", "pol", "band", "role"], "repeats": 1,
        "settle": 1.23, "delay": 0.01, "avg": 2, "instrument_avg": 3,
        "placements": {"Z": "取出样品", "F": "装样", "B": "遮光"},
        "low": None, "high": None,
    }


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("utilities_qt.editor"), "配方编辑器尚未提供")
        from PyQt5.QtWidgets import QApplication
        from utilities_qt.editor import RecipeEditor
        self.__class__.app = QApplication.instance() or QApplication([])
        self.source = example()
        self.dialog = RecipeEditor(self.source)
        self.addCleanup(self.dialog.deleteLater)

    def test_save_roundtrips_template_without_changes(self):
        d = self.dialog
        d.save.click()
        self.assertEqual(d.result(), d.Accepted, d.error.text())
        self.assertEqual(d.value, example())
        d.value["bands"][0][3] = "新滤片"
        self.assertEqual(self.source, example())

    def test_preview_uses_full_order_and_point_count(self):
        d = self.dialog
        d.tabs.setCurrentIndex(2)
        self.assertEqual(d.preview.rowCount(), 18, d.error.text())
        self.assertIn("1,338", d.summary.text())
        self.assertIn("入射", d.preview.item(0, 4).text())
        d.tabs.setCurrentIndex(0)
        d.bands.table.item(1, 2).setText("0")
        d.tabs.setCurrentIndex(2)
        self.assertEqual(d.preview.rowCount(), 0)
        self.assertTrue(d.error.text())
        self.assertNotIn("1,338", d.summary.text())

    def test_editing_rows_preserves_user_order_and_cancel_does_not_leak(self):
        d = self.dialog
        d.angles.add.click()
        d.angles.table.item(1, 0).setText("45")
        d.angles.up.click()
        self.assertEqual(d.angles.table.item(0, 0).text(), "45")
        d.angles.down.click()
        d.angles.drop.click()
        self.assertEqual(d.angles.table.rowCount(), 1)
        d.bands.table.setCurrentCell(1, 1)
        d.bands.up.click()
        self.assertEqual(d.bands.table.item(0, 3).text(), "B")
        d.reject()
        self.assertIsNone(d.value)
        self.assertEqual(self.source, example())

    def test_order_limits_and_metadata_survive_edits(self):
        d = self.dialog
        d.fields["name"].setText("  批次二  ")
        d.fields["notes"].setPlainText("补充说明\n换样")
        d.fields["low"].setText("0")
        d.fields["high"].setText("98.5")
        d.fields["repeats"].setText("2")
        d.pols.setCurrentIndex(1)
        d.roles.setCurrentIndex(1)
        d.order.setCurrentIndex(1)
        d.placements["F"].setText("重新装样")
        d.save.click()
        self.assertEqual(d.result(), d.Accepted, d.error.text())
        self.assertEqual(d.value["version"], 2)
        self.assertEqual(d.value["name"], "批次二")
        self.assertEqual(d.value["notes"], "补充说明\n换样")
        self.assertEqual(d.value["repeats"], 2)
        self.assertEqual(d.value["pols"], ["P", "S"])
        self.assertNotEqual(d.value["roles"], self.source["roles"])
        self.assertNotEqual(d.value["order"], self.source["order"])
        self.assertEqual(d.value["placements"]["F"], "重新装样")
        self.assertEqual((d.value["low"], d.value["high"]), (0.0, 98.5))
        self.assertEqual(self.source, example())

    def test_rejects_invalid_input_without_committing(self):
        d = self.dialog
        for key, value in (("name", " "), ("settle", "-1"), ("delay", "NaN"),
                           ("avg", "2.5"), ("instrument_avg", "0"),
                           ("low", "-inf"), ("repeats", "")):
            with self.subTest(field=key):
                edit = d.fields[key]
                original = edit.text()
                edit.setText(value)
                d.save.click()
                self.assertTrue(d.error.text())
                self.assertIsNone(d.value)
                self.assertNotEqual(d.result(), d.Accepted)
                edit.setText(original)
        d.fields["low"].setText("91")
        d.fields["high"].setText("84")
        d.save.click()
        self.assertTrue(d.error.text())
        self.assertIsNone(d.value)
        d.fields["high"].clear()
        d.save.click()
        self.assertEqual(d.result(), d.Accepted, d.error.text())
        self.assertEqual((d.value["low"], d.value["high"]), (91, None))

    def test_planner_can_block_save(self):
        d = self.dialog
        d.bands.table.item(0, 2).setText("7")
        d.save.click()
        self.assertTrue(d.error.text())
        self.assertIsNone(d.value)
        self.assertEqual(self.source, example())
