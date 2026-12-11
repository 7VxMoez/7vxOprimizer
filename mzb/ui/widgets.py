"""Reusable UI widgets: liquid-glass panels, stat cards, glow buttons, pills.

Everything here is custom-painted so the look is consistent across Windows
versions and does not depend on native style engines.
"""
from __future__ import annotations

import math
import threading
import time

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRect, QRectF, QSize,
    QTimer, QVariantAnimation, Qt, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
    QRadialGradient, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from . import icons, theme
from .theme import BASE


# --------------------------------------------------------------------------- helpers
def _font(size: float, weight: int = 400, italic: bool = False,
          mono: bool = False, spacing: float | None = None,
          heading: bool = False) -> QFont:
    try:
        from . import fonts
        if mono:
            family = fonts.mono_family()
        elif heading:
            family = fonts.heading_family()
        else:
            family = fonts.display_family()
    except Exception:
        family = "JetBrains Mono" if mono else "Segoe UI"
    f = QFont(family)
    f.setPointSizeF(max(9.0, float(size)))
    # Segoe UI tops out at Bold; very heavy weights render as a blurry
    # synthetic bold, so clamp to the real faces.
    f.setWeight(QFont.Weight(min(int(weight), 700)))
    f.setItalic(italic)
    f.setHintingPreference(QFont.PreferFullHinting)
    if spacing is not None:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


# Words that stay upper-case when an ALL-CAPS label is converted.
_ACRONYMS = {
    "ADB", "API", "APK", "CPU", "DMR", "DNS", "DPI", "FPS", "GB", "GPU", "HD",
    "HDR", "HZ", "ID", "IP", "KB", "MB", "OK", "PC", "PUBG", "QM", "RAM",
    "SAV", "SSD", "TCP", "TVM", "UI", "UE4", "USB", "VM", "WASD", "XML",
    "7VX", "HITS", "GHUB", "G-SHIFT", "UAC", "IPV4", "IPV6", "MTU", "NTFS",
    "OLED", "VRR", "NPU", "HAGS", "DX", "GPS", "LAN", "SSID", "MSI",
    "INI", "UMT", "CFG", "JSON", "EXE", "VPN", "LED", "RGB",
}
_BRANDS = {
    "GAMELOOP": "GameLoop", "ACTIVE.SAV": "Active.sav",
    "RAPIDFIRE": "RapidFire", "WINDOWS": "Windows", "ANDROID": "Android",
    "LOGITECH": "Logitech", "DISCORD": "Discord", "YOUTUBE": "YouTube",
    "TIKTOK": "TikTok", "MOEZ": "MOEZ", "G": "G", "HUB": "HUB",
    "LOBBY": "Lobby", "BATTLE": "Battle", "NVIDIA": "NVIDIA", "AMD": "AMD",
    "INTEL": "Intel",
}


def nice_label(text: str) -> str:
    """Turn a SHOUTING label into sentence case, keeping acronyms and brands.

    ``"KILL GAMELOOP"`` becomes ``"Kill GameLoop"``.  Labels that already
    contain lower-case letters are returned unchanged.
    """
    raw = str(text)
    if not raw or raw != raw.upper() or not any(c.isalpha() for c in raw):
        return raw
    out = []
    first = True
    for word in raw.split(" "):
        core = word.strip(".,:;!?()[]…+/")
        upper = core.upper()
        if not core or not any(ch.isalpha() for ch in core):
            out.append(word)
            continue
        if upper in _ACRONYMS or (any(ch.isdigit() for ch in core)
                                  and len(core) <= 6):
            replacement = core
        elif upper in _BRANDS:
            replacement = _BRANDS[upper]
        elif first:
            replacement = core.capitalize()
        else:
            replacement = core.lower()
        out.append(word.replace(core, replacement, 1))
        first = False
    return " ".join(out)


_SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on",
                "or", "the", "to", "via", "vs", "with"}


def nice_title(text: str) -> str:
    """Title Case for page headings: ``"RAM CLEANER"`` -> ``"RAM Cleaner"``."""
    words = nice_label(text).split(" ")
    out = []
    for i, word in enumerate(words):
        if i and word.lower() in _SMALL_WORDS:
            out.append(word.lower())
        elif word[:1].islower():
            out.append(word[:1].upper() + word[1:])
        else:
            out.append(word)
    return " ".join(out)


def _accent() -> QColor:
    return QColor(theme.current().get("accent", "#FFC61A"))


class ElidedLabel(QLabel):
    """QLabel that keeps its full text and draws an ellipsis when narrow."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = str(text)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._apply_text()

    def setText(self, text):
        self._full = str(text)
        self._apply_text()

    def fullText(self) -> str:
        return self._full

    def minimumSizeHint(self):
        # A long single-line label must not force the top bar wider than the
        # window; the painted text is elided to the actual width instead.
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(min(hint.width(), 420), hint.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Defer the text change: calling setText() from inside a layout pass
        # can re-enter QBoxLayout and leave sibling geometries stale.
        QTimer.singleShot(0, self._apply_text)

    def _apply_text(self):
        width = max(0, self.width())
        if width <= 0:
            super().setText(self._full)
            return
        fm = self.fontMetrics()
        super().setText(fm.elidedText(self._full, Qt.ElideRight, width))


def run_async(fn, on_done, parent, interval: int = 120):
    """Run *fn* off the UI thread; call on_done(status, result) when finished."""
    result = []

    def work():
        try:
            result.append(("ok", fn()))
        except Exception as exc:  # pragma: no cover
            result.append(("error", exc))

    threading.Thread(target=work, daemon=True).start()
    timer = QTimer(parent)
    timer.setInterval(interval)

    def poll():
        if result:
            timer.stop()
            status, value = result[0]
            on_done(status, value)
        else:
            timer.start()

    timer.timeout.connect(poll)
    timer.start()


def font_for(size: float, weight: int = 400, italic: bool = False,
             mono: bool = False, spacing: float | None = None,
             heading: bool = False) -> QFont:
    return _font(size, weight, italic, mono, spacing, heading)


def reduced_motion() -> bool:
    """True when Windows "Show animations" is off (Settings > Accessibility)."""
    try:
        import ctypes
        value = ctypes.c_int(1)
        # SPI_GETCLIENTAREAANIMATION
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0,
                                                      ctypes.byref(value), 0):
            return not bool(value.value)
    except Exception:
        pass
    return False


def _accent2() -> QColor:
    return QColor(theme.current().get("accent2", "#F59E0B"))


def _text_color() -> QColor:
    return QColor(theme.current().get("text", "#F3F1EA"))


class AuroraBackground(QWidget):
    """Quiet graphite backdrop with a soft corner light.

    The name is kept for compatibility with the shell; the look now follows
    the flat graphite reference instead of drifting neon blooms.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pal = theme.current()

        # flat graphite canvas, as in the reference app
        p.fillRect(self.rect(), QColor(pal.get("bg1", "#0D0D0F")))

        # one very soft warm lift at the top of the content area so large
        # empty canvases do not look dead; stays well under 3 % luminance.
        glow = QRadialGradient(w * 0.62, -h * 0.10, max(w, h) * 0.70)
        c = QColor(pal.get("accent", "#FFC61A"))
        c.setAlpha(9)
        c2 = QColor(c)
        c2.setAlpha(0)
        glow.setColorAt(0.0, c)
        glow.setColorAt(1.0, c2)
        p.fillRect(self.rect(), glow)
        p.end()


