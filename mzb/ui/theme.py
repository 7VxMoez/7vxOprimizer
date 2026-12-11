"""Graphite + amber design system for 7vxOptimizer.

Design language
---------------
* graphite shell: ``#09090A`` toolbar, ``#0F1012`` rail, ``#0D0D0F`` canvas
* flat ``#17181C`` cards with one ``#2B2E35`` hairline and 14 px radii
* one warm accent (amber ``#FFC61A`` by default) plus semantic green / amber /
  red, used for dots, chips, toggles and the single primary action per card
* Segoe UI for text, Bahnschrift for headings and numbers, sentence-case
  buttons, small upper-case eyebrows above card content
* line icons from ``icons.py``; every checkbox renders as a toggle switch

The palette lives in one place so every page, overlay and custom-painted
widget reads the same values.  ``build_stylesheet`` also refreshes the
process-wide ``_CURRENT`` palette used by the custom painters.
"""
from __future__ import annotations

import os
import sys
import tempfile


def _asset_url(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, rel).replace("\\", "/")


# --------------------------------------------------------------------------- palette
# ``amber`` is the graphite + yellow hero palette.  The other accents keep the
# same structure and only change the highlight, so switching never breaks a
# page layout.
PALETTES = {
    "amber": {
        # 7vx amber (#FFC61A) with dark ink (#17140A) on fills
        "accent": "#FFC61A", "accent_hi": "#FFD54D", "accent_deep": "#B8860B",
        "accent2": "#F59E0B", "cool": "#FFD65A", "on_accent": "#17140A",
    },
    "violet": {
        "accent": "#A855F7", "accent_hi": "#C084FC", "accent_deep": "#6D28D9",
        "accent2": "#7C3AED", "cool": "#E879F9", "on_accent": "#0B0714",
    },
    "cyan": {
        "accent": "#22D3EE", "accent_hi": "#67E8F9", "accent_deep": "#0E7490",
        "accent2": "#0891B2", "cool": "#67E8F9", "on_accent": "#07131A",
    },
    "blue": {
        "accent": "#60A5FA", "accent_hi": "#93C5FD", "accent_deep": "#1D4ED8",
        "accent2": "#3B82F6", "cool": "#93C5FD", "on_accent": "#0A1220",
    },
    "emerald": {
        "accent": "#34D399", "accent_hi": "#6EE7B7", "accent_deep": "#047857",
        "accent2": "#10B981", "cool": "#6EE7B7", "on_accent": "#06140F",
    },
}

BASE = {
    "bg0": "#09090A",       # toolbar
    "bg1": "#0D0D0F",       # canvas
    "bg2": "#121316",
    "sidebar": "#0F1012",   # navigation rail
    "card": "#17181C",
    "card_hi": "#1F2126",
    "raised": "#26282E",
    "stroke": "#2B2E35",
    "stroke_hi": "#3A3E47",
    "panel": "#17181C",
    "panel_border": "rgba(255,255,255,0.10)",
    "text": "#F3F1EA",
    "muted": "#8E8C85",     # secondary text, 5.3:1 on cards
    "faint": "#6C6A64",     # captions only
    "good": "#3FD68A",
    "warn": "#FFB020",
    "danger": "#FF5C5C",
    "purple": "#A855F7",
    "purple_deep": "#7C3AED",
}

_CURRENT = dict(BASE)
_CURRENT.update(PALETTES["amber"])
_CURRENT["accent_name"] = "amber"


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return "rgba(%d,%d,%d,%.3f)" % (r, g, b, alpha)


def current() -> dict:
    """Current palette (used by custom-painted widgets and the backdrop)."""
    return _CURRENT


# --------------------------------------------------------------------------- generated art
def _cache_dir() -> str:
    path = os.path.join(tempfile.gettempdir(), "7vxOptimizer-ui")
    os.makedirs(path, exist_ok=True)
    return path


