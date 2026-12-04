"""Reusable UI widgets: liquid-glass panels, stat cards, glow buttons, pills.

Everything here is custom-painted so the look is consistent across Windows
versions and does not depend on native style engines.
"""
from __future__ import annotations

import math
import threading
import time

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRectF, QSize, QTimer,
    QVariantAnimation, Qt,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
    QRadialGradient, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from . import theme
from .theme import BASE


# --------------------------------------------------------------------------- helpers
def _font(size: float, weight: int = 400, italic: bool = False,
          mono: bool = False, spacing: float | None = None) -> QFont:
    try:
        from . import fonts
        family = fonts.mono_family() if mono else fonts.display_family()
    except Exception:
        family = "JetBrains Mono" if mono else "Outfit"
    f = QFont(family)
    f.setPointSizeF(size)
    f.setWeight(QFont.Weight(weight))
    f.setItalic(italic)
    if spacing is not None:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def _accent() -> QColor:
    return QColor(theme.current().get("accent", "#8B5CF6"))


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
             mono: bool = False, spacing: float | None = None) -> QFont:
    return _font(size, weight, italic, mono, spacing)


def _accent2() -> QColor:
    return QColor(theme.current().get("accent2", "#E879F9"))


def _text_color() -> QColor:
    return QColor(theme.current().get("text", "#F4F2FF"))


