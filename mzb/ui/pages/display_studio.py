"""Overlay & Visuals page: measured monitor, filters and display tuning."""
from __future__ import annotations

import math
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from ...engine import performance_monitor as pm
from ...engine import visual_tuning as vt
from ..overlay import MonitorOverlay, VisualTintOverlay
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class BeforeAfterPreview(QWidget):
    """A simulated scene comparison with a draggable divider.

    This is a preview, not a capture of the game.  The right side applies the
    same kind of tint/brightness/saturation adjustment the controls request.
    """

    def __init__(self, mode: str = "tint", parent=None):
        super().__init__(parent)
        self.mode = mode
        self.strength = 0.5
        self.tint = (255, 242, 222, 20)
        self.divider = 0.54
        self._dragging = False
        self.setMinimumHeight(176)
        self.setMouseTracking(True)
        self.setCursor(Qt.SplitHCursor)

    def set_mode(self, mode: str, strength: float = 0.5,
                 tint: tuple[int, int, int, int] | None = None):
        self.mode = mode
        self.strength = max(0.0, min(1.0, float(strength)))
        if tint is not None:
            self.tint = tint
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(460, 190)

    def _accent(self, color: QColor, boost: float) -> QColor:
        red, green, blue, alpha = color.getRgb()
        return QColor(
            int(max(0, min(255, 128 + (red - 128) * (1.0 + boost)))),
            int(max(0, min(255, 128 + (green - 128) * (1.0 + boost)))),
            int(max(0, min(255, 128 + (blue - 128) * (1.0 + boost)))),
            alpha,
        )

    def _draw_scene(self, painter: QPainter, rect: QRectF, adjusted: bool):
        painter.save()
        painter.setClipRect(rect)
        lift = self.strength * 0.38 if adjusted else 0.0
        vibrance = 0.60 if adjusted and self.mode == "vibrance" else 0.0

        sky = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        top = QColor(12, 18, 40)
        bottom = QColor(76, 48, 94)
        if adjusted and self.mode == "dark":
            top = QColor(
                int(top.red() + (255 - top.red()) * lift),
                int(top.green() + (255 - top.green()) * lift),
                int(top.blue() + (255 - top.blue()) * lift),
            )
            bottom = QColor(
                int(bottom.red() + (255 - bottom.red()) * lift),
                int(bottom.green() + (255 - bottom.green()) * lift),
                int(bottom.blue() + (255 - bottom.blue()) * lift),
            )
        if vibrance:
            top = self._accent(top, vibrance)
            bottom = self._accent(bottom, vibrance)
        sky.setColorAt(0.0, top)
        sky.setColorAt(1.0, bottom)
        painter.fillRect(rect, sky)

        moon = QRectF(
            rect.left() + rect.width() * 0.70,
            rect.top() + rect.height() * 0.14,
            rect.width() * 0.12,
            rect.width() * 0.12,
        )
        moon_color = QColor(245, 229, 178)
        if vibrance:
            moon_color = self._accent(moon_color, vibrance)
        painter.setPen(Qt.NoPen)
        painter.setBrush(moon_color)
        painter.drawEllipse(moon)

        far = QPainterPath()
        far.moveTo(rect.left(), rect.bottom() - rect.height() * 0.26)
        far.lineTo(rect.left() + rect.width() * 0.18, rect.top() + rect.height() * 0.62)
        far.lineTo(rect.left() + rect.width() * 0.36, rect.bottom() - rect.height() * 0.29)
        far.lineTo(rect.left() + rect.width() * 0.56, rect.top() + rect.height() * 0.57)
        far.lineTo(rect.left() + rect.width() * 0.78, rect.bottom() - rect.height() * 0.31)
        far.lineTo(rect.right(), rect.top() + rect.height() * 0.66)
        far.lineTo(rect.right(), rect.bottom())
        far.lineTo(rect.left(), rect.bottom())
        far.closeSubpath()
        far_color = QColor(38, 45, 76)
        if adjusted and self.mode == "dark":
            far_color = QColor(68, 78, 112)
        if vibrance:
            far_color = self._accent(far_color, vibrance)
        painter.setBrush(far_color)
        painter.drawPath(far)

        near = QPainterPath()
        near.moveTo(rect.left(), rect.bottom())
        near.lineTo(rect.left(), rect.bottom() - rect.height() * 0.20)
        near.lineTo(rect.left() + rect.width() * 0.22, rect.top() + rect.height() * 0.73)
        near.lineTo(rect.left() + rect.width() * 0.48, rect.bottom() - rect.height() * 0.17)
        near.lineTo(rect.left() + rect.width() * 0.71, rect.top() + rect.height() * 0.76)
        near.lineTo(rect.right(), rect.bottom() - rect.height() * 0.13)
        near.lineTo(rect.right(), rect.bottom())
        near.closeSubpath()
        near_color = QColor(15, 19, 37)
        if adjusted and self.mode == "dark":
            near_color = QColor(35, 42, 66)
        if vibrance:
            near_color = self._accent(near_color, vibrance)
        painter.setBrush(near_color)
        painter.drawPath(near)

        painter.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
        painter.drawLine(
            QPointF(rect.left(), rect.bottom() - rect.height() * 0.13),
            QPointF(rect.right(), rect.bottom() - rect.height() * 0.13),
        )
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(rect, QColor(7, 9, 18))
        self._draw_scene(painter, rect, False)

        right = QRectF(
            rect.left() + rect.width() * self.divider,
            rect.top(),
            rect.width() * (1.0 - self.divider),
            rect.height(),
        )
        painter.save()
        painter.setClipRect(right)
        self._draw_scene(painter, rect, True)
        if self.mode == "tint":
            painter.fillRect(right, QColor(*self.tint))
        painter.restore()

        marker = rect.left() + rect.width() * self.divider
        painter.setPen(QPen(QColor(255, 255, 255, 190), 1.4))
        painter.drawLine(
            QPointF(marker, rect.top() + 8),
            QPointF(marker, rect.bottom() - 8),
        )
        painter.setBrush(QColor(12, 15, 27))
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.2))
        painter.drawEllipse(QPointF(marker, rect.center().y()), 10, 10)
        painter.setPen(QPen(QColor(180, 192, 220, 210), 1.0))
        painter.drawLine(
            QPointF(marker - 3, rect.center().y()),
            QPointF(marker + 3, rect.center().y()),
        )
        painter.restore()

        painter.setPen(QColor(255, 255, 255, 155))
        painter.setFont(font_for(7.2, 800, spacing=1.0))
        painter.drawText(
            QPointF(rect.left() + 12, rect.top() + 18), "BEFORE"
        )
        painter.drawText(
            QPointF(rect.right() - 54, rect.top() + 18), "AFTER"
        )
        painter.end()

    def _set_from_x(self, x: float):
        width = max(1.0, self.width() - 6.0)
        self.divider = max(0.08, min(0.92, (x - 3.0) / width))
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._set_from_x(event.position().x())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._set_from_x(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)


