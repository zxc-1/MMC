"""Load portable UI fonts and share the chosen families with Qt and plots."""
from functools import lru_cache
from pathlib import Path
import sys

from PyQt5.QtGui import QFont, QFontDatabase, QFontInfo
from PyQt5.QtWidgets import QApplication
from matplotlib import font_manager, rcParams
from utilities import log


FONT_DIR = Path(__file__).resolve().parents[1] / "fonts" / "ui"
FONT_FILES = (
    "Inter-Regular.otf", "Inter-Medium.otf", "Inter-SemiBold.otf", "Inter-Bold.otf",
    "SourceHanSansCN-Regular.otf", "SourceHanSansCN-Medium.otf", "SourceHanSansCN-Bold.otf",
)


def _load_fonts():
    for name in FONT_FILES:
        path = FONT_DIR / name
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warn("UI font could not be loaded:", path)
            continue
        try:
            font_manager.fontManager.addfont(str(path))
        except (OSError, RuntimeError, ValueError) as error:
            log.warn("Plot font could not be loaded:", path, error)


def _families():
    available = set(QFontDatabase().families())
    if sys.platform == "darwin" and {".AppleSystemUIFont", "PingFang SC"} <= available:
        system_font = next((font.name for font in font_manager.fontManager.ttflist
                            if Path(font.fname).name == "SFNS.ttf"), None)
        if system_font:
            return (".AppleSystemUIFont", "PingFang SC"), (system_font, "PingFang SC")
        log.warn("Apple system font is unavailable to the plot renderer; using bundled fonts")
    if {"Inter", "Source Han Sans CN"} <= available:
        return ("Inter", "Source Han Sans CN"), ("Inter", "Source Han Sans CN")
    # A damaged font folder should not prevent instrument startup. Report the
    # problem and select an installed sans-serif family, never an implicit alias.
    candidates = ("Inter", "Segoe UI", "Microsoft YaHei", "DejaVu Sans",
                  "Source Han Sans CN", "Noto Sans CJK SC", "WenQuanYi Zen Hei")
    selected = tuple(name for name in candidates if name in available)
    if not selected:
        selected = (QFontInfo(QFontDatabase.systemFont(QFontDatabase.GeneralFont)).family(),)
    log.warn("Bundled UI fonts are incomplete; using installed fonts:", ", ".join(selected))
    plot_fonts = {font.name for font in font_manager.fontManager.ttflist}
    plot = tuple(name for name in selected if name in plot_fonts) or ("DejaVu Sans",)
    return selected, plot


def configure(application):
    """Apply before loading Designer forms; safe when the main window reopens."""
    choice = getattr(application, "_mmc_font_families", None)
    if choice is None:
        _load_fonts()
        choice = _families()
        application._mmc_font_families = choice
        log.info("UI fonts:", ", ".join(choice[0]), "| plot fonts:", ", ".join(choice[1]))
    ui, plot = choice
    font = QFont()
    font.setFamilies(list(ui))
    font.setPointSize(10)
    font.setStyleHint(QFont.SansSerif)
    application.setFont(font)
    rcParams["font.family"] = list(plot)
    return ui


@lru_cache(maxsize=1)
def mono_family():
    """Select the cleanest installed monospace face for tabular instrument numerals."""
    available = set(QFontDatabase().families())
    for candidate in ("SF Mono", "JetBrains Mono", "Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono"):
        if candidate in available:
            return candidate
    return QFontInfo(QFontDatabase.systemFont(QFontDatabase.FixedFont)).family()


def font_rule():
    """Override legacy Designer font names within MMC's own window styles."""
    families = QApplication.font().families()
    mono = mono_family()
    return (
        'QWidget { font-family: ' + ", ".join('"' + name + '"' for name in families) + '; }\n'
        f'QLabel[mono="true"] {{ font-family: "{mono}", monospace; }}\n'
    )


def apply_mono(widget):
    """Mark a numeric readout widget to render with tabular monospace figures."""
    widget.setProperty("mono", True)
    return widget

