"""GameLoop Settings page backed by the real client registry values."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ...engine import gameloop_settings as gls
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for,
)
from . import BasePage, page_root


class GameLoopSettingsPage(BasePage):
    nav_id = "gameloop_settings"
    title = "GameLoop Settings"
    subtitle = (
        "General, display, audio, device, resolution, quality and FPS \u2014 "
        "real registry values with exact restore"
    )

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._loading = False
        self._dirty = False
        self._current: gls.GameLoopState | None = None
        self._panels: list[Panel] = []
        self._model_presets: list[gls.ModelPreset] = []
        self._resolution_map: dict[str, tuple[int, int]] = {}
        self._build_ui()
        # Keep the curated phone list useful even if GameLoop's registry is
        # unavailable.  A failed read should disable applying settings, but it
        # should not leave the model selector blank.
        self._populate_models(gls.GameLoopState())
        self._refresh()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "GAMELOOP SETTINGS",
            "These are the real values the installed GameLoop client reads. "
            "Only changed values are written, every write is read back, and "
            "the exact previous values stay in a restore stack.",
        ))

        top = QHBoxLayout()
        top.setSpacing(10)
        self.state_pill = Pill("Reading")
        self.backup_note = QLabel("Reading GameLoop values...")
        self.backup_note.setObjectName("faint")
        self.backup_note.setFont(font_for(8.0, 500))
        self.backup_note.setWordWrap(True)
        top.addWidget(self.state_pill)
        top.addWidget(self.backup_note, 1)
        self.restore_btn = QPushButton("RESTORE LAST APPLIED")
        self.restore_btn.setObjectName("ghost")
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.setFixedHeight(30)
        self.restore_btn.setFont(font_for(8.0, 700))
        self.restore_btn.clicked.connect(self._restore_last)
        top.addWidget(self.restore_btn)
        self.refresh_btn = QPushButton("REFRESH FROM REGISTRY")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setFixedHeight(30)
        self.refresh_btn.setFont(font_for(8.0, 700))
        self.refresh_btn.clicked.connect(self._refresh)
        top.addWidget(self.refresh_btn)
        lay.addLayout(top)

        self._build_general(lay)
        self._build_engine(lay)
        self._build_audio(lay)
        self._build_device(lay)
        self._build_game(lay)

        self.op = OperationPanel("APPLY LOG")
        lay.addWidget(self.op)

        apply_row = QHBoxLayout()
        self.apply_btn = GlowButton("APPLY GAMELOOP SETTINGS")
        self.apply_btn.setMinimumHeight(44)
        self.apply_btn.clicked.connect(self._apply)
        apply_row.addWidget(self.apply_btn, 1)
        lay.addLayout(apply_row)

        note = QLabel(
            "One Apply action writes only changed values. Auto-start is the "
            "only machine-wide value and may show one Windows UAC prompt. "
            "Restart GameLoop after applying so the engine, audio, resolution "
            "and device changes are picked up."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        lay.addWidget(note)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

        self._wire(self.auto_start)
        self._wire(self.hide_watermark)
        self._wire(self.dpi_aware)
        self._wire(self.preorder_auto_download)
        self._wire(self.language)
        self._wire(self.region)
        self._wire(self.render_mode)
        self._wire(self.anti_aliasing)
        self._wire(self.shader_cache)
        self._wire(self.local_shader_cache)
        self._wire(self.gpu_priority)
        self._wire(self.render_optimize)
        self._wire(self.vsync)
        self._wire(self.memory)
        self._wire(self.cpu)
        self._wire(self.vm_dpi)
        self._wire(self.width)
        self._wire(self.height)
        self._wire(self.audio_channel)
        self._wire(self.render_endpoint)
        self._wire(self.capture_endpoint)
        self._wire(self.manufacturer)
        self._wire(self.model)
        self._wire(self.game_definition)
        self._wire(self.game_quality)
        self._wire(self.game_fps)

    def _section(self, title: str, subtitle: str):
        panel = Panel()
        body = panel.body()
        body.setSpacing(7)
        head = QHBoxLayout()
        eyebrow = QLabel(title.upper())
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(8.2, 800, spacing=1.3))
        head.addWidget(eyebrow)
        head.addStretch(1)
        body.addLayout(head)
        sub = QLabel(subtitle)
        sub.setObjectName("sub")
        sub.setFont(font_for(8.5, 500))
        sub.setWordWrap(True)
        body.addWidget(sub)
        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        body.addLayout(grid)
        self._panels.append(panel)
        return panel, body, grid

    @staticmethod
    def _cell(label: str, widget: QWidget, hint: str = "") -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        title = QLabel(label)
        title.setObjectName("sub")
        title.setFont(font_for(8.6, 700))
        v.addWidget(title)
        v.addWidget(widget)
        if hint:
            note = QLabel(hint)
            note.setObjectName("faint")
            note.setFont(font_for(7.8, 500))
            note.setWordWrap(True)
            v.addWidget(note)
        return box

    @staticmethod
    def _check_cell(checkbox: QCheckBox, hint: str = "") -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        checkbox.setFont(font_for(9.0, 600))
        v.addWidget(checkbox)
        if hint:
            note = QLabel(hint)
            note.setObjectName("faint")
            note.setFont(font_for(7.8, 500))
            note.setWordWrap(True)
            v.addWidget(note)
        return box

    @staticmethod
    def _fill_combo(combo: QComboBox, items) -> None:
        combo.clear()
        for value, label in items:
            combo.addItem(str(label), value)

    def _build_general(self, lay) -> None:
        panel, body, grid = self._section(
            "GENERAL",
            "GameLoop Basic tab. Auto-start is stored machine-wide; the rest "
            "are per-user values.",
        )
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.setInsertPolicy(QComboBox.NoInsert)
        self.language.setMinimumHeight(30)
        for code, label in gls.LANGUAGE_PRESETS:
            self.language.addItem("%s (%s)" % (label, code), code)
        self.region = QComboBox()
        self.region.setMinimumHeight(30)
        for code, label in gls.REGION_PRESETS:
            self.region.addItem("%s (%s)" % (label, code), code)
        self.auto_start = QCheckBox("Run GameLoop at Windows startup")
        self.hide_watermark = QCheckBox("Hide advanced watermarks")
        self.dpi_aware = QCheckBox("Best fixed window ratio (DPI aware)")
        self.preorder_auto_download = QCheckBox("Auto download reserved game")

        grid.addWidget(self._cell(
            "Language", self.language,
            "Common GameLoop language codes. You may type another exact code.",
        ), 0, 0)
        grid.addWidget(self._cell(
            "Country / District", self.region,
            "Writes GameLoop's Region code. The display country cache is not changed.",
        ), 0, 1)
        grid.addWidget(self._check_cell(
            self.auto_start,
            "Machine-wide AppMarket AutoStart value. May show one UAC prompt.",
        ), 1, 0)
        grid.addWidget(self._check_cell(
            self.hide_watermark,
            "Hides the advanced GameLoop watermark overlays.",
        ), 1, 1)
        grid.addWidget(self._check_cell(
            self.dpi_aware,
            "GameLoop's own 'Best fixed window ratio' value.",
        ), 2, 0)
        grid.addWidget(self._check_cell(
            self.preorder_auto_download,
            "GameLoop's reserved-game pre-download option.",
        ), 2, 1)
        lay.addWidget(panel)

    def _build_engine(self, lay) -> None:
        panel, body, grid = self._section(
            "SCREEN & ENGINE",
            "Renderer, anti-aliasing, caches, GPU priority, memory, CPU, DPI, "
            "and the real VM display size.",
        )
        self.render_mode = QComboBox()
        self.render_mode.setMinimumHeight(30)
        self._fill_combo(self.render_mode, gls.RENDER_MODES)
        self.anti_aliasing = QComboBox()
        self.anti_aliasing.setMinimumHeight(30)
        self._fill_combo(self.anti_aliasing, gls.FXAA_PRESETS)
        self.memory = QComboBox()
        self.memory.setMinimumHeight(30)
        self._fill_combo(self.memory, gls.MEMORY_PRESETS)
        self.cpu = QComboBox()
        self.cpu.setMinimumHeight(30)
        self._fill_combo(self.cpu, gls.CPU_PRESETS)
        self.vm_dpi = QComboBox()
        self.vm_dpi.setMinimumHeight(30)
        self._fill_combo(self.vm_dpi, gls.VM_DPI_PRESETS)

        self.shader_cache = QCheckBox("Enable rendering cache")
        self.local_shader_cache = QCheckBox("Force global rendering cache")
        self.gpu_priority = QCheckBox("Prioritize dedicated GPU")
        self.render_optimize = QCheckBox("Enable rendering optimization")
        self.vsync = QCheckBox("Enable vertical sync")

        self.res_preset = QComboBox()
        self.res_preset.setMinimumHeight(30)
        self.res_preset.addItem("Custom resolution", "")
        for label, width, height in gls.RESOLUTION_PRESETS:
            key = "%dx%d" % (width, height)
            self._resolution_map[key] = (width, height)
            self.res_preset.addItem(label, key)
        self.width = QSpinBox()
        self.width.setRange(320, 7680)
        self.width.setSuffix(" px")
        self.width.setKeyboardTracking(False)
        self.height = QSpinBox()
        self.height.setRange(240, 4320)
        self.height.setSuffix(" px")
        self.height.setKeyboardTracking(False)
        self.width.setMinimumHeight(30)
        self.height.setMinimumHeight(30)
        self.res_preset.currentIndexChanged.connect(self._on_res_preset)
        self.width.valueChanged.connect(self._on_res_spin)
        self.height.valueChanged.connect(self._on_res_spin)

        res_row = QWidget()
        res_lay = QHBoxLayout(res_row)
        res_lay.setContentsMargins(0, 0, 0, 0)
        res_lay.setSpacing(7)
        res_lay.addWidget(self.res_preset, 1)
        res_lay.addWidget(QLabel("W"))
        res_lay.addWidget(self.width)
        res_lay.addWidget(QLabel("H"))
        res_lay.addWidget(self.height)

        grid.addWidget(self._cell(
            "Screen rendering mode", self.render_mode,
            "DirectX+ matches GameLoop's verified current path. OpenGL+ is a "
            "legacy override and this build may still choose DirectX+. Auto "
            "removes both explicit overrides.",
        ), 0, 0)
        grid.addWidget(self._cell("Anti-aliasing", self.anti_aliasing), 0, 1)
        grid.addWidget(self._cell("Memory", self.memory), 1, 0)
        grid.addWidget(self._cell("Processor", self.cpu), 1, 1)
        grid.addWidget(self._cell("Screen DPI", self.vm_dpi), 2, 0)
        grid.addWidget(self._cell(
            "GameLoop VM resolution", res_row,
            "Writes VMResWidth and VMResHeight. Restart GameLoop to apply.",
        ), 2, 1)
        grid.addWidget(self._check_cell(self.shader_cache), 3, 0)
        grid.addWidget(self._check_cell(self.local_shader_cache), 3, 1)
        grid.addWidget(self._check_cell(self.gpu_priority), 4, 0)
        grid.addWidget(self._check_cell(self.render_optimize), 4, 1)
        grid.addWidget(self._check_cell(self.vsync), 5, 0)
        lay.addWidget(panel)

    def _build_audio(self, lay) -> None:
        panel, body, grid = self._section(
            "AUDIO",
            "WaveOut or DirectSound plus real Windows MMDevice playback and "
            "recording endpoints.",
        )
        self.audio_channel = QComboBox()
        self.audio_channel.setMinimumHeight(30)
        self._fill_combo(self.audio_channel, gls.AUDIO_CHANNELS)
        self.render_endpoint = QComboBox()
        self.render_endpoint.setMinimumHeight(30)
        self.render_endpoint.setMinimumWidth(320)
        self.capture_endpoint = QComboBox()
        self.capture_endpoint.setMinimumHeight(30)
        self.capture_endpoint.setMinimumWidth(320)
        self.audio_note = QLabel("Reading Windows audio endpoints...")
        self.audio_note.setObjectName("faint")
        self.audio_note.setFont(font_for(7.9, 500))
        self.audio_note.setWordWrap(True)
        self.audio_refresh_btn = QPushButton("RESCAN AUDIO DEVICES")
        self.audio_refresh_btn.setObjectName("ghost")
        self.audio_refresh_btn.setCursor(Qt.PointingHandCursor)
        self.audio_refresh_btn.setFixedHeight(29)
        self.audio_refresh_btn.setFont(font_for(7.9, 700))
        self.audio_refresh_btn.clicked.connect(self._rescan_audio_endpoints)

        grid.addWidget(self._cell("Audio channel", self.audio_channel), 0, 0)
        grid.addWidget(self._cell(
            "Playback device", self.render_endpoint,
            "Only active Windows render endpoints are listed.",
        ), 0, 1)
        grid.addWidget(self._cell(
            "Recording device", self.capture_endpoint,
            "Only active Windows capture endpoints are listed.",
        ), 1, 0, 1, 2)
        grid.addWidget(self.audio_note, 2, 0, 1, 2)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.audio_refresh_btn)
        body.addLayout(actions)
        lay.addWidget(panel)

    def _build_device(self, lay) -> None:
        panel, body, grid = self._section(
            "DEVICE / MODEL",
            "GameLoop's custom phone identity. Choose a real preset or type "
            "the exact manufacturer and model.",
        )
        self.model_preset = QComboBox()
        self.model_preset.setMinimumHeight(30)
        self.model_preset.currentIndexChanged.connect(self._on_model_preset)
        self.manufacturer = QLineEdit()
        self.manufacturer.setPlaceholderText("e.g. SAMSUNG S24 ULTRA")
        self.manufacturer.setMinimumHeight(30)
        self.model = QLineEdit()
        self.model.setPlaceholderText("e.g. 22081212C")
        self.model.setMinimumHeight(30)
        self.manufacturer.textChanged.connect(self._on_model_edit)
        self.model.textChanged.connect(self._on_model_edit)
        self.phone_device_label = QLabel("GameLoop VMPhoneDevice reference: -")
        self.phone_device_label.setObjectName("faint")
        self.phone_device_label.setFont(font_for(7.9, 500))
        self.phone_device_label.setWordWrap(True)

        grid.addWidget(self._cell(
            "Model preset", self.model_preset,
            "Includes the requested SAMSUNG S24 ULTRA / 22081212C, additional "
            "real models, and any GameLoop phone_device.json profiles found.",
        ), 0, 0, 1, 2)
        grid.addWidget(self._cell("Custom brand", self.manufacturer), 1, 0)
        grid.addWidget(self._cell("Custom model", self.model), 1, 1)
        grid.addWidget(self.phone_device_label, 2, 0, 1, 2)
        lay.addWidget(panel)

    def _build_game(self, lay) -> None:
        panel, body, grid = self._section(
            "PUBG MOBILE GRAPHICS",
            "GameLoop's published Game Definition, Graphics Quality, and FPS "
            "controls for com.tencent.ig.",
        )
        self.game_definition = QComboBox()
        self.game_definition.setMinimumHeight(30)
        self._fill_combo(self.game_definition, gls.GAME_DEFINITIONS)
        self.game_quality = QComboBox()
        self.game_quality.setMinimumHeight(30)
        self._fill_combo(self.game_quality, gls.GAME_QUALITY_PRESETS)
        self.game_fps = QComboBox()
        self.game_fps.setMinimumHeight(30)
        self._fill_combo(self.game_fps, gls.GAME_FPS_PRESETS)

        grid.addWidget(self._cell(
            "Game definition", self.game_definition,
            "SD 720p default, HD 1080p for GTX 660+, FHD 2K for GTX 1060+.",
        ), 0, 0)
        grid.addWidget(self._cell(
            "Graphics quality", self.game_quality,
            "GameLoop values: Automatic, Smooth, Balanced, HD.",
        ), 0, 1)
        grid.addWidget(self._cell(
            "FPS", self.game_fps,
            "Writes com.tencent.ig_FPSLevel. The game may clamp a value on "
            "unsupported hardware; this is a request, not a measured frame rate.",
        ), 1, 0)
        note = QLabel(
            "These three values take effect the next time you enter the game. "
            "High values can be unstable. No FPS number is measured or promised."
        )
        note.setObjectName("faint")
        note.setFont(font_for(7.9, 500))
        note.setWordWrap(True)
        grid.addWidget(note, 1, 1)
        lay.addWidget(panel)

    # ------------------------------------------------------------------ state
    def _wire(self, widget) -> None:
        if isinstance(widget, QCheckBox):
            widget.toggled.connect(self._mark_dirty)
        elif isinstance(widget, QComboBox):
            widget.currentIndexChanged.connect(self._mark_dirty)
            widget.currentTextChanged.connect(self._mark_dirty)
        elif isinstance(widget, QLineEdit):
            widget.textChanged.connect(self._mark_dirty)
        elif isinstance(widget, QSpinBox):
            widget.valueChanged.connect(self._mark_dirty)

    def _mark_dirty(self, *_args) -> None:
        if self._loading:
            return
        self._dirty = True
        self.state_pill.set_pill("Unsaved changes")

    @staticmethod
    def _set_combo(combo: QComboBox, value) -> None:
        index = combo.findData(value)
        if index < 0:
            combo.addItem("Current (%s)" % (value,), value)
            index = combo.count() - 1
        combo.setCurrentIndex(index)

    def _set_language(self, code: str) -> None:
        index = self.language.findData(code)
        if index < 0:
            self.language.addItem(code, code)
            index = self.language.count() - 1
        self.language.setCurrentIndex(index)

    def _language_code(self) -> str:
        text = self.language.currentText().strip()
        if text.endswith(")") and "(" in text:
            return text.rsplit("(", 1)[-1].strip(") ").strip()
        return text or "en"

    def _refresh(self) -> None:
        if self._busy:
            return
        self.state_pill.set_pill("Reading")
        try:
            current = gls.read_settings()
        except Exception as exc:
            self.state_pill.set_pill("Unreadable")
            self.backup_note.setText(str(exc))
            self.op.set_status("Could not read GameLoop values", "error")
            return
        self._current = current
        self._loading = True
        try:
            self.auto_start.setChecked(current.auto_start)
            self.hide_watermark.setChecked(current.hide_watermark)
            self.dpi_aware.setChecked(current.dpi_aware)
            self.preorder_auto_download.setChecked(current.preorder_auto_download)
            self._set_language(current.language)
            self._set_combo(self.region, current.region)
            self._set_combo(self.render_mode, current.render_mode)
            self._set_combo(self.anti_aliasing, current.anti_aliasing)
            self.shader_cache.setChecked(current.shader_cache)
            self.local_shader_cache.setChecked(current.local_shader_cache)
            self.gpu_priority.setChecked(current.gpu_priority)
            self.render_optimize.setChecked(current.render_optimize)
            self.vsync.setChecked(current.vsync)
            self._set_combo(self.memory, current.memory_mb)
            self._set_combo(self.cpu, current.cpu_count)
            self._set_combo(self.vm_dpi, current.vm_dpi)
            self.width.setValue(current.vm_width)
            self.height.setValue(current.vm_height)
            self._sync_res_preset()
            self._set_combo(self.audio_channel, current.audio_channel)
            self._populate_models(current)
            self._populate_audio(current)
            self.manufacturer.setText(current.manufacturer)
            self.model.setText(current.model)
            self.phone_device_label.setText(
                "GameLoop VMPhoneDevice reference: %s"
                % (current.phone_device or "(not set)")
            )
            self._set_combo(self.game_definition, current.game_definition)
            self._set_combo(self.game_quality, current.game_quality)
            self._set_combo(self.game_fps, current.game_fps)
        finally:
            self._loading = False
        self._dirty = False
        self.state_pill.set_pill("Ready")
        self.op.set_status("Loaded real GameLoop values from the registry", "muted")
        self._update_backup_note()

    def _update_backup_note(self) -> None:
        try:
            last = gls.last_backup()
        except Exception:
            last = None
        if last:
            count = int(last.get("count", 0) or 0)
            self.backup_note.setText(
                "Last snapshot: %s \u00b7 %d value%s. Restore puts the exact "
                "previous values back."
                % (last.get("created", "unknown time"), count,
                   "" if count == 1 else "s")
            )
            self.restore_btn.setEnabled(not self._busy)
        else:
            self.backup_note.setText(
                "No GameLoop Settings snapshot yet. The first Apply creates one."
            )
            self.restore_btn.setEnabled(False)

    def _sync_res_preset(self) -> None:
        key = "%dx%d" % (self.width.value(), self.height.value())
        index = self.res_preset.findData(key)
        if index < 0:
            index = 0
        was = self._loading
        self._loading = True
        self.res_preset.setCurrentIndex(index)
        self._loading = was

    def _on_res_preset(self, _index: int) -> None:
        if self._loading:
            return
        key = self.res_preset.currentData()
        if key and key in self._resolution_map:
            width, height = self._resolution_map[key]
            self._loading = True
            self.width.setValue(width)
            self.height.setValue(height)
            self._loading = False
            self._mark_dirty()

    def _on_res_spin(self, _value: int) -> None:
        if self._loading:
            return
        self._sync_res_preset()
        self._mark_dirty()

    def _populate_models(self, current: gls.GameLoopState) -> None:
        self._model_presets = gls.model_presets()
        combo = self.model_preset
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Custom / current values", "")
        for preset in self._model_presets:
            combo.addItem("%s \u00b7 %s" % (preset.label, preset.source), preset.key)
        key = current.manufacturer + "\x1f" + current.model
        index = combo.findData(key)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _on_model_preset(self, _index: int) -> None:
        if self._loading:
            return
        key = self.model_preset.currentData()
        if not key:
            return
        preset = next((p for p in self._model_presets if p.key == key), None)
        if preset is None:
            return
        self._loading = True
        self.manufacturer.setText(preset.manufacturer)
        self.model.setText(preset.model)
        self._loading = False
        self._mark_dirty()

    def _on_model_edit(self, *_args) -> None:
        if self._loading:
            return
        self._loading = True
        self.model_preset.setCurrentIndex(0)
        self._loading = False
        self._mark_dirty()

    def _populate_audio(self, current: gls.GameLoopState | None) -> None:
        current = current or self._current
        if current is None:
            return
        for combo, flow, active_id in (
            (self.render_endpoint, "render", current.audio_render_endpoint),
            (self.capture_endpoint, "capture", current.audio_capture_endpoint),
        ):
            previous = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("Keep current (no change)", gls.KEEP_CURRENT)
            combo.addItem("Automatic (remove endpoint override)", gls.REMOVE_OVERRIDE)
            endpoints = gls.enumerate_audio_endpoints(flow)
            for endpoint in endpoints:
                combo.addItem(endpoint.label, endpoint.id)
                combo.setItemData(combo.count() - 1, endpoint.id, Qt.ToolTipRole)
            if active_id and not any(
                combo.itemData(i) == active_id for i in range(combo.count())
            ):
                combo.addItem(
                    "Current: %s" % gls.endpoint_label(active_id), active_id
                )
            target = previous if previous is not None else active_id
            index = combo.findData(target) if target else 0
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        render = current.audio_render_endpoint or "(not set)"
        capture = current.audio_capture_endpoint or "(not set)"
        self.audio_note.setText(
            "Current playback: %s\nCurrent recording: %s"
            % (gls.endpoint_label(render), gls.endpoint_label(capture))
        )

    def _rescan_audio_endpoints(self) -> None:
        if self._busy:
            return
        if self._current is None:
            self._refresh()
            return
        self._populate_audio(self._current)
        self.win.toast("Windows audio endpoints rescanned")

    # ------------------------------------------------------------------ collect / apply
    @staticmethod
    def _combo_int(combo: QComboBox, default: int = 0) -> int:
        value = combo.currentData()
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _collect(self) -> dict:
        return {
            "auto_start": self.auto_start.isChecked(),
            "hide_watermark": self.hide_watermark.isChecked(),
            "dpi_aware": self.dpi_aware.isChecked(),
            "preorder_auto_download": self.preorder_auto_download.isChecked(),
            "language": self._language_code(),
            "region": self.region.currentData() or self.region.currentText(),
            "render_mode": self.render_mode.currentData() or "auto",
            "anti_aliasing": self._combo_int(self.anti_aliasing, 0),
            "shader_cache": self.shader_cache.isChecked(),
            "local_shader_cache": self.local_shader_cache.isChecked(),
            "gpu_priority": self.gpu_priority.isChecked(),
            "render_optimize": self.render_optimize.isChecked(),
            "vsync": self.vsync.isChecked(),
            "memory_mb": self._combo_int(self.memory, 0),
            "cpu_count": self._combo_int(self.cpu, 0),
            "vm_dpi": self._combo_int(self.vm_dpi, 320),
            "vm_width": self.width.value(),
            "vm_height": self.height.value(),
            "audio_channel": self._combo_int(self.audio_channel, 1),
            "audio_render_endpoint": self.render_endpoint.currentData(),
            "audio_capture_endpoint": self.capture_endpoint.currentData(),
            "manufacturer": self.manufacturer.text().strip(),
            "model": self.model.text().strip(),
            "game_definition": self._combo_int(self.game_definition, 0),
            "game_quality": self._combo_int(self.game_quality, -1),
            "game_fps": self._combo_int(self.game_fps, 0),
        }

    def _apply(self) -> None:
        if self._busy:
            return
        desired = self._collect()
        try:
            current = gls.read_settings()
            changes = gls.build_changes(desired, current)
        except Exception as exc:
            QMessageBox.warning(self, "GameLoop Settings", str(exc))
            return
        if not changes:
            self.win.toast("No changes to apply")
            return
        if any(change.hive.upper() == "HKLM" for change in changes):
            answer = QMessageBox.question(
                self, "Administrator permission needed",
                "Changing GameLoop's Windows auto-start value needs one UAC "
                "prompt. The other values are written directly for your user "
                "account.\n\nContinue?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return

        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying GameLoop Settings...", "accent")
        self.op.add(
            "Applying %d changed registry value%s."
            % (len(changes), "" if len(changes) == 1 else "s"), "step"
        )
        worker = self.win.start_task(
            lambda step: gls.apply_settings(desired, progress=step),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _restore_last(self) -> None:
        if self._busy:
            return
        try:
            last = gls.last_backup()
        except Exception as exc:
            QMessageBox.warning(self, "GameLoop Settings", str(exc))
            return
        if not last:
            self.win.toast("No GameLoop Settings snapshot to restore", "warn")
            return
        count = int(last.get("count", 0) or 0)
        answer = QMessageBox.question(
            self, "Restore previous GameLoop values?",
            "Restore %d value%s from %s?\n\nThis puts the exact values from "
            "before the last apply back. Windows may ask for administrator "
            "permission if the snapshot contains the auto-start value."
            % (count, "" if count == 1 else "s", last.get("created", "the backup")),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Restoring previous GameLoop values...", "accent")
        worker = self.win.start_task(
            lambda step: gls.restore_last(progress=step),
            self._on_step, self._on_restore_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_step(self, text: str) -> None:
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _on_apply_done(self, status, result) -> None:
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Apply failed", "error")
            self.op.add(str(result), "error")
            self.win.toast("GameLoop Settings were not applied", "error")
            QMessageBox.warning(self, "Apply failed", str(result))
            self._refresh()
            self.state_pill.set_pill("Failed")
            self._update_backup_note()
            return
        self.op.set_status("Applied and verified", "ok")
        self.op.add(str(result), "ok")
        self.win.toast(str(result))
        self._refresh()
        self.state_pill.set_pill("Applied")
        self._update_backup_note()

    def _on_restore_done(self, status, result) -> None:
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Restore failed", "error")
            self.op.add(str(result), "error")
            self.win.toast("Previous GameLoop values were not restored", "error")
            QMessageBox.warning(self, "Restore failed", str(result))
            self._refresh()
            self.state_pill.set_pill("Failed")
            self._update_backup_note()
            return
        self.op.set_status("Previous values restored", "ok")
        self.op.add(str(result), "ok")
        self.win.toast(str(result))
        self._refresh()
        self.state_pill.set_pill("Applied")
        self._update_backup_note()

    def _set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self.apply_btn.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.restore_btn.setEnabled(not busy and gls.last_backup() is not None)
        self.audio_refresh_btn.setEnabled(not busy)
        for panel in self._panels:
            panel.setEnabled(not busy)

    def on_shown(self):
        if not self._dirty and not self._busy:
            self._refresh()
