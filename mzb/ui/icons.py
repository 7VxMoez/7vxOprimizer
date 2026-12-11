"""Line icon set (Lucide geometry, ISC licence) rendered through QtSvg.

Every icon is a 24x24 stroke drawing, so they share one visual weight across
the sidebar, toolbar, page headers, toasts and buttons.  Rendered pixmaps are
cached per (name, size, colour, device-pixel-ratio).
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

try:  # QtSvg ships with PySide6; keep a painted fallback just in case.
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # pragma: no cover
    QSvgRenderer = None

_P = {
    # ---------------------------------------------------------------- pages
    "dashboard": (
        '<rect width="7" height="9" x="3" y="3" rx="1.5"/>'
        '<rect width="7" height="5" x="14" y="3" rx="1.5"/>'
        '<rect width="7" height="9" x="14" y="12" rx="1.5"/>'
        '<rect width="7" height="5" x="3" y="16" rx="1.5"/>'
    ),
    "editor": (
        '<path d="M21 4h-7"/><path d="M10 4H3"/><path d="M21 12h-9"/>'
        '<path d="M8 12H3"/><path d="M21 20h-5"/><path d="M12 20H3"/>'
        '<path d="M14 2v4"/><path d="M8 10v4"/><path d="M16 18v4"/>'
    ),
    "joystick": (
        '<path d="M6 11h4"/><path d="M8 9v4"/><path d="M15 12h.01"/>'
        '<path d="M18 10h.01"/>'
        '<path d="M17.32 5H6.68a4 4 0 0 0-3.978 3.59c-.006.052-.01.101-.017.152'
        'C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414'
        'A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1'
        'a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258-.007-.05-.011-.1-.017-.151'
        'A4 4 0 0 0 17.32 5z"/>'
    ),
    "resolution": (
        '<path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/>'
        '<path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/>'
        '<rect width="8" height="6" x="8" y="9" rx="1"/>'
    ),
    "display_resolution": (
        '<rect width="20" height="14" x="2" y="3" rx="2"/>'
        '<path d="M8 21h8"/><path d="M12 17v4"/>'
    ),
    "gameloop_settings": (
        '<path d="M20 7h-9"/><path d="M14 17H5"/>'
        '<circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>'
    ),
    "mouse_dpi": (
        '<rect x="5" y="2" width="14" height="20" rx="7"/><path d="M12 6v4"/>'
    ),
    "display_studio": (
        '<path d="M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83'
        'l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/>'
        '<path d="M22 17.65l-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/>'
        '<path d="M22 12.65l-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>'
    ),
    "crosshair": (
        '<path d="M2 12h3"/><path d="M19 12h3"/><path d="M12 2v3"/>'
        '<path d="M12 19v3"/><circle cx="12" cy="12" r="7"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    "recorder": (
        '<path d="M16 13l5.22 3.48a.5.5 0 0 0 .78-.42V7.87a.5.5 0 0 0-.75-.43L16 10.5"/>'
        '<rect x="2" y="6" width="14" height="12" rx="2"/>'
    ),
    "record": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="4"/>',
    "replay": (
        '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
        '<path d="M3 3v5h5"/><path d="M10 9l5 3-5 3z"/>'
    ),
    "camera": (
        '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9'
        'a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/>'
    ),
    "folder": (
        '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9'
        'L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>'
    ),
    "gauge": (
        '<path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>'
    ),
    "jump_prone": (
        '<path d="M18 9l-6-6-6 6"/><path d="M12 3v14"/><path d="M5 21h14"/>'
    ),
    "macro": (
        '<circle cx="12" cy="12" r="10"/><path d="M22 12h-4"/><path d="M6 12H2"/>'
        '<path d="M12 6V2"/><path d="M12 22v-4"/>'
    ),
    "ram_cleaner": (
        '<path d="M6 19v-3"/><path d="M10 19v-3"/><path d="M14 19v-3"/>'
        '<path d="M18 19v-3"/><path d="M8 11V9"/><path d="M16 11V9"/>'
        '<path d="M12 11V9"/><path d="M2 15h20"/>'
        '<path d="M2 7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v1.1a2 2 0 0 0 0 3.837V17'
        'a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5.1a2 2 0 0 0 0-3.837Z"/>'
    ),
    "optimize": (
        '<path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>'
    ),
    "safe_tweaks": (
        '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13'
        'V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0'
        'C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M9 12l2 2 4-4"/>'
    ),
    "adb_boost": (
        '<rect width="14" height="20" x="5" y="2" rx="2"/>'
        '<path d="M12.667 8L10 12h4l-2.667 4"/>'
    ),
    "launcher": (
        '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91'
        'a2.18 2.18 0 0 0-2.91-.09z"/>'
        '<path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2'
        'c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/>'
        '<path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/>'
        '<path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>'
    ),
    "clean": (
        '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/>'
        '<path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>'
        '<path d="M10 11v6"/><path d="M14 11v6"/>'
    ),
    "backups": (
        '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
        '<path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>'
    ),
    "settings": (
        '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25'
        'a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73'
        'l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73'
        'l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73'
        'V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25'
        'a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73'
        'l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73'
        'l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73'
        'V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>'
    ),
    # ---------------------------------------------------------------- actions
    "back": '<path d="M15 18l-6-6 6-6"/>',
    "plug": (
        '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/>'
        '<path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>'
    ),
    "refresh": (
        '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
        '<path d="M21 3v5h-5"/>'
        '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/>'
        '<path d="M8 16H3v5"/>'
    ),
    "power": '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>',
    "zap": (
        '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46'
        'l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2'
        'a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>'
    ),
    "shield": (
        '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13'
        'V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0'
        'C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M9 12l2 2 4-4"/>'
    ),
    "external": (
        '<path d="M15 3h6v6"/><path d="M10 14L21 3"/>'
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
    ),
    "ok": '<circle cx="12" cy="12" r="10"/><path d="M9 12l2 2 4-4"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "warn": (
        '<path d="M21.73 18l-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16'
        'a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>'
    ),
    "error": '<circle cx="12" cy="12" r="10"/><path d="M15 9l-6 6"/><path d="M9 9l6 6"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
}

ALIASES = {
    "overview": "dashboard",
    "success": "ok",
    "muted": "info",
}

_cache: dict[tuple, QPixmap] = {}
_renderers: dict[tuple, object] = {}


def names() -> list[str]:
    return sorted(_P)


def has(name: str) -> bool:
    return ALIASES.get(name, name) in _P


def _svg(name: str, color: str, stroke: float) -> bytes:
    body = _P.get(ALIASES.get(name, name), '<circle cx="12" cy="12" r="8"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        'viewBox="0 0 24 24" fill="none" stroke="%s" stroke-width="%.2f" '
        'stroke-linecap="round" stroke-linejoin="round">%s</svg>'
        % (color, stroke, body)
    ).encode("utf-8")


def _renderer(name: str, color: str, stroke: float):
    key = (name, color, round(stroke, 2))
    renderer = _renderers.get(key)
    if renderer is None and QSvgRenderer is not None:
        renderer = QSvgRenderer(QByteArray(_svg(name, color, stroke)))
        _renderers[key] = renderer
    return renderer


def draw(painter: QPainter, name: str, rect: QRectF, color, stroke: float = 2.0):
    """Paint icon *name* into *rect* with a solid stroke colour."""
    qcolor = QColor(color)
    hex_color = qcolor.name(QColor.HexRgb)
    renderer = _renderer(name, hex_color, stroke)
    painter.save()
    if qcolor.alpha() < 255:
        painter.setOpacity(painter.opacity() * qcolor.alphaF())
    if renderer is not None and renderer.isValid():
        renderer.render(painter, QRectF(rect))
    else:  # pragma: no cover - only without QtSvg
        painter.setPen(qcolor)
        painter.drawEllipse(QRectF(rect).adjusted(4, 4, -4, -4))
    painter.restore()


def pixmap(name: str, size: int, color, stroke: float = 2.0,
           dpr: float = 2.0, gap: int = 0) -> QPixmap:
    """Icon pixmap; *gap* adds transparent space on the right so a button's
    label does not sit flush against its icon."""
    qcolor = QColor(color)
    key = (name, int(size), qcolor.rgba(), round(stroke, 2), round(dpr, 2),
           int(gap))
    pm = _cache.get(key)
    if pm is not None:
        return pm
    pm = QPixmap(int((size + gap) * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, name, QRectF(0, 0, size, size), qcolor, stroke)
    p.end()
    _cache[key] = pm
    return pm


def icon(name: str, color, size: int = 18, disabled_color=None,
         gap: int = 0) -> QIcon:
    """QIcon with an optional dimmed variant for disabled buttons."""
    ic = QIcon()
    ic.addPixmap(pixmap(name, size, color, gap=gap), QIcon.Normal, QIcon.Off)
    ic.addPixmap(pixmap(name, size, color, gap=gap), QIcon.Active, QIcon.Off)
    if disabled_color is not None:
        ic.addPixmap(pixmap(name, size, disabled_color, gap=gap),
                     QIcon.Disabled, QIcon.Off)
    return ic


def set_button_icon(button, name: str, color, size: int = 16, gap: int = 7,
                    disabled_color=None) -> None:
    """Give a QPushButton a line icon with comfortable spacing to its text."""
    from PySide6.QtCore import QSize
    if not button.text():
        gap = 0
    button.setIcon(icon(name, color, size, disabled_color, gap))
    button.setIconSize(QSize(size + gap, size))
