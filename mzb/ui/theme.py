"""Liquid-glass theme. Builds a QSS string for the chosen accent color.

Design language:
* translucent layered glass panels with specular top edges
* Outfit for UI/display text, JetBrains Mono for numeric readouts
* soft accent blooms instead of hard borders
"""
import os
import sys


def _asset_url(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, rel).replace("\\", "/")

PALETTES = {
    "cyan": {
        "accent": "#22D3EE", "accent_hi": "#7DEBFA", "accent_deep": "#0E7490",
        "accent2": "#3B82F6", "cool": "#8B5CF6",
    },
    "blue": {
        "accent": "#3B82F6", "accent_hi": "#93C5FD", "accent_deep": "#1D4ED8",
        "accent2": "#22D3EE", "cool": "#8B5CF6",
    },
    "violet": {
        "accent": "#8B5CF6", "accent_hi": "#C4B5FD", "accent_deep": "#4C1D95",
        "accent2": "#22D3EE", "cool": "#E879F9",
    },
    "emerald": {
        "accent": "#34D399", "accent_hi": "#86EFAC", "accent_deep": "#047857",
        "accent2": "#22D3EE", "cool": "#A78BFA",
    },
}

BASE = {
    "bg0": "#05060C",
    "bg1": "#0A0816",
    "panel": "rgba(20,17,38,0.55)",
    "panel_border": "rgba(255,255,255,0.10)",
    "text": "#F4F2FF",
    "muted": "#A7A0C6",
    "faint": "#6F688F",
    "good": "#34D399",
    "warn": "#FBBF24",
    "danger": "#F87171",
}

_CURRENT = dict(BASE)
_CURRENT.update(PALETTES["cyan"])
_CURRENT["accent_name"] = "cyan"


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return "rgba(%d,%d,%d,%.3f)" % (r, g, b, alpha)


def current() -> dict:
    """Current palette (used by custom-painted widgets and the aurora)."""
    return _CURRENT


