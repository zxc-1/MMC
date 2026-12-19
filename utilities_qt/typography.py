"""Load portable UI fonts and share the chosen families with Qt and plots."""
from functools import lru_cache
from pathlib import Path
import sys

from PyQt5.QtGui import QFont, QFontDatabase, QFontInfo
from PyQt5.QtWidgets import QApplication
from matplotlib import font_manager, rcParams
from utilities import log


def _resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]


FONT_DIR = _resource_root() / "fonts" / "ui"
FONT_FILES = (
    "FrexSansGB-Regular.ttf", "FrexSansGB-SemiBold.ttf", "FrexSansGB-Bold.ttf",
    "Inter-Regular.otf", "Inter-Medium.otf", "Inter-SemiBold.otf", "Inter-Bold.otf",
    "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf",
)


def _load_fonts():
    font_dir = _resource_root() / "fonts" / "ui"
    for name in FONT_FILES:
        path = font_dir / name
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warn("UI font could not be loaded:", path)
            continue
        try:
            font_manager.fontManager.addfont(str(path))
        except (OSError, RuntimeError, ValueError) as error:
            log.warn("Plot font could not be loaded:", path, error)
    mono_family.cache_clear()


def _families():
    available = set(QFontDatabase().families())
    plot_fonts = {font.name for font in font_manager.fontManager.ttflist}
    primary = (
        "Frex Sans GB VF" if "Frex Sans GB VF" in available
        else ("Frex Sans GB" if "Frex Sans GB" in available else None)
    )
    if primary and "Inter" in available:
        plot_primary = "Frex Sans GB VF" if "Frex Sans GB VF" in plot_fonts else primary
        plot_pair = (plot_primary, "Inter") if plot_primary in plot_fonts else ("Inter",)
        return (primary, "Inter"), plot_pair
    # A damaged font folder should not prevent instrument startup. Report the
    # problem and select an installed sans-serif family, never an implicit alias.
    candidates = (
        "Frex Sans GB VF", "Frex Sans GB", "Inter", "PingFang SC",
        "Segoe UI", "Microsoft YaHei", "DejaVu Sans",
        "Noto Sans CJK SC", "WenQuanYi Zen Hei",
    )
    selected = tuple(name for name in candidates if name in available)
    if not selected:
        selected = (QFontInfo(QFontDatabase.systemFont(QFontDatabase.GeneralFont)).family(),)
    log.warn("Bundled UI fonts are incomplete; using installed fonts:", ", ".join(selected))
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
    font.setStyleStrategy(QFont.PreferAntialias)
    application.setFont(font)
    rcParams["font.family"] = list(plot)
    return ui


@lru_cache(maxsize=1)
def mono_family():
    """Select the bundled slashed-zero monospace face matching the V4 design specification."""
    available = set(QFontDatabase().families())
    for candidate in ("DejaVu Sans Mono", "Menlo", "SF Mono", "JetBrains Mono", "Consolas", "DejaVu Sans"):
        if candidate in available:
            return candidate
    return QFontInfo(QFontDatabase.systemFont(QFontDatabase.FixedFont)).family()


def font_rule():
    """Override legacy Designer font names within MMC's own window styles."""
    families = QApplication.font().families()
    family_css = ", ".join('"' + name + '"' for name in families)
    mono = mono_family()
    mono_css = f'"{mono}", ' + family_css if mono not in families else family_css
    return (
        f"QWidget {{ font-family: {family_css}; }}\n"
        f'QWidget[mono="true"], QLabel#runIdLabel, QLabel#version, QLabel#checkIdx {{ font-family: {mono_css}; }}\n'
    )


def apply_mono(widget):
    """Mark a numeric readout widget to render with tabular monospace figures."""
    widget.setProperty("mono", True)
    return widget

