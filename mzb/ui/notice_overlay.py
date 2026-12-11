"""Tiny in-game notices: "Replay saved" flashes and the REC indicator.

Both are click-through, topmost and hidden from screen capture, so they show
on the monitor without ending up in the recorded video.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import win_overlay

_FLAGS = (
    Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    | Qt.NoDropShadowWindowHint
)


def _font(size: float, weight: int = 800) -> QFont:
    font = QFont("Segoe UI")
    font.setPointSizeF(size)
    font.setWeight(QFont.Weight(weight))
    return font


class ScreenNotice(QWidget):
    """A short pill message at the top centre of a screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlags(_FLAGS)
        self._text = ""
        self._kind = "ok"
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def flash(self, text: str, kind: str = "ok", screen=None, ms: int = 2600):
        self._text = text
        self._kind = kind
        metrics = QFontMetrics(_font(11.0))
        width = metrics.horizontalAdvance(text) + 64
        height = 44
        screen = screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.geometry()
        self.setFixedSize(width, height)
        self.move(geo.center().x() - width // 2, geo.top() + 36)
        self.show()
        win_overlay.exclude_from_capture(self, True)
        win_overlay.set_topmost(self)
        self.update()
        self._hide_timer.start(ms)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        accent = {
            "ok": QColor("#FFC61A"), "error": QColor("#FF4D4D"),
            "rec": QColor("#FF3B3B"), "muted": QColor("#8E8C85"),
        }.get(self._kind, QColor("#FFC61A"))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 150), 1.2))
        painter.setBrush(QColor(12, 12, 14, 228))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QRectF(rect.left() + 18, rect.center().y() - 5, 10, 10))
        painter.setPen(QColor("#F3F1EA"))
        painter.setFont(_font(11.0))
        painter.drawText(rect.adjusted(38, 0, -16, 0), Qt.AlignVCenter | Qt.AlignLeft, self._text)
        painter.end()


class RecIndicator(QWidget):
    """A small "REC 00:42" badge in the top-right corner while recording."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlags(_FLAGS)
        self.setFixedSize(132, 34)
        self._text = "REC 00:00"
        self._blink = True
        self._replay = False

    def place(self, screen=None):
        screen = screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.geometry()
        self.move(geo.right() - self.width() - 24, geo.top() + 24)

    def set_state(self, text: str, replay: bool = False):
        self._text = text
        self._replay = replay
        self._blink = not self._blink
        if not self.isVisible():
            self.show()
            win_overlay.exclude_from_capture(self, True)
        win_overlay.set_topmost(self)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(QColor(10, 10, 12, 210))
        painter.drawRoundedRect(rect, 9, 9)
        dot = QColor("#FF3B3B") if not self._replay else QColor("#FFC61A")
        if not self._blink and not self._replay:
            dot.setAlpha(90)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(QRectF(rect.left() + 11, rect.center().y() - 5, 10, 10))
        painter.setPen(QColor("#F3F1EA"))
        painter.setFont(_font(9.5))
        painter.drawText(rect.adjusted(28, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self._text)
        painter.end()
