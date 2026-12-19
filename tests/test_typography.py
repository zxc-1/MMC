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
        from utilities_qt import typography
        w = self.boot()
        widgets = [w.findChild(QLabel, "wordmark"), w.start_set_spinbox,
                   w.dmw.label_4, w.dmw.samp_combo]
        for widget in widgets:
            with self.subTest(widget=widget.objectName()):
                self.assertIn(QFontInfo(widget.font()).family(),
                              ("Frex Sans GB VF", "Frex Sans GB", "Inter"))
                self.assertNotIn("Bahnschrift", widget.font().family())
                self.assertLessEqual(QFontInfo(widget.font()).weight(), 75)
        self.assertEqual(typography.mono_family(), "DejaVu Sans Mono")

    def test_chinese_and_latin_text_use_the_selected_families(self):
        self.boot()
        label = QLabel("MMC 160.8 光谱测量", self.window)
        label.ensurePolished()
        layout = QTextLayout(label.text(), label.font())
        layout.beginLayout()
        layout.createLine()
        layout.endLayout()
        families = {run.rawFont().familyName() for run in layout.glyphRuns()}
        self.assertTrue(families & {"Frex Sans GB VF", "Frex Sans GB", "Inter"}, families)
        self.assertFalse(families & {"Times New Roman", "MS Shell Dlg 2", "Bahnschrift"}, families)
        for run in layout.glyphRuns():
            self.assertNotIn(0, run.glyphIndexes())

    def test_graph_uses_the_application_typefaces(self):
        w = self.boot()
        canvas = w.display.canvas
        canvas.pts = [(130., 1.), (160.8, 4.), (220., 2.)]
        canvas.draw()
        self.assertIn(canvas.axes.xaxis.label.get_fontname(), ("Frex Sans GB VF", "Frex Sans GB", "Inter"))
        for tick in canvas.axes.get_xticklabels():
            self.assertIn(tick.get_fontname(), ("Frex Sans GB VF", "Frex Sans GB", "Inter"))

    def test_buttons_remain_unclipped_and_centered_across_pages(self):
        from PyQt5.QtGui import QImage
        from PyQt5.QtWidgets import QPushButton

        w = self.boot()
        w.resize(1536, 960)
        self.app.processEvents()
        ws = w.workspace

        checked_buttons = []
        for page_idx in (0, 1, 2, 3):
            ws.show_page(page_idx)
            self.app.processEvents()
            root = ws.extra[page_idx] if page_idx else ws.work
            for btn in root.findChildren(QPushButton):
                if not btn.isVisible() or btn.width() < 24 or btn.height() < 22:
                    continue
                txt = btn.text().strip()
                if not txt:
                    continue
                checked_buttons.append((page_idx, txt, btn))
                fm = btn.fontMetrics()
                icon_w = (btn.iconSize().width() + 4) if not btn.icon().isNull() else 0
                self.assertGreaterEqual(
                    btn.width(),
                    fm.horizontalAdvance(txt) + icon_w + 8,
                    f"Button {txt!r} on page {page_idx} is too narrow ({btn.width()}px)",
                )
                # Verify vertical ink balance on bordered action buttons
                if btn.height() >= 34 and btn.objectName() not in ("link", "mutedLink", "locateBtn"):
                    img = btn.grab().toImage().convertToFormat(QImage.Format_ARGB32)
                    dpr = btn.devicePixelRatioF()
                    pad_y = max(3, int(round(3 * dpr)))
                    pad_x = max(4, int(round(4 * dpr)))
                    bg = img.pixelColor(pad_x, pad_y)
                    ys = [
                        yy for yy in range(pad_y, img.height() - pad_y)
                        for xx in range(pad_x, img.width() - pad_x)
                        if (abs(img.pixelColor(xx, yy).red() - bg.red())
                            + abs(img.pixelColor(xx, yy).green() - bg.green())
                            + abs(img.pixelColor(xx, yy).blue() - bg.blue())) > 45
                    ]
                    if ys:
                        top_m = min(ys) / dpr
                        bot_m = ((img.height() - 1) - max(ys)) / dpr
                        self.assertLessEqual(
                            abs(bot_m - top_m), 2.5,
                            f"Button {txt!r} on page {page_idx} off-center vertically: top={top_m:.1f}, bot={bot_m:.1f}",
                        )
        self.assertGreaterEqual(len(checked_buttons), 12)