# --------------------------------------------------------------------------- panels
class Panel(QFrame):
    """A frosted glass card with a specular top edge and soft drop shadow."""

    def __init__(self, parent=None, row=False):
        super().__init__(parent)
        self._row = row
        self._sidebar = False
        self._hover = 0.0
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.setObjectName("glassRow" if row else "glass")

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)

        self._layout = QVBoxLayout(self)
        if row:
            self._layout.setContentsMargins(16, 12, 16, 12)
            self._layout.setSpacing(8)
        else:
            self._layout.setContentsMargins(22, 19, 22, 19)
            self._layout.setSpacing(10)

    def body(self) -> QVBoxLayout:
        return self._layout

    def set_sidebar(self, sidebar: bool = True):
        self._sidebar = bool(sidebar)
        self.update()

    def _on_hover(self, value):
        self._hover = float(value)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()

        if self._sidebar:
            # Flush navigation rail: flat fill with one hairline on the right.
            p.fillRect(self.rect(), QColor(pal.get("sidebar", "#0F1012")))
            p.setPen(QPen(QColor(pal.get("stroke", "#2B2E35")), 1.0))
            x = self.width() - 0.5
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
            p.end()
            return

        radius = 12.0 if self._row else 14.0
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.fillPath(path, QColor(pal.get("card", "#17181C")))

        # one hairline border that warms slightly toward the accent on hover
        stroke = QColor(pal.get("stroke", "#2B2E35"))
        if self._hover > 0.01:
            accent = _accent()
            t = 0.22 * self._hover
            border = QColor(
                int(stroke.red() + (accent.red() - stroke.red()) * t),
                int(stroke.green() + (accent.green() - stroke.green()) * t),
                int(stroke.blue() + (accent.blue() - stroke.blue()) * t),
            )
        else:
            border = stroke
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)
        p.end()


class BrandMark(QWidget):
    """Vector brand tile — a gradient glass square with a lightning glyph."""

    def __init__(self, size: int = 46, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        radius = rect.width() * 0.28
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        pal = theme.current()

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(pal.get("accent_hi", "#FFE08A")))
        grad.setColorAt(0.45, QColor(pal.get("accent", "#FFC61A")))
        grad.setColorAt(1.0, QColor(pal.get("accent2", "#F59E0B")))
        p.fillPath(path, grad)

        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 60))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        p.drawPath(path)

        # bolt in the dark ink used on accent fills
        w, h = rect.width(), rect.height()
        bolt = QPainterPath()
        bolt.moveTo(rect.left() + 0.60 * w, rect.top() + 0.10 * h)
        bolt.lineTo(rect.left() + 0.24 * w, rect.top() + 0.56 * h)
        bolt.lineTo(rect.left() + 0.47 * w, rect.top() + 0.56 * h)
        bolt.lineTo(rect.left() + 0.39 * w, rect.top() + 0.90 * h)
        bolt.lineTo(rect.left() + 0.77 * w, rect.top() + 0.42 * h)
        bolt.lineTo(rect.left() + 0.53 * w, rect.top() + 0.42 * h)
        bolt.closeSubpath()
        p.fillPath(bolt, QColor(pal.get("on_accent", "#17140A")))
        p.end()


class InfoTile(Panel):
    """Compact status tile used in the editor header."""

    def __init__(self, title: str, parent=None, accent: str | None = None):
        super().__init__(parent)
        self._accent = QColor(accent or theme.current().get("accent", "#FFC61A"))
        self.body().setSpacing(5)

        self.body().setContentsMargins(18, 15, 18, 15)
        head = QHBoxLayout()
        head.setSpacing(7)
        dot = StatusDot(self._accent)
        self._title = QLabel(title.upper())
        self._title.setObjectName("statTitle")
        self._title.setFont(_font(7.6, 700, spacing=1.1))
        head.addWidget(dot, 0, Qt.AlignVCenter)
        head.addWidget(self._title, 0, Qt.AlignVCenter)
        head.addStretch(1)
        self.body().addLayout(head)

        self._value = QLabel("\u2014")
        self._value.setFont(_font(14.5, 600, heading=True))
        self._value.setWordWrap(True)
        self.body().addWidget(self._value)

        self._sub = QLabel("")
        self._sub.setObjectName("statSub")
        self._sub.setFont(_font(9.0, 400))
        self._sub.setWordWrap(True)
        self.body().addWidget(self._sub)

    def set_value(self, value: str, sub: str = "", tone: str = "normal"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#3FD68A"),
            "warn": pal.get("warn", "#FFB020"),
            "danger": pal.get("danger", "#FF5C5C"),
            "muted": pal.get("muted", "#8E8C85"),
            "accent": pal.get("accent", "#FFC61A"),
        }.get(tone, pal.get("text", "#F3F1EA"))
        self._value.setStyleSheet("color:%s;" % color)
        self._value.setText(value)
        self._sub.setText(sub)


