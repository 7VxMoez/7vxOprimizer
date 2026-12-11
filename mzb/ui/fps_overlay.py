"""Painted FPS overlay styles (OSD card, top bar, big number, graph, ...).

Same data as the tile monitor (DWM frame timing + Windows counters), drawn
with QPainter so every style scales cleanly with the Size setting.
"""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter,
    QPainterPath, QPen,
)
from PySide6.QtWidgets import QWidget

from ..engine import performance_monitor as pm
from . import win_overlay

GRAPH_POINTS = 90


def _font(size: float, weight: int = 700, family: str = "Segoe UI") -> QFont:
    font = QFont(family)
    font.setPointSizeF(max(4.0, size))
    font.setWeight(QFont.Weight(weight))
    return font


def tier_color(fps: float | None) -> QColor:
    if fps is None:
        return QColor("#8E8C85")
    if fps >= 60:
        return QColor("#3FD68A")
    if fps >= 30:
        return QColor("#FFC61A")
    return QColor("#FF5C5C")


def _num(value, fmt="%.0f", none="--"):
    return none if value is None else fmt % value


DEMO_SNAPSHOT = pm.Snapshot(
    fps=88.0, fps_low_1=29.0, fps_low_01=24.0, frame_time_ms=11.4,
    cpu_usage=15.0, gpu_usage=26.0, ram_usage=58.0, time_text="21:04:33",
)
DEMO_HISTORY = [
    88 + 9 * ((i * 7) % 11 - 5) / 5.0 - (30 if i in (41, 42, 66) else 0)
    for i in range(GRAPH_POINTS)
]


class _DemoCollector:
    """Stand-in used by gallery previews: no Windows counters are opened."""

    def snapshot(self):
        return DEMO_SNAPSHOT

    def reset_fps(self):
        pass

    def set_refresh_timing(self, _ms):
        pass

    def close(self):
        pass


