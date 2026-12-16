"""A draft needs the archived, intact trial for this revision before release."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from measurement.method import Library, load, revision_text, save
from measurement.record_recipe import read_recipe
from test_measurement_quality import trial
from test_record_recipe import SOURCE


class PublishTrial(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.session = trial(self.root)
        self.session.archive()
        self.index = self.session.run["idx"]
        self.path = self.session.folder / "run.json"

    def assert_blocked(self):
        lib = Library(self.root)
        before = lib.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "试测"):
            lib.publish(self.index)
        self.assertEqual(lib.items[self.index]["status"], "draft")
        self.assertEqual(lib.path.read_bytes(), before)

    def test_missing_or_corrupt_selected_data_blocks_release_until_repaired(self):
        path = self.session.folder / self.session.run["selected"][0]["path"]
        original = path.read_bytes()
        path.write_bytes(b"damaged")
        self.assert_blocked()
        path.unlink()
        self.assert_blocked()
        path.write_bytes(original)
        Library(self.root).publish(self.index)
        self.assertEqual(Library(self.root).items[self.index]["status"], "published")

    def test_only_an_archived_trial_for_the_exact_recipe_and_index_can_publish(self):
        saved = load(self.path)
        for change in (dict(id="other"), dict(state="review"), dict(trial=False),
                       dict(idx=0), dict(idx=True), dict(selected=[]), dict(attempts=[]),
                       dict(recipe=dict(saved["recipe"], version=1)),
                       dict(recipe=dict(saved["recipe"], avg=4))):
            with self.subTest(change=change):
                save(self.path, dict(saved, **change))
                self.assert_blocked()

    def test_missing_or_malformed_run_is_a_publish_error(self):
        self.path.write_text("[]")
        self.assert_blocked()
        self.path.write_text("{}")
        self.assert_blocked()
        self.path.unlink()
        self.assert_blocked()


class RevisionOptics(TestCase):
    def setUp(self):
        self.old = read_recipe(SOURCE)
        self.new = deepcopy(self.old)
        self.new["version"] += 1

    def diff(self):
        return revision_text([dict(recipe=self.old), dict(recipe=self.new)], 1)

    def test_display_actual_changes_by_scan_condition(self):
        self.new["record"]["slits"] = [.7, .8]
        row = self.new["record"]["rows"][1]
        row.update(axes_deg=[25, 49], polarizer=45)
        self.new["record"]["rows"].reverse()
        text = self.diff()
        for token in ("24°", "反射光", "P态", "140", "160", "样品轴", "24° → 25°",
                      "探测器轴", "48° → 49°", "偏振器", "90° → 45°",
                      "入口狭缝", "0.4 mm → 0.7 mm", "出口狭缝", "0.6 mm → 0.8 mm"):
            self.assertIn(token, text)
        self.assertNotIn("入射光", text)
        self.assertNotIn("背景光", text)

    def test_unbound_or_renumbered_source_rows_do_not_change_the_effective_plan(self):
        for recipe in (self.old, self.new):
            del recipe["bands"][0]
        self.new["record"]["rows"][0]["axes_deg"] = [5, 20]
        self.new["record"]["rows"][4]["source_scan"] = 400
        self.new["record"]["rows"].reverse()
        self.assertIn("条件相同", self.diff())

    def test_removed_optical_settings_are_visible(self):
        del self.new["record"]
        text = self.diff()
        self.assertIn("偏振器", text)
        self.assertIn("入口狭缝", text)
        self.assertIn("未指定", text)
