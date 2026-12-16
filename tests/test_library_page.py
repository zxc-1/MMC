"""Inline recipe management against the actual recipe store and planner."""
from importlib.util import find_spec
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from measurement.method import Library, template
from utilities_qt.widgets import app_instance, fill, table


class Controls:
    """Use the original recipe operations without the instrument worker."""
    from utilities_qt.recipe_ui import RecipeControls
    chosen = RecipeControls.chosen
    trial = RecipeControls.trial
    publish = RecipeControls.publish
    retire = RecipeControls.retire
    compare_versions = RecipeControls.compare_versions
    revision_text = RecipeControls.revision_text
    change_mode = RecipeControls.change_mode

    def __init__(self, root):
        from PyQt5.QtWidgets import QComboBox, QDialog, QLineEdit, QAction
        self.lib = Library(root)
        self.recipes = table(["名称"])
        self.station = SimpleNamespace(bench=None)
        self.view = SimpleNamespace(simulated=True, recipe_action=QAction(checkable=True))
        self.pages = []
        self.workspace = SimpleNamespace(show_page=self.pages.append)
        self.session = None
        self.mode, self.pick = QComboBox(), QComboBox()
        self.mode.addItem("SIM")
        self.library_dialog = QDialog()
        self.machine = QLineEdit()
        self.reload()

    def reload(self):
        fill(self.recipes, [[entry["recipe"]["name"]] for entry in self.lib.items])
        self.change_mode()

    def preview(self):
        pass


