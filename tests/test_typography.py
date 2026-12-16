"""The application's typefaces must not depend on the machine's dialog font."""
from PyQt5.QtGui import QFont, QFontInfo, QTextLayout
from PyQt5.QtWidgets import QLabel
from qt_fixture import WindowCase
from utilities_qt.widgets import app_instance


class Typography(WindowCase):
    def setUp(self):
        app = app_instance()
        previous = app.font()
        app.setFont(QFont("Times New Roman"))
        self.addCleanup(app.setFont, previous)
        super().setUp()

    def test_main_window_and_designer_controls_override_serif_default(self):
        w = self.boot()
        widgets = [w.findChild(QLabel, "wordmark"), w.start_set_spinbox,
                   w.dmw.label_4, w.dmw.samp_combo]
        for widget in widgets:
            with self.subTest(widget=widget.objectName()):
                self.assertIn(QFontInfo(widget.font()).family(),
                              (".AppleSystemUIFont", "Inter"))
                self.assertNotIn("Bahnschrift", widget.font().family())

    def test_chinese_and_latin_text_use_the_selected_families(self):
        self.boot()
        label = QLabel("MMC 160.8 光谱测量", self.window)
        label.ensurePolished()
        layout = QTextLayout(label.text(), label.font())
        layout.beginLayout()
        layout.createLine()
        layout.endLayout()
        families = {run.rawFont().familyName() for run in layout.glyphRuns()}
        self.assertTrue(families & {".AppleSystemUIFont", ".SF NS", "Inter"}, families)
        self.assertTrue(families & {"PingFang SC", "Source Han Sans CN"}, families)
        for run in layout.glyphRuns():
            self.assertNotIn(0, run.glyphIndexes())

    def test_graph_uses_the_application_typefaces(self):
        w = self.boot()
        canvas = w.display.canvas
        canvas.pts = [(130., 1.), (160.8, 4.), (220., 2.)]
        canvas.draw()
        self.assertIn(canvas.axes.xaxis.label.get_fontname(), ("System Font", "Inter"))
        for tick in canvas.axes.get_xticklabels():
            self.assertIn(tick.get_fontname(), ("System Font", "Inter"))