def _generated_assets(p: dict) -> dict[str, str]:
    """Paint toggle-switch indicators and chevrons for the stylesheet.

    QSS cannot draw a switch, so the states are rendered once per accent into
    PNGs and referenced from ``QCheckBox::indicator``.  Returns ``{}`` when no
    QApplication exists yet (the stylesheet then falls back to plain boxes).
    """
    try:
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
        if QGuiApplication.instance() is None:
            return {}
        from . import icons
    except Exception:
        return {}

    out: dict[str, str] = {}
    folder = _cache_dir()
    tag = p["accent"].lstrip("#")
    scale = 2

    def toggle(name, track, knob, border=None, knob_x=None):
        w, h = 40, 22
        pm = QPixmap(w * scale, h * scale)
        pm.setDevicePixelRatio(scale)
        pm.fill(Qt.transparent)
        g = QPainter(pm)
        g.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        g.setPen(QColor(border) if border else Qt.NoPen)
        g.setBrush(QColor(track))
        g.drawRoundedRect(rect, h / 2.0 - 0.5, h / 2.0 - 0.5)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(knob))
        d = h - 6
        x = knob_x if knob_x is not None else 3
        g.drawEllipse(QRectF(x, 3, d, d))
        g.end()
        path = os.path.join(folder, "%s_%s.png" % (name, tag))
        pm.save(path)
        out[name] = path.replace("\\", "/")

    on_x = 40 - 3 - (22 - 6)
    toggle("toggle_off", p["raised"], "#8E8C85", p["stroke_hi"])
    dim_accent = QColor(p["accent"])
    dim_accent.setAlpha(80)
    toggle("toggle_off_hover", p["raised"], p["text"], p["accent"])
    toggle("toggle_on", p["accent"], p.get("on_accent", "#17140A"), None, on_x)
    toggle("toggle_on_hover", p["accent_hi"], p.get("on_accent", "#17140A"),
           None, on_x)
    toggle("toggle_off_disabled", p["card_hi"], "#4A4A50", p["stroke"])
    toggle("toggle_on_disabled", dim_accent, "#4A4A50", None, on_x)

    for name, color in (("chevron", p["muted"]), ("chevron_hi", p["text"])):
        try:
            pm = icons.pixmap("back", 14, QColor(color), 2.2, scale)
            from PySide6.QtGui import QTransform
            pm = pm.transformed(QTransform().rotate(-90))
            pm.setDevicePixelRatio(scale)
            path = os.path.join(folder, "%s_%s.png" % (name, tag))
            pm.save(path)
            out[name] = path.replace("\\", "/")
        except Exception:
            pass
    for name, rot in (("spin_up", 90), ("spin_down", -90)):
        try:
            from PySide6.QtGui import QTransform
            pm = icons.pixmap("back", 10, QColor(p["muted"]), 2.4, scale)
            pm = pm.transformed(QTransform().rotate(rot))
            pm.setDevicePixelRatio(scale)
            path = os.path.join(folder, "%s_%s.png" % (name, tag))
            pm.save(path)
            out[name] = path.replace("\\", "/")
        except Exception:
            pass
    return out