class OptionCard(QPushButton):
    """Checkable, custom-painted option card with a value badge."""

    def __init__(self, title: str, sub: str = "", badge: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("%s %s" % (badge, title))
        self._title = title
        self._sub = sub
        self._badge = badge
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)
        self.toggled.connect(lambda _: self.update())

    def _on_hover(self, value):
        self._hover = float(value)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def sizeHint(self):
        return QSize(158, 54)

    def minimumSizeHint(self):
        return QSize(112, 54)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        accent2 = QColor(pal.get("accent2", "#3B82F6"))
        text = QColor(pal.get("text", "#F3F1EA"))
        muted = QColor(pal.get("muted", "#8E8C85"))
        faint = QColor(pal.get("faint", "#6F688F"))

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = 13.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        checked = self.isChecked()
        enabled = self.isEnabled()
        hover = self._hover if enabled else 0.0

        if not enabled:
            p.fillPath(path, QColor(255, 255, 255, 5))
            border = QColor(255, 255, 255, 12)
        elif checked:
            fill = QColor(accent)
            fill.setAlpha(26)
            p.fillPath(path, fill)
            border = QColor(accent)
            border.setAlpha(150)
        else:
            p.fillPath(path, QColor(255, 255, 255, int(8 + 10 * hover)))
            border = QColor(255, 255, 255, int(20 + 18 * hover))

        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        if checked:
            bar = QRectF(rect.left() + 1.5, rect.center().y() - 11, 3, 22)
            bpath = QPainterPath()
            bpath.addRoundedRect(bar, 1.5, 1.5)
            p.fillPath(bpath, accent)

        # value badge
        bsize = 26.0
        brect = QRectF(rect.left() + 10, rect.center().y() - bsize / 2, bsize, bsize)
        bpath = QPainterPath()
        bpath.addRoundedRect(brect, 7.0, 7.0)
        if checked:
            bfill = QColor(accent)
            bfill.setAlpha(30)
            p.fillPath(bpath, bfill)
            badge_text = accent
        else:
            p.fillPath(bpath, QColor(255, 255, 255, 10 if enabled else 4))
            badge_text = accent if enabled else faint
        p.setPen(badge_text)
        p.setFont(_font(8.6, 700))
        p.drawText(brect, Qt.AlignCenter, self._badge)

        x = brect.right() + 10
        max_w = max(30.0, rect.right() - x - 16)
        p.setFont(_font(9.8, 600))
        title_color = text if enabled else faint
        fm = QFontMetrics(p.font())
        p.setPen(title_color)
        p.drawText(
            QRectF(x, rect.top() + 7, max_w, 17),
            Qt.AlignLeft | Qt.AlignVCenter,
            fm.elidedText(self._title, Qt.ElideRight, int(max_w)),
        )
        p.setFont(_font(8.4, 400))
        fm = QFontMetrics(p.font())
        p.setPen(muted if enabled else faint)
        p.drawText(
            QRectF(x, rect.top() + 25, max_w, 15),
            Qt.AlignLeft | Qt.AlignVCenter,
            fm.elidedText(self._sub, Qt.ElideRight, int(max_w)),
        )

        if self.hasFocus():
            focus = QColor(accent)
            focus.setAlpha(150)
            p.setPen(QPen(focus, 1.0, Qt.DotLine))
            p.drawPath(path)
        p.end()