def build_stylesheet(accent: str = "cyan") -> str:
    p = dict(BASE)
    p.update(PALETTES.get(accent, PALETTES["cyan"]))
    p["accent_name"] = accent if accent in PALETTES else "cyan"
    _CURRENT.clear()
    _CURRENT.update(p)

    try:
        from . import fonts
        ui = fonts.display_family()
        mono = fonts.mono_family()
    except Exception:
        ui, mono = "Outfit", "JetBrains Mono"

    a = p["accent"]
    a_hi = p["accent_hi"]
    a2 = p["accent2"]
    a_deep = p["accent_deep"]
    text = p["text"]
    muted = p["muted"]
    faint = p["faint"]
    check_icon = _asset_url(os.path.join("assets", "check.png"))

    qss = f"""
/* ---------- base ---------- */
* {{
    font-family: "{ui}";
    color: {text};
}}
QMainWindow {{
    background-color: {p['bg0']};
}}
QWidget#root {{
    background: transparent;
}}
QWidget {{
    font-size: 13px;
}}
QDialog {{
    background-color: {p['bg1']};
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background-color: rgba(16,13,30,0.97);
    color: {text};
    border: 1px solid {rgba(a, 0.55)};
    padding: 7px 10px;
    border-radius: 10px;
    font-size: 12px;
}}

/* ---------- typography ---------- */
QLabel#h1 {{
    font-size: 30px;
    font-weight: 800;
    color: {text};
}}
QLabel#h2 {{
    font-size: 18px;
    font-weight: 700;
    color: {text};
}}
QLabel#sub {{
    font-size: 10.8px;
    color: {muted};
}}
QLabel#sectionTitle {{
    font-size: 22px;
    font-weight: 800;
    color: {text};
}}
QLabel#sectionSub {{
    font-size: 11.4px;
    color: {muted};
    padding: 1px 0 3px 0;
}}
QLabel#eyebrow {{
    font-size: 8.4px;
    font-weight: 700;
    color: {rgba(a, 0.95)};
}}
QLabel#statTitle {{
    font-size: 8.4px;
    font-weight: 700;
    color: {muted};
}}
QLabel#statValue {{
    font-family: "{mono}";
    font-size: 27px;
    font-weight: 700;
    color: {text};
}}
QLabel#statSub {{
    font-size: 9.3px;
    color: {muted};
}}
QLabel#mono {{
    font-family: "{mono}";
    font-size: 11px;
    color: {muted};
}}
QLabel#good {{ color: {p['good']}; }}
QLabel#warn {{ color: {p['warn']}; }}
QLabel#danger {{ color: {p['danger']}; }}
QLabel#accent {{ color: {a}; }}
QLabel#faint {{ color: {faint}; font-size: 9.2px; }}
QLabel#brand {{
    font-size: 17px;
    font-weight: 800;
    color: {text};
}}
QLabel#brandSub {{
    font-size: 9.5px;
    font-weight: 700;
    color: {rgba(a, 0.9)};
}}
QLabel#brandBadge {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {a}, stop:1 {a2});
    border-radius: 14px;
    color: #120A29;
    font-size: 21px;
}}
QLabel#safeChip {{
    background: rgba(52,211,153,0.09);
    border: 1px solid rgba(52,211,153,0.22);
    border-radius: 9px;
    color: rgba(52,211,153,0.92);
    padding: 4px 9px;
    font-size: 9px;
    font-weight: 700;
}}

/* ---------- glass panels (custom painted; QSS fallback) ---------- */
QFrame#glass, QFrame#glassRow {{
    background: transparent;
    border: none;
}}

/* ---------- dividers ---------- */
QFrame#accentBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {a}, stop:1 {a2});
    border-radius: 2px;
}}
QFrame#divider {{
    border: none;
    max-height: 1px;
    min-height: 1px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 transparent,
        stop:0.18 {rgba(a, 0.28)},
        stop:0.5 rgba(255,255,255,0.16),
        stop:0.82 {rgba(a, 0.28)},
        stop:1 transparent);
}}

/* ---------- buttons ---------- */
QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255,255,255,0.105),
        stop:1 rgba(255,255,255,0.035));
    border: 1px solid rgba(255,255,255,0.13);
    border-radius: 14px;
    padding: 9px 18px;
    font-weight: 600;
    color: {text};
}}
QPushButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {rgba(a, 0.30)},
        stop:1 {rgba(a, 0.10)});
    border-color: {rgba(a, 0.62)};
}}
QPushButton:pressed {{
    background: {rgba(a_deep, 0.45)};
    border-color: {rgba(a, 0.75)};
    padding-top: 10px;
    padding-bottom: 8px;
}}
QPushButton:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.03);
    border-color: rgba(255,255,255,0.06);
}}
QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {a}, stop:0.55 {a_hi}, stop:1 {a2});
    border: none;
    color: #0B0714;
    font-weight: 800;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {a_hi}, stop:1 {a2});
}}
QPushButton#primary:disabled {{
    background: {rgba(a_deep, 0.55)};
    color: {rgba("#0B0714", 0.55)};
}}
QPushButton#ghost {{
    background: transparent;
    border: 1px solid rgba(255,255,255,0.16);
    color: {text};
}}
QPushButton#ghost:hover {{
    background: {rgba(a, 0.14)};
    border-color: {rgba(a, 0.55)};
}}
QPushButton#ghost:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {rgba(a, 0.34)}, stop:1 {rgba(a, 0.12)});
    border-color: {rgba(a, 0.72)};
    color: {text};
}}
QPushButton#ghost:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.07);
}}
QPushButton#danger {{
    background: rgba(220,60,80,0.13);
    border: 1px solid rgba(248,113,113,0.42);
    color: {p['danger']};
}}
QPushButton#danger:hover {{
    background: rgba(220,60,80,0.26);
    border-color: rgba(248,113,113,0.7);
}}
QPushButton#danger:disabled {{
    color: {faint};
    background: rgba(220,60,80,0.05);
    border-color: rgba(248,113,113,0.14);
}}
QPushButton#success {{
    background: rgba(52,211,153,0.13);
    border: 1px solid rgba(52,211,153,0.42);
    color: {p['good']};
}}
QPushButton#success:hover {{
    background: rgba(52,211,153,0.24);
}}
QPushButton#preset {{
    background: rgba(255,255,255,0.045);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 10px;
    padding: 6px 11px;
    font-size: 9px;
    font-weight: 700;
    color: {muted};
}}
QPushButton#preset:hover {{
    background: {rgba(a, 0.16)};
    border-color: {rgba(a, 0.48)};
    color: {text};
}}
QPushButton#preset:pressed {{
    background: {rgba(a, 0.24)};
}}
QPushButton#preset:disabled {{
    color: {faint};
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.05);
}}
QPushButton#nav {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 13px;
    padding: 11px 14px;
    text-align: left;
    color: {muted};
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#nav:hover {{
    background: rgba(255,255,255,0.055);
    color: {text};
}}
QPushButton#nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {rgba(a, 0.30)},
        stop:0.7 {rgba(a, 0.10)},
        stop:1 rgba(255,255,255,0.02));
    border: 1px solid {rgba(a, 0.38)};
    color: {text};
    font-weight: 700;
}}
QPushButton#windowBtn {{
    background: rgba(255,255,255,0.045);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 10px;
    padding: 0;
    font-size: 13px;
    color: {muted};
}}
QPushButton#windowBtn:hover {{
    background: rgba(255,255,255,0.14);
    border-color: rgba(255,255,255,0.22);
    color: {text};
}}

/* ---------- forms ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 12px;
    padding: 8px 12px;
    color: {text};
    selection-background-color: {rgba(a, 0.55)};
    selection-color: #0B0714;
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: rgba(255,255,255,0.22);
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {rgba(a, 0.85)};
    background-color: rgba(255,255,255,0.075);
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox QAbstractItemView {{
    background-color: #14112A;
    border: 1px solid {rgba(a, 0.4)};
    border-radius: 10px;
    padding: 4px;
    selection-background-color: {rgba(a, 0.28)};
    selection-color: {text};
    outline: none;
}}
QCheckBox {{
    spacing: 9px;
    color: {text};
}}
QCheckBox::indicator {{
    width: 18px; height: 18px;
    border-radius: 6px;
    border: 1px solid rgba(255,255,255,0.22);
    background: rgba(255,255,255,0.05);
}}
QCheckBox::indicator:hover {{
    border-color: {rgba(a, 0.65)};
}}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {a}, stop:1 {a2});
    border-color: {rgba(a_hi, 0.9)};
    image: url("{check_icon}");
}}

/* ---------- log ---------- */
QPlainTextEdit, QTextEdit {{
    background-color: rgba(2,3,8,0.55);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 12px;
    padding: 8px 10px;
    color: {muted};
    selection-background-color: {rgba(a, 0.35)};
    selection-color: {text};
}}
QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {rgba(a, 0.35)};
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
    width: 9px;
    margin: 3px 1px;
}}
QScrollBar::handle:vertical {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {rgba(a, 0.30)}, stop:1 {rgba(a2, 0.30)});
    border-radius: 4px;
    min-height: 34px;
}}
QScrollBar::handle:vertical:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {rgba(a, 0.65)}, stop:1 {rgba(a2, 0.65)});
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0; width: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 1px 3px;
}}
QScrollBar::handle:horizontal {{
    background: {rgba(a, 0.32)};
    border-radius: 4px;
    min-width: 34px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {rgba(a, 0.65)};
}}

/* ---------- tables ---------- */
QTableWidget, QTableView {{
    background-color: rgba(255,255,255,0.028);
    alternate-background-color: rgba(255,255,255,0.012);
    border: 1px solid rgba(255,255,255,0.09);
    border-radius: 14px;
    gridline-color: rgba(255,255,255,0.05);
    selection-background-color: {rgba(a, 0.26)};
    selection-color: {text};
    outline: none;
}}
QTableWidget::item, QTableView::item {{
    padding: 6px;
    border: none;
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background: {rgba(a, 0.26)};
}}
QHeaderView::section {{
    background-color: rgba(255,255,255,0.045);
    color: {muted};
    border: none;
    border-bottom: 1px solid rgba(255,255,255,0.09);
    padding: 9px 8px;
    font-weight: 700;
    font-size: 11px;
}}
QTableCornerButton::section {{
    background: transparent;
    border: none;
}}

/* ---------- progress ---------- */
QProgressBar {{
    background-color: rgba(255,255,255,0.07);
    border: none;
    border-radius: 5px;
    text-align: center;
    color: {muted};
    font-size: 10px;
    min-height: 8px;
    max-height: 8px;
}}
QProgressBar::chunk {{
    border-radius: 5px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {a}, stop:1 {a2});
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
    background: {rgba(a, 0.18)};
}}
QMenu {{
    background-color: #14112A;
    border: 1px solid {rgba(a, 0.35)};
    border-radius: 12px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 24px;
    border-radius: 8px;
}}
QMenu::item:selected {{
    background: {rgba(a, 0.24)};
}}
QMenu::separator {{
    height: 1px;
    background: rgba(255,255,255,0.08);
    margin: 5px 8px;
}}

/* ---------- misc ---------- */
QSplitter::handle {{
    background: transparent;
    width: 6px;
}}
QTabWidget::pane {{
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    background: rgba(255,255,255,0.02);
}}
QTabBar::tab {{
    background: transparent;
    color: {muted};
    padding: 8px 16px;
    border-radius: 10px;
    margin-right: 4px;
}}
QTabBar::tab:selected {{
    background: {rgba(a, 0.22)};
    color: {text};
}}
"""
    return qss