class LibraryTests(TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("utilities_qt.library_page"), "主窗口尚未嵌入配方库")
        from utilities_qt.library_page import LibraryPage
        self.app = app_instance()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.controls = Controls(temp.name)
        self.page = LibraryPage(self.controls)
        self.addCleanup(self.page.deleteLater)
        self.page.resize(1230, 640)
        self.page.show()
        self.app.processEvents()

    def test_new_recipe_auto_assigns_filters_and_splits_broad_range(self):
        p = self.page
        p.new_button.click()
        p.editor.fields["name"].setText("新方法")
        bands = p.editor.bands
        while bands.edits:
            bands.drop(0)
        bands.append()
        fields = bands.edits[0]
        self.assertEqual(fields[2].text(),"1")
        fields[0].setText("130")
        fields[1].setText("350")
        fields[1].editingFinished.emit()
        self.assertEqual([r[3] for r in bands.values()],["滤光片 1","滤光片 2","滤光片 3"])
        self.assertEqual(p.editor._read()[0]["bands"],
                         [[130,220,1,"滤光片 1"],[220,300,1,"滤光片 2"],[300,350,1,"滤光片 3"]])

    def test_import_record_is_a_preview_until_saved(self):
        from test_record_recipe import SOURCE, NUMBERS
        from measurement.method import plan
        p = self.page
        with patch("PyQt5.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(SOURCE), "")):
            p.import_button.click()
        self.assertTrue(p.dirty)
        self.assertFalse(p.import_button.isEnabled())
        self.assertEqual(len(self.controls.lib.items), 1)
        p.editor.tabs.setCurrentIndex(3)
        self.assertEqual(p.editor.preview.rowCount(), 18)
        self.assertIn(f"Scan{NUMBERS[0]}", p.editor.preview.item(0,0).text())
        p.editor.tabs.setCurrentIndex(0)
        p.editor.bands.edits[0][2].setText("0.5")
        p.save_button.click()
        item = Library(self.controls.lib.root).items[-1]
        self.assertEqual(item["status"], "draft")
        self.assertFalse(item["recipe"]["record_verified"])
        self.assertEqual([r["source_scan"] for r in plan(item["recipe"])], NUMBERS)
        self.assertEqual(plan(item["recipe"])[0]["step"],.5)
        self.assertTrue(p.trial_button.isEnabled())

    def test_embedded_editor_shows_real_plan_and_preserves_version(self):
        p = self.page
        self.assertEqual([p.editor.tabs.tabText(i) for i in range(4)],
                         ["基础参数", "顺序与采集", "判定范围", "扫描预览"])
        self.assertFalse(p.editor.isWindow())
        self.assertFalse(p.editor.fields["name"].isEnabled())
        p.copy_button.click()
        p.editor.angles.append(30)
        p.editor.fields["notes"].setPlainText("添加角度")
        p.editor.tabs.setCurrentIndex(3)
        self.assertEqual(p.editor.preview.rowCount(), 36)
        self.assertIn("2,676", p.summary.text())
        p.save_button.click()
        items = Library(self.controls.lib.root).items
        self.assertEqual(items[0]["recipe"], template())
        self.assertEqual(items[1]["recipe"]["angles"], [15, 30])
        self.assertEqual(items[1]["recipe"]["version"], 2)
        self.assertEqual(items[1]["status"], "draft")
        self.assertFalse(p.publish_button.isEnabled())
        self.assertIn("角度", self.controls.revision_text())

    def test_validation_errors_do_not_create_a_revision(self):
        p = self.page
        p.new_button.click()
        p.editor.fields["name"].setText("紫外镜")
        p.editor.bands.edits[1][2].setText("7")
        p.save_button.click()
        self.assertIn("步长", p.summary.text())
        self.assertEqual(len(self.controls.lib.items), 1)
        p.editor.bands.edits[1][2].setText("1")
        p.editor.fields["low"].setText("80")
        p.editor.fields["high"].setText("70")
        self.assertFalse(p.save_button.isEnabled())
        p.editor.fields["high"].setText("85")
        p.save_button.click()
        self.assertEqual(self.controls.lib.items[-1]["recipe"]["high"], 85)

    def test_filter_trial_publish_and_retire_target_selected_version(self):
        p, c = self.page, self.controls
        index = c.lib.draft(dict(template(), product="反射镜", name="测试一"))
        c.lib.draft(dict(template(), name="测试二"))
        c.reload()
        p.refresh()
        p.search.setText("反射镜")
        self.assertEqual(p.list.count(), 1)
        self.assertEqual(c.chosen(), index)
        p.trial_button.click()
        self.assertEqual(c.pages, [0])
        self.assertTrue(c.view.recipe_action.isChecked())
        self.assertEqual(c.pick.currentData(), index)
        from measurement.runner import Session
        draft = c.lib.new()
        c.lib.pick(draft, index, trial=True)
        run = c.lib.start(dict(draft, sample="样品", size="2 inch", operator="测试"))
        trial = Session(c.lib, run)
        trial.begin()
        while trial.state in ("confirm", "scanning"):
            if trial.state == "confirm":
                trial.confirm()
            trial.tick(500)
        trial.archive()
        p.refresh()
        with patch("utilities_qt.recipe_ui.ask", return_value=True):
            p.publish_button.click()
            self.assertEqual(c.lib.items[index]["status"], "published")
            p.retire_action.trigger()
            self.assertEqual(c.lib.items[index]["status"], "retired")
        self.assertEqual(c.lib.items[-1]["status"], "draft")
        p.status.setCurrentIndex(p.status.findData("published"))
        self.assertEqual(p.list.count(), 0)
        self.assertFalse(p.copy_button.isEnabled())

    def test_refresh_keeps_unsaved_edits_and_no_real_trial(self):
        p = self.page
        p.copy_button.click()
        p.editor.fields["product"].setText("待保存")
        p.refresh()
        self.assertEqual(p.editor.fields["product"].text(), "待保存")
        p.save_button.click()
        self.controls.view.simulated = False
        p.refresh()
        self.assertFalse(p.trial_button.isEnabled())
        self.assertTrue(p.save_button.visibleRegion().contains(p.save_button.rect().center()))

    def test_summary_and_notes_fit_in_compact_page(self):
        p = self.page
        p.copy_button.click()
        p.editor.angles.append(30)
        self.app.processEvents()
        self.assertGreaterEqual(p.summary.width(), p.summary.fontMetrics().horizontalAdvance(p.summary.text()))
        self.assertEqual(p.editor.tabs.widget(0).verticalScrollBar().maximum(), 0)

    def test_untested_draft_is_editable_but_needs_save_before_trial(self):
        p = self.page
        p.copy_button.click()
        p.save_button.click()
        self.assertTrue(p.editor.fields["name"].isEnabled())
        self.assertTrue(p.trial_button.isEnabled())
        p.editor.fields["notes"].setPlainText("新测量条件")
        self.assertFalse(p.trial_button.isEnabled())
        p.save_button.click()
        self.assertEqual(self.controls.lib.items[-1]["recipe"]["version"], 3)
        self.assertEqual(self.controls.lib.items[-1]["recipe"]["notes"], "新测量条件")

    def test_edit_band_list_and_remove_angles(self):
        p = self.page
        p.copy_button.click()
        d = p.editor
        d.add_band.click()
        self.assertFalse(p.save_button.isEnabled())
        d.bands.drop(3)
        d.angles.append(45)
        d.angles.items[0][0].click()
        p.save_button.click()
        self.assertEqual(self.controls.lib.items[-1]["recipe"]["angles"], [45])
        self.assertEqual(len(self.controls.lib.items[-1]["recipe"]["bands"]), 3)

    def test_esc_does_not_hide_the_embedded_editor_and_cancel_needs_confirmation(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        from PyQt5.QtWidgets import QMessageBox
        p = self.page
        p.new_button.click()
        p.editor.fields["name"].setText("未保存")
        self.app.processEvents()
        QTest.keyClick(p.editor.fields["name"], Qt.Key_Escape)
        self.assertTrue(p.editor.isVisible())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            p.cancel_action.trigger()
        self.assertEqual(p.editor.fields["name"].text(), "未保存")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            p.cancel_action.trigger()
        self.assertEqual(p.editor.fields["name"].text(), template()["name"])
        self.assertEqual(len(self.controls.lib.items), 1)

    def test_trial_disabled_while_a_measurement_is_active(self):
        p = self.page
        p.copy_button.click()
        p.save_button.click()
        self.controls.session = object()
        p.refresh()
        self.assertFalse(p.trial_button.isEnabled())

    def test_new_recipe_remains_discoverable_without_clicking_an_existing_recipe(self):
        p = self.page
        p.new_button.click()
        p.editor.fields["name"].setText("真实记录")
        p.save_button.click()
        self.assertEqual(self.controls.chosen(), 1)
        self.assertEqual(p.editor.fields["name"].text(), "真实记录")
        self.assertEqual(self.controls.lib.items[1]["recipe"]["version"], 1)
        self.assertIn("真实记录", p.title.text())
