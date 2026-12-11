"""Mouse DPI and real Windows pointer-control page.

Windows has no generic hardware-sensor DPI API.  This page changes the real,
documented Windows pointer settings, verifies them, and keeps an exact restore
stack.  Hardware DPI and in-game sensitivity are an informational reference the
user enters; they are stored locally and never written to the system or a game.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox,
    QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from ...core.utils import data_dir
from ...engine import mouse_profiles as mp
from ...engine import mouse_settings as ms
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, nice_label
from . import BasePage, page_root


class MouseDpiPage(BasePage):
    nav_id = "mouse_dpi"
    title = "Mouse Studio"
    subtitle = "G HUB-style profiles plus verified Windows pointer settings"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._loading = False
        self._dirty = False
        self._current: ms.MouseState | None = None
        self._panels: list[Panel] = []
        self._ghub_ready = False
        self.profile_store = mp.load_store()
        self._build_ui()
        self._refresh()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "MOUSE STUDIO",
            "G HUB-style profiles with five DPI stages, polling rate, button "
            "maps, G-Shift, sensor/HITS/lighting notes and game profiles. "
            "Hardware-only values are stored locally and clearly labelled; "
            "the Windows pointer values below are real and verified.",
        ))

        top = QHBoxLayout()
        top.setSpacing(10)
        self.state_pill = Pill("Reading")
        self.backup_note = QLabel("Reading mouse settings...")
        self.backup_note.setObjectName("faint")
        self.backup_note.setFont(font_for(8.0, 500))
        self.backup_note.setWordWrap(True)
        top.addWidget(self.state_pill)
        top.addWidget(self.backup_note, 1)
        self.restore_btn = QPushButton("Restore last applied")
        self.restore_btn.setObjectName("ghost")
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.setFixedHeight(30)
        self.restore_btn.setFont(font_for(8.0, 700))
        self.restore_btn.clicked.connect(self._restore_last)
        top.addWidget(self.restore_btn)
        self.refresh_btn = QPushButton("Refresh from Windows")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setFixedHeight(30)
        self.refresh_btn.setFont(font_for(8.0, 700))
        self.refresh_btn.clicked.connect(self._refresh)
        top.addWidget(self.refresh_btn)
        lay.addLayout(top)

        self._build_ghub(lay)
        self._build_pointer(lay)
        self._build_click(lay)
        self._build_live(lay)

        self.op = OperationPanel("APPLY LOG")
        lay.addWidget(self.op)

        apply_row = QHBoxLayout()
        self.defaults_btn = QPushButton("Windows defaults")
        self.defaults_btn.setObjectName("ghost")
        self.defaults_btn.setCursor(Qt.PointingHandCursor)
        self.defaults_btn.setMinimumHeight(44)
        self.defaults_btn.setFont(font_for(8.5, 700))
        self.defaults_btn.clicked.connect(self._use_defaults)
        apply_row.addWidget(self.defaults_btn)
        self.apply_btn = GlowButton("Apply mouse settings")
        self.apply_btn.setMinimumHeight(44)
        self.apply_btn.clicked.connect(self._apply)
        apply_row.addWidget(self.apply_btn, 3)
        lay.addLayout(apply_row)

        note = QLabel(
            "One Apply writes only the changed Windows values and makes them "
            "active immediately. Hardware DPI and in-game sensitivity are saved "
            "locally as a reference only. Use “Restore last applied” to put the "
            "exact previous Windows values back. No game files, anti-cheat "
            "components or vendor-driver profiles are touched."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        lay.addWidget(note)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

        self._wire(self.speed_preset)
        self._wire(self.acceleration)
        self._wire(self.accel_threshold1)
        self._wire(self.accel_threshold2)
        self._wire(self.double_click_spin)
        self._wire(self.double_click_preset)
        self._wire(self.swap_buttons)
        self._wire(self.snap_default)
        self._wire(self.wheel_lines)
        self._wire(self.wheel_preset)
        self._wire(self.hardware_dpi)
        self._wire(self.game_sensitivity)
        self.pointer_slider.valueChanged.connect(self._on_speed_changed)
        self.speed_preset.currentIndexChanged.connect(
            lambda _i: self._on_preset(self.speed_preset, self.pointer_slider)
        )
        self.double_click_preset.currentIndexChanged.connect(
            lambda _i: self._on_preset(self.double_click_preset, self.double_click_spin)
        )
        self.wheel_preset.currentIndexChanged.connect(
            lambda _i: self._on_preset(self.wheel_preset, self.wheel_lines)
        )
        self._presets_wired = True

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
    def _ghost(text: str):
        button = QPushButton(nice_label(text))
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(34)
        button.setFont(font_for(9.0, 600))
        return button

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

    # ------------------------------------------------------------------ G HUB profile
    def _build_ghub(self, lay) -> None:
        panel, _, grid = self._section(
            "G HUB profile & five DPI stages",
            "A G HUB-style local profile. DPI stages, polling rate, on-board "
            "slot notes and hardware values are stored locally; only the "
            "Windows pointer speed is real and reversible.",
        )
        self.profile_combo = QComboBox()
        self.profile_combo.currentIndexChanged.connect(self._profile_selected)
        grid.addWidget(self._cell("Profile", self.profile_combo), 0, 0)

        profile_buttons = QHBoxLayout()
        for text, slot in (
            ("NEW", self._new_profile), ("DUPLICATE", self._duplicate_profile),
            ("DELETE", self._delete_profile), ("SAVE PROFILE", self._save_profile),
        ):
            button = self._ghost(text)
            button.clicked.connect(slot)
            profile_buttons.addWidget(button)
        grid.addLayout(profile_buttons, 0, 1)

        stage_box = QWidget()
        stage_grid = QGridLayout(stage_box)
        stage_grid.setContentsMargins(0, 0, 0, 0)
        stage_grid.setHorizontalSpacing(8)
        stage_grid.setVerticalSpacing(4)
        for column, caption in enumerate(("STAGE", "DPI", "WINDOWS SPEED")):
            label = QLabel(caption)
            label.setObjectName("eyebrow")
            label.setFont(font_for(7.0, 800, spacing=1.0))
            stage_grid.addWidget(label, 0, column)
        self.stage_dpi: list[QSpinBox] = []
        self.stage_speed: list[QSpinBox] = []
        for index in range(mp.STAGE_COUNT):
            label = QLabel("%d" % (index + 1))
            label.setObjectName("sub")
            label.setFont(font_for(8.2, 700))
            dpi = QSpinBox()
            dpi.setRange(mp.MIN_DPI, mp.MAX_DPI)
            dpi.setSingleStep(50)
            dpi.setSuffix(" DPI")
            speed = QSpinBox()
            speed.setRange(1, 20)
            speed.setSuffix(" / 20")
            dpi.valueChanged.connect(self._ghub_changed)
            speed.valueChanged.connect(self._ghub_changed)
            stage_grid.addWidget(label, index + 1, 0)
            stage_grid.addWidget(dpi, index + 1, 1)
            stage_grid.addWidget(speed, index + 1, 2)
            self.stage_dpi.append(dpi)
            self.stage_speed.append(speed)
        grid.addWidget(self._cell(
            "Five-stage DPI table", stage_box,
            "Each stage keeps a hardware DPI reference and a real Windows "
            "pointer speed. Applying a stage writes only the Windows speed.",
        ), 1, 0, 1, 2)

        self.active_stage = QComboBox()
        for index in range(1, mp.STAGE_COUNT + 1):
            self.active_stage.addItem("Stage %d" % index, index)
        self.active_stage.currentIndexChanged.connect(self._ghub_changed)
        grid.addWidget(self._cell("Active DPI stage", self.active_stage), 2, 0)

        self.polling_rate = QComboBox()
        for rate in mp.POLLING_RATES:
            self.polling_rate.addItem("%d Hz" % rate, rate)
        self.polling_rate.currentIndexChanged.connect(self._ghub_changed)
        grid.addWidget(self._cell(
            "Polling rate", self.polling_rate,
            "Stored reference only. Windows does not expose USB polling-rate "
            "control; set the real value in G HUB.",
        ), 2, 1)

        apply_stage = self._ghost("APPLY ACTIVE STAGE TO WINDOWS")
        apply_stage.clicked.connect(self._apply_active_stage)
        grid.addWidget(apply_stage, 3, 0)
        self.ghub_summary = QLabel("No profile loaded")
        self.ghub_summary.setObjectName("faint")
        self.ghub_summary.setFont(font_for(8.0, 500))
        self.ghub_summary.setWordWrap(True)
        grid.addWidget(self.ghub_summary, 3, 1)
        onboard = QLabel(
            "ON-BOARD MEMORY: Windows has no generic API for a mouse's "
            "on-board slots. This profile stays in 7vxOptimizer's local JSON "
            "file; use Logitech G HUB to write real on-board memory."
        )
        onboard.setObjectName("faint")
        onboard.setFont(font_for(7.8, 500))
        onboard.setWordWrap(True)
        grid.addWidget(onboard, 4, 0, 1, 2)
        lay.addWidget(panel)

        self._build_ghub_buttons(lay)
        self._build_ghub_extras(lay)
        self._ghub_ready = True
        self._load_profiles_ui()

    def _build_ghub_buttons(self, lay) -> None:
        panel, _, grid = self._section(
            "Buttons, G-Shift, sensor & HITS",
            "Button maps, G-Shift, HERO 2 sensor values and HITS settings are "
            "stored in the profile. Actual hardware remapping and actuation "
            "require Logitech G HUB and compatible hardware.",
        )
        button_box = QWidget()
        button_grid = QGridLayout(button_box)
        button_grid.setContentsMargins(0, 0, 0, 0)
        button_grid.setHorizontalSpacing(8)
        button_grid.setVerticalSpacing(4)
        self.button_combos: dict[str, QComboBox] = {}
        for row, button in enumerate(mp.BUTTONS):
            label = QLabel(mp.BUTTON_LABELS[button])
            label.setObjectName("sub")
            label.setFont(font_for(8.2, 700))
            combo = QComboBox()
            combo.setEditable(True)
            combo.addItems(mp.ACTION_LABELS)
            combo.currentTextChanged.connect(self._ghub_changed)
            button_grid.addWidget(label, row, 0)
            button_grid.addWidget(combo, row, 1)
            self.button_combos[button] = combo
        grid.addWidget(self._cell("Button remapping", button_box), 0, 0)

        gshift_box = QWidget()
        gshift_layout = QVBoxLayout(gshift_box)
        gshift_layout.setContentsMargins(0, 0, 0, 0)
        gshift_layout.setSpacing(5)
        self.gshift_enabled = QCheckBox("Enable G-Shift layer")
        self.gshift_enabled.toggled.connect(self._ghub_changed)
        gshift_layout.addWidget(self.gshift_enabled)
        self.gshift_button = QComboBox()
        for button in mp.BUTTONS:
            self.gshift_button.addItem(mp.BUTTON_LABELS[button], button)
        self.gshift_button.currentIndexChanged.connect(self._ghub_changed)
        gshift_layout.addWidget(self.gshift_button)
        self.gshift_note = QLabel(
            "The G-Shift layer is stored in this profile only. It does not "
            "create a global mouse hook or suppress the original button."
        )
        self.gshift_note.setObjectName("faint")
        self.gshift_note.setFont(font_for(7.6, 500))
        self.gshift_note.setWordWrap(True)
        gshift_layout.addWidget(self.gshift_note)
        grid.addWidget(self._cell("G-Shift", gshift_box), 0, 1)

        sensor_box = QWidget()
        sensor_grid = QGridLayout(sensor_box)
        sensor_grid.setContentsMargins(0, 0, 0, 0)
        sensor_grid.setHorizontalSpacing(8)
        sensor_grid.setVerticalSpacing(4)
        self.sensor_x = QSpinBox()
        self.sensor_x.setRange(mp.MIN_DPI, mp.MAX_DPI)
        self.sensor_x.setSuffix(" X DPI")
        self.sensor_y = QSpinBox()
        self.sensor_y.setRange(mp.MIN_DPI, mp.MAX_DPI)
        self.sensor_y.setSuffix(" Y DPI")
        self.lift_off = QComboBox()
        self.lift_off.addItems(mp.LIFT_OFF)
        self.calibration = QLineEdit()
        self.calibration.setPlaceholderText("Mousepad / calibration note")
        for widget in (self.sensor_x, self.sensor_y):
            widget.valueChanged.connect(self._ghub_changed)
        self.lift_off.currentIndexChanged.connect(self._ghub_changed)
        self.calibration.textChanged.connect(self._ghub_changed)
        sensor_grid.addWidget(QLabel("X / Y sensor DPI"), 0, 0)
        sensor_grid.addWidget(self.sensor_x, 0, 1)
        sensor_grid.addWidget(self.sensor_y, 0, 2)
        sensor_grid.addWidget(QLabel("Lift-off distance"), 1, 0)
        sensor_grid.addWidget(self.lift_off, 1, 1, 1, 2)
        sensor_grid.addWidget(self.calibration, 2, 0, 1, 3)
        grid.addWidget(self._cell("HERO 2 sensor (reference)", sensor_box), 1, 0)

        hits_box = QWidget()
        hits_grid = QGridLayout(hits_box)
        hits_grid.setContentsMargins(0, 0, 0, 0)
        hits_grid.setHorizontalSpacing(8)
        hits_grid.setVerticalSpacing(4)
        self.actuation = QDoubleSpinBox()
        self.actuation.setRange(0.1, 5.0)
        self.actuation.setDecimals(2)
        self.actuation.setSingleStep(0.05)
        self.actuation.setSuffix(" mm")
        self.rapid_trigger = QDoubleSpinBox()
        self.rapid_trigger.setRange(0.0, 5.0)
        self.rapid_trigger.setDecimals(2)
        self.rapid_trigger.setSingleStep(0.05)
        self.rapid_trigger.setSuffix(" mm")
        self.haptic = QSpinBox()
        self.haptic.setRange(0, 100)
        self.haptic.setSuffix(" %")
        for widget in (self.actuation, self.rapid_trigger, self.haptic):
            widget.valueChanged.connect(self._ghub_changed)
        hits_grid.addWidget(QLabel("Actuation point"), 0, 0)
        hits_grid.addWidget(self.actuation, 0, 1)
        hits_grid.addWidget(QLabel("Rapid trigger"), 1, 0)
        hits_grid.addWidget(self.rapid_trigger, 1, 1)
        hits_grid.addWidget(QLabel("Haptic feedback"), 2, 0)
        hits_grid.addWidget(self.haptic, 2, 1)
        grid.addWidget(self._cell("HITS (reference)", hits_box), 1, 1)
        lay.addWidget(panel)

    def _build_ghub_extras(self, lay) -> None:
        panel, _, grid = self._section(
            "Lighting, game profiles, sharing & streaming",
            "LIGHTSYNC colors and OBS fields are local notes. Community "
            "sharing exports a JSON profile file; it never uploads anything.",
        )
        lighting_box = QWidget()
        lighting_grid = QGridLayout(lighting_box)
        lighting_grid.setContentsMargins(0, 0, 0, 0)
        lighting_grid.setHorizontalSpacing(8)
        lighting_grid.setVerticalSpacing(4)
        self.light_color = QLineEdit("#22d3ee")
        self.light_color.setMaxLength(7)
        self.light_effect = QComboBox()
        self.light_effect.addItems(mp.LIGHTING_EFFECTS)
        self.light_brightness = QSlider(Qt.Horizontal)
        self.light_brightness.setRange(0, 100)
        self.light_brightness.setValue(80)
        self.light_color.textChanged.connect(self._ghub_changed)
        self.light_effect.currentIndexChanged.connect(self._ghub_changed)
        self.light_brightness.valueChanged.connect(self._ghub_changed)
        lighting_grid.addWidget(QLabel("Color (#RRGGBB)"), 0, 0)
        lighting_grid.addWidget(self.light_color, 0, 1)
        lighting_grid.addWidget(QLabel("Effect"), 1, 0)
        lighting_grid.addWidget(self.light_effect, 1, 1)
        lighting_grid.addWidget(QLabel("Brightness"), 2, 0)
        lighting_grid.addWidget(self.light_brightness, 2, 1)
        grid.addWidget(self._cell("LIGHTSYNC (reference)", lighting_box), 0, 0)

        community_box = QWidget()
        community_layout = QVBoxLayout(community_box)
        community_layout.setContentsMargins(0, 0, 0, 0)
        community_layout.setSpacing(5)
        community_row = QHBoxLayout()
        export_btn = self._ghost("EXPORT PROFILE")
        export_btn.clicked.connect(self._export_profile)
        import_btn = self._ghost("IMPORT PROFILE")
        import_btn.clicked.connect(self._import_profile)
        community_row.addWidget(export_btn)
        community_row.addWidget(import_btn)
        community_layout.addLayout(community_row)
        community_note = QLabel(
            "Exports go to a file you choose. There is no online community "
            "upload, account login or automatic sharing."
        )
        community_note.setObjectName("faint")
        community_note.setFont(font_for(7.7, 500))
        community_note.setWordWrap(True)
        community_layout.addWidget(community_note)
        grid.addWidget(self._cell("Community sharing", community_box), 0, 1)

        game_box = QWidget()
        game_layout = QVBoxLayout(game_box)
        game_layout.setContentsMargins(0, 0, 0, 0)
        game_layout.setSpacing(4)
        self.game_list = QListWidget()
        self.game_list.setMaximumHeight(86)
        game_layout.addWidget(self.game_list)
        game_row = QHBoxLayout()
        self.game_exe = QLineEdit()
        self.game_exe.setPlaceholderText("Game exe, e.g. PUBG.exe")
        self.game_profile_name = QLineEdit()
        self.game_profile_name.setPlaceholderText("Profile name")
        add_game = self._ghost("ADD")
        add_game.clicked.connect(self._add_game_profile)
        remove_game = self._ghost("REMOVE")
        remove_game.clicked.connect(self._remove_game_profile)
        game_row.addWidget(self.game_exe)
        game_row.addWidget(self.game_profile_name)
        game_row.addWidget(add_game)
        game_row.addWidget(remove_game)
        game_layout.addLayout(game_row)
        grid.addWidget(self._cell(
            "Game profiles", game_box,
            "Local exe-to-profile links. They do not change hardware onboard "
            "memory or inject into the game.",
        ), 1, 0, 1, 2)

        streaming_box = QWidget()
        streaming_grid = QGridLayout(streaming_box)
        streaming_grid.setContentsMargins(0, 0, 0, 0)
        streaming_grid.setHorizontalSpacing(8)
        streaming_grid.setVerticalSpacing(4)
        self.obs_host = QLineEdit("127.0.0.1:4455")
        self.obs_scene = QLineEdit()
        self.obs_scene.setPlaceholderText("Optional scene name")
        for widget in (self.obs_host, self.obs_scene):
            widget.textChanged.connect(self._ghub_changed)
        streaming_grid.addWidget(QLabel("OBS WebSocket host"), 0, 0)
        streaming_grid.addWidget(self.obs_host, 0, 1)
        streaming_grid.addWidget(QLabel("Scene"), 1, 0)
        streaming_grid.addWidget(self.obs_scene, 1, 1)
        grid.addWidget(self._cell(
            "Streaming integration (stored)", streaming_box,
            "Host and scene are stored locally. Passwords are never stored. "
            "This build does not connect to OBS; use OBS WebSocket tools for "
            "live scene control.",
        ), 2, 0, 1, 2)
        lay.addWidget(panel)

    def _ghub_profile(self) -> mp.MouseProfile | None:
        return self.profile_store.active()

    def _load_profiles_ui(self) -> None:
        self._loading = True
        try:
            self.profile_combo.clear()
            for profile in self.profile_store.profiles:
                self.profile_combo.addItem(profile.name)
            active = self.profile_store.active()
            if active is not None:
                index = self.profile_combo.findText(active.name)
                self.profile_combo.setCurrentIndex(index if index >= 0 else 0)
                self._load_profile_ui(active)
        finally:
            self._loading = False

    def _load_profile_ui(self, profile: mp.MouseProfile) -> None:
        for index, value in enumerate(profile.dpi_stages):
            self.stage_dpi[index].setValue(value)
        for index, value in enumerate(profile.windows_speeds):
            self.stage_speed[index].setValue(value)
        self.active_stage.setCurrentIndex(profile.active_stage - 1)
        index = self.polling_rate.findData(profile.polling_rate)
        self.polling_rate.setCurrentIndex(index if index >= 0 else 0)
        for button, combo in self.button_combos.items():
            combo.setCurrentText(profile.button_map.get(button, "Default"))
        self.gshift_enabled.setChecked(profile.gshift_enabled)
        index = self.gshift_button.findData(profile.gshift_button)
        self.gshift_button.setCurrentIndex(index if index >= 0 else 0)
        self.sensor_x.setValue(int(profile.sensor.get("x_dpi", 1600)))
        self.sensor_y.setValue(int(profile.sensor.get("y_dpi", 1600)))
        index = self.lift_off.findText(str(profile.sensor.get("lift_off", "Medium")))
        self.lift_off.setCurrentIndex(index if index >= 0 else 1)
        self.calibration.setText(str(profile.sensor.get("calibration", "")))
        self.actuation.setValue(float(profile.hits.get("actuation_mm", 1.0)))
        self.rapid_trigger.setValue(float(profile.hits.get("rapid_trigger_mm", 0.5)))
        self.haptic.setValue(int(profile.hits.get("haptic", 50)))
        self.light_color.setText(str(profile.lighting.get("color", "#22d3ee")))
        index = self.light_effect.findText(str(profile.lighting.get("effect", "Static")))
        self.light_effect.setCurrentIndex(index if index >= 0 else 0)
        self.light_brightness.setValue(int(profile.lighting.get("brightness", 80)))
        self.obs_host.setText(str(profile.streaming.get("obs_host", "127.0.0.1:4455")))
        self.obs_scene.setText(str(profile.streaming.get("scene", "")))
        self._refresh_game_list(profile)
        self._update_ghub_summary(profile)

    def _store_profile_from_ui(self, profile: mp.MouseProfile | None = None) -> None:
        profile = profile or self._ghub_profile()
        if profile is None:
            return
        profile.dpi_stages = [spin.value() for spin in self.stage_dpi]
        profile.windows_speeds = [spin.value() for spin in self.stage_speed]
        profile.active_stage = int(self.active_stage.currentData() or 1)
        profile.polling_rate = int(self.polling_rate.currentData() or 1000)
        profile.button_map = {
            button: (combo.currentText().strip() or "Default")
            for button, combo in self.button_combos.items()
        }
        profile.gshift_enabled = self.gshift_enabled.isChecked()
        profile.gshift_button = str(self.gshift_button.currentData() or "g5")
        profile.sensor = {
            "x_dpi": self.sensor_x.value(), "y_dpi": self.sensor_y.value(),
            "lift_off": self.lift_off.currentText(),
            "calibration": self.calibration.text().strip(),
        }
        profile.hits = {
            "actuation_mm": self.actuation.value(),
            "rapid_trigger_mm": self.rapid_trigger.value(),
            "haptic": self.haptic.value(),
        }
        profile.lighting = {
            "color": self.light_color.text().strip() or "#22d3ee",
            "effect": self.light_effect.currentText(),
            "brightness": self.light_brightness.value(),
        }
        profile.streaming = {
            "obs_host": self.obs_host.text().strip() or "127.0.0.1:4455",
            "scene": self.obs_scene.text().strip(),
        }
        self._update_ghub_summary(profile)

    def _update_ghub_summary(self, profile: mp.MouseProfile | None = None) -> None:
        profile = profile or self._ghub_profile()
        if profile is None:
            self.ghub_summary.setText("No profile loaded")
            return
        self.ghub_summary.setText(
            "%s | active stage %d: %d DPI reference, Windows %d/20 | %d Hz"
            % (
                profile.name, profile.active_stage, profile.active_dpi(),
                profile.active_windows_speed(), profile.polling_rate,
            )
        )

    def _ghub_changed(self, *_args) -> None:
        if self._loading or not getattr(self, "_ghub_ready", False):
            return
        self._store_profile_from_ui()
        self._dirty = True
        self.state_pill.set_pill("Profile unsaved")

    def _profile_selected(self, _index: int) -> None:
        if self._loading or not getattr(self, "_ghub_ready", False):
            return
        name = self.profile_combo.currentText()
        old = self._ghub_profile()
        if old is not None:
            self._store_profile_from_ui(old)
        if not name:
            return
        self.profile_store.active_name = name
        active = self._ghub_profile()
        if active is not None:
            self._loading = True
            try:
                self._load_profile_ui(active)
            finally:
                self._loading = False

    def _new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New mouse profile", "Profile name:")
        if not ok or not name.strip():
            return
        self._store_profile_from_ui()
        try:
            profile = mp.new_profile(name)
            self.profile_store.profiles.append(profile)
            self.profile_store.active_name = profile.name
            mp.validate_store(self.profile_store)
            mp.save_store(self.profile_store)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse profile", str(exc))
            return
        self._load_profiles_ui()
        self.win.toast("Created mouse profile '%s'" % profile.name)

    def _duplicate_profile(self) -> None:
        current = self._ghub_profile()
        if current is None:
            return
        self._store_profile_from_ui(current)
        name, ok = QInputDialog.getText(
            self, "Duplicate mouse profile", "New profile name:",
            text=current.name + " copy",
        )
        if not ok or not name.strip():
            return
        try:
            clone = mp.duplicate_profile(current, name)
            self.profile_store.profiles.append(clone)
            self.profile_store.active_name = clone.name
            mp.validate_store(self.profile_store)
            mp.save_store(self.profile_store)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse profile", str(exc))
            return
        self._load_profiles_ui()
        self.win.toast("Duplicated mouse profile")

    def _delete_profile(self) -> None:
        if len(self.profile_store.profiles) <= 1:
            self.win.toast("Keep at least one mouse profile", "warn")
            return
        current = self._ghub_profile()
        if current is None:
            return
        answer = QMessageBox.question(
            self, "Delete mouse profile",
            "Delete '%s'? This only removes the local profile." % current.name,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.profile_store.profiles = [
            profile for profile in self.profile_store.profiles
            if profile.name != current.name
        ]
        self.profile_store.active_name = self.profile_store.profiles[0].name
        try:
            mp.save_store(self.profile_store)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse profile", str(exc))
            return
        self._load_profiles_ui()
        self.win.toast("Deleted mouse profile")

    def _save_profile(self) -> None:
        profile = self._ghub_profile()
        if profile is None:
            return
        self._store_profile_from_ui(profile)
        try:
            mp.validate_store(self.profile_store)
            mp.save_store(self.profile_store)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse profile", str(exc))
            return
        self._load_profiles_ui()
        self.state_pill.set_pill("Profile saved")
        self.win.toast("Mouse profile saved locally")
        self.op.add("Saved mouse profile '%s'" % profile.name, "ok")

    def _apply_active_stage(self) -> None:
        profile = self._ghub_profile()
        if profile is None:
            return
        self._store_profile_from_ui(profile)
        try:
            applied = mp.apply_active_stage(profile)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse profile", str(exc))
            return
        self._loading = True
        try:
            self.pointer_slider.setValue(int(applied["windows_speed"]))
            self.pointer_value.setText("%d / 20" % int(applied["windows_speed"]))
            self._sync_combo(self.speed_preset, int(applied["windows_speed"]))
        finally:
            self._loading = False
        self.op.add(
            "Stage %d: Windows speed %d/20; hardware %d DPI is reference only."
            % (profile.active_stage, applied["windows_speed"],
               applied["hardware_dpi"]),
            "step",
        )
        self._apply()

    def _refresh_game_list(self, profile: mp.MouseProfile | None = None) -> None:
        profile = profile or self._ghub_profile()
        self.game_list.clear()
        if profile is None:
            return
        for item in profile.game_profiles:
            self.game_list.addItem(
                "%s  ->  %s" % (item.get("exe", ""), item.get("profile", ""))
            )

    def _add_game_profile(self) -> None:
        profile = self._ghub_profile()
        if profile is None:
            return
        try:
            mp.add_game_profile(profile, self.game_exe.text(),
                                self.game_profile_name.text())
        except Exception as exc:
            QMessageBox.warning(self, "Game profile", str(exc))
            return
        self.game_exe.clear()
        self.game_profile_name.clear()
        self._refresh_game_list(profile)
        self._dirty = True

    def _remove_game_profile(self) -> None:
        profile = self._ghub_profile()
        row = self.game_list.currentRow()
        if profile is None or row < 0 or row >= len(profile.game_profiles):
            return
        profile.game_profiles.pop(row)
        self._refresh_game_list(profile)
        self._dirty = True

    def _export_profile(self) -> None:
        profile = self._ghub_profile()
        if profile is None:
            return
        self._store_profile_from_ui(profile)
        folder = data_dir() / "mouse_profiles"
        folder.mkdir(parents=True, exist_ok=True)
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export mouse profile",
            str(folder / ("%s.json" % profile.name)), "JSON files (*.json)",
        )
        if not path:
            return
        try:
            target = mp.export_profile(profile, path)
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        self.op.add("Exported mouse profile to %s" % target.name, "ok")
        self.win.toast("Mouse profile exported")

    def _import_profile(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import mouse profile", str(data_dir()), "JSON files (*.json)"
        )
        if not path:
            return
        self._store_profile_from_ui()
        try:
            profile = mp.import_profile(path)
            base = profile.name
            counter = 1
            while any(item.name.lower() == profile.name.lower()
                      for item in self.profile_store.profiles):
                profile.name = "%s (%d)" % (base[:54], counter)
                counter += 1
            self.profile_store.profiles.append(profile)
            self.profile_store.active_name = profile.name
            mp.validate_store(self.profile_store)
            mp.save_store(self.profile_store)
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return
        self._load_profiles_ui()
        self.op.add("Imported mouse profile '%s'" % profile.name, "ok")
        self.win.toast("Mouse profile imported")

    def _build_pointer(self, lay) -> None:
        panel, _, grid = self._section(
            "Pointer & sensor",
            "Windows pointer speed is a 1-20 curve, not hardware DPI. "
            "Use your mouse driver for sensor DPI; the reference fields below "
            "only calculate eDPI for your notes.",
        )
        speed_box = QWidget()
        speed_row = QHBoxLayout(speed_box)
        speed_row.setContentsMargins(0, 0, 0, 0)
        speed_row.setSpacing(10)
        self.pointer_slider = QSlider(Qt.Horizontal)
        self.pointer_slider.setRange(1, 20)
        self.pointer_slider.setSingleStep(1)
        self.pointer_slider.setPageStep(1)
        self.pointer_value = QLabel("10 / 20")
        self.pointer_value.setObjectName("eyebrow")
        self.pointer_value.setFont(font_for(9.0, 800))
        self.pointer_value.setMinimumWidth(64)
        speed_row.addWidget(self.pointer_slider, 1)
        speed_row.addWidget(self.pointer_value)
        grid.addWidget(self._cell(
            "Windows pointer speed", speed_box,
            "10 / 20 is the Windows default. Apply makes this active immediately.",
        ), 0, 0)

        self.speed_preset = QComboBox()
        self.speed_preset.addItem("Custom", 0)
        for value, label in ms.POINTER_SPEED_PRESETS:
            self.speed_preset.addItem(label, value)
        grid.addWidget(self._cell("Speed preset", self.speed_preset), 0, 1)

        self.hardware_dpi = QSpinBox()
        self.hardware_dpi.setRange(100, 32000)
        self.hardware_dpi.setSingleStep(100)
        self.hardware_dpi.setSuffix(" DPI")
        grid.addWidget(self._cell(
            "Your mouse hardware DPI", self.hardware_dpi,
            "Enter the value from your mouse driver. Windows cannot read or change it.",
        ), 1, 0)

        self.game_sensitivity = QDoubleSpinBox()
        self.game_sensitivity.setRange(0.01, 100.0)
        self.game_sensitivity.setSingleStep(0.1)
        self.game_sensitivity.setDecimals(2)
        grid.addWidget(self._cell(
            "In-game sensitivity", self.game_sensitivity,
            "Your game's own sensitivity value, used only for the eDPI reference.",
        ), 1, 1)

        self.edpi_value = QLabel("eDPI: 0")
        self.edpi_value.setObjectName("eyebrow")
        self.edpi_value.setFont(font_for(10.0, 800))
        grid.addWidget(self._cell(
            "Effective DPI (reference)", self.edpi_value,
            "eDPI = hardware DPI x in-game sensitivity. Not a measurement and not a claim.",
        ), 2, 0, 1, 2)

        self.acceleration = QCheckBox("Enhance pointer precision (acceleration)")
        self.acceleration.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self._cell(
            "Acceleration", self.acceleration,
            "Off gives a constant 1:1 pointer curve for consistent aim.",
        ), 3, 0)

        threshold_box = QWidget()
        threshold_row = QHBoxLayout(threshold_box)
        threshold_row.setContentsMargins(0, 0, 0, 0)
        threshold_row.setSpacing(8)
        self.accel_threshold1 = QSpinBox()
        self.accel_threshold1.setRange(0, 20)
        self.accel_threshold2 = QSpinBox()
        self.accel_threshold2.setRange(0, 20)
        threshold_row.addWidget(QLabel("Threshold 1"))
        threshold_row.addWidget(self.accel_threshold1)
        threshold_row.addWidget(QLabel("Threshold 2"))
        threshold_row.addWidget(self.accel_threshold2)
        grid.addWidget(self._cell(
            "Acceleration thresholds", threshold_box,
            "Only used when acceleration is enabled. Windows defaults: 6 / 10.",
        ), 3, 1)
        lay.addWidget(panel)

    def _build_click(self, lay) -> None:
        panel, _, grid = self._section(
            "Click & scroll",
            "All of these are real Windows values with read-back verification.",
        )
        self.double_click_spin = QSpinBox()
        self.double_click_spin.setRange(100, 1000)
        self.double_click_spin.setSingleStep(50)
        self.double_click_spin.setSuffix(" ms")
        grid.addWidget(self._cell(
            "Double-click speed", self.double_click_spin,
            "Lower is faster. Windows default: 500 ms.",
        ), 0, 0)

        self.double_click_preset = QComboBox()
        self.double_click_preset.addItem("Custom", 0)
        for value, label in ms.DOUBLE_CLICK_PRESETS:
            self.double_click_preset.addItem(label, value)
        grid.addWidget(self._cell("Double-click preset", self.double_click_preset), 0, 1)

        self.swap_buttons = QCheckBox("Swap primary and secondary buttons")
        self.swap_buttons.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self._cell(
            "Button order", self.swap_buttons,
            "For left-handed use. Takes effect immediately.",
        ), 1, 0)

        self.snap_default = QCheckBox("Snap pointer to the default dialog button")
        self.snap_default.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self._cell(
            "Snap to default", self.snap_default,
            "Windows convenience feature. Off by default.",
        ), 1, 1)

        self.wheel_lines = QSpinBox()
        self.wheel_lines.setRange(0, 20)
        self.wheel_lines.setSuffix(" lines")
        grid.addWidget(self._cell(
            "Wheel scroll lines", self.wheel_lines,
            "0 disables wheel scrolling. Windows default: 3 lines.",
        ), 2, 0)

        self.wheel_preset = QComboBox()
        self.wheel_preset.addItem("Custom", 0)
        for value, label in ms.WHEEL_PRESETS:
            self.wheel_preset.addItem(label, value)
        grid.addWidget(self._cell("Wheel preset", self.wheel_preset), 2, 1)
        lay.addWidget(panel)

    def _build_live(self, lay) -> None:
        panel, body, grid = self._section(
            "Live Windows state",
            "Read straight from Windows after every refresh and every apply.",
        )
        self.present_label = QLabel("Checking...")
        self.live_speed_label = QLabel("Checking...")
        self.registry_speed_label = QLabel("Checking...")
        for label, widget, row in (
            ("Pointing device", self.present_label, 0),
            ("Live pointer speed", self.live_speed_label, 1),
            ("Saved registry value", self.registry_speed_label, 2),
        ):
            value = QLabel(label)
            value.setObjectName("sub")
            value.setFont(font_for(8.6, 700))
            widget.setWordWrap(True)
            widget.setFont(font_for(8.4, 600))
            grid.addWidget(value, row, 0)
            grid.addWidget(widget, row, 1)
        note = QLabel(
            "Hardware sensor DPI is intentionally not listed: Windows does not "
            "expose it. Vendor tools such as Logitech G HUB or Razer Synapse "
            "report and change it. No FPS increase or account-safety result is "
            "claimed by this page."
        )
        note.setObjectName("faint")
        note.setFont(font_for(7.9, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        lay.addWidget(panel)

    # ------------------------------------------------------------------ state
    def _wire(self, widget) -> None:
        if isinstance(widget, QCheckBox):
            widget.toggled.connect(self._mark_dirty)
        elif isinstance(widget, QComboBox):
            widget.currentIndexChanged.connect(self._mark_dirty)
        elif isinstance(widget, QSpinBox):
            widget.valueChanged.connect(self._mark_dirty)
        elif isinstance(widget, QDoubleSpinBox):
            widget.valueChanged.connect(self._mark_dirty)

    def _mark_dirty(self, *_args) -> None:
        if self._loading:
            return
        self._dirty = True
        self.state_pill.set_pill("Unsaved changes")
        if self.hardware_dpi and self.game_sensitivity:
            self._update_edpi()

    def _update_edpi(self) -> None:
        dpi = ms.effective_dpi(
            self.hardware_dpi.value(), self.game_sensitivity.value()
        )
        self.edpi_value.setText("eDPI: %s" % (int(dpi) if dpi == int(dpi) else dpi))

    def _sync_combo(self, combo: QComboBox, value) -> None:
        index = combo.findData(value)
        if index < 0:
            index = 0
        was = self._loading
        self._loading = True
        combo.setCurrentIndex(index)
        self._loading = was

    def _on_speed_changed(self, value: int) -> None:
        if self._loading:
            return
        self.pointer_value.setText("%d / 20" % value)
        self._sync_combo(self.speed_preset, value)
        self._mark_dirty()

    def _on_preset(self, combo: QComboBox, target) -> None:
        if self._loading:
            return
        data = combo.currentData()
        if not data:
            return
        self._loading = True
        target.setValue(int(data))
        if target is self.pointer_slider:
            self.pointer_value.setText("%d / 20" % int(data))
        self._loading = False
        self._mark_dirty()

    def _refresh(self) -> None:
        if self._busy:
            return
        self.state_pill.set_pill("Reading")
        try:
            current = ms.read_state()
        except Exception as exc:
            self.state_pill.set_pill("Unreadable")
            self.backup_note.setText(str(exc))
            self.op.set_status("Could not read Windows mouse values", "error")
            return
        self._current = current
        self._loading = True
        try:
            self.pointer_slider.setValue(current.pointer_speed)
            self.pointer_value.setText("%d / 20" % current.pointer_speed)
            self._sync_combo(self.speed_preset, current.pointer_speed)
            self.acceleration.setChecked(current.acceleration)
            self.accel_threshold1.setValue(current.accel_threshold1)
            self.accel_threshold2.setValue(current.accel_threshold2)
            self.double_click_spin.setValue(current.double_click_ms)
            self._sync_combo(self.double_click_preset, current.double_click_ms)
            self.swap_buttons.setChecked(current.swap_buttons)
            self.snap_default.setChecked(current.snap_to_default)
            self.wheel_lines.setValue(current.wheel_lines)
            self._sync_combo(self.wheel_preset, current.wheel_lines)
            self.hardware_dpi.setValue(int(self.win.state.get("mouse_hardware_dpi", 800)))
            self.game_sensitivity.setValue(
                float(self.win.state.get("mouse_game_sensitivity", 1.0))
            )
            self._update_edpi()
            self._update_live(current)
        finally:
            self._loading = False
        self._dirty = False
        self.state_pill.set_pill("Ready")
        self.op.set_status("Loaded real Windows mouse values", "muted")
        self._update_backup_note()

    def _update_live(self, current: ms.MouseState) -> None:
        self.present_label.setText(
            "Detected" if current.mouse_present else "Not detected"
        )
        self.live_speed_label.setText(
            "%s / 20 (SPI_GETMOUSESPEED)"
            % (current.live_pointer_speed if current.live_pointer_speed is not None
               else "unavailable")
        )
        saved = current.raw.get("pointer_speed")
        self.registry_speed_label.setText(
            "%s (HKCU\\Control Panel\\Mouse\\MouseSensitivity)"
            % (saved if saved is not None else "not set")
        )

    def _update_backup_note(self) -> None:
        try:
            last = ms.last_backup()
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
                "No mouse settings snapshot yet. The first Apply creates one."
            )
            self.restore_btn.setEnabled(False)

    def _use_defaults(self) -> None:
        if self._busy:
            return
        self._loading = True
        try:
            self.pointer_slider.setValue(10)
            self.acceleration.setChecked(False)
            self.accel_threshold1.setValue(6)
            self.accel_threshold2.setValue(10)
            self.double_click_spin.setValue(500)
            self.swap_buttons.setChecked(False)
            self.snap_default.setChecked(False)
            self.wheel_lines.setValue(3)
            self.pointer_value.setText("10 / 20")
            for combo, value in (
                (self.speed_preset, 10), (self.double_click_preset, 500),
                (self.wheel_preset, 3),
            ):
                index = combo.findData(value)
                combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self._loading = False
        self._mark_dirty()
        self.win.toast("Windows defaults loaded - press Apply to write them")

    # ------------------------------------------------------------------ collect / apply
    def _collect(self) -> dict:
        return {
            "pointer_speed": self.pointer_slider.value(),
            "acceleration": self.acceleration.isChecked(),
            "accel_threshold1": self.accel_threshold1.value(),
            "accel_threshold2": self.accel_threshold2.value(),
            "double_click_ms": self.double_click_spin.value(),
            "swap_buttons": self.swap_buttons.isChecked(),
            "snap_to_default": self.snap_default.isChecked(),
            "wheel_lines": self.wheel_lines.value(),
        }

    def _save_reference(self) -> None:
        state = self.win.state
        state.set("mouse_hardware_dpi", int(self.hardware_dpi.value()))
        state.set("mouse_game_sensitivity", float(self.game_sensitivity.value()))
        state.save_settings()

    def _apply(self) -> None:
        if self._busy:
            return
        desired = self._collect()
        self._save_reference()
        try:
            current = ms.read_state()
            changes = ms.build_changes(desired, current)
        except Exception as exc:
            QMessageBox.warning(self, "Mouse DPI", str(exc))
            return
        if not changes:
            self.win.toast("Reference saved - no Windows mouse values changed")
            self._refresh()
            return

        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying mouse settings...", "accent")
        self.op.add(
            "Applying %d changed Windows value%s."
            % (len(changes), "" if len(changes) == 1 else "s"), "step"
        )
        worker = self.win.start_task(
            lambda step: ms.apply_settings(desired, current=current, progress=step),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _restore_last(self) -> None:
        if self._busy:
            return
        try:
            last = ms.last_backup()
        except Exception as exc:
            QMessageBox.warning(self, "Mouse DPI", str(exc))
            return
        if not last:
            self.win.toast("No mouse settings snapshot to restore", "warn")
            return
        count = int(last.get("count", 0) or 0)
        answer = QMessageBox.question(
            self, "Restore previous mouse values?",
            "Restore %d value%s from %s?\n\nThis puts the exact values from "
            "before the last apply back and makes them active immediately."
            % (count, "" if count == 1 else "s", last.get("created", "the backup")),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Restoring previous mouse values...", "accent")
        worker = self.win.start_task(
            lambda step: ms.restore_last(progress=step),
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
            self.win.toast("Mouse settings were not applied", "error")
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
            self.win.toast("Previous mouse values were not restored", "error")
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
        self.defaults_btn.setEnabled(not busy)
        try:
            has_backup = ms.last_backup() is not None
        except Exception:
            has_backup = False
        self.restore_btn.setEnabled(not busy and has_backup)
        for panel in self._panels:
            panel.setEnabled(not busy)

    def on_shown(self):
        if not self._dirty and not self._busy:
            self._refresh()