def build_stylesheet(accent: str = "amber") -> str:
    p = dict(BASE)
    p.update(PALETTES.get(accent, PALETTES["amber"]))
    p["accent_name"] = accent if accent in PALETTES else "amber"
    _CURRENT.clear()
    _CURRENT.update(p)

    try:
        from . import fonts
        ui = fonts.display_family()
        head = fonts.heading_family()
        mono = fonts.mono_family()
    except Exception:
        ui, head, mono = "Segoe UI", "Bahnschrift", "JetBrains Mono"

    a = p["accent"]
    a_hi = p["accent_hi"]
    on_accent = p.get("on_accent", "#17140A")
    text = p["text"]
    muted = p["muted"]
    faint = p["faint"]
    bg0 = p["bg0"]
    bg1 = p["bg1"]
    card = p["card"]
    card_hi = p["card_hi"]
    raised = p["raised"]
    stroke = p["stroke"]
    stroke_hi = p["stroke_hi"]
    good = p["good"]
    warn = p["warn"]
    danger = p["danger"]
    check_icon = _asset_url(os.path.join("assets", "check.png"))
    art = _generated_assets(p)

    if art.get("toggle_on"):
        check_qss = f"""
QCheckBox {{
    spacing: 12px;
    color: {text};
}}
QCheckBox::indicator {{
    width: 40px; height: 22px;
    border: none;
    background: transparent;
    image: url("{art['toggle_off']}");
}}
QCheckBox::indicator:hover {{
    image: url("{art['toggle_off_hover']}");
}}
QCheckBox::indicator:checked {{
    image: url("{art['toggle_on']}");
}}
QCheckBox::indicator:checked:hover {{
    image: url("{art['toggle_on_hover']}");
}}
QCheckBox::indicator:disabled {{
    image: url("{art['toggle_off_disabled']}");
}}
QCheckBox::indicator:checked:disabled {{
    image: url("{art['toggle_on_disabled']}");
}}
QCheckBox:disabled {{
    color: {faint};
}}
"""
    else:
        check_qss = f"""
QCheckBox {{
    spacing: 10px;
    color: {text};
}}
QCheckBox::indicator {{
    width: 18px; height: 18px;
    border-radius: 5px;
    border: 1px solid {stroke_hi};
    background: {card_hi};
}}
QCheckBox::indicator:hover {{
    border-color: {rgba(a, 0.65)};
}}
QCheckBox::indicator:checked {{
    background: {a};
    border-color: {a};
    image: url("{check_icon}");
}}
"""

    chevron = (f'image: url("{art["chevron"]}");' if art.get("chevron")
               else "image: none;")
    chevron_hi = (f'image: url("{art["chevron_hi"]}");' if art.get("chevron_hi")
                  else "")
    spin_up = (f'image: url("{art["spin_up"]}");' if art.get("spin_up") else "")
    spin_down = (f'image: url("{art["spin_down"]}");' if art.get("spin_down")
                 else "")

    qss = f"""
/* ---------- base ---------- */
* {{
    font-family: "{ui}";
    color: {text};
    outline: none;
}}
QMainWindow {{
    background-color: {bg0};
}}
QFrame#toolbar {{
    background-color: {bg0};
    border: none;
    border-bottom: 1px solid {stroke};
}}
QFrame#toolDivider {{
    background: {stroke};
    border: none;
}}
QPushButton#toolBtn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0;
}}
QFrame#noteBox {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 12px;
}}
QWidget#root {{
    background: transparent;
}}
QDialog, QMessageBox {{
    background-color: {card};
}}
QMessageBox QLabel {{
    color: {text};
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background-color: {raised};
    color: {text};
    border: 1px solid {stroke_hi};
    padding: 6px 10px;
    border-radius: 8px;
    font-size: 12px;
}}

/* ---------- typography ---------- */
QLabel#h1 {{
    font-family: "{head}";
    font-size: 28px;
    font-weight: 600;
    color: {text};
}}
QLabel#h2 {{
    font-family: "{head}";
    font-size: 18px;
    font-weight: 600;
    color: {text};
}}
QLabel#sub {{
    color: {muted};
}}
QLabel#sectionTitle {{
    font-family: "{head}";
    font-size: 22px;
    font-weight: 600;
    color: {text};
}}
QLabel#sectionSub {{
    font-size: 13px;
    color: {muted};
    padding: 1px 0 4px 0;
}}
QLabel#eyebrow {{
    font-size: 11px;
    font-weight: 700;
    color: {muted};
}}
QLabel#statTitle {{
    font-size: 10.5px;
    font-weight: 700;
    color: {muted};
}}
QLabel#statValue {{
    font-family: "{head}";
    font-size: 28px;
    font-weight: 600;
    color: {text};
}}
QLabel#statSub {{
    color: {muted};
}}
QLabel#mono {{
    font-family: "{mono}";
    font-size: 11.5px;
    color: {muted};
}}
QLabel#good {{ color: {good}; }}
QLabel#warn {{ color: {warn}; }}
QLabel#danger {{ color: {danger}; }}
QLabel#accent {{ color: {a}; }}
QLabel#faint {{ color: {faint}; }}
QLabel#error {{
    color: {danger};
    background: {rgba(danger, 0.10)};
    border: 1px solid {rgba(danger, 0.30)};
    border-radius: 10px;
    padding: 8px 11px;
}}
QLabel#brand {{
    font-family: "{head}";
    font-size: 18px;
    font-weight: 700;
    color: {text};
}}
QLabel#brandSub {{
    font-weight: 700;
    color: {a};
}}
QLabel#brandBadge {{
    background: {a};
    border-radius: 12px;
    color: {on_accent};
    font-size: 19px;
}}
QLabel#navGroup {{
    font-size: 10.5px;
    font-weight: 700;
    color: {faint};
    padding: 7px 0 3px 0;
}}
QLabel#safeChip {{
    background: {rgba(a, 0.12)};
    border: none;
    border-radius: 6px;
    color: {a};
    padding: 2px 8px;
    font-weight: 700;
}}
QLabel#verChip {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 6px;
    color: {muted};
    padding: 2px 8px;
}}

/* ---------- cards (custom painted; QSS fallback) ---------- */
QFrame#glass, QFrame#glassRow {{
    background: transparent;
    border: none;
}}

/* ---------- dividers ---------- */
QFrame#accentBar {{
    background: {a};
    border-radius: 2px;
}}
QFrame#divider {{
    border: none;
    max-height: 1px;
    min-height: 1px;
    background: {stroke};
}}

/* ---------- buttons ---------- */
QPushButton {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 10px;
    padding: 7px 16px;
    font-weight: 600;
    color: {text};
}}
QPushButton:hover {{
    background: {raised};
    border-color: {stroke_hi};
}}
QPushButton:focus {{
    border-color: {rgba(a, 0.45)};
}}
QPushButton:pressed {{
    background: {rgba(a, 0.14)};
    border-color: {rgba(a, 0.70)};
}}
QPushButton:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.025);
    border-color: rgba(255,255,255,0.06);
}}
QPushButton#primary {{
    background: {a};
    border: 1px solid {a};
    color: {on_accent};
    font-weight: 700;
}}
QPushButton#primary:hover {{
    background: {a_hi};
    border-color: {a_hi};
}}
QPushButton#primary:pressed {{
    background: {p["accent2"]};
    border-color: {p["accent2"]};
}}
QPushButton#primary:disabled {{
    background: {rgba(a, 0.22)};
    border-color: transparent;
    color: {rgba(on_accent, 0.60)};
}}
QPushButton#ghost {{
    background: {card_hi};
    border: 1px solid {stroke};
    color: {text};
}}
QPushButton#ghost:hover {{
    background: {raised};
    border-color: {stroke_hi};
}}
QPushButton#ghost:focus {{
    border-color: {rgba(a, 0.45)};
}}
QPushButton#ghost:pressed {{
    background: {rgba(a, 0.14)};
    border-color: {rgba(a, 0.70)};
}}
QPushButton#ghost:checked {{
    background: {rgba(a, 0.12)};
    border-color: {rgba(a, 0.62)};
    color: {a};
}}
QPushButton#ghost:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.06);
}}
QPushButton#danger {{
    background: {rgba(danger, 0.10)};
    border: 1px solid {rgba(danger, 0.36)};
    color: {danger};
}}
QPushButton#danger:hover {{
    background: {rgba(danger, 0.18)};
    border-color: {rgba(danger, 0.60)};
}}
QPushButton#danger:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.06);
}}
QPushButton#success {{
    background: {rgba(good, 0.11)};
    border: 1px solid {rgba(good, 0.36)};
    color: {good};
}}
QPushButton#success:hover {{
    background: {rgba(good, 0.20)};
}}
QPushButton#preset {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 8px;
    padding: 5px 11px;
    font-weight: 600;
    color: {muted};
}}
QPushButton#preset:hover {{
    background: {raised};
    border-color: {stroke_hi};
    color: {text};
}}
QPushButton#preset:pressed, QPushButton#preset:checked {{
    background: {rgba(a, 0.14)};
    border-color: {rgba(a, 0.60)};
    color: {a};
}}
QPushButton#preset:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.05);
}}
QPushButton#nav {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 10px 14px;
    text-align: left;
    color: {muted};
    font-weight: 600;
}}
QPushButton#nav:hover {{
    background: rgba(255,255,255,0.05);
    color: {text};
}}
QPushButton#nav:checked {{
    background: {card_hi};
    color: {text};
}}
QPushButton#windowBtn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0;
}}
QPushButton#connectBtn {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 17px;
    padding: 0 14px 0 12px;
    font-weight: 600;
    color: {text};
}}
QPushButton#connectBtn:hover {{
    background: {raised};
    border-color: {rgba(a, 0.55)};
}}
QPushButton#connectBtn:pressed {{
    background: {rgba(a, 0.14)};
}}

/* ---------- forms ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {card_hi};
    border: 1px solid {stroke};
    border-radius: 10px;
    padding: 7px 12px;
    min-height: 20px;
    color: {text};
    selection-background-color: {rgba(a, 0.55)};
    selection-color: {on_accent};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {stroke_hi};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QComboBox:on {{
    border-color: {a};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled,
QDoubleSpinBox:disabled {{
    color: {faint};
    background-color: rgba(255,255,255,0.02);
}}
QComboBox {{
    padding-right: 30px;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    width: 28px;
}}
QComboBox::down-arrow {{
    {chevron}
    width: 14px;
    height: 14px;
}}
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{
    {chevron_hi}
}}
QComboBox QAbstractItemView {{
    background-color: {card};
    border: 1px solid {stroke_hi};
    border-radius: 10px;
    padding: 5px;
    selection-background-color: {rgba(a, 0.16)};
    selection-color: {text};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 0 8px;
    border-radius: 6px;
}}
QSpinBox, QDoubleSpinBox {{
    padding: 6px 20px 6px 9px;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    width: 18px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-position: top right;
    margin: 3px 3px 0 0;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-position: bottom right;
    margin: 0 3px 3px 0;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {raised};
    border-radius: 5px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    {spin_up}
    width: 10px; height: 10px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    {spin_down}
    width: 10px; height: 10px;
}}
{check_qss}
QRadioButton {{
    spacing: 10px;
    color: {text};
}}
QRadioButton::indicator {{
    width: 18px; height: 18px;
    border-radius: 9px;
    border: 1px solid {stroke_hi};
    background: {card_hi};
}}
QRadioButton::indicator:hover {{
    border-color: {a};
}}
QRadioButton::indicator:checked {{
    border: 5px solid {a};
    background: {on_accent};
}}

/* ---------- log ---------- */
QPlainTextEdit, QTextEdit {{
    background-color: {bg1};
    border: 1px solid {stroke};
    border-radius: 10px;
    padding: 9px 11px;
    color: {muted};
    selection-background-color: {rgba(a, 0.35)};
    selection-color: {text};
}}
QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {rgba(a, 0.50)};
}}

/* ---------- lists ---------- */
QListWidget, QListView {{
    background: {card};
    border: 1px solid {stroke};
    border-radius: 10px;
    padding: 5px;
    outline: none;
}}
QListWidget::item, QListView::item {{
    padding: 8px 10px;
    border-radius: 7px;
    color: {muted};
}}
QListWidget::item:hover, QListView::item:hover {{
    background: {card_hi};
    color: {text};
}}
QListWidget::item:selected, QListView::item:selected {{
    background: {rgba(a, 0.14)};
    color: {text};
}}
QListView::indicator, QTableView::indicator {{
    width: 16px; height: 16px;
    border-radius: 4px;
    border: 1px solid {stroke_hi};
    background: {card_hi};
    image: none;
}}
QListView::indicator:checked, QTableView::indicator:checked {{
    background: {a};
    border-color: {a};
    image: url("{check_icon}");
}}

/* ---------- scroll ---------- */
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: rgba(255,255,255,0.12);
    border-radius: 3px;
    min-height: 40px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(255,255,255,0.26);
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0; width: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(255,255,255,0.12);
    border-radius: 3px;
    min-width: 40px;
}}
QScrollBar::handle:horizontal:hover {{
    background: rgba(255,255,255,0.26);
}}

/* ---------- tables ---------- */
QTableWidget, QTableView {{
    background-color: {card};
    alternate-background-color: {p["bg2"]};
    border: 1px solid {stroke};
    border-radius: 10px;
    gridline-color: rgba(255,255,255,0.04);
    selection-background-color: {rgba(a, 0.16)};
    selection-color: {text};
    outline: none;
}}
QTableWidget::item, QTableView::item {{
    padding: 7px;
    border: none;
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background: {rgba(a, 0.16)};
}}
QHeaderView::section {{
    background-color: {card_hi};
    color: {muted};
    border: none;
    border-bottom: 1px solid {stroke};
    padding: 9px 8px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: transparent;
    border: none;
}}

/* ---------- progress / sliders ---------- */
QProgressBar {{
    background-color: {raised};
    border: none;
    border-radius: 4px;
    text-align: center;
    color: {muted};
    font-size: 10px;
    min-height: 8px;
    max-height: 8px;
}}
QProgressBar::chunk {{
    border-radius: 4px;
    background: {a};
}}
QSlider {{
    min-height: 22px;
}}
QSlider::groove:horizontal {{
    height: 6px;
    border-radius: 3px;
    background: {raised};
}}
QSlider::sub-page:horizontal {{
    border-radius: 3px;
    background: {a};
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
    background: {a};
    border: 1px solid {a};
}}
QSlider::handle:horizontal:hover {{
    background: {a_hi};
    border: 3px solid {rgba(a, 0.35)};
    margin: -8px -2px;
    width: 16px;
    height: 16px;
    border-radius: 11px;
}}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{
    background: {stroke_hi};
    border-color: {stroke_hi};
}}
QSlider::groove:vertical {{
    width: 6px;
    border-radius: 3px;
    background: {raised};
}}
QSlider::add-page:vertical {{
    border-radius: 3px;
    background: {a};
}}
QSlider::handle:vertical {{
    width: 16px;
    height: 16px;
    margin: 0 -6px;
    border-radius: 9px;
    background: {a};
}}

/* ---------- menus ---------- */
QMenuBar {{
    background-color: transparent;
}}
QMenuBar::item {{
    padding: 6px 12px;
    background: transparent;
    border-radius: 6px;
}}
QMenuBar::item:selected {{
    background: {raised};
}}
QMenu {{
    background-color: {card};
    border: 1px solid {stroke_hi};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 22px;
    border-radius: 7px;
}}
QMenu::item:selected {{
    background: {card_hi};
    color: {a};
}}
QMenu::separator {{
    height: 1px;
    background: {stroke};
    margin: 5px 8px;
}}

/* ---------- misc ---------- */
QSplitter::handle {{
    background: transparent;
    width: 6px;
}}
QTabWidget::pane {{
    border: 1px solid {stroke};
    border-radius: 12px;
    background: {card};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {muted};
    padding: 8px 16px;
    border-radius: 8px;
    margin-right: 4px;
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {text};
    background: {card_hi};
}}
QTabBar::tab:selected {{
    background: {rgba(a, 0.12)};
    color: {a};
}}
QGroupBox {{
    border: 1px solid {stroke};
    border-radius: 12px;
    margin-top: 12px;
    padding-top: 10px;
    color: {text};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {muted};
    font-weight: 600;
}}
QToolButton {{
    background: {card_hi};
    border: 1px solid {stroke};
    border-radius: 8px;
    padding: 6px;
    color: {muted};
}}
QToolButton:hover {{
    background: {raised};
    border-color: {stroke_hi};
    color: {text};
}}
"""
    return qss