class AuroraBackground(QWidget):
    """Animated liquid-glass backdrop: deep gradient + slow drifting blooms."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self):
        self._t += 0.010
        self.update()

    def showEvent(self, event):
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange:
            if self.isActiveWindow():
                self._timer.start()
            else:
                self._timer.stop()
        super().changeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pal = theme.current()

        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.0, QColor("#05060C"))
        base.setColorAt(0.45, QColor("#0A0818"))
        base.setColorAt(1.0, QColor("#070510"))
        p.fillRect(self.rect(), base)

        blooms = (
            (QColor(pal.get("accent", "#8B5CF6")), 0.0, 0.0, 0.46),
            (QColor(pal.get("accent2", "#E879F9")), 2.3, 1.7, 0.40),
            (QColor(pal.get("cool", "#22D3EE")), 4.1, 3.2, 0.34),
        )
        for idx, (color, phase, speed, scale) in enumerate(blooms):
            t = self._t * (0.55 + idx * 0.17)
            cx = w * (0.50 + 0.40 * math.sin(t + phase))
            cy = h * (0.40 + 0.32 * math.cos(t * 0.8 + phase * 1.3))
            radius = max(w, h) * scale
            grad = QRadialGradient(cx, cy, radius)
            c0 = QColor(color)
            c0.setAlpha(62)
            c1 = QColor(color)
            c1.setAlpha(20)
            c2 = QColor(color)
            c2.setAlpha(0)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.45, c1)
            grad.setColorAt(1.0, c2)
            p.fillRect(self.rect(), grad)

        vignette = QRadialGradient(w / 2.0, h / 2.0, max(w, h) * 0.78)
        vignette.setColorAt(0.0, QColor(0, 0, 0, 0))
        vignette.setColorAt(0.72, QColor(0, 0, 0, 18))
        vignette.setColorAt(1.0, QColor(0, 0, 0, 90))
        p.fillRect(self.rect(), vignette)
        p.end()


# --------------------------------------------------------------------------- panels
class Panel(QFrame):
    """A frosted glass card with a specular top edge and soft drop shadow."""

    def __init__(self, parent=None, row=False):
        super().__init__(parent)
        self._row = row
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
            self._layout.setContentsMargins(14, 11, 14, 11)
            self._layout.setSpacing(7)
        else:
            self._layout.setContentsMargins(20, 17, 20, 17)
            self._layout.setSpacing(9)

    def body(self) -> QVBoxLayout:
        return self._layout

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
        radius = 15.0 if self._row else 21.0
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        # smoky base so text stays readable over the aurora
        base_alpha = 150 if not self._row else 105
        p.fillPath(path, QColor(14, 12, 28, base_alpha))

        # glass fill: brighter at the top-left, fading out
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        top = 26 if not self._row else 18
        fill.setColorAt(0.0, QColor(255, 255, 255, top))
        fill.setColorAt(0.35, QColor(255, 255, 255, 8))
        fill.setColorAt(1.0, QColor(255, 255, 255, 3))
        p.fillPath(path, fill)

        # specular sheen across the top third
        p.save()
        p.setClipPath(path)
        sheen_rect = QRectF(rect.left(), rect.top(), rect.width(), rect.height() * 0.42)
        sheen = QLinearGradient(sheen_rect.topLeft(), sheen_rect.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 24))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(sheen_rect, sheen)

        # soft inner shade at the bottom for depth
        shade_rect = QRectF(rect.left(), rect.top() + rect.height() * 0.55,
                            rect.width(), rect.height() * 0.45)
        shade = QLinearGradient(shade_rect.topLeft(), shade_rect.bottomLeft())
        shade.setColorAt(0.0, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, 52))
        p.fillRect(shade_rect, shade)
        p.restore()

        # rim light
        rim = QPen(QColor(255, 255, 255, int(26 + 36 * self._hover)))
        rim.setWidthF(1.0)
        p.setPen(rim)
        p.drawPath(path)

        # accent bloom around the border on hover
        if self._hover > 0.01:
            acc = _accent()
            acc.setAlpha(int(80 * self._hover))
            pen = QPen(acc)
            pen.setWidthF(1.3)
            p.setPen(pen)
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
        rect = QRectF(self.rect()).adjusted(0.7, 0.7, -0.7, -0.7)
        radius = rect.width() * 0.30
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        pal = theme.current()
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(pal.get("accent", "#22D3EE")))
        grad.setColorAt(1.0, QColor(pal.get("accent2", "#3B82F6")))
        p.fillPath(path, grad)

        # top-left specular sheen
        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 78))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 78), 1.0))
        p.drawPath(path)

        # bolt
        w, h = rect.width(), rect.height()
        bolt = QPainterPath()
        bolt.moveTo(rect.left() + 0.60 * w, rect.top() + 0.10 * h)
        bolt.lineTo(rect.left() + 0.24 * w, rect.top() + 0.56 * h)
        bolt.lineTo(rect.left() + 0.47 * w, rect.top() + 0.56 * h)
        bolt.lineTo(rect.left() + 0.39 * w, rect.top() + 0.90 * h)
        bolt.lineTo(rect.left() + 0.77 * w, rect.top() + 0.42 * h)
        bolt.lineTo(rect.left() + 0.53 * w, rect.top() + 0.42 * h)
        bolt.closeSubpath()
        p.fillPath(bolt, QColor("#071018"))
        p.end()


class InfoTile(Panel):
    """Compact status tile used in the editor header."""

    def __init__(self, title: str, parent=None, accent: str | None = None):
        super().__init__(parent)
        self._accent = QColor(accent or theme.current().get("accent", "#22D3EE"))
        self.body().setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(7)
        dot = QLabel("\u25CF")
        dot.setStyleSheet("color:%s; font-size:8px;" % self._accent.name())
        self._title = QLabel(title.upper())
        self._title.setObjectName("statTitle")
        self._title.setFont(_font(8.2, 700, spacing=1.4))
        head.addWidget(dot)
        head.addWidget(self._title)
        head.addStretch(1)
        self.body().addLayout(head)

        self._value = QLabel("\u2014")
        self._value.setFont(_font(11.6, 700))
        self._value.setWordWrap(True)
        self.body().addWidget(self._value)

        self._sub = QLabel("")
        self._sub.setObjectName("statSub")
        self._sub.setFont(_font(9.2, 500))
        self._sub.setWordWrap(True)
        self.body().addWidget(self._sub)

    def set_value(self, value: str, sub: str = "", tone: str = "normal"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#34D399"),
            "warn": pal.get("warn", "#FBBF24"),
            "danger": pal.get("danger", "#F87171"),
            "muted": pal.get("muted", "#A7A0C6"),
            "accent": pal.get("accent", "#22D3EE"),
        }.get(tone, pal.get("text", "#F4F2FF"))
        self._value.setStyleSheet("color:%s;" % color)
        self._value.setText(value)
        self._sub.setText(sub)


class OptionCard(QPushButton):
    """Checkable, custom-painted option card with a value badge."""

    def __init__(self, title: str, sub: str = "", badge: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(48)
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
        return QSize(145, 48)

    def minimumSizeHint(self):
        return QSize(96, 48)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = QColor(pal.get("accent", "#22D3EE"))
        accent2 = QColor(pal.get("accent2", "#3B82F6"))
        text = QColor(pal.get("text", "#F4F2FF"))
        muted = QColor(pal.get("muted", "#A7A0C6"))
        faint = QColor(pal.get("faint", "#6F688F"))

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = 12.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        checked = self.isChecked()
        enabled = self.isEnabled()
        hover = self._hover if enabled else 0.0

        if not enabled:
            p.fillPath(path, QColor(255, 255, 255, 6))
            border = QColor(255, 255, 255, 12)
        elif checked:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            c0 = QColor(accent)
            c0.setAlpha(96)
            c1 = QColor(accent2)
            c1.setAlpha(36)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(1.0, c1)
            p.fillPath(path, grad)
            p.save()
            p.setClipPath(path)
            sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 36))
            sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
            p.fillRect(rect, sheen)
            p.restore()
            border = QColor(accent)
            border.setAlpha(210)
        else:
            p.fillPath(path, QColor(255, 255, 255, int(9 + 11 * hover)))
            border = QColor(255, 255, 255, int(22 + 22 * hover))

        p.setPen(QPen(border, 1.25 if checked else 1.0))
        p.drawPath(path)

        # value badge
        bsize = 24.0
        brect = QRectF(rect.left() + 8, rect.center().y() - bsize / 2, bsize, bsize)
        bpath = QPainterPath()
        bpath.addEllipse(brect)
        if checked:
            bgrad = QLinearGradient(brect.topLeft(), brect.bottomRight())
            bgrad.setColorAt(0.0, accent)
            bgrad.setColorAt(1.0, accent2)
            p.fillPath(bpath, bgrad)
            badge_text = QColor("#071018")
        else:
            p.fillPath(bpath, QColor(255, 255, 255, 12 if enabled else 5))
            p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
            p.drawPath(bpath)
            badge_text = accent if enabled else faint
        p.setPen(badge_text)
        p.setFont(_font(8.2, 800))
        p.drawText(brect, Qt.AlignCenter, self._badge)

        x = brect.right() + 8
        max_w = max(30.0, rect.right() - x - 15)
        p.setFont(_font(8.8, 700))
        title_color = text if enabled else faint
        fm = QFontMetrics(p.font())
        p.setPen(title_color)
        p.drawText(
            QRectF(x, rect.top() + 5, max_w, 16),
            Qt.AlignLeft | Qt.AlignVCenter,
            fm.elidedText(self._title, Qt.ElideRight, int(max_w)),
        )
        p.setFont(_font(7.5, 500))
        fm = QFontMetrics(p.font())
        p.setPen(muted if enabled else faint)
        p.drawText(
            QRectF(x, rect.top() + 21, max_w, 14),
            Qt.AlignLeft | Qt.AlignVCenter,
            fm.elidedText(self._sub, Qt.ElideRight, int(max_w)),
        )

        if checked:
            cx = rect.right() - 13
            cy = rect.top() + 13
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            p.drawEllipse(QRectF(cx - 5.5, cy - 5.5, 11, 11))
            tick = QPen(QColor("#071018"), 1.7)
            tick.setCapStyle(Qt.RoundCap)
            tick.setJoinStyle(Qt.RoundJoin)
            p.setPen(tick)
            p.drawLine(QPointF(cx - 2.8, cy), QPointF(cx - 0.7, cy + 2.1))
            p.drawLine(QPointF(cx - 0.7, cy + 2.1), QPointF(cx + 3.0, cy - 2.1))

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
        self.setFixedHeight(7)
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
        path.addRoundedRect(rect, 3.5, 3.5)
        p.fillPath(path, QColor(255, 255, 255, 16))
        if not self._busy:
            p.end()
            return

        pal = theme.current()
        accent = QColor(pal.get("accent", "#22D3EE"))
        accent2 = QColor(pal.get("accent2", "#3B82F6"))
        band = max(60.0, rect.width() * 0.30)
        x = -band + (rect.width() + band * 2) * self._phase
        grad = QLinearGradient(x, 0, x + band, 0)
        c0 = QColor(accent)
        c0.setAlpha(0)
        c1 = QColor(accent)
        c1.setAlpha(235)
        c2 = QColor(accent2)
        c2.setAlpha(0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(0.45, c1)
        grad.setColorAt(1.0, c2)

        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(x, rect.top(), band, rect.height()), grad)
        p.restore()
        p.end()


class OperationPanel(Panel):
    """Status line + animated bar + timestamped operation log."""

    def __init__(self, title: str = "OPERATION", parent=None):
        super().__init__(parent)
        head = QHBoxLayout()
        head.setSpacing(8)
        self._title = QLabel(title.upper())
        self._title.setObjectName("eyebrow")
        self._title.setFont(_font(8.2, 700, spacing=1.4))
        self._status = QLabel("Idle")
        self._status.setObjectName("sub")
        self._status.setFont(_font(9.5, 500))
        head.addWidget(self._title)
        head.addStretch(1)
        head.addWidget(self._status)
        self.body().addLayout(head)

        self.bar = PulseBar()
        self.body().addWidget(self.bar)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(240)
        self.log.setMinimumHeight(68)
        self.log.setMaximumHeight(122)
        self.log.setFont(_font(9.0, 500, mono=True))
        self.log.setPlaceholderText("Operation steps appear here.")
        self.body().addWidget(self.log)

    def clear(self):
        self.log.clear()

    def set_status(self, text: str, kind: str = "info"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#34D399"),
            "warn": pal.get("warn", "#FBBF24"),
            "error": pal.get("danger", "#F87171"),
            "accent": pal.get("accent", "#22D3EE"),
            "muted": pal.get("muted", "#A7A0C6"),
        }.get(kind, pal.get("muted", "#A7A0C6"))
        self._status.setStyleSheet("color:%s;" % color)
        self._status.setText(text)

    def set_busy(self, busy: bool):
        self.bar.set_busy(busy)

    def add(self, message: str, kind: str = "info"):
        pal = theme.current()
        color = {
            "ok": pal.get("good", "#34D399"),
            "warn": pal.get("warn", "#FBBF24"),
            "error": pal.get("danger", "#F87171"),
            "step": pal.get("accent", "#22D3EE"),
            "muted": pal.get("muted", "#A7A0C6"),
        }.get(kind, pal.get("muted", "#A7A0C6"))
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.insertText("%s  %s\n" % (time.strftime("%H:%M:%S"), message), fmt)
        self.log.setTextCursor(cursor)
        self.log.ensureCursorVisible()


class SectionTitle(QWidget):
    """Eyebrow accent line + display title + subtitle."""

    def __init__(self, text: str, sub: str = "", parent=None):
        super().__init__(parent)
        self._last_sub_width = -1
        self._sub_timer = QTimer(self)
        self._sub_timer.setSingleShot(True)
        self._sub_timer.timeout.connect(self._fix_sub_height)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 4)
        lay.setSpacing(5)

        bar = QFrame()
        bar.setObjectName("accentBar")
        bar.setFixedSize(34, 4)
        lay.addWidget(bar)

        self._title = QLabel(text)
        self._title.setObjectName("sectionTitle")
        self._title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lay.addWidget(self._title)

        self._sub = QLabel(sub)
        self._sub.setObjectName("sectionSub")
        self._sub.setWordWrap(True)
        self._sub.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self._sub.setVisible(bool(sub))
        lay.addWidget(self._sub)

    def _schedule_sub_height(self):
        width = max(1, self.width() - 4)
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
        self.setFixedHeight(7)
        self.setMinimumWidth(60)

    def setValue(self, value: int):
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 3.5, 3.5)
        p.fillPath(path, QColor(255, 255, 255, 20))

        if self._value > 0:
            w = rect.width() * self._value / 100.0
            fill_rect = QRectF(rect.left(), rect.top(), max(3.0, w), rect.height())
            fpath = QPainterPath()
            fpath.addRoundedRect(fill_rect, 3.5, 3.5)
            grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
            grad.setColorAt(0.0, self._accent)
            end = QColor(theme.current().get("accent2", "#E879F9"))
            grad.setColorAt(1.0, end)
            p.fillPath(fpath, grad)
        p.end()


class StatCard(Panel):
    """A system-stat glass card with title, big value, sub line, optional bar."""

    _TITLE_ACCENTS = {
        "CPU": "#8B5CF6", "GPU": "#22D3EE", "RAM": "#34D399",
        "CPU TEMP": "#FBBF24", "GPU TEMP": "#F59E0B", "STORAGE": "#F472B6",
    }

    def __init__(self, title: str = "", parent=None, accent: str | None = None):
        super().__init__(parent)
        self._accent_color = QColor(accent or self._TITLE_ACCENTS.get(
            title.upper(), theme.current().get("accent", "#8B5CF6")))

        head = QHBoxLayout()
        head.setSpacing(8)
        dot = QLabel("\u25CF")
        dot.setStyleSheet("color:%s; font-size:9px;" % self._accent_color.name())
        self._title = QLabel(title.upper())
        self._title.setObjectName("statTitle")
        tf = _font(8.5, 700, spacing=1.4)
        self._title.setFont(tf)
        head.addWidget(dot)
        head.addWidget(self._title)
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
        "Connected": "#34D399",
        "Ready": "#34D399",
        "Found": "#34D399",
        "Loaded": "#34D399",
        "Running": "#34D399",
        "Verified": "#34D399",
        "Applied": "#34D399",
        "Not Connected": "#9C94BD",
        "Not loaded": "#9C94BD",
        "Stopped": "#9C94BD",
        "Idle": "#9C94BD",
        "Missing": "#F87171",
        "Unreadable": "#F87171",
        "Unauthorized": "#FBBF24",
        "Offline": "#F87171",
        "Unsaved changes": "#FBBF24",
        "Working": "#A78BFA",
        "Info": "#A78BFA",
    }

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(26)
        self.setFont(_font(8.5, 700, spacing=0.4))
        self.set_pill(text)

    def _colors(self):
        text = self.text().strip().lower()
        if text.startswith("not ") or text in (
            "idle", "stopped", "offline", "unavailable", "unknown", "not loaded",
        ):
            return QColor("#9C94BD")
        if any(word in text for word in (
            "unauthorized", "missing", "unreadable", "failed", "error",
            "denied", "invalid",
        )):
            return QColor("#F87171")
        if any(word in text for word in (
            "connected", "ready", "found", "loaded", "running", "verified",
            "applied", "saved", "online", "authorized", "clean", "emptied",
            "flushed", "scanned",
        )):
            return QColor("#34D399")
        if any(word in text for word in (
            "unsaved", "changed", "warning", "restart", "requires", "detected",
            "skipped", "in use", "limited", "partial", "check",
        )):
            return QColor("#FBBF24")
        return QColor(self.STATUS_COLORS.get(self.text(), self.STATUS_COLORS["Info"]))

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text()) + 34, 26)

    def set_pill(self, text: str):
        self.setText(text)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event):
        fg = self._colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        fill = QColor(fg)
        fill.setAlpha(34)
        p.fillPath(path, fill)
        pen_color = QColor(fg)
        pen_color.setAlpha(95)
        p.setPen(QPen(pen_color))
        p.drawPath(path)

        dot_x = rect.left() + 12
        p.setPen(Qt.NoPen)
        p.setBrush(fg)
        p.drawEllipse(QRectF(dot_x, rect.center().y() - 2.5, 5, 5))

        p.setPen(fg)
        p.setFont(self.font())
        text_rect = rect.adjusted(20, 0, -10, 0)
        p.drawText(text_rect, Qt.AlignCenter, self.text())
        p.end()


# --------------------------------------------------------------------------- buttons
class GlowButton(QPushButton):
    """Primary action button: gradient glass face with an animated halo."""

    def __init__(self, text: str = "", parent=None, size: tuple[int, int] | None = None):
        super().__init__(text, parent)
        self._hover = 0.0
        if size:
            self.setFixedSize(*size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(_font(10.5, 800, spacing=0.3))
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(200)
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
        w, h = self.width(), self.height()
        radius = min(18.0, h / 2.0)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        enabled = self.isEnabled()
        if not enabled:
            p.fillPath(path, QColor(70, 60, 100, 90))
            p.setPen(QColor(200, 195, 225, 90))
            p.setFont(self.font())
            p.drawText(self.rect(), Qt.AlignCenter, self.text())
            p.end()
            return

        acc = _accent()
        a2 = _accent2()

        # animated halo
        for i in range(5, 0, -1):
            halo = QColor(acc)
            halo.setAlpha(int(10 + 46 * self._hover) - i * 4)
            glow_rect = rect.adjusted(-i, -i, i, i)
            gp = QPainterPath()
            gp.addRoundedRect(glow_rect, radius + i, radius + i)
            p.fillPath(gp, halo)

        # glass gradient face
        grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        top = QColor(acc)
        if self.isDown():
            top = top.darker(120)
        hi = QColor(acc).lighter(135)
        grad.setColorAt(0.0, top)
        grad.setColorAt(0.52, hi)
        grad.setColorAt(1.0, a2)
        p.fillPath(path, grad)

        # top sheen
        p.save()
        p.setClipPath(path)
        sheen_rect = QRectF(rect.left(), rect.top(), rect.width(), rect.height() * 0.55)
        sheen = QLinearGradient(sheen_rect.topLeft(), sheen_rect.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 80))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(sheen_rect, sheen)
        p.restore()

        # rim
        rim = QPen(QColor(255, 255, 255, int(70 + 60 * self._hover)))
        rim.setWidthF(1.2)
        p.setPen(rim)
        p.drawPath(path)

        # label
        p.setPen(QColor("#0B0714"))
        font = self.font()
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        p.end()


# --------------------------------------------------------------------------- nav
class NavButton(QPushButton):
    """Sidebar navigation with a hand-drawn vector icon (no system glyphs)."""

    def __init__(self, nav_id: str, label: str, parent=None):
        super().__init__(label, parent)
        self.nav_id = nav_id
        self._hover = 0.0
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(34)
        self.setFont(_font(9.4, 600))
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
        return QSize(200, 34)

    @staticmethod
    def _draw_icon(p: QPainter, nav_id: str, r: QRectF, color: QColor):
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        p.save()
        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        if nav_id == "dashboard":
            # four-tile dashboard grid
            for gy in (0.13, 0.54):
                for gx in (0.13, 0.54):
                    p.drawRoundedRect(
                        QRectF(x + gx * w, y + gy * h, 0.33 * w, 0.33 * h),
                        2.4, 2.4,
                    )
        elif nav_id == "clean":
            # trash can with a lid and vertical ribs
            p.drawLine(QPointF(x + 0.18 * w, y + 0.25 * h),
                       QPointF(x + 0.82 * w, y + 0.25 * h))
            p.drawLine(QPointF(x + 0.40 * w, y + 0.16 * h),
                       QPointF(x + 0.60 * w, y + 0.16 * h))
            p.drawLine(QPointF(x + 0.40 * w, y + 0.16 * h),
                       QPointF(x + 0.40 * w, y + 0.25 * h))
            p.drawLine(QPointF(x + 0.60 * w, y + 0.16 * h),
                       QPointF(x + 0.60 * w, y + 0.25 * h))
            p.drawRoundedRect(
                QRectF(x + 0.25 * w, y + 0.25 * h, 0.50 * w, 0.60 * h),
                3.0, 3.0,
            )
            for rx in (0.40, 0.50, 0.60):
                p.drawLine(QPointF(x + rx * w, y + 0.38 * h),
                           QPointF(x + rx * w, y + 0.72 * h))
        elif nav_id == "editor":
            # three sliders
            for ly, knob in ((0.23, 0.66), (0.50, 0.34), (0.77, 0.58)):
                p.drawLine(QPointF(x + 0.06 * w, y + ly * h),
                           QPointF(x + 0.94 * w, y + ly * h))
                p.setBrush(color)
                p.setPen(Qt.NoPen)
                p.drawEllipse(QRectF(x + knob * w - 2.6, y + ly * h - 2.6, 5.2, 5.2))
                p.setBrush(Qt.NoBrush)
                p.setPen(pen)
        elif nav_id == "backups":
            # clock / history
            p.drawEllipse(QRectF(x + 0.12 * w, y + 0.12 * h, 0.76 * w, 0.76 * h))
            p.drawLine(QPointF(x + 0.50 * w, y + 0.50 * h),
                       QPointF(x + 0.50 * w, y + 0.26 * h))
            p.drawLine(QPointF(x + 0.50 * w, y + 0.50 * h),
                       QPointF(x + 0.68 * w, y + 0.62 * h))
            # little arrow at the top-left
            p.drawLine(QPointF(x + 0.16 * w, y + 0.34 * h),
                       QPointF(x + 0.16 * w, y + 0.16 * h))
            p.drawLine(QPointF(x + 0.16 * w, y + 0.16 * h),
                       QPointF(x + 0.34 * w, y + 0.16 * h))
        elif nav_id == "joystick":
            # joystick base, shaft and thumb stick
            p.drawRoundedRect(
                QRectF(x + 0.16 * w, y + 0.58 * h, 0.68 * w, 0.27 * h),
                4.0, 4.0,
            )
            p.drawLine(QPointF(x + 0.50 * w, y + 0.58 * h),
                       QPointF(x + 0.50 * w, y + 0.32 * h))
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(
                QRectF(x + 0.39 * w, y + 0.12 * h, 0.22 * w, 0.22 * h)
            )
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
        elif nav_id == "resolution":
            # monitor with resize arrows
            p.drawRoundedRect(
                QRectF(x + 0.10 * w, y + 0.16 * h, 0.80 * w, 0.58 * h),
                3.0, 3.0,
            )
            p.drawLine(QPointF(x + 0.50 * w, y + 0.74 * h),
                       QPointF(x + 0.50 * w, y + 0.86 * h))
            p.drawLine(QPointF(x + 0.32 * w, y + 0.86 * h),
                       QPointF(x + 0.68 * w, y + 0.86 * h))
            p.drawLine(QPointF(x + 0.30 * w, y + 0.56 * h),
                       QPointF(x + 0.30 * w, y + 0.36 * h))
            p.drawLine(QPointF(x + 0.30 * w, y + 0.56 * h),
                       QPointF(x + 0.50 * w, y + 0.56 * h))
            p.drawLine(QPointF(x + 0.70 * w, y + 0.36 * h),
                       QPointF(x + 0.70 * w, y + 0.56 * h))
            p.drawLine(QPointF(x + 0.70 * w, y + 0.36 * h),
                       QPointF(x + 0.50 * w, y + 0.36 * h))
        elif nav_id == "display_resolution":
            # monitor with a refresh arc over the screen
            p.drawRoundedRect(
                QRectF(x + 0.10 * w, y + 0.24 * h, 0.80 * w, 0.52 * h),
                3.0, 3.0,
            )
            p.drawLine(QPointF(x + 0.50 * w, y + 0.76 * h),
                       QPointF(x + 0.50 * w, y + 0.88 * h))
            p.drawLine(QPointF(x + 0.32 * w, y + 0.88 * h),
                       QPointF(x + 0.68 * w, y + 0.88 * h))
            p.drawArc(
                QRectF(x + 0.54 * w, y + 0.06 * h, 0.30 * w, 0.30 * h),
                30 * 16, 260 * 16,
            )
            p.drawLine(QPointF(x + 0.80 * w, y + 0.08 * h),
                       QPointF(x + 0.86 * w, y + 0.08 * h))
            p.drawLine(QPointF(x + 0.86 * w, y + 0.08 * h),
                       QPointF(x + 0.86 * w, y + 0.15 * h))
        elif nav_id == "optimize":
            # speedometer arc with a needle
            p.drawArc(
                QRectF(x + 0.10 * w, y + 0.20 * h, 0.80 * w, 0.70 * h),
                0, 180 * 16,
            )
            p.drawLine(QPointF(x + 0.50 * w, y + 0.56 * h),
                       QPointF(x + 0.70 * w, y + 0.30 * h))
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(
                QRectF(x + 0.44 * w, y + 0.50 * h, 0.12 * w, 0.12 * h)
            )
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
        elif nav_id == "adb_boost":
            # Android phone with a boost bolt
            p.drawRoundedRect(
                QRectF(x + 0.25 * w, y + 0.10 * h, 0.50 * w, 0.80 * h),
                4.0, 4.0,
            )
            p.drawLine(QPointF(x + 0.42 * w, y + 0.18 * h),
                       QPointF(x + 0.58 * w, y + 0.18 * h))
            bolt = QPainterPath()
            bolt.moveTo(x + 0.55 * w, y + 0.34 * h)
            bolt.lineTo(x + 0.42 * w, y + 0.54 * h)
            bolt.lineTo(x + 0.53 * w, y + 0.54 * h)
            bolt.lineTo(x + 0.44 * w, y + 0.72 * h)
            bolt.lineTo(x + 0.62 * w, y + 0.48 * h)
            bolt.lineTo(x + 0.51 * w, y + 0.48 * h)
            bolt.closeSubpath()
            p.drawPath(bolt)
        elif nav_id == "launcher":
            # monitor with a play glyph
            p.drawRoundedRect(
                QRectF(x + 0.12 * w, y + 0.14 * h, 0.76 * w, 0.58 * h),
                3.0, 3.0,
            )
            p.drawLine(QPointF(x + 0.50 * w, y + 0.72 * h),
                       QPointF(x + 0.50 * w, y + 0.84 * h))
            p.drawLine(QPointF(x + 0.32 * w, y + 0.84 * h),
                       QPointF(x + 0.68 * w, y + 0.84 * h))
            play = QPainterPath()
            play.moveTo(x + 0.42 * w, y + 0.30 * h)
            play.lineTo(x + 0.42 * w, y + 0.56 * h)
            play.lineTo(x + 0.64 * w, y + 0.43 * h)
            play.closeSubpath()
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawPath(play)
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
        elif nav_id == "jump_prone":
            # up arrow above a flat prone line
            p.drawLine(QPointF(x + 0.30 * w, y + 0.34 * h),
                       QPointF(x + 0.50 * w, y + 0.14 * h))
            p.drawLine(QPointF(x + 0.50 * w, y + 0.14 * h),
                       QPointF(x + 0.70 * w, y + 0.34 * h))
            p.drawLine(QPointF(x + 0.50 * w, y + 0.14 * h),
                       QPointF(x + 0.50 * w, y + 0.52 * h))
            p.drawLine(QPointF(x + 0.14 * w, y + 0.76 * h),
                       QPointF(x + 0.86 * w, y + 0.76 * h))
            p.drawEllipse(
                QRectF(x + 0.30 * w, y + 0.70 * h, 0.40 * w, 0.12 * h)
            )
        elif nav_id == "macro":
            # pulse waveform with a small record dot
            wave = QPainterPath()
            wave.moveTo(x + 0.06 * w, y + 0.52 * h)
            wave.lineTo(x + 0.24 * w, y + 0.52 * h)
            wave.lineTo(x + 0.34 * w, y + 0.22 * h)
            wave.lineTo(x + 0.48 * w, y + 0.78 * h)
            wave.lineTo(x + 0.62 * w, y + 0.36 * h)
            wave.lineTo(x + 0.72 * w, y + 0.52 * h)
            wave.lineTo(x + 0.94 * w, y + 0.52 * h)
            p.drawPath(wave)
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QRectF(x + 0.72 * w, y + 0.48 * h, 3.2, 3.2))
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
        elif nav_id == "ram_cleaner":
            # memory chip with pins and a small sparkle
            p.drawRoundedRect(
                QRectF(x + 0.22 * w, y + 0.22 * h, 0.56 * w, 0.56 * h),
                2.6, 2.6,
            )
            p.drawRect(QRectF(x + 0.36 * w, y + 0.36 * h, 0.28 * w, 0.28 * h))
            for i in range(3):
                off = 0.30 + i * 0.20
                p.drawLine(QPointF(x + off * w, y + 0.10 * h),
                           QPointF(x + off * w, y + 0.22 * h))
                p.drawLine(QPointF(x + off * w, y + 0.78 * h),
                           QPointF(x + off * w, y + 0.90 * h))
                p.drawLine(QPointF(x + 0.10 * w, y + off * h),
                           QPointF(x + 0.22 * w, y + off * h))
                p.drawLine(QPointF(x + 0.78 * w, y + off * h),
                           QPointF(x + 0.90 * w, y + off * h))
        elif nav_id == "mouse_dpi":
            # mouse body with a scroll wheel
            body = QPainterPath()
            body.moveTo(x + 0.34 * w, y + 0.10 * h)
            body.cubicTo(x + 0.16 * w, y + 0.10 * h, x + 0.16 * w, y + 0.32 * h,
                         x + 0.18 * w, y + 0.48 * h)
            body.lineTo(x + 0.22 * w, y + 0.78 * h)
            body.cubicTo(x + 0.24 * w, y + 0.90 * h, x + 0.76 * w, y + 0.90 * h,
                         x + 0.78 * w, y + 0.78 * h)
            body.lineTo(x + 0.82 * w, y + 0.48 * h)
            body.cubicTo(x + 0.84 * w, y + 0.32 * h, x + 0.84 * w, y + 0.10 * h,
                         x + 0.66 * w, y + 0.10 * h)
            body.closeSubpath()
            p.drawPath(body)
            p.drawLine(QPointF(x + 0.50 * w, y + 0.10 * h),
                       QPointF(x + 0.50 * w, y + 0.34 * h))
            p.drawLine(QPointF(x + 0.50 * w, y + 0.24 * h),
                       QPointF(x + 0.50 * w, y + 0.38 * h))
        elif nav_id == "optimize":
            # three tuning sliders
            for row, knob in ((0.28, 0.62), (0.50, 0.38), (0.72, 0.54)):
                p.drawLine(QPointF(x + 0.16 * w, y + row * h),
                           QPointF(x + 0.84 * w, y + row * h))
                p.drawEllipse(QRectF(
                    x + (knob - 0.07) * w, y + (row - 0.07) * h,
                    0.14 * w, 0.14 * h,
                ))
        elif nav_id == "settings":
            p.drawEllipse(QRectF(x + 0.28 * w, y + 0.28 * h, 0.44 * w, 0.44 * h))
            for i in range(8):
                angle = math.radians(i * 45)
                p.drawLine(
                    QPointF(x + (0.5 + 0.34 * math.cos(angle)) * w,
                            y + (0.5 + 0.34 * math.sin(angle)) * h),
                    QPointF(x + (0.5 + 0.46 * math.cos(angle)) * w,
                            y + (0.5 + 0.46 * math.sin(angle)) * h))
        else:
            p.drawEllipse(QRectF(x + 0.22 * w, y + 0.22 * h, 0.56 * w, 0.56 * h))
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        accent = QColor(pal.get("accent", "#8B5CF6"))
        accent2 = QColor(pal.get("accent2", "#E879F9"))
        text = QColor(pal.get("text", "#F4F2FF"))
        muted = QColor(pal.get("muted", "#A7A0C6"))
        hi = QColor(pal.get("accent_hi", "#B9A2FF"))

        rect = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        radius = 12.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        checked = self.isChecked()
        hover = self._hover

        if checked:
            fill = QLinearGradient(rect.topLeft(), rect.topRight())
            c0 = QColor(accent)
            c0.setAlpha(82)
            c1 = QColor(accent)
            c1.setAlpha(20)
            fill.setColorAt(0.0, c0)
            fill.setColorAt(1.0, c1)
            p.fillPath(path, fill)
            border = QColor(accent)
            border.setAlpha(120)
        else:
            if hover > 0.01:
                c = QColor(255, 255, 255)
                c.setAlpha(int(14 * hover))
                p.fillPath(path, c)
            border = QColor(255, 255, 255, int(8 + 10 * hover))

        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        if checked:
            bar = QRectF(rect.left() + 1.5, rect.center().y() - 9, 3, 18)
            bpath = QPainterPath()
            bpath.addRoundedRect(bar, 1.5, 1.5)
            grad = QLinearGradient(bar.topLeft(), bar.bottomLeft())
            grad.setColorAt(0.0, accent)
            grad.setColorAt(1.0, accent2)
            p.fillPath(bpath, grad)

        icon_color = hi if checked else muted
        if hover > 0.01 and not checked:
            icon_color = muted.lighter(120)
        self._draw_icon(p, self.nav_id, QRectF(16, (self.height() - 18) / 2.0, 18, 18),
                        icon_color)

        label_color = text if checked else muted
        if hover > 0.01 and not checked:
            label_color = text
        p.setPen(label_color)
        font = self.font()
        if checked:
            font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(QRectF(46, 0, self.width() - 54, self.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.text())
        p.end()


class WindowButton(QPushButton):
    """Compact liquid-glass window control: minimize, maximize/restore, close.

    Custom painted so the glyphs match the sidebar glass instead of relying on
    system title-bar art.  ``kind`` switches the maximize button to a restore
    glyph when the window is maximized.
    """

    _SIZE = 24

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
        text = QColor(pal.get("text", "#F4F2FF"))
        muted = QColor(pal.get("muted", "#A7A0C6"))
        danger = QColor(pal.get("danger", "#F87171"))

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = rect.height() * 0.32
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        hover = self._hover
        close = self._kind == "close"
        if close and hover > 0.01:
            fill = QColor(danger)
            fill.setAlpha(int(38 + 96 * hover))
            p.fillPath(path, fill)
            border = QColor(danger)
            border.setAlpha(int(120 + 110 * hover))
        else:
            fill = QColor(255, 255, 255)
            fill.setAlpha(int(8 + 16 * hover))
            p.fillPath(path, fill)
            border = QColor(255, 255, 255, int(16 + 34 * hover))
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, int(22 + 22 * hover)))
        sheen.setColorAt(0.62, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        p.restore()

        if close:
            glyph = QColor("#FFFFFF") if hover > 0.01 else muted
        else:
            glyph = text if hover > 0.01 else muted
        pen = QPen(glyph, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        cx = rect.center().x()
        cy = rect.center().y()
        s = 3.6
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
    v.setStyleSheet("color:%s;" % theme.current().get("text", "#F4F2FF"))
    v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    box.addWidget(l)
    box.addStretch(1)
    box.addWidget(v)
    wrap = QWidget()
    wrap.setLayout(box)
    return wrap