class ColorReferenceWidget(QWidget):
    """Reference grayscale, RGB and skin-tone patches."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(104)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.fillRect(rect, QColor(8, 10, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawRect(rect)

        inset = rect.adjusted(8, 8, -8, -8)
        steps = 16
        gap = 3.0
        bar_w = (inset.width() - gap * (steps - 1)) / steps
        gray_y = inset.top()
        for index in range(steps):
            value = int(index * 255 / (steps - 1))
            painter.fillRect(
                QRectF(
                    inset.left() + index * (bar_w + gap), gray_y,
                    bar_w, 30,
                ),
                QColor(value, value, value),
            )

        rgb_y = gray_y + 38
        colors = (
            QColor(220, 70, 70), QColor(70, 210, 110),
            QColor(70, 130, 240), QColor(235, 205, 165),
            QColor(120, 80, 55), QColor(245, 245, 245),
        )
        swatch_w = (inset.width() - gap * (len(colors) - 1)) / len(colors)
        for index, color in enumerate(colors):
            painter.fillRect(
                QRectF(
                    inset.left() + index * (swatch_w + gap), rgb_y,
                    swatch_w, 28,
                ),
                color,
            )
        painter.end()


class DisplayStudioPage(BasePage):
    nav_id = "display_studio"
    title = "Overlay & Visuals"
    subtitle = "Measured monitor, game-filter presets and reversible display color"

    def __init__(self, win):
        super().__init__(win)
        self.monitor_config = pm.load_config()
        self.visual_config = vt.load_config()
        # Gamma is restored on exit, so never reopen in a half-applied state.
        self.visual_config.filter_enabled = False
        self.collector = pm.MetricsCollector(
            self.monitor_config.refresh_timing_ms
        )
        self.gamma = vt.GammaController()
        self._overlay: MonitorOverlay | None = None
        self._tint: VisualTintOverlay | None = None
        self._loading = True
        self._preview_values: dict[str, QLabel] = {}
        self._slider_values: dict[str, QLabel] = {}
        self._sensor_checks: dict[str, QCheckBox] = {}
        self._monitor_controls: dict[str, QWidget] = {}
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._save_now)
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(1000)
        self._preview_timer.timeout.connect(self._refresh_preview)
        self._build_ui()
        self._loading = False
        self._sync_monitor_controls()
        self._sync_visual_controls()
        self._refresh_preview()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "OVERLAY & VISUALS",
            "An always-on-top performance card, preset screen filters and "
            "reversible primary-display gamma controls. The monitor measures "
            "DWM frame timing; it does not hook a game. Hardware-only sensors "
            "show N/A instead of guessed values.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_monitor())
        lay.addWidget(self._build_sensors())
        lay.addWidget(self._build_visual())
        lay.addWidget(self._build_color())
        self.op = OperationPanel("OVERLAY & VISUAL LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(20)
        left = QVBoxLayout()
        left.setSpacing(5)
        eyebrow = QLabel("WINDOWS OVERLAY · NO GAME HOOK")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        left.addWidget(eyebrow)
        title = QLabel("See the numbers. Tune the picture.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(20.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)
        copy = QLabel(
            "The monitor can sit over a windowed or borderless game and be "
            "dragged when unlocked. Ctrl+Shift+Tab opens this page, Ctrl+F10 "
            "shows/hides the monitor and Ctrl+F5 toggles the visual effect.\n\n"
            "The tint is a real click-through overlay. Display color controls "
            "use the Windows gamma ramp and are restored when 7vxOptimizer "
            "quits. Neither feature injects into a game or bypasses anti-cheat."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.0, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(7)
        right.addStretch(1)
        self.monitor_pill = Pill("Monitor hidden")
        right.addWidget(self.monitor_pill)
        self.visual_pill = Pill("Visual off")
        right.addWidget(self.visual_pill)
        self.monitor_toggle_btn = GlowButton("SHOW MONITOR", size=(240, 46))
        self.monitor_toggle_btn.clicked.connect(self.toggle_monitor)
        right.addWidget(self.monitor_toggle_btn)
        self.visual_toggle_btn = QPushButton("TOGGLE VISUAL  (Ctrl+F5)")
        self.visual_toggle_btn.setObjectName("ghost")
        self.visual_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.visual_toggle_btn.setMinimumHeight(34)
        self.visual_toggle_btn.setFont(font_for(8.2, 700))
        self.visual_toggle_btn.clicked.connect(self.toggle_filter)
        right.addWidget(self.visual_toggle_btn)
        self.hotkey_label = QLabel(
            "Hotkeys: Ctrl+Shift+Tab settings · Ctrl+F10 monitor · Ctrl+F5 filter"
        )
        self.hotkey_label.setObjectName("faint")
        self.hotkey_label.setFont(font_for(7.8, 500))
        self.hotkey_label.setWordWrap(True)
        right.addWidget(self.hotkey_label)
        right.addStretch(1)
        row.addLayout(right)
        panel.body().addLayout(row)
        return panel

    def _build_monitor(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("PERFORMANCE MONITOR")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.position_label = QLabel("position %d, %d" % (
            self.monitor_config.x, self.monitor_config.y
        ))
        self.position_label.setObjectName("faint")
        self.position_label.setFont(font_for(7.8, 500, mono=True))
        head.addWidget(self.position_label)
        body.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(7)
        label = QLabel("LAYOUT")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, 0, 0)
        self.layout_combo = QComboBox()
        self.layout_combo.addItems(pm.LAYOUTS)
        self.layout_combo.currentTextChanged.connect(self._monitor_changed)
        grid.addWidget(self.layout_combo, 0, 1, 1, 2)

        label = QLabel("REFRESH TIMING")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, 0, 3)
        self.refresh_spin = QSpinBox()
        self.refresh_spin.setRange(250, 5000)
        self.refresh_spin.setSingleStep(250)
        self.refresh_spin.setSuffix(" ms")
        self.refresh_spin.valueChanged.connect(self._monitor_changed)
        grid.addWidget(self.refresh_spin, 0, 4)

        label = QLabel("OPACITY")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, 1, 0)
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.valueChanged.connect(self._monitor_changed)
        grid.addWidget(self.opacity_slider, 1, 1, 1, 2)
        self.opacity_value = QLabel("88%")
        self.opacity_value.setObjectName("mono")
        self.opacity_value.setFont(font_for(8.2, 700, mono=True))
        grid.addWidget(self.opacity_value, 1, 3, 1, 2)

        self.lock_check = QCheckBox("Lock position / click-through")
        self.lock_check.setFont(font_for(8.4, 500))
        self.lock_check.toggled.connect(self._monitor_changed)
        grid.addWidget(self.lock_check, 2, 0, 1, 2)

        self.start_check = QCheckBox("Show when this page opens")
        self.start_check.setFont(font_for(8.4, 500))
        self.start_check.toggled.connect(self._monitor_changed)
        grid.addWidget(self.start_check, 2, 2, 1, 2)

        label = QLabel("EDGE SNAP (ADSORPTION)")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=0.9))
        grid.addWidget(label, 3, 0)
        self.snap_combo = QComboBox()
        self.snap_combo.addItems(("On", "Off"))
        self.snap_combo.currentTextChanged.connect(self._monitor_changed)
        grid.addWidget(self.snap_combo, 3, 1)

        self.reset_fps_btn = QPushButton("RESET FPS")
        self.reset_fps_btn.setObjectName("ghost")
        self.reset_fps_btn.setCursor(Qt.PointingHandCursor)
        self.reset_fps_btn.setMinimumHeight(32)
        self.reset_fps_btn.clicked.connect(self._reset_fps)
        grid.addWidget(self.reset_fps_btn, 3, 2)

        self.oled_btn = QPushButton("OPEN OLED SETTINGS")
        self.oled_btn.setObjectName("ghost")
        self.oled_btn.setCursor(Qt.PointingHandCursor)
        self.oled_btn.setMinimumHeight(32)
        self.oled_btn.clicked.connect(self._open_oled)
        grid.addWidget(self.oled_btn, 3, 3, 1, 2)
        body.addLayout(grid)

        note = QLabel(
            "FPS, 1% low and 0.1% low are computed from DWM unique-frame samples. "
            "They are useful for windowed/borderless presentation but are not a "
            "DirectX hook. Exclusive fullscreen and anti-cheat-protected games "
            "may not expose usable frame timing."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.1, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        body.addWidget(h_line())
        body.addWidget(self._build_preview())
        return panel

    def _build_preview(self) -> QWidget:
        box = QFrame()
        box.setObjectName("monitorPreview")
        box.setStyleSheet(
            "#monitorPreview { background: rgba(5,7,14,220);"
            " border: 1px solid rgba(34,211,238,100); border-radius: 13px; }"
            "QLabel#previewLabel { color: #7F7B9C; }"
            "QLabel#previewValue { color: #F7F5FF; }"
        )
        lay = QVBoxLayout(box)
        lay.setContentsMargins(15, 12, 15, 12)
        lay.setSpacing(7)
        head = QHBoxLayout()
        title = QLabel("OVERLAY PREVIEW")
        title.setObjectName("eyebrow")
        title.setFont(font_for(7.2, 800, spacing=1.2))
        head.addWidget(title)
        head.addStretch(1)
        self.preview_game = QLabel("No foreground window")
        self.preview_game.setObjectName("faint")
        self.preview_game.setFont(font_for(7.5, 500))
        head.addWidget(self.preview_game)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        specs = (
            ("fps", "FPS"), ("fps_low_1", "1% LOW"),
            ("fps_low_01", "0.1% LOW"), ("frame_time", "FRAME TIME"),
            ("cpu_usage", "CPU"), ("gpu_usage", "GPU"),
            ("ram_usage", "MEMORY"), ("running_time", "RUN TIME"),
            ("cpu_model", "CPU MODEL"), ("gpu_model", "GPU MODEL"),
            ("cpu_temp", "CPU TEMP"), ("cpu_voltage", "CPU VOLT"),
            ("cpu_power", "CPU POWER"), ("cpu_clock", "CPU CLOCK"),
            ("gpu_temp", "GPU TEMP"), ("gpu_voltage", "GPU VOLT"),
            ("gpu_power", "GPU POWER"), ("gpu_clock", "GPU CLOCK"),
            ("net_down", "DOWNLOAD"), ("net_up", "UPLOAD"),
            ("battery", "BATTERY"), ("time", "TIME"),
        )
        for index, (key, caption) in enumerate(specs):
            cell = QFrame()
            cell.setStyleSheet(
                "QFrame { background: rgba(255,255,255,12);"
                " border-radius: 8px; }"
            )
            cell_lay = QVBoxLayout(cell)
            cell_lay.setContentsMargins(8, 5, 8, 5)
            cell_lay.setSpacing(1)
            caption_label = QLabel(caption)
            caption_label.setObjectName("previewLabel")
            caption_label.setFont(font_for(6.6, 800, spacing=0.7))
            value = QLabel("--")
            value.setObjectName("previewValue")
            value.setFont(font_for(
                13.0 if key in ("fps", "frame_time") else 8.4, 800
            ))
            self._preview_values[key] = value
            cell_lay.addWidget(caption_label)
            cell_lay.addWidget(value)
            grid.addWidget(cell, index // 4, index % 4)
        lay.addLayout(grid)
        self.preview_api = QLabel("Graphics API: DWM unique frames")
        self.preview_api.setObjectName("faint")
        self.preview_api.setFont(font_for(7.6, 500))
        self.preview_api.setWordWrap(True)
        lay.addWidget(self.preview_api)
        return box

    def _build_sensors(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("SENSORS · BASIC / CPU / GPU / MEMORY")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)
        note = QLabel(
            "Select what the overlay shows. Missing hardware sensors stay "
            "visible as N/A so it is clear that no value was invented."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.1, 500))
        note.setWordWrap(True)
        body.addWidget(note)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(3)
        for column, (category, keys) in enumerate(pm.SENSOR_CATEGORIES.items()):
            title = QLabel(category.upper())
            title.setObjectName("eyebrow")
            title.setFont(font_for(7.2, 800, spacing=1.1))
            grid.addWidget(title, 0, column)
            for row, key in enumerate(keys, start=1):
                check = QCheckBox(pm.SENSOR_LABELS.get(key, key))
                check.setFont(font_for(8.1, 500))
                check.setChecked(bool(self.monitor_config.sensors.get(key)))
                check.toggled.connect(self._sensor_toggled)
                self._sensor_checks[key] = check
                grid.addWidget(check, row, column)
        body.addLayout(grid)
        return panel

    def _build_visual(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("VISUAL ENHANCEMENT & GAME FILTERS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.filter_check = QCheckBox("Enable visual enhancement")
        self.filter_check.setFont(font_for(8.4, 600))
        self.filter_check.toggled.connect(self._filter_toggled)
        head.addWidget(self.filter_check)
        body.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(7)
        label = QLabel("PRESET")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, 0, 0)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(tuple(vt.PRESETS))
        self.preset_combo.currentTextChanged.connect(self._preset_changed)
        grid.addWidget(self.preset_combo, 0, 1, 1, 2)

        self.tint_color_btn = QPushButton("TINT COLOR")
        self.tint_color_btn.setObjectName("ghost")
        self.tint_color_btn.setCursor(Qt.PointingHandCursor)
        self.tint_color_btn.setMinimumHeight(32)
        self.tint_color_btn.clicked.connect(self._pick_tint)
        grid.addWidget(self.tint_color_btn, 0, 3, 1, 2)

        self.intensity_slider = QSlider(Qt.Horizontal)
        self.intensity_slider.setRange(0, 100)
        self.intensity_slider.valueChanged.connect(self._visual_slider_changed)
        self.intensity_slider.sliderReleased.connect(self._reapply_visual)
        self._slider_row(
            grid, 1, "EFFECT STRENGTH", self.intensity_slider,
            "intensity", "%",
        )
        self.tint_slider = QSlider(Qt.Horizontal)
        self.tint_slider.setRange(0, 40)
        self.tint_slider.valueChanged.connect(self._visual_slider_changed)
        self.tint_slider.sliderReleased.connect(self._reapply_visual)
        self._slider_row(
            grid, 2, "TINT OPACITY", self.tint_slider, "tint", "",
        )
        body.addLayout(grid)

        self.compare = BeforeAfterPreview("tint")
        body.addWidget(self.compare)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.apply_visual_btn = GlowButton("APPLY VISUAL", size=(178, 38))
        self.apply_visual_btn.clicked.connect(self._enable_visual)
        row.addWidget(self.apply_visual_btn)
        self.off_visual_btn = QPushButton("TURN VISUAL OFF")
        self.off_visual_btn.setObjectName("ghost")
        self.off_visual_btn.setCursor(Qt.PointingHandCursor)
        self.off_visual_btn.setMinimumHeight(36)
        self.off_visual_btn.clicked.connect(self._disable_visual)
        row.addWidget(self.off_visual_btn)
        row.addStretch(1)
        body.addLayout(row)
        note = QLabel(
            "Presets are locally defined tint + gamma recipes. The comparison "
            "uses a simulated scene, not a game capture. A true game filter "
            "requires GPU-driver or game support and is not claimed here."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    def _build_color(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("DISPLAY & COLOR TUNING")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.gamma_pill = Pill("Gamma ready")
        head.addWidget(self.gamma_pill)
        body.addLayout(head)

        dark_row = QHBoxLayout()
        dark_row.setSpacing(8)
        self.dark_check = QCheckBox("Dark Scene Balance")
        self.dark_check.setFont(font_for(8.6, 600))
        self.dark_check.toggled.connect(self._color_changed)
        dark_row.addWidget(self.dark_check)
        self.dark_slider = QSlider(Qt.Horizontal)
        self.dark_slider.setRange(0, 100)
        self.dark_slider.valueChanged.connect(self._color_changed)
        self.dark_slider.sliderReleased.connect(self._reapply_color)
        dark_row.addWidget(self.dark_slider, 1)
        self.dark_value = QLabel("50")
        self.dark_value.setObjectName("mono")
        self.dark_value.setFont(font_for(8.2, 700, mono=True))
        dark_row.addWidget(self.dark_value)
        body.addLayout(dark_row)

        dark_compare = BeforeAfterPreview("dark")
        dark_compare.setMinimumHeight(128)
        body.addWidget(dark_compare)
        self.dark_compare = dark_compare

        vib_row = QHBoxLayout()
        vib_row.setSpacing(8)
        self.vibrance_check = QCheckBox("Digital Vibration (gamma approximation)")
        self.vibrance_check.setFont(font_for(8.6, 600))
        self.vibrance_check.toggled.connect(self._color_changed)
        vib_row.addWidget(self.vibrance_check)
        self.vibrance_slider = QSlider(Qt.Horizontal)
        self.vibrance_slider.setRange(0, 100)
        self.vibrance_slider.valueChanged.connect(self._color_changed)
        self.vibrance_slider.sliderReleased.connect(self._reapply_color)
        vib_row.addWidget(self.vibrance_slider, 1)
        self.vibrance_value = QLabel("50")
        self.vibrance_value.setObjectName("mono")
        self.vibrance_value.setFont(font_for(8.2, 700, mono=True))
        vib_row.addWidget(self.vibrance_value)
        body.addLayout(vib_row)

        vib_compare = BeforeAfterPreview("vibrance")
        vib_compare.setMinimumHeight(128)
        body.addWidget(vib_compare)
        self.vibrance_compare = vib_compare

        body.addWidget(h_line())
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        label = QLabel("CHANNEL")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, 0, 0)
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(vt.CHANNELS)
        self.channel_combo.currentTextChanged.connect(self._color_changed)
        grid.addWidget(self.channel_combo, 0, 1)
        label = QLabel("Gamma applies to the primary display only.")
        label.setObjectName("faint")
        label.setFont(font_for(7.8, 500))
        grid.addWidget(label, 0, 2, 1, 3)

        self.brightness_slider = QSlider(Qt.Horizontal)
        self.brightness_slider.setRange(0, 100)
        self.brightness_slider.valueChanged.connect(self._color_changed)
        self.brightness_slider.sliderReleased.connect(self._reapply_color)
        self._slider_row(
            grid, 1, "BRIGHTNESS", self.brightness_slider, "brightness", "",
        )
        self.contrast_slider = QSlider(Qt.Horizontal)
        self.contrast_slider.setRange(0, 100)
        self.contrast_slider.valueChanged.connect(self._color_changed)
        self.contrast_slider.sliderReleased.connect(self._reapply_color)
        self._slider_row(
            grid, 2, "CONTRAST", self.contrast_slider, "contrast", "",
        )
        self.gamma_slider = QSlider(Qt.Horizontal)
        self.gamma_slider.setRange(0, 100)
        self.gamma_slider.valueChanged.connect(self._color_changed)
        self.gamma_slider.sliderReleased.connect(self._reapply_color)
        self._slider_row(
            grid, 3, "GAMMA", self.gamma_slider, "gamma", "",
        )
        self.hue_slider = QSlider(Qt.Horizontal)
        self.hue_slider.setRange(-180, 180)
        self.hue_slider.valueChanged.connect(self._color_changed)
        self.hue_slider.sliderReleased.connect(self._reapply_color)
        self._slider_row(
            grid, 4, "HUE", self.hue_slider, "hue", "°",
        )
        body.addLayout(grid)

        body.addWidget(QLabel("REFERENCE IMAGES"))
        body.itemAt(body.count() - 1).widget().setObjectName("eyebrow")
        body.itemAt(body.count() - 1).widget().setFont(
            font_for(7.2, 800, spacing=1.1)
        )
        body.addWidget(ColorReferenceWidget())

        row = QHBoxLayout()
        row.setSpacing(8)
        self.apply_color_btn = GlowButton("APPLY COLOR", size=(178, 38))
        self.apply_color_btn.clicked.connect(self._apply_color)
        row.addWidget(self.apply_color_btn)
        self.restore_color_btn = QPushButton("RESTORE DEFAULTS")
        self.restore_color_btn.setObjectName("ghost")
        self.restore_color_btn.setCursor(Qt.PointingHandCursor)
        self.restore_color_btn.setMinimumHeight(36)
        self.restore_color_btn.clicked.connect(self._restore_defaults)
        row.addWidget(self.restore_color_btn)
        self.oled_link_btn = QPushButton("OPEN OLED SETTINGS")
        self.oled_link_btn.setObjectName("ghost")
        self.oled_link_btn.setCursor(Qt.PointingHandCursor)
        self.oled_link_btn.setMinimumHeight(36)
        self.oled_link_btn.clicked.connect(self._open_oled)
        row.addWidget(self.oled_link_btn)
        row.addStretch(1)
        body.addLayout(row)

        note = QLabel(
            "Digital Vibration here is a gamma/channel approximation, not a "
            "NVIDIA driver control. The original gamma table is captured before "
            "the first change and restored by RESTORE DEFAULTS or when the app "
            "quits. If the app is killed, Windows keeps the last ramp until the "
            "session ends."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    def _slider_row(self, grid: QGridLayout, row: int, label_text: str,
                    slider: QSlider, key: str, suffix: str):
        label = QLabel(label_text)
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.2, 800, spacing=1.0))
        grid.addWidget(label, row, 0)
        grid.addWidget(slider, row, 1, 1, 3)
        value = QLabel("50" + suffix)
        value.setObjectName("mono")
        value.setFont(font_for(8.2, 700, mono=True))
        self._slider_values[key] = value
        grid.addWidget(value, row, 4)

    # ------------------------------------------------------------------ sync
    def _sync_monitor_controls(self):
        self._loading = True
        try:
            config = self.monitor_config
            self.layout_combo.setCurrentText(config.layout)
            self.refresh_spin.setValue(config.refresh_timing_ms)
            self.opacity_slider.setValue(config.opacity)
            self.opacity_value.setText("%d%%" % config.opacity)
            self.lock_check.setChecked(config.lock_position)
            self.start_check.setChecked(config.show_on_start)
            self.snap_combo.setCurrentText("On" if config.edge_snap else "Off")
            for key, check in self._sensor_checks.items():
                check.setChecked(bool(config.sensors.get(key)))
            self.position_label.setText("position %d, %d" % (config.x, config.y))
            self.monitor_toggle_btn.setText(
                "HIDE MONITOR" if self._overlay is not None
                and self._overlay.isVisible() else "SHOW MONITOR"
            )
            self.monitor_pill.set_pill(
                "Monitor visible" if self._overlay is not None
                and self._overlay.isVisible() else "Monitor hidden"
            )
        finally:
            self._loading = False

    def _sync_visual_controls(self):
        self._loading = True
        try:
            config = self.visual_config
            self.filter_check.setChecked(config.filter_enabled)
            self.preset_combo.setCurrentText(config.preset)
            self.intensity_slider.setValue(config.filter_intensity)
            self.tint_slider.setValue(config.tint_opacity)
            self.dark_check.setChecked(config.dark_balance)
            self.dark_slider.setValue(config.dark_balance_strength)
            self.dark_value.setText(str(config.dark_balance_strength))
            self.vibrance_check.setChecked(config.digital_vibrance)
            self.vibrance_slider.setValue(config.digital_vibrance_strength)
            self.vibrance_value.setText(str(config.digital_vibrance_strength))
            self.channel_combo.setCurrentText(config.channel)
            self.brightness_slider.setValue(config.brightness)
            self.contrast_slider.setValue(config.contrast)
            self.gamma_slider.setValue(config.gamma)
            self.hue_slider.setValue(config.hue)
            self._slider_values["intensity"].setText(
                "%d%%" % config.filter_intensity
            )
            self._slider_values["tint"].setText(str(config.tint_opacity))
            self._slider_values["brightness"].setText(str(config.brightness))
            self._slider_values["contrast"].setText(str(config.contrast))
            self._slider_values["gamma"].setText(str(config.gamma))
            self._slider_values["hue"].setText("%d°" % config.hue)
            self._update_tint_button()
            self._update_compare()
            self.visual_pill.set_pill(
                "Visual on" if config.filter_enabled else "Visual off"
            )
            self.visual_toggle_btn.setText(
                "TURN VISUAL OFF  (Ctrl+F5)" if config.filter_enabled
                else "TOGGLE VISUAL  (Ctrl+F5)"
            )
        finally:
            self._loading = False

    def _update_tint_button(self):
        red, green, blue = vt.parse_color(self.visual_config.tint_color)
        self.tint_color_btn.setStyleSheet(
            "QPushButton { background: rgba(%d,%d,%d,0.22);"
            " border: 1px solid rgba(%d,%d,%d,0.72); border-radius: 9px;"
            " color: #F4F2FF; font-weight: 700; }"
            % (red, green, blue, red, green, blue)
        )
        self.tint_color_btn.setText("TINT  #%02X%02X%02X" % (red, green, blue))

    def _update_compare(self):
        red, green, blue, alpha = vt.preset_tint(self.visual_config)
        self.compare.set_mode(
            "tint",
            self.visual_config.filter_intensity / 100.0,
            (red, green, blue, min(60, max(8, alpha * 3))),
        )
        self.dark_compare.set_mode(
            "dark", self.visual_config.dark_balance_strength / 100.0
        )
        self.vibrance_compare.set_mode(
            "vibrance",
            self.visual_config.digital_vibrance_strength / 100.0,
        )

    # ------------------------------------------------------------------ monitor events
    def _monitor_changed(self, *_args):
        if self._loading:
            return
        config = self.monitor_config
        config.layout = self.layout_combo.currentText()
        config.refresh_timing_ms = self.refresh_spin.value()
        config.opacity = self.opacity_slider.value()
        config.lock_position = self.lock_check.isChecked()
        config.show_on_start = self.start_check.isChecked()
        config.edge_snap = self.snap_combo.currentText() == "On"
        self.opacity_value.setText("%d%%" % config.opacity)
        for key, check in self._sensor_checks.items():
            config.sensors[key] = check.isChecked()
        if self._overlay is not None:
            self._overlay.apply_config(config)
        self._refresh_preview()
        self._schedule_save()

    def _sensor_toggled(self, *_args):
        if self._loading:
            return
        for key, check in self._sensor_checks.items():
            self.monitor_config.sensors[key] = check.isChecked()
        if self._overlay is not None:
            self._overlay.apply_config(self.monitor_config)
        self._schedule_save()

    def _ensure_overlay(self) -> MonitorOverlay:
        if self._overlay is None:
            self._overlay = MonitorOverlay(self.monitor_config)
            self._overlay.geometry_changed.connect(self._overlay_moved)
        return self._overlay

    def _overlay_moved(self, x: int, y: int):
        self.monitor_config.x = int(x)
        self.monitor_config.y = int(y)
        self.position_label.setText("position %d, %d" % (x, y))
        self._schedule_save()

    def toggle_monitor(self):
        overlay = self._ensure_overlay()
        if overlay.isVisible():
            overlay.hide_overlay()
            message = "Performance monitor hidden."
        else:
            overlay.show_overlay()
            message = "Performance monitor shown. Drag it after unlocking position."
        self.monitor_config.enabled = overlay.isVisible()
        self._schedule_save()
        self._sync_monitor_controls()
        self.op.add(message, "ok")
        self.op.set_status("Monitor visible" if overlay.isVisible() else "Monitor hidden", "ok" if overlay.isVisible() else "muted")

    def _reset_fps(self):
        self.collector.reset_fps()
        if self._overlay is not None:
            self._overlay.collector.reset_fps()
        self.op.add("FPS sample history cleared.", "ok")
        self.win.toast("FPS calculation reset", "ok")

    def _open_oled(self):
        opened = False
        for target in ("ms-settings:display-advanced", "ms-settings:display"):
            try:
                os.startfile(target)
                opened = True
                break
            except OSError:
                continue
        if opened:
            self.op.add("Opened Windows display/OLED settings.", "ok")
        else:
            self.op.add("Windows display settings could not be opened.", "warn")
            QMessageBox.information(
                self, "Display settings",
                "Open Windows Settings > System > Display to reach the OLED "
                "brightness and screen-saver controls on this PC.",
            )

    # ------------------------------------------------------------------ visual events
    def _visual_slider_changed(self, *_args):
        if self._loading:
            return
        config = self.visual_config
        config.filter_intensity = self.intensity_slider.value()
        config.tint_opacity = self.tint_slider.value()
        self._slider_values["intensity"].setText("%d%%" % config.filter_intensity)
        self._slider_values["tint"].setText(str(config.tint_opacity))
        self._update_compare()
        if self._tint is not None and config.filter_enabled:
            self._tint.set_filter(config)
        self._schedule_save()

    def _preset_changed(self, name: str):
        if self._loading:
            return
        values = vt.preset_values(name)
        self.visual_config.preset = name
        self.visual_config.tint_color = str(values.get("tint", "#FFF2DE"))
        self.visual_config.tint_opacity = int(values.get("opacity", 8))
        self._loading = True
        try:
            self.tint_slider.setValue(self.visual_config.tint_opacity)
            self._slider_values["tint"].setText(
                str(self.visual_config.tint_opacity)
            )
        finally:
            self._loading = False
        self._update_tint_button()
        self._update_compare()
        if self.visual_config.filter_enabled:
            self._enable_visual()
        self._schedule_save()

    def _pick_tint(self):
        current = QColor(self.visual_config.tint_color)
        chosen = QColorDialog.getColor(current, self, "Overlay tint color")
        if not chosen.isValid():
            return
        self.visual_config.tint_color = chosen.name().upper()
        self._update_tint_button()
        self._update_compare()
        if self._tint is not None and self.visual_config.filter_enabled:
            self._tint.set_filter(self.visual_config)
        self._schedule_save()

    def _filter_toggled(self, checked: bool):
        if self._loading:
            return
        if checked:
            self._enable_visual()
        else:
            self._disable_visual()

    def _enable_visual(self):
        self.visual_config.filter_enabled = True
        self._sync_visual_controls()
        self._apply_visual(announce=True)
        self._schedule_save()

    def _disable_visual(self):
        self._loading = True
        try:
            self.visual_config.filter_enabled = False
            self.filter_check.setChecked(False)
        finally:
            self._loading = False
        self._hide_tint()
        ok, message = self.gamma.restore()
        self.op.add(
            "Visual enhancement off. " + message,
            "ok" if ok else "warn",
        )
        self._sync_visual_controls()
        self._schedule_save()

    def _reapply_visual(self):
        if self.visual_config.filter_enabled:
            self._apply_visual(announce=False)

    def _apply_visual(self, announce: bool = True):
        ok, message = self.gamma.apply(self.visual_config)
        if self._tint is None:
            self._tint = VisualTintOverlay(self.visual_config)
        self._tint.set_filter(self.visual_config)
        self._tint.show_overlay()
        if ok:
            self.gamma_pill.set_pill("Gamma applied")
            self.op.add(message, "ok")
        else:
            self.gamma_pill.set_pill("Gamma unavailable")
            self.op.add(message, "warn")
            if announce:
                self.win.toast("Visual tint is on; gamma was rejected", "warn")
        self.visual_pill.set_pill("Visual on")
        if announce:
            self.op.set_status("Visual applied", "ok")
        self._schedule_save()

    def _hide_tint(self):
        if self._tint is not None:
            self._tint.hide_overlay()
        self.visual_pill.set_pill("Visual off")

    def toggle_filter(self):
        if self.visual_config.filter_enabled:
            self._disable_visual()
        else:
            self._enable_visual()

    # ------------------------------------------------------------------ color events
    def _color_changed(self, *_args):
        if self._loading:
            return
        config = self.visual_config
        config.dark_balance = self.dark_check.isChecked()
        config.dark_balance_strength = self.dark_slider.value()
        config.digital_vibrance = self.vibrance_check.isChecked()
        config.digital_vibrance_strength = self.vibrance_slider.value()
        config.channel = self.channel_combo.currentText()
        config.brightness = self.brightness_slider.value()
        config.contrast = self.contrast_slider.value()
        config.gamma = self.gamma_slider.value()
        config.hue = self.hue_slider.value()
        self.dark_value.setText(str(config.dark_balance_strength))
        self.vibrance_value.setText(str(config.digital_vibrance_strength))
        self._slider_values["brightness"].setText(str(config.brightness))
        self._slider_values["contrast"].setText(str(config.contrast))
        self._slider_values["gamma"].setText(str(config.gamma))
        self._slider_values["hue"].setText("%d°" % config.hue)
        self._update_compare()
        self._schedule_save()

    def _reapply_color(self):
        if self.gamma.applied:
            self._apply_color()

    def _apply_color(self):
        ok, message = self.gamma.apply(self.visual_config)
        if ok:
            self.gamma_pill.set_pill("Gamma applied")
            self.op.add(message, "ok")
        else:
            self.gamma_pill.set_pill("Gamma unavailable")
            self.op.add(message, "warn")
            self.win.toast("Windows rejected the gamma change", "warn")
        self._schedule_save()

    def _restore_defaults(self):
        defaults = vt.VisualConfig()
        self.visual_config = defaults
        ok, message = self.gamma.restore()
        self._hide_tint()
        self._sync_visual_controls()
        self._update_compare()
        self._schedule_save()
        self.gamma_pill.set_pill("Gamma restored" if ok else "Restore failed")
        self.op.add(
            "Visual and color controls reset. " + message,
            "ok" if ok else "warn",
        )
        self.win.toast("Display defaults restored", "ok" if ok else "warn")

    # ------------------------------------------------------------------ data
    def _refresh_preview(self):
        try:
            snap = self.collector.snapshot()
        except Exception:
            return
        for key, label in self._preview_values.items():
            text = snap.text(key)
            tip = snap.tooltip(key)
            if key in ("cpu_model", "gpu_model"):
                tip = tip or text
                if len(text) > 23:
                    text = text[:22] + "\u2026"
            label.setText(text)
            if tip:
                label.setToolTip(tip)
        title = snap.foreground_title.strip()
        self.preview_game.setText(
            title[:46] + ("..." if len(title) > 46 else "")
            if title else "No foreground window"
        )
        self.preview_api.setText(
            "Graphics API: %s · GPU: %s" % (snap.graphics_api, snap.gpu_model)
        )
        if self._overlay is not None and self._overlay.isVisible():
            self.monitor_pill.set_pill("Monitor visible")
            self.monitor_toggle_btn.setText("HIDE MONITOR")
        else:
            self.monitor_pill.set_pill("Monitor hidden")
            self.monitor_toggle_btn.setText("SHOW MONITOR")

    def _schedule_save(self):
        if not self._loading:
            self._save_timer.start()

    def _save_now(self):
        pm.save_config(self.monitor_config)
        vt.save_config(self.visual_config)

    # ------------------------------------------------------------------ lifecycle
    def _update_hotkey_label(self):
        try:
            status = self.win.hotkey_status()
        except Exception:
            return
        available = []
        missing = []
        for key, label in (
            ("settings", "Ctrl+Shift+Tab settings"),
            ("monitor", "Ctrl+F10 monitor"),
            ("filter", "Ctrl+F5 filter"),
        ):
            (available if status.get(key) else missing).append(label)
        if missing:
            self.hotkey_label.setText(
                "Hotkeys unavailable or already used by another app: "
                + ", ".join(missing)
            )
        else:
            self.hotkey_label.setText(
                "Hotkeys: " + " · ".join(available)
            )

    def on_shown(self):
        self._update_hotkey_label()
        self._refresh_preview()
        if not self._preview_timer.isActive():
            self._preview_timer.start()
        if (
            self.monitor_config.show_on_start
            and (self._overlay is None or not self._overlay.isVisible())
        ):
            self._ensure_overlay().show_overlay()
            self.monitor_config.enabled = True
            self._sync_monitor_controls()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._preview_timer.isActive():
            self._preview_timer.start()

    def hideEvent(self, event):
        self._preview_timer.stop()
        super().hideEvent(event)

    def stop_overlays(self):
        """Restore real display state and hide windows when quitting."""
        if self._overlay is not None:
            self._overlay.stop()
            self._overlay = None
        self._hide_tint()
        if self._tint is not None:
            self._tint.close()
            self._tint = None
        self.gamma.restore()
        self.collector.close()
        self._preview_timer.stop()
        self._save_timer.stop()
        pm.save_config(self.monitor_config)
        vt.save_config(self.visual_config)