def render_preview(style: str, color: str = "amber", width: int = 190,
                   height: int = 120):
    """A pixmap of one overlay style over a dark game-like backdrop."""
    from PySide6.QtGui import QPixmap

    config = pm.MonitorConfig(style=style, color=color, scale=100, show_graph=True)
    widget = PaintedMonitor(config, demo=True)
    widget._resize()
    canvas = QPixmap(width, height)
    canvas.fill(QColor("#16181C"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing, True)
    gradient = QLinearGradient(0, 0, 0, height)
    gradient.setColorAt(0.0, QColor("#2A3140"))
    gradient.setColorAt(1.0, QColor("#3A3A2A"))
    painter.fillRect(canvas.rect(), gradient)
    shot = widget.grab()
    scale = min(1.0, (width - 12) / max(1, shot.width()), (height - 12) / max(1, shot.height()))
    w, h = int(shot.width() * scale), int(shot.height() * scale)
    painter.drawPixmap((width - w) // 2, (height - h) // 2, w, h, shot)
    painter.end()
    widget.deleteLater()
    return canvas


class PaintedMonitor(QWidget):
    """Every non-tile overlay style, drawn on a translucent click-through card."""

    geometry_changed = Signal(int, int)

    def __init__(self, config: pm.MonitorConfig, parent=None, demo: bool = False):
        super().__init__(parent)
        self.config = config
        self.demo = demo
        self.collector = _DemoCollector() if demo else pm.MetricsCollector(
            config.refresh_timing_ms
        )
        self.snapshot = pm.Snapshot()
        self.history: deque[float] = deque(maxlen=GRAPH_POINTS)
        self.resolution = ""
        if demo:
            self.snapshot = DEMO_SNAPSHOT
            self.history.extend(DEMO_HISTORY)
            self.resolution = "2560x1440"
        self.benchmark: pm.Benchmark | None = None
        self.result_until = 0
        self._ticks = 0
        self._drag_origin: QPoint | None = None
        self._drag_start: QPoint | None = None
        self.setObjectName("paintedMonitor")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._apply_window_flags()
        self._resize()

    # ------------------------------------------------------------ window
    def _apply_window_flags(self):
        visible = self.isVisible()
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                 | Qt.NoDropShadowWindowHint)
        if self.config.lock_position or self.config.position != "custom":
            flags |= Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)
        if visible:
            self.show()

    def _apply_theme(self):
        self.update()

    @property
    def k(self) -> float:
        return max(0.5, min(2.5, self.config.scale / 100.0))

    def _size_for_style(self) -> tuple[int, int]:
        k = self.k
        style = self.config.style
        if self.benchmark is not None and self.benchmark.running:
            pass
        sizes = {
            "osd": (176, 150 if self.config.show_graph else 112),
            "bar": (560, 34),
            "minimal": (128, 70),
            "graph": (250, 120),
            "pill": (150, 40),
            "neon": (150, 150),
            "text": (170, 128),
            "hud": (236, 150),
            "corner": (64, 34),
        }
        width, height = sizes.get(style, (176, 150))
        if self._showing_result():
            width, height = max(width, 236), max(height, 168)
        elif self.benchmark is not None and self.benchmark.running and style in ("corner", "pill", "minimal"):
            height += 22
        return int(width * k), int(height * k)

    def _resize(self):
        width, height = self._size_for_style()
        if self.width() != width or self.height() != height:
            self.setFixedSize(width, height)
            self._place()

    def _screen(self):
        for screen in QGuiApplication.screens():
            if self.config.monitor and screen.name() == self.config.monitor:
                return screen
        if self.config.position == "custom":
            screen = QGuiApplication.screenAt(QPoint(self.config.x, self.config.y))
            if screen is not None:
                return screen
        return QGuiApplication.primaryScreen()

    def _place(self):
        screen = self._screen()
        if screen is None:
            return
        area = screen.geometry()
        margin = int(14 * self.k)
        position = self.config.position
        if position == "custom":
            x = max(area.left(), min(int(self.config.x), area.right() - self.width()))
            y = max(area.top(), min(int(self.config.y), area.bottom() - self.height()))
            self.move(x, y)
            return
        horizontal, vertical = {
            "top_left": ("left", "top"), "top_center": ("center", "top"),
            "top_right": ("right", "top"), "middle_left": ("left", "middle"),
            "middle_right": ("right", "middle"), "bottom_left": ("left", "bottom"),
            "bottom_center": ("center", "bottom"), "bottom_right": ("right", "bottom"),
        }.get(position, ("right", "top"))
        x = {
            "left": area.left() + margin,
            "center": area.center().x() - self.width() // 2,
            "right": area.right() - self.width() - margin + 1,
        }[horizontal]
        y = {
            "top": area.top() + margin,
            "middle": area.center().y() - self.height() // 2,
            "bottom": area.bottom() - self.height() - margin + 1,
        }[vertical]
        self.move(x, y)

    # ------------------------------------------------------------ public API
    def apply_config(self, config: pm.MonitorConfig):
        self.config = config
        self.collector.set_refresh_timing(config.refresh_timing_ms)
        self._timer.setInterval(max(120, int(config.refresh_ms)))
        self._apply_window_flags()
        self.setWindowOpacity(max(0.30, min(1.0, config.opacity / 100.0)))
        self._resize()
        self._place()
        if self.isVisible():
            win_overlay.exclude_from_capture(self, self._hide_from_capture())
        self.update()

    def _hide_from_capture(self) -> bool:
        """Where FPS comes from screen-update counting, the overlay must stay
        out of the capture or its own redraws would be counted as frames."""
        if self.config.hide_from_capture:
            return True
        from ..engine import frame_counter
        return not frame_counter.dwm_counts()

    def show_overlay(self):
        self.apply_config(self.config)
        self.show()
        self.raise_()
        win_overlay.exclude_from_capture(self, self._hide_from_capture())
        self._timer.start(max(120, int(self.config.refresh_ms)))
        self._tick()

    def hide_overlay(self):
        self._timer.stop()
        self.hide()

    def toggle(self):
        if self.isVisible():
            self.hide_overlay()
        else:
            self.show_overlay()
        return self.isVisible()

    def stop(self):
        self._timer.stop()
        if self.benchmark is not None:
            self.benchmark.cancel()
        self.collector.close()
        self.hide()

    def start_benchmark(self, benchmark: pm.Benchmark):
        self.benchmark = benchmark
        self.result_until = 0
        self.collector.reset_fps()
        self.history.clear()
        if not self.isVisible():
            self.show_overlay()
        self._resize()
        self.update()

    def show_result(self, seconds: int = 12):
        self._ticks_result = int(seconds * 1000 / max(120, self.config.refresh_ms))
        self.result_until = self._ticks + self._ticks_result
        self._resize()
        self.update()

    def _showing_result(self) -> bool:
        return (self.benchmark is not None and self.benchmark.result is not None
                and not self.benchmark.running and self._ticks < self.result_until)

    # ------------------------------------------------------------ data
    def _tick(self):
        self._ticks += 1
        try:
            self.snapshot = self.collector.snapshot()
        except Exception:
            self.snapshot = pm.Snapshot()
        if self.snapshot.fps is not None:
            self.history.append(float(self.snapshot.fps))
        if self.benchmark is not None:
            self.benchmark.add_snapshot(self.snapshot)
        if self._ticks % 4 == 1:
            _name, rect = win_overlay.foreground_client()
            self.resolution = "%dx%d" % (rect[2], rect[3]) if rect else ""
            win_overlay.set_topmost(self)
        self._resize()
        self.update()

    def _accent(self) -> QColor:
        value = pm.OVERLAY_COLORS.get(self.config.color, "#FFC61A")
        if not value:
            return tier_color(self.snapshot.fps)
        return QColor(value)

    def _fps_color(self) -> QColor:
        if self.config.color == "tier":
            return tier_color(self.snapshot.fps)
        return QColor("#FFFFFF")

    # ------------------------------------------------------------ drag
    def mousePressEvent(self, event):
        if self.config.position == "custom" and not self.config.lock_position \
                and event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._drag_start = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and self._drag_start is not None:
            self.move(self._drag_start + event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_origin is not None:
            self._drag_origin = None
            self.config.x, self.config.y = int(self.x()), int(self.y())
            self.geometry_changed.emit(self.config.x, self.config.y)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event):
        self._timer.stop()
        self.collector.close()
        super().closeEvent(event)

    # ------------------------------------------------------------ painting
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        if self._showing_result():
            self._paint_result(painter)
        else:
            getattr(self, "_paint_" + self.config.style, self._paint_osd)(painter)
            if self.benchmark is not None and self.benchmark.running:
                self._paint_countdown(painter)
        painter.end()

    def _card(self, painter, rect: QRectF, radius: float, alpha: int = 240):
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1))
        painter.setBrush(QColor(9, 9, 10, alpha))
        painter.drawRoundedRect(rect, radius, radius)

    def _graph(self, painter, rect: QRectF, color: QColor, fill: bool = True):
        values = list(self.history)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))
        if len(values) < 2:
            return
        top = max(max(values) * 1.15, 30.0)
        step = rect.width() / (GRAPH_POINTS - 1)
        start = GRAPH_POINTS - len(values)
        path = QPainterPath()
        for index, value in enumerate(values):
            x = rect.left() + (start + index) * step
            y = rect.bottom() - (value / top) * rect.height()
            if index == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        if fill:
            area = QPainterPath(path)
            area.lineTo(rect.right(), rect.bottom())
            area.lineTo(rect.left() + start * step, rect.bottom())
            area.closeSubpath()
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            top_color = QColor(color)
            top_color.setAlpha(90)
            bottom = QColor(color)
            bottom.setAlpha(0)
            gradient.setColorAt(0.0, top_color)
            gradient.setColorAt(1.0, bottom)
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            painter.drawPath(area)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color, max(1.2, 1.6 * self.k)))
        painter.drawPath(path)

    def _text(self, painter, rect: QRectF, text: str, size: float, color,
              weight: int = 700, align=Qt.AlignLeft | Qt.AlignVCenter,
              family: str = "Segoe UI"):
        painter.setFont(_font(size * self.k, weight, family))
        painter.setPen(QColor(color))
        painter.drawText(rect, align, text)

    def _rows(self) -> list[tuple[str, str]]:
        s = self.snapshot
        rows = [
            ("1% LOW", _num(s.fps_low_1)),
            ("FRAME", _num(s.frame_time_ms, "%.1f ms")),
            ("CPU", _num(s.cpu_usage, "%.0f%%")),
            ("GPU", _num(s.gpu_usage, "%.0f%%")),
        ]
        if self.resolution:
            rows.append(("RES", self.resolution))
        return rows

    def _paint_osd(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 10 * k)
        accent = self._accent()
        pad = 11 * k
        fps = self.snapshot.fps
        self._text(painter, QRectF(pad, 6 * k, rect.width() * 0.62, 34 * k),
                   _num(fps), 21, self._fps_color(), 800, family="Bahnschrift")
        self._text(painter, QRectF(rect.width() * 0.55, 10 * k, rect.width() * 0.4, 26 * k),
                   "FPS", 9, accent, 800, Qt.AlignRight | Qt.AlignVCenter)
        y = 42 * k
        for label, value in self._rows():
            self._text(painter, QRectF(pad, y, 70 * k, 13 * k), label, 6.6,
                       QColor(255, 255, 255, 150), 700)
            self._text(painter, QRectF(pad, y, rect.width() - 2 * pad, 13 * k), value,
                       7.4, "#F3F1EA", 800, Qt.AlignRight | Qt.AlignVCenter)
            y += 13.5 * k
        if self.config.show_graph:
            self._graph(painter, QRectF(pad, rect.height() - 34 * k,
                                        rect.width() - 2 * pad, 26 * k), accent)

    def _paint_bar(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, rect.height() / 2)
        s = self.snapshot
        accent = self._accent()
        parts = [
            ("FPS", _num(s.fps)), ("1% LOW", _num(s.fps_low_1)),
            ("FRAME", _num(s.frame_time_ms, "%.1f ms")),
            ("CPU", _num(s.cpu_usage, "%.0f%%")), ("GPU", _num(s.gpu_usage, "%.0f%%")),
            ("RAM", _num(s.ram_usage, "%.0f%%")),
        ]
        x = 16 * k
        width = (rect.width() - 32 * k) / len(parts)
        for index, (label, value) in enumerate(parts):
            cell = QRectF(x + index * width, 0, width, rect.height())
            painter.setFont(_font(6.6 * k, 800))
            label_w = QFontMetricsF(painter.font()).horizontalAdvance(label + " ")
            self._text(painter, QRectF(cell.left(), 0, label_w, rect.height()), label,
                       6.6, accent, 800)
            color = self._fps_color() if label == "FPS" else "#F3F1EA"
            self._text(painter, QRectF(cell.left() + label_w, 0, width - label_w, rect.height()),
                       value, 8.6 if label == "FPS" else 7.6, color, 800)

    def _paint_minimal(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 12 * k, 150)
        self._text(painter, QRectF(10 * k, 0, rect.width() - 20 * k, 52 * k),
                   _num(self.snapshot.fps), 28, self._fps_color(), 800,
                   Qt.AlignCenter, "Bahnschrift")
        self._text(painter, QRectF(0, 46 * k, rect.width(), 18 * k), "FPS", 7,
                   self._accent(), 800, Qt.AlignCenter)

    def _paint_graph(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 10 * k)
        accent = self._accent()
        s = self.snapshot
        self._text(painter, QRectF(12 * k, 6 * k, 120 * k, 26 * k),
                   "%s FPS" % _num(s.fps), 14, self._fps_color(), 800, family="Bahnschrift")
        self._text(painter, QRectF(0, 8 * k, rect.width() - 12 * k, 22 * k),
                   "%s  ·  low %s" % (_num(s.frame_time_ms, "%.1f ms"), _num(s.fps_low_1)),
                   7.2, QColor(255, 255, 255, 170), 700, Qt.AlignRight | Qt.AlignVCenter)
        self._graph(painter, QRectF(12 * k, 38 * k, rect.width() - 24 * k,
                                    rect.height() - 50 * k), accent)

    def _paint_pill(self, painter):
        k = self.k
        rect = QRectF(0.5, 0.5, self.width() - 1, 40 * k - 1)
        self._card(painter, rect, rect.height() / 2)
        dot = tier_color(self.snapshot.fps)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(QRectF(14 * k, rect.center().y() - 5 * k, 10 * k, 10 * k))
        self._text(painter, QRectF(32 * k, 0, rect.width() - 40 * k, rect.height()),
                   "%s FPS  ·  %s" % (_num(self.snapshot.fps),
                                      _num(self.snapshot.frame_time_ms, "%.1f ms")),
                   9, "#F3F1EA", 800)

    def _paint_neon(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 18 * k, 170)
        accent = self._accent()
        fps = self.snapshot.fps or 0.0
        ring = rect.adjusted(16 * k, 16 * k, -16 * k, -16 * k)
        painter.setPen(QPen(QColor(255, 255, 255, 25), 7 * k, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(ring, 225 * 16, -270 * 16)
        glow = QColor(accent)
        glow.setAlpha(70)
        span = -270 * min(1.0, fps / 165.0)
        painter.setPen(QPen(glow, 13 * k, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(ring, 225 * 16, int(span * 16))
        painter.setPen(QPen(accent, 6 * k, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(ring, 225 * 16, int(span * 16))
        self._text(painter, QRectF(rect.left(), rect.center().y() - 26 * k, rect.width(), 40 * k),
                   _num(self.snapshot.fps), 24, "#FFFFFF", 800, Qt.AlignCenter, "Bahnschrift")
        self._text(painter, QRectF(rect.left(), rect.center().y() + 10 * k, rect.width(), 18 * k),
                   "FPS  ·  %s" % _num(self.snapshot.frame_time_ms, "%.1f ms"),
                   7, accent, 800, Qt.AlignCenter)

    def _paint_text(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 6 * k, 140)
        s = self.snapshot
        accent = self._accent()
        lines = [
            ("GPU", _num(s.gpu_usage, "%.0f %%")),
            ("CPU", _num(s.cpu_usage, "%.0f %%")),
            ("RAM", _num(s.ram_usage, "%.0f %%")),
            ("FPS", _num(s.fps)),
            ("LOW", _num(s.fps_low_1)),
            ("MS", _num(s.frame_time_ms, "%.1f")),
            ("TIME", s.time_text or "--"),
        ]
        y = 6 * k
        for label, value in lines:
            self._text(painter, QRectF(10 * k, y, 60 * k, 16 * k), label, 8, accent, 800,
                       family="Consolas")
            self._text(painter, QRectF(58 * k, y, rect.width() - 68 * k, 16 * k), value, 8,
                       "#FFFFFF", 700, family="Consolas")
            y += 16.5 * k

    def _bar(self, painter, rect: QRectF, value, color: QColor):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 22))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        if value is not None:
            filled = QRectF(rect.left(), rect.top(),
                            rect.width() * max(0.0, min(1.0, value / 100.0)), rect.height())
            painter.setBrush(color)
            painter.drawRoundedRect(filled, rect.height() / 2, rect.height() / 2)

    def _paint_hud(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 10 * k)
        s = self.snapshot
        accent = self._accent()
        self._text(painter, QRectF(12 * k, 6 * k, 110 * k, 38 * k), _num(s.fps), 24,
                   self._fps_color(), 800, family="Bahnschrift")
        self._text(painter, QRectF(12 * k, 6 * k, rect.width() - 24 * k, 18 * k),
                   "FPS", 7, accent, 800, Qt.AlignRight | Qt.AlignVCenter)
        self._text(painter, QRectF(12 * k, 22 * k, rect.width() - 24 * k, 18 * k),
                   "1%% %s · 0.1%% %s · %s" % (_num(s.fps_low_1), _num(s.fps_low_01),
                                              _num(s.frame_time_ms, "%.1fms")),
                   6.8, QColor(255, 255, 255, 170), 700, Qt.AlignRight | Qt.AlignVCenter)
        y = 52 * k
        for label, value in (("CPU", s.cpu_usage), ("GPU", s.gpu_usage), ("RAM", s.ram_usage)):
            self._text(painter, QRectF(12 * k, y, 40 * k, 14 * k), label, 7, "#F3F1EA", 800)
            self._bar(painter, QRectF(48 * k, y + 4 * k, rect.width() - 100 * k, 6 * k),
                      value, accent)
            self._text(painter, QRectF(0, y, rect.width() - 12 * k, 14 * k),
                       _num(value, "%.0f%%"), 7, "#F3F1EA", 800, Qt.AlignRight | Qt.AlignVCenter)
            y += 18 * k
        self._graph(painter, QRectF(12 * k, rect.height() - 38 * k, rect.width() - 24 * k,
                                    28 * k), accent)

    def _paint_corner(self, painter):
        k = self.k
        rect = QRectF(0.5, 0.5, self.width() - 1, 34 * k - 1)
        self._card(painter, rect, 7 * k, 150)
        self._text(painter, rect, _num(self.snapshot.fps), 13,
                   tier_color(self.snapshot.fps), 800, Qt.AlignCenter, "Bahnschrift")

    def _paint_countdown(self, painter):
        k = self.k
        remaining = self.benchmark.remaining() if self.benchmark else 0
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        band = QRectF(rect.left(), rect.bottom() - 20 * k, rect.width(), 20 * k)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 198, 26, 235))
        painter.drawRoundedRect(band, 6 * k, 6 * k)
        self._text(painter, band, "BENCHMARK  %d s" % int(remaining + 0.99), 7.4,
                   "#0B0B0C", 900, Qt.AlignCenter)

    def _paint_result(self, painter):
        k = self.k
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        self._card(painter, rect, 10 * k, 236)
        result = self.benchmark.result if self.benchmark else {}
        accent = QColor("#FFC61A")
        self._text(painter, QRectF(12 * k, 6 * k, rect.width(), 18 * k),
                   "BENCHMARK RESULT", 7.4, accent, 900)
        self._text(painter, QRectF(12 * k, 22 * k, rect.width() - 24 * k, 40 * k),
                   "%s FPS" % _num(result.get("avg_fps")), 22, "#FFFFFF", 800,
                   family="Bahnschrift")
        rows = (
            ("1% low", _num(result.get("low_1"))),
            ("0.1% low", _num(result.get("low_01"))),
            ("Frame time", _num(result.get("frame_time_ms"), "%.1f ms")),
            ("CPU avg", _num(result.get("cpu_avg"), "%.0f%%")),
            ("GPU avg", _num(result.get("gpu_avg"), "%.0f%%")),
        )
        y = 66 * k
        for label, value in rows:
            self._text(painter, QRectF(12 * k, y, 100 * k, 16 * k), label, 7.6,
                       QColor(255, 255, 255, 160), 700)
            self._text(painter, QRectF(12 * k, y, rect.width() - 24 * k, 16 * k), value,
                       8.2, "#F3F1EA", 800, Qt.AlignRight | Qt.AlignVCenter)
            y += 18 * k
