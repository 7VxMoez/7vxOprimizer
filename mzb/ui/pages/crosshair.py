"""Crosshair page: on-screen aim dot / cross with shapes, sizes and colours."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from ...engine import crosshair as ch
from ..crosshair_overlay import CrosshairOverlay, CrosshairPreview
from ..hotkey_field import HotkeyField
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for
from . import BasePage, page_root


def _eyebrow(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("eyebrow")
    label.setFont(font_for(7.8, 800, spacing=1.4))
    return label


class _PresetTile(QPushButton):
    """A clickable gallery tile that previews one ready-made crosshair."""

    def __init__(self, name: str, config: ch.CrosshairConfig, parent=None):
        super().__init__(parent)
        self.name = name
        self.setObjectName("ghost")
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setFixedSize(112, 112)
        self.setToolTip(name)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 4)
        lay.setSpacing(2)
        self.preview = CrosshairPreview(config, 70)
        lay.addWidget(self.preview, 1)
        label = QLabel(name)
        label.setAlignment(Qt.AlignCenter)
        label.setObjectName("faint")
        label.setFont(font_for(7.4, 700))
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(label)


class _Swatch(QPushButton):
    def __init__(self, name: str, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(30, 30)
        self.setToolTip(name)
        self.setCheckable(True)
        self._paint(False)

    def _paint(self, selected: bool):
        border = "#FFFFFF" if selected else "rgba(255,255,255,0.18)"
        self.setStyleSheet(
            "QPushButton { background: %s; border: 2px solid %s; border-radius: 15px; }"
            % (self.color, border)
        )

    def set_selected(self, selected: bool):
        self.setChecked(selected)
        self._paint(selected)


class CrosshairPage(BasePage):
    nav_id = "crosshair"
    title = "Crosshair"
    subtitle = "An aim mark drawn over the screen - shapes, sizes and colours"

    def __init__(self, win):
        super().__init__(win)
        self.config = ch.load_config()
        self.overlay: CrosshairOverlay | None = None
        self._loading = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(lambda: ch.save_config(self.config))
        self._build_ui()
        self._sync()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        _, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "Crosshair",
            "A click-through window that sits on top of GameLoop. It never reads "
            "or changes the game.",
            icon="crosshair",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_gallery())
        lay.addWidget(self._build_editor())
        lay.addWidget(self._build_placement())
        self.op = OperationPanel("CROSSHAIR LOG")
        lay.addWidget(self.op)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_hero(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(20)
        self.preview = CrosshairPreview(self.config, 168)
        self.preview.setFixedSize(168, 168)
        row.addWidget(self.preview)
        mid = QVBoxLayout()
        mid.setSpacing(6)
        mid.addWidget(_eyebrow("LIVE PREVIEW"))
        self.status_pill = Pill("Hidden")
        mid.addWidget(self.status_pill, 0, Qt.AlignLeft)
        self.summary = QLabel("")
        self.summary.setObjectName("sub")
        self.summary.setFont(font_for(9.0, 600))
        self.summary.setWordWrap(True)
        mid.addWidget(self.summary)
        self.target_label = QLabel("")
        self.target_label.setObjectName("faint")
        self.target_label.setFont(font_for(8.0, 500))
        mid.addWidget(self.target_label)
        mid.addStretch(1)
        row.addLayout(mid, 1)
        right = QVBoxLayout()
        right.addStretch(1)
        self.toggle_btn = GlowButton("Show crosshair", size=(230, 48))
        self.toggle_btn.set_glyph("crosshair")
        self.toggle_btn.clicked.connect(self.toggle_overlay)
        right.addWidget(self.toggle_btn)
        self.hotkey_field = HotkeyField(self.win, "crosshair", "Show / hide shortcut",
                                        self.config.hotkey)
        self.hotkey_field.changed.connect(self._hotkey_changed)
        right.addWidget(self.hotkey_field)
        right.addStretch(1)
        row.addLayout(right)
        body.addLayout(row)
        return panel

    def _build_gallery(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("STYLE GALLERY"))
        hint = QLabel("Pick a ready-made design, then fine-tune it below.")
        hint.setObjectName("faint")
        hint.setFont(font_for(8.2, 500))
        body.addWidget(hint)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.tiles: list[_PresetTile] = []
        for index, name in enumerate(ch.PRESETS):
            cfg = ch.CrosshairConfig()
            cfg.apply_preset(name)
            tile = _PresetTile(name, cfg)
            tile.clicked.connect(lambda _checked=False, n=name: self._apply_preset(n))
            self.tiles.append(tile)
            grid.addWidget(tile, index // 6, index % 6)
        grid.setColumnStretch(6, 1)
        body.addLayout(grid)
        return panel

    def _slider(self, low: int, high: int) -> tuple[QSlider, QLabel]:
        slider = QSlider(Qt.Horizontal)
        slider.setRange(low, high)
        slider.valueChanged.connect(self._changed)
        value = QLabel("")
        value.setObjectName("mono")
        value.setFont(font_for(8.2, 700, mono=True))
        value.setMinimumWidth(44)
        return slider, value

    def _build_editor(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("DESIGN"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)

        def label(text):
            item = QLabel(text)
            item.setObjectName("sub")
            item.setFont(font_for(8.6, 700))
            return item

        self.shape_combo = QComboBox()
        for key, name in ch.SHAPES.items():
            self.shape_combo.addItem(name, key)
        self.shape_combo.currentIndexChanged.connect(self._changed)
        grid.addWidget(label("Shape"), 0, 0)
        grid.addWidget(self.shape_combo, 0, 1, 1, 2)

        self.size_slider, self.size_value = self._slider(1, 120)
        self.thick_slider, self.thick_value = self._slider(1, 12)
        self.gap_slider, self.gap_value = self._slider(0, 60)
        self.dot_slider, self.dot_value = self._slider(1, 16)
        self.opacity_slider, self.opacity_value = self._slider(10, 100)
        self.outline_slider, self.outline_value = self._slider(1, 4)
        rows = (
            ("Size", self.size_slider, self.size_value),
            ("Thickness", self.thick_slider, self.thick_value),
            ("Gap from centre", self.gap_slider, self.gap_value),
        )
        for row, (text, slider, value) in enumerate(rows, start=1):
            grid.addWidget(label(text), row, 0)
            grid.addWidget(slider, row, 1)
            grid.addWidget(value, row, 2)
        rows = (
            ("Centre dot size", self.dot_slider, self.dot_value),
            ("Opacity", self.opacity_slider, self.opacity_value),
            ("Outline width", self.outline_slider, self.outline_value),
        )
        for row, (text, slider, value) in enumerate(rows, start=1):
            grid.addWidget(label(text), row, 3)
            grid.addWidget(slider, row, 4)
            grid.addWidget(value, row, 5)

        self.dot_check = QCheckBox("Centre dot")
        self.dot_check.setCursor(Qt.PointingHandCursor)
        self.dot_check.toggled.connect(self._changed)
        grid.addWidget(self.dot_check, 0, 3)
        self.outline_check = QCheckBox("Black outline (easier to see)")
        self.outline_check.setCursor(Qt.PointingHandCursor)
        self.outline_check.toggled.connect(self._changed)
        grid.addWidget(self.outline_check, 0, 4, 1, 2)
        body.addLayout(grid)

        body.addWidget(_eyebrow("COLOUR"))
        swatches = QHBoxLayout()
        swatches.setSpacing(8)
        self.swatches: list[_Swatch] = []
        for name, color in ch.COLORS.items():
            swatch = _Swatch(name, color)
            swatch.clicked.connect(lambda _checked=False, c=color: self._set_color(c))
            self.swatches.append(swatch)
            swatches.addWidget(swatch)
        self.custom_btn = QPushButton("Custom...")
        self.custom_btn.setObjectName("ghost")
        self.custom_btn.setCursor(Qt.PointingHandCursor)
        self.custom_btn.setFixedHeight(30)
        self.custom_btn.clicked.connect(self._pick_color)
        swatches.addWidget(self.custom_btn)
        self.outline_color_btn = QPushButton("Outline colour...")
        self.outline_color_btn.setObjectName("ghost")
        self.outline_color_btn.setCursor(Qt.PointingHandCursor)
        self.outline_color_btn.setFixedHeight(30)
        self.outline_color_btn.clicked.connect(self._pick_outline)
        swatches.addWidget(self.outline_color_btn)
        swatches.addStretch(1)
        body.addLayout(swatches)
        return panel

    def _build_placement(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("PLACEMENT"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)

        def label(text):
            item = QLabel(text)
            item.setObjectName("sub")
            item.setFont(font_for(8.6, 700))
            return item

        self.monitor_combo = QComboBox()
        self.monitor_combo.currentIndexChanged.connect(self._changed)
        grid.addWidget(label("Monitor"), 0, 0)
        grid.addWidget(self.monitor_combo, 0, 1, 1, 2)
        self.offx_slider, self.offx_value = self._slider(-200, 200)
        self.offy_slider, self.offy_value = self._slider(-200, 200)
        grid.addWidget(label("Move left / right"), 1, 0)
        grid.addWidget(self.offx_slider, 1, 1)
        grid.addWidget(self.offx_value, 1, 2)
        grid.addWidget(label("Move up / down"), 1, 3)
        grid.addWidget(self.offy_slider, 1, 4)
        grid.addWidget(self.offy_value, 1, 5)
        self.follow_check = QCheckBox("Centre on the GameLoop game area when it is in front")
        self.follow_check.setCursor(Qt.PointingHandCursor)
        self.follow_check.toggled.connect(self._changed)
        grid.addWidget(self.follow_check, 2, 0, 1, 3)
        self.only_check = QCheckBox("Only show while GameLoop is in front")
        self.only_check.setCursor(Qt.PointingHandCursor)
        self.only_check.toggled.connect(self._changed)
        grid.addWidget(self.only_check, 2, 3, 1, 3)
        self.capture_check = QCheckBox("Hide from screenshots and recordings")
        self.capture_check.setCursor(Qt.PointingHandCursor)
        self.capture_check.toggled.connect(self._changed)
        grid.addWidget(self.capture_check, 3, 0, 1, 3)
        self.center_btn = QPushButton("Reset position")
        self.center_btn.setObjectName("ghost")
        self.center_btn.setCursor(Qt.PointingHandCursor)
        self.center_btn.setFixedHeight(32)
        self.center_btn.clicked.connect(self._reset_offset)
        grid.addWidget(self.center_btn, 3, 3)
        body.addLayout(grid)
        note = QLabel(
            "Works with GameLoop in a window or borderless full screen. Games in "
            "exclusive full screen can draw over any overlay."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    # ------------------------------------------------------------------ sync
    def _fill_monitors(self):
        self.monitor_combo.blockSignals(True)
        self.monitor_combo.clear()
        primary = QGuiApplication.primaryScreen()
        self.monitor_combo.addItem("Main monitor", "")
        for number, screen in enumerate(QGuiApplication.screens(), 1):
            geo = screen.geometry()
            dpr = screen.devicePixelRatio() or 1.0
            self.monitor_combo.addItem(
                "%s  -  %dx%d%s" % (
                    screen.name().replace("\\\\.\\", "") or "Monitor %d" % number,
                    int(geo.width() * dpr), int(geo.height() * dpr),
                    "  (main)" if screen is primary else "",
                ),
                screen.name(),
            )
        index = self.monitor_combo.findData(self.config.monitor)
        self.monitor_combo.setCurrentIndex(max(0, index))
        self.monitor_combo.blockSignals(False)

    def _sync(self):
        self._loading = True
        try:
            config = self.config
            self._fill_monitors()
            self.shape_combo.setCurrentIndex(max(0, self.shape_combo.findData(config.shape)))
            self.size_slider.setValue(config.size)
            self.thick_slider.setValue(config.thickness)
            self.gap_slider.setValue(config.gap)
            self.dot_slider.setValue(config.dot_size)
            self.opacity_slider.setValue(config.opacity)
            self.outline_slider.setValue(config.outline_width)
            self.dot_check.setChecked(config.dot)
            self.outline_check.setChecked(config.outline)
            self.offx_slider.setValue(max(-200, min(200, config.offset_x)))
            self.offy_slider.setValue(max(-200, min(200, config.offset_y)))
            self.follow_check.setChecked(config.follow_gameloop)
            self.only_check.setChecked(config.only_gameloop)
            self.capture_check.setChecked(config.hide_from_capture)
        finally:
            self._loading = False
        self._refresh_labels()

    def _refresh_labels(self):
        config = self.config
        self.size_value.setText("%d px" % config.size)
        self.thick_value.setText("%d px" % config.thickness)
        self.gap_value.setText("%d px" % config.gap)
        self.dot_value.setText("%d px" % config.dot_size)
        self.opacity_value.setText("%d%%" % config.opacity)
        self.outline_value.setText("%d px" % config.outline_width)
        self.offx_value.setText("%+d" % config.offset_x)
        self.offy_value.setText("%+d" % config.offset_y)
        color_name = next(
            (name for name, value in ch.COLORS.items() if value.upper() == config.color.upper()),
            config.color,
        )
        self.summary.setText("%s  ·  %s  ·  %d px" % (
            ch.SHAPES.get(config.shape, config.shape), color_name, config.size,
        ))
        for swatch in self.swatches:
            swatch.set_selected(swatch.color.upper() == config.color.upper())
        self.preview.set_config(config)
        visible = self.overlay is not None and self.overlay.active()
        self.status_pill.set_pill("Shown" if visible else "Hidden")
        self.toggle_btn.setText("Hide crosshair" if visible else "Show crosshair")
        if visible and self.overlay is not None:
            self.target_label.setText("Centred on: %s" % self.overlay.target_text)
        else:
            self.target_label.setText("")

    def _changed(self, *_args):
        if self._loading:
            return
        config = self.config
        config.shape = str(self.shape_combo.currentData() or "cross_dot")
        config.size = self.size_slider.value()
        config.thickness = self.thick_slider.value()
        config.gap = self.gap_slider.value()
        config.dot_size = self.dot_slider.value()
        config.opacity = self.opacity_slider.value()
        config.outline_width = self.outline_slider.value()
        config.dot = self.dot_check.isChecked()
        config.outline = self.outline_check.isChecked()
        config.monitor = str(self.monitor_combo.currentData() or "")
        config.offset_x = self.offx_slider.value()
        config.offset_y = self.offy_slider.value()
        config.follow_gameloop = self.follow_check.isChecked()
        config.only_gameloop = self.only_check.isChecked()
        config.hide_from_capture = self.capture_check.isChecked()
        for tile in self.tiles:
            tile.setChecked(False)
        self._apply()

    def _apply(self):
        if self.overlay is not None:
            self.overlay.apply_config(self.config)
        self._refresh_labels()
        self._save_timer.start()

    def _apply_preset(self, name: str):
        self.config.apply_preset(name)
        for tile in self.tiles:
            tile.setChecked(tile.name == name)
        self._sync()
        self._apply()
        self.op.add("Style: %s" % name, "ok")

    def _set_color(self, color: str):
        self.config.color = color
        self._apply()

    def _pick_color(self):
        color = QColorDialog.getColor(QColor(self.config.color), self, "Crosshair colour")
        if color.isValid():
            self._set_color(color.name().upper())

    def _pick_outline(self):
        color = QColorDialog.getColor(QColor(self.config.outline_color), self, "Outline colour")
        if color.isValid():
            self.config.outline_color = color.name().upper()
            self._apply()

    def _reset_offset(self):
        self.config.offset_x = 0
        self.config.offset_y = 0
        self._sync()
        self._apply()

    def _hotkey_changed(self, text: str):
        self.config.hotkey = text
        ch.save_config(self.config)

    # ------------------------------------------------------------------ overlay
    def _ensure_overlay(self) -> CrosshairOverlay:
        if self.overlay is None:
            self.overlay = CrosshairOverlay(self.config)
        return self.overlay

    def toggle_overlay(self):
        overlay = self._ensure_overlay()
        if overlay.active():
            overlay.hide_overlay()
            self.config.enabled = False
            self.op.add("Crosshair hidden", "warn")
        else:
            overlay.show_overlay()
            self.config.enabled = True
            self.op.add("Crosshair shown - %s" % overlay.target_text, "ok")
        ch.save_config(self.config)
        self._refresh_labels()
        self.win.toast("Crosshair %s" % ("on" if self.config.enabled else "off"),
                       "ok" if self.config.enabled else "muted")

    def start_from_saved(self):
        overlay = self._ensure_overlay()
        if not overlay.active():
            overlay.show_overlay()
        self._refresh_labels()

    def on_shown(self):
        self._loading = True
        try:
            self._fill_monitors()
        finally:
            self._loading = False
        self.hotkey_field.refresh_state()
        self._refresh_labels()

    def stop_overlays(self):
        if self.overlay is not None:
            self.overlay.hide_overlay()
