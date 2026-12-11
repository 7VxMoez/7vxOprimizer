"""Typography: Segoe UI (text) + Bahnschrift (headings / numbers).

Both families ship with Windows 10 and 11, so the app renders with the same
crisp ClearType text as the rest of the OS.  The bundled Outfit and
JetBrains Mono files in ``assets/fonts`` are registered as a fallback for
systems where the Windows families are missing.
"""
from __future__ import annotations

import os
import sys

_BUNDLED = {
    "display": ("Outfit", "Outfit-Variable.ttf"),
    "mono": ("JetBrains Mono", "JetBrainsMono-Variable.ttf"),
}

# preferred system families, best first
_PREFERRED = {
    "display": ("Segoe UI",),
    "heading": ("Bahnschrift", "Segoe UI Variable Display", "Segoe UI Semibold"),
}

_loaded: dict[str, str] = {}


def _resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    return os.path.join(base, rel)


def _register_windows_fonts(QFontDatabase) -> None:
    """Offscreen/minimal Qt platforms do not see system fonts; add them."""
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for filename in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf",
                     "bahnschrift.ttf"):
        path = os.path.join(windir, "Fonts", filename)
        if os.path.isfile(path):
            try:
                QFontDatabase.addApplicationFont(path)
            except Exception:
                pass


def load_fonts() -> dict[str, str]:
    """Resolve and register font families once; returns ``{key: family}``."""
    if _loaded:
        return _loaded
    try:
        from PySide6.QtGui import QFontDatabase
    except Exception:
        _loaded.update({"display": "Segoe UI", "heading": "Bahnschrift",
                        "mono": "JetBrains Mono"})
        return _loaded

    bundled: dict[str, str] = {}
    for key, (fallback, filename) in _BUNDLED.items():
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
        bundled[key] = family

    try:
        available = set(QFontDatabase.families())
        if "Segoe UI" not in available and os.name == "nt":
            _register_windows_fonts(QFontDatabase)
            available = set(QFontDatabase.families())
    except Exception:
        available = set()

    def pick(key: str, fallback: str) -> str:
        for name in _PREFERRED[key]:
            if name in available:
                return name
        return fallback

    _loaded["display"] = pick("display", bundled["display"])
    _loaded["heading"] = pick("heading", _loaded["display"])
    _loaded["mono"] = bundled["mono"]
    return _loaded


def display_family() -> str:
    return _loaded.get("display", "Segoe UI")


def heading_family() -> str:
    return _loaded.get("heading", display_family())


def mono_family() -> str:
    return _loaded.get("mono", "JetBrains Mono")
