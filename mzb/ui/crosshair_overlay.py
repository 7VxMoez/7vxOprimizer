"""Click-through crosshair window and the painter shared with its previews."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..engine import crosshair as ch
from . import win_overlay


def _shape_path(config: ch.CrosshairConfig, cx: float, cy: float) -> QPainterPath:
    """Every stroked part of the crosshair (lines, rings, outlines)."""
    s = float(config.size)
    g = float(config.gap)
    path = QPainterPath()

    def line(x1, y1, x2, y2):
        path.moveTo(cx + x1, cy + y1)
        path.lineTo(cx + x2, cy + y2)

    shape = config.shape
    if shape in ("cross", "cross_dot", "t_shape", "circle_cross", "sniper"):
        length = s if shape != "circle_cross" else s + g
        start = g
        line(-start - length, 0, -start, 0)
        line(start, 0, start + length, 0)
        line(0, start, 0, start + length)
        if shape != "t_shape":
            line(0, -start - length, 0, -start)
        if shape == "circle_cross":
            path.addEllipse(QPointF(cx, cy), s, s)
        if shape == "sniper":
            radius = max(4.0, (s + g) * 0.55)
            path.addEllipse(QPointF(cx, cy), radius, radius)
    elif shape in ("circle", "circle_dot"):
        path.addEllipse(QPointF(cx, cy), s, s)
    elif shape == "plus_ring":
        path.addEllipse(QPointF(cx, cy), s, s)
        tick = max(3.0, g)
        line(-s - tick, 0, -s + 1, 0)
        line(s - 1, 0, s + tick, 0)
        line(0, -s - tick, 0, -s + 1)
        line(0, s - 1, 0, s + tick)
    elif shape == "x_cross":
        d = 1.0 / math.sqrt(2.0)
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            line(sx * g * d, sy * g * d, sx * (g + s) * d, sy * (g + s) * d)
    elif shape == "chevron":
        path.moveTo(cx - s, cy + g + s * 0.75)
        path.lineTo(cx, cy + g)
        path.lineTo(cx + s, cy + g + s * 0.75)
    elif shape in ("square", "square_dot"):
        path.addRect(QRectF(cx - s, cy - s, 2 * s, 2 * s))
    elif shape == "triangle":
        h = s * math.sqrt(3.0) / 2.0
        path.moveTo(cx, cy - s)
        path.lineTo(cx + h, cy + s / 2.0)
        path.lineTo(cx - h, cy + s / 2.0)
        path.closeSubpath()
    elif shape == "diamond":
        path.moveTo(cx, cy - s)
        path.lineTo(cx + s, cy)
        path.lineTo(cx, cy + s)
        path.lineTo(cx - s, cy)
        path.closeSubpath()
    elif shape == "brackets":
        arm = max(3.0, s - g)
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            path.moveTo(cx + sx * (s - arm), cy + sy * s)
            path.lineTo(cx + sx * s, cy + sy * s)
            path.lineTo(cx + sx * s, cy + sy * (s - arm))
    return path


def _dot_radius(config: ch.CrosshairConfig) -> float:
    if config.shape == "dot":
        return max(1.0, config.size / 2.0)
    if config.dot or config.shape in ("cross_dot", "circle_dot", "square_dot"):
        return max(0.5, config.dot_size / 2.0)
    return 0.0


def paint_crosshair(painter: QPainter, config: ch.CrosshairConfig,
                    cx: float, cy: float, scale: float = 1.0) -> None:
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    if scale != 1.0:
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        cx = cy = 0.0
    color = QColor(config.color)
    outline = QColor(config.outline_color)
    path = _shape_path(config, cx, cy)
    width = float(config.thickness)
    if not path.isEmpty():
        if config.outline:
            pen = QPen(outline, width + 2.0 * config.outline_width)
            pen.setCapStyle(Qt.SquareCap)
            pen.setJoinStyle(Qt.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        pen = QPen(color, width)
        pen.setCapStyle(Qt.FlatCap)
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
    radius = _dot_radius(config)
    if radius > 0:
        painter.setPen(Qt.NoPen)
        if config.outline:
            painter.setBrush(outline)
            r = radius + config.outline_width
            painter.drawEllipse(QPointF(cx, cy), r, r)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
    painter.restore()


class CrosshairPreview(QWidget):
    """A small swatch that draws a crosshair on a game-like background."""

    def __init__(self, config: ch.CrosshairConfig | None = None, size: int = 120,
                 parent=None):
        super().__init__(parent)
        self.config = config or ch.CrosshairConfig()
        self.setMinimumSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_config(self, config: ch.CrosshairConfig) -> None:
        self.config = config
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.setBrush(QColor("#17181B"))
        painter.drawRoundedRect(rect, 10, 10)
        # A faint horizon so dark and bright colours can both be judged.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(64, 72, 60, 90))
        painter.drawRoundedRect(
            QRectF(rect.left(), rect.center().y() + 6, rect.width(),
                   rect.height() / 2 - 6), 10, 10,
        )
        extent = max(1, self.config.extent())
        scale = min(1.6, max(0.35, (min(rect.width(), rect.height()) / 2 - 8) / extent))
        painter.setOpacity(max(0.1, self.config.opacity / 100.0))
        paint_crosshair(painter, self.config, rect.center().x(), rect.center().y(), scale)
        painter.end()


class CrosshairOverlay(QWidget):
    """Always-on-top, click-through crosshair centred on a screen or GameLoop."""

    def __init__(self, config: ch.CrosshairConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setObjectName("crosshairOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlags(
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
            | Qt.NoDropShadowWindowHint
        )
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._follow)
        self._ticks = 0
        self.target_text = "Screen centre"

    # ------------------------------------------------------------ placement
    def _screen(self):
        name = self.config.monitor
        for screen in QGuiApplication.screens():
            if name and screen.name() == name:
                return screen
        return QGuiApplication.primaryScreen()

    def _target_center(self):
        if self.config.follow_gameloop or self.config.only_gameloop:
            rect = win_overlay.gameloop_client_rect()
            if rect is not None:
                x, y, w, h = rect
                self.target_text = "GameLoop window"
                return win_overlay.physical_to_logical(x + w // 2, y + h // 2), True
            if self.config.only_gameloop:
                return None, False
        screen = self._screen()
        if screen is None:
            return None, False
        self.target_text = "Screen centre (%s)" % screen.name().replace("\\\\.\\", "")
        return screen.geometry().center(), False

    def _follow(self):
        center, _is_game = self._target_center()
        if center is None:
            if self.isVisible():
                self.hide()
            return
        extent = self.config.extent()
        side = extent * 2 + 1
        if self.width() != side:
            self.setFixedSize(side, side)
        x = center.x() + self.config.offset_x - extent
        y = center.y() + self.config.offset_y - extent
        if self.x() != x or self.y() != y:
            self.move(x, y)
        if not self.isVisible():
            self.show()
            win_overlay.exclude_from_capture(self, self.config.hide_from_capture)
        self._ticks += 1
        if self._ticks % 4 == 0:
            win_overlay.set_topmost(self)

    # ------------------------------------------------------------ public
    def apply_config(self, config: ch.CrosshairConfig) -> None:
        self.config = config
        self.setWindowOpacity(max(0.1, min(1.0, config.opacity / 100.0)))
        if self.isVisible():
            win_overlay.exclude_from_capture(self, config.hide_from_capture)
            self._follow()
        self.update()

    def show_overlay(self) -> None:
        self.apply_config(self.config)
        self._follow()
        self._timer.start()

    def hide_overlay(self) -> None:
        self._timer.stop()
        self.hide()

    def active(self) -> bool:
        return self._timer.isActive()

    def paintEvent(self, _event):
        painter = QPainter(self)
        extent = self.config.extent()
        # Odd line widths sit on pixel centres, even widths on pixel edges,
        # so straight lines stay perfectly sharp.
        centre = extent + (0.5 if self.config.thickness % 2 else 0.0)
        paint_crosshair(painter, self.config, centre, centre)
        painter.end()
