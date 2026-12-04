"""Bundled typography: Outfit (UI/display) + JetBrains Mono (numbers).

Fonts live in ``assets/fonts`` and are registered with Qt at startup so the
app looks identical on every Windows machine (no system-font roulette).
"""
from __future__ import annotations

import os
import sys

_FONTS = {
    "display": ("Outfit", "Outfit-Variable.ttf"),
    "mono": ("JetBrains Mono", "JetBrainsMono-Variable.ttf"),
}

_loaded: dict[str, str] = {}


def _resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    return os.path.join(base, rel)


def load_fonts() -> dict[str, str]:
    """Register bundled fonts once; returns ``{key: family}``.

    Safe to call before or after QApplication creation — when Qt isn't ready
    (or a font file is missing) the family names fall back to the bundled
    names, and Qt uses its default UI font.
    """
    if _loaded:
        return _loaded
    try:
        from PySide6.QtGui import QFontDatabase
    except Exception:
        _loaded.update({k: fam for k, (fam, _f) in _FONTS.items()})
        return _loaded

    for key, (fallback, filename) in _FONTS.items():
        family = fallback
        try:
            path = _resource_path(os.path.join("assets", "fonts", filename))
            if os.path.isfile(path):
                fid = QFontDatabase.addApplicationFont(path)
                families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
                if families:
                    family = families[0]
        except Exception:
            pass
        _loaded[key] = family
    return _loaded


def display_family() -> str:
    return _loaded.get("display", "Outfit")


def mono_family() -> str:
    return _loaded.get("mono", "JetBrains Mono")