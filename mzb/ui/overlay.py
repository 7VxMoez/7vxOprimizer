"""Always-on-top performance monitor and click-through visual tint window."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from ..engine import performance_monitor as pm
from ..engine import visual_tuning as vt
from . import theme
from .widgets import font_for


class MonitorOverlay(QWidget):
    """A draggable or click-through performance card, not a game hook."""

    geometry_changed = Signal(int, int)

    def __init__(self, config: pm.MonitorConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.collector = pm.MetricsCollector(config.refresh_timing_ms)
        self._snapshot = pm.Snapshot()
        self._tiles: dict[str, tuple[QFrame, QLabel, QLabel]] = {}
        self._drag_origin: QPoint | None = None
        self._drag_start: QPoint | None = None
        self._was_visible = False

        self.setObjectName("monitorOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._apply_theme()
        self.setToolTip(
            "7vxOptimizer monitor. Press Ctrl+F10 to hide/show. "
            "FPS uses DWM unique-frame timing, not a game hook."
        )

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._build_shell()
        self._apply_window_flags()
        self._apply_opacity()
        self._rebuild()
        self._restore_position()

    def _apply_theme(self) -> None:
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        bg0 = QColor(pal.get("bg0", "#09090A"))
        bg2 = QColor(pal.get("bg2", "#121316"))
        self.setStyleSheet(
            "#monitorOverlay {"
            " background: rgba(%d,%d,%d,235);"
            " border: 1px solid rgba(%d,%d,%d,120);"
            " border-radius: 14px;"
            " }"
            "#monitorTile {"
            " background: rgba(%d,%d,%d,238);"
            " border: 1px solid rgba(255,255,255,30);"
            " border-radius: 9px;"
            " }"
            "QLabel#monitorLabel { color: %s; }"
            "QLabel#monitorValue { color: #FFFFFF; }"
            "QLabel#monitorHint { color: %s; }"
            % (
                bg0.red(), bg0.green(), bg0.blue(),
                accent.red(), accent.green(), accent.blue(),
                bg2.red(), bg2.green(), bg2.blue(),
                pal.get("muted", "#8E8C85"),
                pal.get("faint", "#6C6A64"),
            )
        )

    # ------------------------------------------------------------------ shell
    def _build_shell(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 14, 12)
        outer.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._hint = QLabel("7VX MONITOR")
        self._hint.setObjectName("monitorHint")
        self._hint.setFont(font_for(7.0, 800, spacing=1.1))
        self._hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        header.addWidget(self._hint)
        header.addStretch(1)
        self._game = QLabel("DWM frames")
        self._game.setObjectName("monitorHint")
        self._game.setFont(font_for(7.0, 500))
        self._game.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        header.addWidget(self._game)
        outer.addLayout(header)

        self._grid_host = QWidget()
        self._grid_host.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(7)
        self._grid.setVerticalSpacing(7)
        outer.addWidget(self._grid_host)

    def _apply_window_flags(self):
        self._was_visible = self.isVisible()
        flags = (
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
        )
        if self.config.lock_position:
            flags |= Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)
        if self._was_visible:
            self.show()
            self.raise_()

    def _apply_opacity(self):
        self.setWindowOpacity(
            max(0.30, min(1.0, self.config.opacity / 100.0))
        )

    def _restore_position(self):
        position = getattr(self.config, "position", "custom")
        if position != "custom":
            screen = None
            for candidate in QGuiApplication.screens():
                if self.config.monitor and candidate.name() == self.config.monitor:
                    screen = candidate
            screen = screen or QGuiApplication.primaryScreen()
            if screen is not None:
                self.adjustSize()
                area = screen.geometry()
                margin = 14
                horizontal = "left" if "left" in position else (
                    "right" if "right" in position else "center")
                vertical = "top" if position.startswith("top") else (
                    "bottom" if position.startswith("bottom") else "middle")
                x = {"left": area.left() + margin,
                     "center": area.center().x() - self.width() // 2,
                     "right": area.right() - self.width() - margin}[horizontal]
                y = {"top": area.top() + margin,
                     "middle": area.center().y() - self.height() // 2,
                     "bottom": area.bottom() - self.height() - margin}[vertical]
                self.move(x, y)
                return
        x, y = int(self.config.x), int(self.config.y)
        screen = QGuiApplication.screenAt(QPoint(x, y))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
            y = max(area.top() + 8, min(y, area.bottom() - self.height() - 8))
        self.move(x, y)

    # ------------------------------------------------------------------ tiles
    def _clear_tiles(self):
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._tiles.clear()

    def _make_tile(self, key: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("monitorTile")
        frame.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(9, 6, 9, 7)
        lay.setSpacing(1)
        label = QLabel(pm.SENSOR_LABELS.get(key, key.upper()))
        label.setObjectName("monitorLabel")
        label.setFont(font_for(6.8, 800, spacing=0.7))
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        value = QLabel("--")
        value.setObjectName("monitorValue")
        value.setFont(font_for(
            17.0 if key in ("fps", "frame_time")
            else 8.0 if key in ("cpu_model", "gpu_model")
            else 11.2,
            800,
        ))
        value.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(label)
        lay.addWidget(value)
        self._tiles[key] = (frame, label, value)
        return frame

    def _rebuild(self):
        self._clear_tiles()
        rows = pm.layout_rows(self.config.layout, self.config.sensors)
        max_columns = max((len(row) for row in rows), default=1)
        for row_index, row in enumerate(rows):
            for column_index, key in enumerate(row):
                tile = self._make_tile(key)
                tile.setMinimumWidth(
                    100 if max_columns >= 3 else 124
                )
                self._grid.addWidget(tile, row_index, column_index)
        self._grid.setColumnStretch(max_columns, 1)
        self._grid_host.adjustSize()
        self.adjustSize()

    # ------------------------------------------------------------------ data
    def _tick(self):
        try:
            self._snapshot = self.collector.snapshot()
        except Exception:
            self._snapshot = pm.Snapshot()
        for key, (_frame, label, value) in self._tiles.items():
            text = self._snapshot.text(key)
            tip = self._snapshot.tooltip(key)
            if key in ("cpu_model", "gpu_model"):
                if len(text) > 30:
                    text = text[:29] + "\u2026"
                tip = tip or self._snapshot.text(key)
            value.setText(text)
            if tip:
                value.setToolTip(tip)
                label.setToolTip(tip)
        title = self._snapshot.foreground_title.strip()
        if title:
            self._game.setText(title[:34] + ("..." if len(title) > 34 else ""))
        else:
            self._game.setText(self._snapshot.graphics_api)
        self.update()

    def apply_config(self, config: pm.MonitorConfig):
        self.config = config
        self.collector.set_refresh_timing(config.refresh_timing_ms)
        self._timer.setInterval(config.refresh_ms)
        self._apply_window_flags()
        self._apply_opacity()
        self._rebuild()
        self._restore_position()
        if self.isVisible():
            self._tick()

    def show_overlay(self):
        if not self.isVisible():
            self._apply_window_flags()
        self._restore_position()
        self.show()
        self.raise_()
        try:
            from . import win_overlay
            win_overlay.exclude_from_capture(
                self, bool(getattr(self.config, "hide_from_capture", False)))
        except Exception:
            pass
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
        self.collector.close()
        self.hide()

    # ------------------------------------------------------------------ drag
    def _snap(self):
        if not self.config.edge_snap:
            return
        screen = QGuiApplication.screenAt(self.pos())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        margin = 14
        x, y = self.x(), self.y()
        if x < area.left() + margin:
            x = area.left() + margin
        elif x + self.width() > area.right() - margin:
            x = area.right() - self.width() - margin
        if y < area.top() + margin:
            y = area.top() + margin
        elif y + self.height() > area.bottom() - margin:
            y = area.bottom() - self.height() - margin
        self.move(x, y)

    def mousePressEvent(self, event):
        if (
            not self.config.lock_position
            and event.button() == Qt.LeftButton
        ):
            self._drag_origin = event.globalPosition().toPoint()
            self._drag_start = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and self._drag_start is not None:
            delta = event.globalPosition().toPoint() - self._drag_origin
            self.move(self._drag_start + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_origin is not None:
            self._drag_origin = None
            self._drag_start = None
            self._snap()
            self.config.x = int(self.x())
            self.config.y = int(self.y())
            self.geometry_changed.emit(self.config.x, self.config.y)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event):
        self._timer.stop()
        self.collector.close()
        super().closeEvent(event)


class VisualTintOverlay(QWidget):
    """A click-through screen tint. It does not capture or inject into a game."""

    def __init__(self, config: vt.VisualConfig | None = None, parent=None):
        super().__init__(parent)
        self.config = config or vt.VisualConfig()
        self.setObjectName("visualTintOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlags(
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
            | Qt.NoDropShadowWindowHint
        )

    def set_filter(self, config: vt.VisualConfig):
        self.config = config
        self.update()

    def show_overlay(self):
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()

    def hide_overlay(self):
        self.hide()

    def paintEvent(self, event):
        if not self.config.filter_enabled:
            return
        red, green, blue, alpha = vt.preset_tint(self.config)
        if alpha <= 0:
            return
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(red, green, blue, alpha))
        painter.end()
