"""The startup gate requires a deliberate choice after the three reference values are visible."""
from unittest import TestCase
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QLabel, QPushButton
from PyQt5.QtTest import QTest
from utilities_qt.widgets import app_instance
from test_instruments import synthetic_profile


class StartConfirmationTests(TestCase):
    def setUp(self):
        from utilities_qt import station_controls
        self.app = app_instance()
        self.assertTrue(hasattr(station_controls, "StartConfirmation"),
                        "缺少可核对三轴档案值、展开连接详情的启动确认框")
        self.profile = synthetic_profile()
        self.dialog = station_controls.StartConfirmation(self.profile)
        self.addCleanup(self.dialog.deleteLater)
        self.addCleanup(self.dialog.close)
        self.dialog.show()
        self.app.processEvents()

    def visible_text(self):
        return " ".join(label.text() for label in self.dialog.findChildren(QLabel) if label.isVisible())

    def button(self, title):
        return next(b for b in self.dialog.findChildren(QPushButton) if b.text() == title)

    def test_reference_values_visible_and_ports_collapsed_until_requested(self):
        text = self.visible_text()
        for word in ("单色仪波长", "样品台角度", "探测器角度", "档案", "静止"):
            self.assertIn(word, text)
        for port in self.profile["ports"].values():
            self.assertNotIn(port, text)
        details = self.button("查看设备及连接详情")
        details.click()
        self.app.processEvents()
        for port in self.profile["ports"].values():
            self.assertIn(port, self.visible_text())
        self.assertIn(self.profile["machine"], self.visible_text())
        details.click()
        self.app.processEvents()
        self.assertTrue(self.dialog.isVisible())
        self.assertNotIn(self.profile["ports"]["main"], self.visible_text())

    def test_return_cannot_confirm_even_with_enable_focused(self):
        enable = self.button("确认并启用")
        self.assertFalse(enable.isDefault())
        enable.setFocus()
        QTest.keyClick(enable, Qt.Key_Return)
        self.assertNotEqual(self.dialog.result(), QDialog.Accepted)

    def test_explicit_choice_is_required(self):
        enable = self.button("确认并启用")
        self.assertFalse(enable.isEnabled())
        self.dialog.ack_check.click()
        self.assertTrue(enable.isEnabled())
        enable.click()
        self.assertEqual(self.dialog.result(), QDialog.Accepted)

    def test_escape_rejects(self):
        QTest.keyClick(self.dialog, Qt.Key_Escape)
        self.assertFalse(self.dialog.isVisible())
        self.assertEqual(self.dialog.result(), QDialog.Rejected)

    def test_no_axis_value_or_unit_is_split_and_no_fallback_to_fixed_demo_values(self):
        from utilities_qt.station_controls import StartConfirmation
        self.profile["initial"].update(wave=147.125, sample=-2.5, detector=179.75)
        dialog = StartConfirmation(self.profile)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        for value in ("147.125 nm", "-2.5°", "179.75°"):
            field, = [label for label in dialog.findChildren(QLabel) if label.text() == value]
            self.assertFalse(field.wordWrap())
            self.assertGreaterEqual(field.width(), field.minimumSizeHint().width())

    def test_cancel_has_initial_focus_and_rejects(self):
        cancel = self.button("取消")
        self.assertTrue(cancel.hasFocus())
        cancel.click()
        self.assertFalse(self.dialog.isVisible())
        self.assertEqual(self.dialog.result(), QDialog.Rejected)

    def test_title_bar_close_rejects(self):
        self.dialog.close()
        self.assertEqual(self.dialog.result(), QDialog.Rejected)