class PulseBar(QWidget):
    """Slim animated bar used while an ADB operation is running."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(8)
        self._busy = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(28)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        self._phase = (self._phase + 0.025) % 1.0
        self.update()

    def set_busy(self, busy: bool):
        self._busy = bool(busy)
        if self._busy:
            self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 4.0, 4.0)
        p.fillPath(path, QColor(255, 255, 255, 14))
        if not self._busy:
            p.end()
            return

        accent = _accent()
        band = max(80.0, rect.width() * 0.28)
        x = -band + (rect.width() + band * 2) * self._phase

        p.save()
        p.setClipPath(path)
        grad = QLinearGradient(x, 0, x + band, 0)
        c0 = QColor(accent)
        c0.setAlpha(0)
        c1 = QColor(accent)
        c1.setAlpha(235)
        c2 = QColor(accent)
        c2.setAlpha(0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(0.5, c1)
        grad.setColorAt(1.0, c2)
        p.fillRect(QRectF(x, rect.top(), band, rect.height()), grad)
        p.restore()
        p.end()


class OperationPanel(Panel):
    """Status line + animated bar + timestamped operation log."""

    def __init__(self, title: str = "OPERATION", parent=None):
        super().__init__(parent)
        head = QHBoxLayout()
        head.setSpacing(8)
        self._dot = QLabel("\u25CF")
        self._dot.setFont(_font(7.0, 800))
        self._dot.setStyleSheet(
            "color:%s;" % theme.current().get("muted", "#8E8C85")
        )
        self._title = QLabel(title.upper())
        self._title.setObjectName("eyebrow")
        self._title.setFont(_font(7.6, 700, spacing=1.2))
        self._status = QLabel("Idle")
        self._status.setObjectName("sub")
        self._status.setFont(_font(10.0, 600))
        head.addWidget(self._dot)
        head.addWidget(self._title)
        head.addStretch(1)
        head.addWidget(self._status)
        self.body().addLayout(head)

        self.bar = PulseBar()
        self.body().addWidget(self.bar)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(240)
        self.log.setMinimumHeight(90)
        self.log.setMaximumHeight(150)
        self.log.setFont(_font(9.5, 500, mono=True))
        self.log.setPlaceholderText("Operation steps appear here.")
        self.body().addWidget(self.log)

    def clear(self):
        self.log.clear()

    def set_status(self, text: str, kind: str = "info"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#3FD68A"),
            "warn": pal.get("warn", "#FFB020"),
            "error": pal.get("danger", "#FF5C5C"),
            "accent": pal.get("accent", "#FFC61A"),
            "muted": pal.get("muted", "#8E8C85"),
        }.get(kind, pal.get("muted", "#8E8C85"))
        self._status.setStyleSheet("color:%s;" % color)
        self._dot.setStyleSheet("color:%s;" % color)
        self._status.setText(text)

    def set_busy(self, busy: bool):
        self.bar.set_busy(busy)

    def add(self, message: str, kind: str = "info"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#3FD68A"),
            "warn": pal.get("warn", "#FFB020"),
            "error": pal.get("danger", "#FF5C5C"),
            "step": pal.get("accent", "#FFC61A"),
            "muted": pal.get("muted", "#8E8C85"),
        }.get(kind, pal.get("muted", "#8E8C85"))
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.insertText("%s  %s\n" % (time.strftime("%H:%M:%S"), message), fmt)
        self.log.setTextCursor(cursor)
        self.log.ensureCursorVisible()


class StatusDot(QWidget):
    """Small status dot with a soft halo; optionally breathes while live."""

    def __init__(self, color=None, size: int = 10, parent=None):
        super().__init__(parent)
        self._color = QColor(color or _accent())
        self._phase = 0.0
        self.setFixedSize(size, size)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1800)
        self._anim.setLoopCount(-1)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.valueChanged.connect(self._on_anim)

    def set_color(self, color):
        self._color = QColor(color)
        self.update()

    def set_pulse(self, pulse: bool):
        if pulse and not reduced_motion():
            if self._anim.state() != QVariantAnimation.Running:
                self._anim.start()
        else:
            self._anim.stop()
            self._phase = 0.0
            self.update()

    def _on_anim(self, value):
        self._phase = float(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QRectF(self.rect()).center()
        s = min(self.width(), self.height())
        halo = QColor(self._color)
        wave = math.sin(self._phase * math.pi)
        halo.setAlpha(int(46 + 50 * wave))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        r_halo = s / 2.0 * (0.80 + 0.20 * wave)
        p.drawEllipse(c, r_halo, r_halo)
        p.setBrush(self._color)
        p.drawEllipse(c, s * 0.27, s * 0.27)
        p.end()


class IconTile(QWidget):
    """Small accent-tinted square that carries a page or feature icon."""

    def __init__(self, nav_id: str, size: int = 40, parent=None,
                 color: str | None = None):
        super().__init__(parent)
        self._nav_id = nav_id
        self._explicit = color
        self.setFixedSize(size, size)

    def _color(self) -> QColor:
        return QColor(self._explicit) if self._explicit else _accent()

    def set_icon(self, nav_id: str, color: str | None = None):
        self._nav_id = nav_id
        self._explicit = color
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self._color()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.width() * 0.28
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        fill = QColor(color)
        fill.setAlpha(26)
        p.fillPath(path, fill)
        border = QColor(color)
        border.setAlpha(70)
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)
        size = rect.width() * 0.5
        icon_rect = QRectF(rect.center().x() - size / 2.0,
                           rect.center().y() - size / 2.0, size, size)
        icons.draw(p, self._nav_id, icon_rect, color, 2.0)
        p.end()


class SectionTitle(QWidget):
    """Icon tile + page title + one-line subtitle."""

    def __init__(self, text: str, sub: str = "", icon: str = "", parent=None):
        super().__init__(parent)
        self._last_sub_width = -1
        self._explicit_icon = bool(icon)
        self._sub_timer = QTimer(self)
        self._sub_timer.setSingleShot(True)
        self._sub_timer.timeout.connect(self._fix_sub_height)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 6)
        outer.setSpacing(14)

        self._tile = IconTile(icon or "dashboard", 44)
        outer.addWidget(self._tile, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)

        text = nice_title(text) if text.isupper() else text
        self._title = QLabel(text)
        self._title.setObjectName("sectionTitle")
        self._title.setFont(_font(16.5, 600, heading=True))
        self._title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        col.addWidget(self._title)

        self._sub = QLabel(sub)
        self._sub.setObjectName("sectionSub")
        self._sub.setWordWrap(True)
        self._sub.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self._sub.setVisible(bool(sub))
        col.addWidget(self._sub)
        outer.addLayout(col, 1)

    def _schedule_sub_height(self):
        width = max(1, self.width() - 56)
        if width == self._last_sub_width:
            return
        self._last_sub_width = width
        self._sub_timer.start(0)

    def _fix_sub_height(self):
        if not self._sub.text() or self._last_sub_width <= 0:
            return
        needed = self._sub.heightForWidth(self._last_sub_width) + 4
        if abs(self._sub.minimumHeight() - needed) > 1:
            self._sub.setMinimumHeight(needed)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_sub_height()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._explicit_icon:
            widget = self.parentWidget()
            while widget is not None:
                nav_id = str(getattr(widget, "nav_id", "") or "")
                if nav_id:
                    self._tile.set_icon(nav_id)
                    break
                widget = widget.parentWidget()
        self._last_sub_width = -1
        self._schedule_sub_height()

    def set_subtitle(self, sub: str):
        self._sub.setText(sub)
        self._sub.setVisible(bool(sub))
        self._last_sub_width = -1
        self._schedule_sub_height()


class GlowBar(QWidget):
    """Slim gradient meter used by stat cards."""

    def __init__(self, accent: QColor, parent=None):
        super().__init__(parent)
        self._accent = accent
        self._value = 0.0
        self.setFixedHeight(8)
        self.setMinimumWidth(60)

    def setValue(self, value: int):
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 4.0, 4.0)
        p.fillPath(path, QColor(255, 255, 255, 18))

        if self._value > 0:
            w = rect.width() * self._value / 100.0
            fill_rect = QRectF(rect.left(), rect.top(), max(3.0, w), rect.height())
            fpath = QPainterPath()
            fpath.addRoundedRect(fill_rect, 4.0, 4.0)
            p.fillPath(fpath, self._accent)
        p.end()


class StatCard(Panel):
    """A system-stat card with title, big value, sub line, optional bar."""

    _TITLE_ACCENTS = {
        "CPU": "#FFC61A", "GPU": "#38BDF8", "RAM": "#3FD68A",
        "CPU TEMP": "#FFB020", "GPU TEMP": "#F59E0B", "STORAGE": "#F472B6",
    }

    def __init__(self, title: str = "", parent=None, accent: str | None = None):
        super().__init__(parent)
        self._accent_color = QColor(accent or self._TITLE_ACCENTS.get(
            title.upper(), theme.current().get("accent", "#FFC61A")))

        head = QHBoxLayout()
        head.setSpacing(7)
        dot = StatusDot(self._accent_color)
        self._title = QLabel(title.upper())
        self._title.setObjectName("statTitle")
        tf = _font(7.6, 700, spacing=1.1)
        self._title.setFont(tf)
        head.addWidget(dot, 0, Qt.AlignVCenter)
        head.addWidget(self._title, 0, Qt.AlignVCenter)
        head.addStretch(1)
        self.body().addLayout(head)

        self._value = QLabel("—")
        self._value.setObjectName("statValue")
        self.body().addWidget(self._value)

        self._bar = GlowBar(self._accent_color)
        self._bar.setVisible(False)
        self.body().addWidget(self._bar)

        self._sub = QLabel("")
        self._sub.setObjectName("statSub")
        self._sub.setWordWrap(True)
        self.body().addWidget(self._sub)

    def set_value(self, value: str, sub: str = "", pct: float | None = None):
        self._value.setText(value)
        self._sub.setText(sub)
        if pct is None:
            self._bar.setVisible(False)
        else:
            self._bar.setVisible(True)
            self._bar.setValue(int(pct))


# --------------------------------------------------------------------------- pills
class Pill(QLabel):
    """Glowing status pill: Optimized / Not optimized / Unsupported …"""

    STATUS_COLORS = {
        "Connected": "#3FD68A",
        "Ready": "#3FD68A",
        "Found": "#3FD68A",
        "Loaded": "#3FD68A",
        "Running": "#3FD68A",
        "Verified": "#3FD68A",
        "Applied": "#3FD68A",
        "On": "#3FD68A",
        "Active": "#3FD68A",
        "Off": "#8E8C85",
        "Not active": "#8E8C85",
        "Not created": "#8E8C85",
        "Partial": "#FFB020",
        "Unavailable": "#FF5C5C",
        "Not Connected": "#8E8C85",
        "Not loaded": "#8E8C85",
        "Stopped": "#8E8C85",
        "Idle": "#8E8C85",
        "Missing": "#FF5C5C",
        "Unreadable": "#FF5C5C",
        "Unauthorized": "#FFB020",
        "Offline": "#FF5C5C",
        "Unsaved changes": "#FFB020",
        "Working": "#FFC61A",
        "Info": "#FFC61A",
        "Recording": "#FF5C5C",
        "Replay on": "#3FD68A",
        "Replay off": "#8E8C85",
        "Shown": "#3FD68A",
        "Hidden": "#8E8C85",
        "Armed": "#3FD68A",
        "Benchmarking": "#FFC61A",
        "FFmpeg missing": "#FF5C5C",
        "Checking": "#FFC61A",
    }

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(28)
        self.setFont(_font(9.2, 600))
        self._pulse = False
        self._phase = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1800)
        self._anim.setLoopCount(-1)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.valueChanged.connect(self._on_anim)
        self.set_pill(text)

    def _on_anim(self, value):
        self._phase = float(value)
        self.update()

    def set_pulse(self, pulse: bool):
        """Let the status dot breathe (used for the live connection chip)."""
        self._pulse = bool(pulse) and not reduced_motion()
        self._sync_pulse()

    def _sync_pulse(self):
        live = self._pulse and self._colors().name().upper() == "#3FD68A"
        if live:
            if self._anim.state() != QVariantAnimation.Running:
                self._anim.start()
        else:
            self._anim.stop()
            self._phase = 0.0
        self.update()

    def _colors(self):
        text = self.text().strip().lower()
        if text.startswith("not ") or text in (
            "idle", "stopped", "offline", "unavailable", "unknown", "not loaded",
        ) or text.endswith((" off", " hidden", " disabled", " paused")):
            return QColor("#8E8C85")
        if any(word in text for word in (
            "unauthorized", "missing", "unreadable", "failed", "error",
            "denied", "invalid",
        )):
            return QColor("#FF5C5C")
        if any(word in text for word in (
            "connected", "ready", "found", "loaded", "running", "verified",
            "applied", "saved", "online", "authorized", "clean", "emptied",
            "flushed", "scanned",
        )) or text.endswith((" on", " visible", " enabled", " shown")):
            return QColor("#3FD68A")
        if any(word in text for word in (
            "unsaved", "changed", "warning", "restart", "requires", "detected",
            "skipped", "in use", "limited", "partial", "check",
        )):
            return QColor("#FFB020")
        fixed = self.STATUS_COLORS.get(self.text())
        if fixed and self.text() not in ("Working", "Info"):
            return QColor(fixed)
        return _accent()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text()) + 38, 28)

    def minimumSizeHint(self):
        return self.sizeHint()

    def set_pill(self, text: str):
        self.setText(text)
        self.updateGeometry()
        if hasattr(self, "_anim"):
            self._sync_pulse()
        self.update()

    def paintEvent(self, event):
        # Neutral chip like the reference toolbar status: dark face, hairline,
        # coloured dot (with a breathing halo when live), light label.
        fg = self._colors()
        pal = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.fillPath(path, QColor(pal.get("card_hi", "#1F2126")))
        p.setPen(QPen(QColor(pal.get("stroke", "#2B2E35")), 1.0))
        p.drawPath(path)

        center = QPointF(rect.left() + 14, rect.center().y())
        wave = math.sin(self._phase * math.pi) if self._phase else 0.0
        halo = QColor(fg)
        halo.setAlpha(int(40 + 60 * wave))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        r = 4.2 + 2.6 * wave
        p.drawEllipse(center, r, r)
        p.setBrush(fg)
        p.drawEllipse(center, 3.0, 3.0)

        p.setPen(QColor(pal.get("text", "#F3F1EA")))
        p.setFont(self.font())
        text_rect = rect.adjusted(24, 0, -12, 0)
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


# --------------------------------------------------------------------------- buttons
class GlowButton(QPushButton):
    """Primary action button: one solid accent face, dark ink label."""

    def __init__(self, text: str = "", parent=None, size: tuple[int, int] | None = None):
        super().__init__(text, parent)
        self._hover = 0.0
        if size:
            self.setFixedSize(*size)
        else:
            self.setMinimumHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(_font(10.4, 700))
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setObjectName("glowButton")

    def _on_anim(self, v):
        self._hover = float(v)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height()
        radius = 10.0
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        pal = theme.current()

        enabled = self.isEnabled()
        if not enabled:
            p.fillPath(path, QColor(pal.get("card_hi", "#1F2126")))
            p.setPen(QPen(QColor(pal.get("stroke", "#2B2E35")), 1.0))
            p.drawPath(path)
            self._draw_label(p, QColor(pal.get("faint", "#6C6A64")), 0)
            p.end()
            return

        acc = _accent()
        hi = QColor(pal.get("accent_hi", "#FFD54D"))
        if self.isDown():
            face = acc.darker(110)
        else:
            t = self._hover
            face = QColor(
                int(acc.red() + (hi.red() - acc.red()) * t),
                int(acc.green() + (hi.green() - acc.green()) * t),
                int(acc.blue() + (hi.blue() - acc.blue()) * t),
            )
        p.fillPath(path, face)
        if self.hasFocus():
            ring = QColor(acc)
            ring.setAlpha(110)
            p.setPen(QPen(ring, 2.0))
            p.drawRoundedRect(rect.adjusted(-0.0, -0.0, 0.0, 0.0), radius, radius)

        self._draw_label(p, QColor(pal.get("on_accent", "#17140A")),
                         1 if self.isDown() else 0)
        p.end()

    def set_glyph(self, name: str) -> None:
        """Show a line icon before the label (drawn in the label colour)."""
        self._glyph = name if icons.has(name) else ""
        self.update()

    def _draw_label(self, p: QPainter, color: QColor, dy: int) -> None:
        p.setPen(color)
        p.setFont(self.font())
        text_rect = QRectF(self.rect()).translated(0, dy)
        glyph = getattr(self, "_glyph", "")
        if not glyph:
            p.drawText(text_rect, Qt.AlignCenter, self.text())
            return
        size, gap = 16.0, 8.0
        text_w = self.fontMetrics().horizontalAdvance(self.text())
        left = (self.width() - (size + gap + text_w)) / 2.0
        icons.draw(p, glyph, QRectF(left, (self.height() - size) / 2.0 + dy, size, size),
                   color, 2.0)
        p.setPen(color)
        p.drawText(QRectF(left + size + gap, dy, text_w + 2, self.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self.text())


# --------------------------------------------------------------------------- nav
class NavButton(QPushButton):
    """Sidebar navigation with a hand-drawn vector icon (no system glyphs)."""

    def __init__(self, nav_id: str, label: str, parent=None):
        super().__init__(label, parent)
        self.nav_id = nav_id
        self._hover = 0.0
        self._flat = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self.setFont(_font(10.0, 400))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)
        self.toggled.connect(lambda _: self.update())

    def _on_hover(self, value):
        self._hover = float(value)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def sizeHint(self):
        return QSize(200, 40)

    def set_flat(self, flat: bool = True):
        self._flat = bool(flat)
        self.update()

    @staticmethod
    def _draw_icon(p: QPainter, nav_id: str, r: QRectF, color: QColor):
        icons.draw(p, nav_id, r, color, 1.9)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = _accent()
        text = QColor(pal.get("text", "#F3F1EA"))
        muted = QColor(pal.get("muted", "#8E8C85"))

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 9.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        checked = self.isChecked()
        hover = self._hover

        # The sliding indicator in NavList owns the checked background.  The
        # button only adds a quiet hover wash so the two never double-paint.
        if self._flat:
            if hover > 0.01 and not checked:
                c = QColor(255, 255, 255)
                c.setAlpha(int(7 * hover))
                p.fillPath(path, c)
        elif checked:
            fill = QColor(pal.get("card_hi", "#1F2126"))
            p.fillPath(path, fill)
            border = QColor(pal.get("stroke", "#2B2E35"))
            p.setPen(QPen(border, 1.0))
            p.drawPath(path)
            bar = QRectF(rect.left() + 1.5, rect.center().y() - 10, 3, 20)
            bpath = QPainterPath()
            bpath.addRoundedRect(bar, 1.5, 1.5)
            p.fillPath(bpath, accent)
        else:
            if hover > 0.01:
                c = QColor(255, 255, 255)
                c.setAlpha(int(8 * hover))
                p.fillPath(path, c)
            border = QColor(255, 255, 255, int(7 + 8 * hover))
            p.setPen(QPen(border, 1.0))
            p.drawPath(path)

        def mix(a: QColor, b: QColor, t: float) -> QColor:
            return QColor(
                int(a.red() + (b.red() - a.red()) * t),
                int(a.green() + (b.green() - a.green()) * t),
                int(a.blue() + (b.blue() - a.blue()) * t),
            )

        # hover blends muted -> text and nudges the row 2 px to the right
        shift = 0.0 if checked else 2.0 * hover
        icon_color = accent if checked else mix(muted, text, hover)
        self._draw_icon(p, self.nav_id,
                        QRectF(16 + shift, (self.height() - 18) / 2.0, 18, 18),
                        icon_color)

        label_color = text if checked else mix(muted, text, hover)
        p.setPen(label_color)
        font = self.font()
        font.setWeight(QFont.Weight.DemiBold if checked else QFont.Weight.Normal)
        p.setFont(font)
        fm = QFontMetrics(font)
        label = fm.elidedText(self.text(), Qt.ElideRight, max(20, self.width() - 60))
        p.drawText(QRectF(46 + shift, 0, self.width() - 58, self.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, label)
        p.end()


class ToolButton(QPushButton):
    """Compact toolbar icon button used by the top strip."""

    def __init__(self, nav_id: str, tooltip: str = "", parent=None):
        super().__init__(parent)
        self._nav_id = nav_id
        self._hover = 0.0
        self.setFixedSize(36, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or nav_id)
        self.setObjectName("toolBtn")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)

    def _on_hover(self, value):
        self._hover = float(value)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.0, 8.0)
        checked = self.isChecked()
        enabled = self.isEnabled()
        if not enabled:
            icon = QColor(pal.get("stroke_hi", "#3A3E47"))
        elif checked:
            p.fillPath(path, QColor(pal.get("card_hi", "#1F2126")))
            p.setPen(QPen(QColor(pal.get("stroke", "#2B2E35")), 1.0))
            p.drawPath(path)
            icon = _accent()
        else:
            if self._hover > 0.01:
                p.fillPath(path, QColor(255, 255, 255, int(12 * self._hover)))
            icon = QColor(pal.get("muted", "#8E8C85"))
            if self._hover > 0.01:
                icon = QColor(pal.get("text", "#F3F1EA"))
        size = 18.0
        offset = 1.0 if self.isDown() else 0.0
        NavButton._draw_icon(
            p, self._nav_id,
            QRectF(rect.center().x() - size / 2, rect.center().y() - size / 2
                   + offset, size, size),
            icon,
        )
        p.end()


class WindowButton(QPushButton):
    """Compact liquid-glass window control: minimize, maximize/restore, close.

    Custom painted so the glyphs match the sidebar glass instead of relying on
    system title-bar art.  ``kind`` switches the maximize button to a restore
    glyph when the window is maximized.
    """

    _SIZE = 32

    def __init__(self, kind: str = "min", parent=None):
        super().__init__(parent)
        self._kind = kind if kind in ("min", "max", "restore", "close") else "max"
        self._hover = 0.0
        self.setFixedSize(self._SIZE, self._SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setObjectName("windowBtn")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)

    def kind(self) -> str:
        return self._kind

    def set_kind(self, kind: str):
        kind = kind if kind in ("min", "max", "restore", "close") else "max"
        if kind != self._kind:
            self._kind = kind
            self.update()

    def _on_hover(self, value):
        self._hover = float(value)
        self.update()

    def enterEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        text = QColor(pal.get("text", "#F3F1EA"))
        muted = QColor(pal.get("muted", "#8E8C85"))
        danger = QColor(pal.get("danger", "#FF5C5C"))

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = 7.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        hover = self._hover
        close = self._kind == "close"
        if close and hover > 0.01:
            fill = QColor(danger)
            fill.setAlpha(int(120 + 110 * hover))
            p.fillPath(path, fill)
            glyph = QColor("#FFFFFF")
        else:
            if hover > 0.01:
                p.fillPath(path, QColor(255, 255, 255, int(8 + 12 * hover)))
            glyph = text if hover > 0.01 else muted

        pen = QPen(glyph, 1.4)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        cx = rect.center().x()
        cy = rect.center().y()
        s = 4.0
        if self._kind == "min":
            p.drawLine(QPointF(cx - s, cy + 2.0), QPointF(cx + s, cy + 2.0))
        elif self._kind == "max":
            p.drawRect(QRectF(cx - s, cy - s, s * 2, s * 2))
        elif self._kind == "restore":
            p.drawRect(QRectF(cx - s, cy - s + 2.0, s * 2 - 2.0, s * 2 - 2.0))
            back = QPainterPath()
            back.moveTo(cx - s + 2.0, cy - s)
            back.lineTo(cx + s, cy - s)
            back.lineTo(cx + s, cy + s - 2.0)
            p.drawPath(back)
        elif self._kind == "close":
            p.drawLine(QPointF(cx - s, cy - s), QPointF(cx + s, cy + s))
            p.drawLine(QPointF(cx + s, cy - s), QPointF(cx - s, cy + s))
        p.end()


# --------------------------------------------------------------------------- motion controls
class SegmentedControl(QWidget):
    """Pill segmented control with a motion-path thumb and comet trail.

    The thumb travels along a shallow quadratic arc instead of a straight
    line, and leaves a short blurred-looking trail behind it.  Labels stay
    crisp above the thumb; the active label flips to dark ink as the thumb
    settles underneath it.
    """

    currentIndexChanged = Signal(int)

    def __init__(self, items=None, parent=None):
        super().__init__(parent)
        self._items = list(items or [])
        self._index = 0
        self._t = 1.0
        self._from = 0.0
        self._to = 0.0
        self._hover = -1
        self._ready = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(360)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)

    # -- public API
    def addItem(self, text: str):
        self._items.append(text)
        self.updateGeometry()
        self.update()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._index

    def currentText(self) -> str:
        if 0 <= self._index < len(self._items):
            return self._items[self._index]
        return ""

    def setCurrentIndex(self, index: int, animate: bool = True):
        if not self._items:
            return
        index = max(0, min(len(self._items) - 1, int(index)))
        if index == self._index and self._t >= 1.0:
            return
        old = self._index
        self._index = index
        self._ensure_position()
        if animate and self.isVisible():
            self._from = self._slot_center(old)
            self._to = self._slot_center(index)
            self._t = 0.0
            self._anim.stop()
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._t = 1.0
            self._to = self._slot_center(index)
            self._from = self._to
        self.update()
        self.currentIndexChanged.emit(index)

    def setCurrentText(self, text: str, animate: bool = True):
        if text in self._items:
            self.setCurrentIndex(self._items.index(text), animate)

    # -- geometry
    def _slot_center(self, index: int) -> float:
        if not self._items:
            return 0.0
        slot = self.width() / float(len(self._items))
        return slot * (index + 0.5)

    def _ensure_position(self):
        if not self._items:
            return
        if not self._ready or self._to <= 0.0:
            self._to = self._slot_center(self._index)
            self._from = self._to
            self._t = 1.0
            self._ready = True

    def _bezier(self, t: float):
        x0, x1 = self._from, self._to
        x = x0 + (x1 - x0) * t
        y = self.height() / 2.0
        return x, y

    def _on_anim(self, value):
        self._t = float(value)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._items:
            self._to = self._slot_center(self._index)
            self._from = self._to
            self._t = 1.0
            self._ready = True
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(_font(11.2, 600))
        widest = max((fm.horizontalAdvance(t) for t in self._items), default=80)
        return QSize(max(240, widest * max(1, len(self._items)) + 44), 40)

    # -- painting
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        text = QColor(pal.get("text", "#F3F1EA"))
        muted = QColor(pal.get("muted", "#8E8C85"))
        ink = QColor(pal.get("on_accent", "#17140A"))

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 10.0
        track = QPainterPath()
        track.addRoundedRect(rect, radius, radius)

        p.fillPath(track, QColor(pal.get("card", "#17181C")))
        p.setPen(QPen(QColor(pal.get("stroke", "#2B2E35")), 1.0))
        p.drawPath(track)

        if not self._items:
            p.end()
            return
        self._ensure_position()

        n = len(self._items)
        slot = rect.width() / float(n)
        thumb_w = max(36.0, slot - 8.0)
        thumb_h = rect.height() - 8.0
        thumb_r = 7.0

        x, y = self._bezier(self._t)

        thumb_rect = QRectF(x - thumb_w / 2.0, y - thumb_h / 2.0,
                            thumb_w, thumb_h)
        thumb = QPainterPath()
        thumb.addRoundedRect(thumb_rect, thumb_r, thumb_r)
        p.fillPath(thumb, accent)

        # labels
        for i, label in enumerate(self._items):
            cx = rect.left() + slot * (i + 0.5)
            active = i == self._index
            if active and self._t > 0.55:
                color = ink
            elif i == self._hover:
                color = text
            else:
                color = muted
            p.setPen(color)
            p.setFont(_font(11.2, 600, spacing=0.2))
            p.drawText(QRectF(cx - slot / 2.0, rect.top(), slot, rect.height()),
                       Qt.AlignCenter, label)
        p.end()

    # -- input
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._items:
            slot = self.width() / float(len(self._items))
            index = int(event.position().x() // slot)
            self.setCurrentIndex(index)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._items:
            slot = self.width() / float(len(self._items))
            hover = int(event.position().x() // slot)
            hover = max(0, min(len(self._items) - 1, hover))
            if hover != self._hover:
                self._hover = hover
                self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and self._items:
            delta = -1 if event.key() == Qt.Key_Left else 1
            self.setCurrentIndex((self._index + delta) % len(self._items))
            event.accept()
            return
        super().keyPressEvent(event)


class NavList(QWidget):
    """Vertical navigation with one glass highlight that slides between items."""

    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self._buttons: dict[str, NavButton] = {}
        self._groups: dict[str, QLabel] = {}
        self._current_group: QLabel | None = None
        self._active = ""
        self._indicator_y = 0.0
        self._ready = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(300)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def add_group(self, title: str):
        label = QLabel(title.upper())
        label.setObjectName("navGroup")
        label.setFont(_font(7.4, 700, spacing=1.3))
        label.setContentsMargins(16, 12, 0, 4)
        self._current_group = label
        self._layout.addWidget(label)

    def add_item(self, nav_id: str, label: str) -> NavButton:
        button = NavButton(nav_id, label)
        button.set_flat(True)
        button.setToolTip(label)
        button.clicked.connect(
            lambda _checked=False, n=nav_id: self.select(n)
        )
        self._layout.addWidget(button)
        self._buttons[nav_id] = button
        if self._current_group is not None:
            self._groups[nav_id] = self._current_group
        return button

    def group_header(self, nav_id: str) -> QLabel | None:
        return self._groups.get(nav_id)

    def buttons(self) -> list[NavButton]:
        return list(self._buttons.values())

    def button(self, nav_id: str) -> NavButton | None:
        return self._buttons.get(nav_id)

    def select(self, nav_id: str, animate: bool = True):
        if nav_id not in self._buttons:
            return
        self._active = nav_id
        for key, button in self._buttons.items():
            button.setChecked(key == nav_id)
        target = self._target_y(nav_id)
        if target is None:
            return
        if animate and self._ready and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._indicator_y)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._indicator_y = target
            self.update()
        self.selected.emit(nav_id)

    def _target_y(self, nav_id: str) -> float | None:
        button = self._buttons.get(nav_id)
        if button is None:
            return None
        self._layout.activate()
        return float(button.geometry().y())

    def _sync(self):
        if not self._active:
            return
        target = self._target_y(self._active)
        if target is None:
            return
        self._indicator_y = target
        self._ready = True
        self.update()

    def _on_anim(self, value):
        self._indicator_y = float(value)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync()

    def sizeHint(self):
        return self._layout.sizeHint()

    def paintEvent(self, event):
        if not self._active or not self._buttons:
            return
        button = self._buttons.get(self._active)
        if button is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = _accent()
        rect = QRectF(0.0, self._indicator_y, self.width(), float(button.height()))
        radius = 9.0
        path = QPainterPath()
        path.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        p.fillPath(path, QColor(pal.get("card_hi", "#1F2126")))

        # accent bar; it stretches while travelling and settles at 18 px
        moving = self._anim.state() == QVariantAnimation.Running
        bar_h = 24.0 if moving else 18.0
        bar = QRectF(rect.left() + 0.5, rect.center().y() - bar_h / 2, 3, bar_h)
        bpath = QPainterPath()
        bpath.addRoundedRect(bar, 1.5, 1.5)
        p.fillPath(bpath, accent)
        p.end()


class Toast(QWidget):
    """Glass notification card used by ``MainWindow.toast``."""

    def __init__(self, message: str, kind: str = "ok", parent=None):
        super().__init__(parent)
        self._message = str(message)
        self._kind = kind if kind in ("ok", "warn", "error", "info") else "info"
        self._font = _font(9.6, 400)
        self._title_font = _font(9.8, 600)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedWidth(380)
        self._measure()
        self.setFixedHeight(self._height)

    _TITLES = {"ok": "Done", "warn": "Heads up", "error": "Something went wrong",
               "info": "Info"}

    def _measure(self):
        fm = QFontMetrics(self._font)
        bounds = fm.boundingRect(QRect(0, 0, 310, 2000), Qt.TextWordWrap,
                                 self._message)
        self._height = max(66, bounds.height() + 44)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#3FD68A"),
            "warn": pal.get("warn", "#FFB020"),
            "error": pal.get("danger", "#FF5C5C"),
            "info": pal.get("accent", "#FFC61A"),
        }.get(self._kind, pal.get("accent", "#FFC61A"))
        color = QColor(color)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 12.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        p.fillPath(path, QColor(pal.get("card_hi", "#1F2126")))
        p.setPen(QPen(QColor(pal.get("stroke_hi", "#3A3E47")), 1.0))
        p.drawPath(path)

        # tinted icon chip on the left
        chip = QRectF(rect.left() + 14, rect.top() + 14, 30, 30)
        cpath = QPainterPath()
        cpath.addRoundedRect(chip, 9, 9)
        tint = QColor(color)
        tint.setAlpha(30)
        p.fillPath(cpath, tint)
        icons.draw(p, self._kind, chip.adjusted(7, 7, -7, -7), color, 2.2)

        x = chip.right() + 12
        p.setPen(QColor(pal.get("text", "#F3F1EA")))
        p.setFont(self._title_font)
        p.drawText(QRectF(x, rect.top() + 12, rect.width() - x - 14, 18),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   self._TITLES.get(self._kind, "Info"))

        p.setPen(QColor(pal.get("muted", "#A3A199")))
        p.setFont(self._font)
        p.drawText(QRectF(x, rect.top() + 31, rect.width() - x - 14,
                          rect.height() - 40),
                   Qt.TextWordWrap | Qt.AlignTop, self._message)
        p.end()


# --------------------------------------------------------------------------- lines
def h_line() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def pair(label: str, value: str) -> QWidget:
    """A single key/value row used in status panels."""
    box = QHBoxLayout()
    box.setContentsMargins(0, 0, 0, 0)
    l = QLabel(label)
    l.setObjectName("sub")
    v = QLabel(value)
    v.setFont(_font(9, 600))
    v.setStyleSheet("color:%s;" % theme.current().get("text", "#F3F1EA"))
    v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    box.addWidget(l)
    box.addStretch(1)
    box.addWidget(v)
    wrap = QWidget()
    wrap.setLayout(box)
    return wrap