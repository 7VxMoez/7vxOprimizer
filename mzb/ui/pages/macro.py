"""Macro, recoil, rapid-fire and auto-clicker page.

All features send plain Windows input events through Win32 SendInput.  This
page never injects into a process, edits game memory, or bypasses anti-cheat.
It reports only what Windows accepted, not what the game did with the input.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from ...core.utils import data_dir
from ...engine import input_sim, macro_engine as me
from .. import theme
from ..admin_banner import AdminBanner
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, nice_label
from . import BasePage, page_root

MODE_LABELS = (
    ("once", "Play once (no repeat)"),
    ("hold", "Repeat while holding"),
    ("toggle", "Toggle on/off"),
    ("sequence", "Sequence: tap plays once, hold repeats"),
)
COLOR_PRESETS = (
    ("Cyan", "#22d3ee"), ("Violet", "#a78bfa"), ("Emerald", "#34d399"),
    ("Amber", "#fbbf24"), ("Rose", "#fb7185"),
)


class MacroOverlay(QWidget):
    """Small draggable always-on-top status panel with a recoil crosshair."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowTitle("7vxOptimizer macro status")
        self.setFixedSize(260, 96)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self._crosshair = QColor("#FFC61A")
        self.title_label = QLabel("7vx MACRO", self)
        self.title_label.setGeometry(58, 8, 190, 20)
        self.title_label.setFont(font_for(8.0, 800))
        self.status_label = QLabel("Idle", self)
        self.status_label.setGeometry(58, 28, 190, 20)
        self.status_label.setFont(font_for(7.6, 600))
        self.current_label = QLabel("Current: -", self)
        self.current_label.setGeometry(58, 48, 190, 20)
        self.current_label.setFont(font_for(7.6, 600))
        self.hint = QLabel("drag to move", self)
        self.hint.setGeometry(58, 70, 190, 18)
        self.hint.setFont(font_for(7.0, 500))
        self._drag = None
        self.refresh_theme()

    def refresh_theme(self) -> None:
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        bg0 = QColor(pal.get("bg0", "#09090A"))
        self._crosshair = accent
        self.setStyleSheet(
            "background: rgba(%d,%d,%d,235);"
            " border: 1px solid rgba(%d,%d,%d,150);"
            " border-radius: 12px; color: #FFFFFF;"
            % (
                bg0.red(), bg0.green(), bg0.blue(),
                accent.red(), accent.green(), accent.blue(),
            )
        )
        self.hint.setStyleSheet("color: %s;" % pal.get("muted", "#8E8C85"))
        self.update()

    def set_text(self, status: str, current: str) -> None:
        self.status_label.setText(str(status)[:42])
        self.current_label.setText("Current: %s" % (str(current)[:28] or "-"))

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(self._crosshair, 1.6)
        painter.setPen(pen)
        cx, cy = 28, 48
        painter.drawLine(cx - 16, cy, cx + 16, cy)
        painter.drawLine(cx, cy - 16, cx, cy + 16)
        painter.drawEllipse(cx - 8, cy - 8, 16, 16)

    def mousePressEvent(self, event):
        self._drag = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)


class MacroPage(BasePage):
    nav_id = "macro"
    title = "Macro / Recoil"
    subtitle = "UMT recoil, RapidFire, auto clicker and custom macros"

    def __init__(self, win):
        super().__init__(win)
        self.config = me.load_config()
        self.runtime = me.MacroRuntime(self.config)
        self.overlay = MacroOverlay()
        self._loading = False
        self._recording = False
        self._current_index = -1
        self.timer = QTimer(self)
        self.timer.setInterval(25)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self._refresh_all()

    def refresh_theme(self):
        overlay = getattr(self, "overlay", None)
        if overlay is not None:
            try:
                overlay.refresh_theme()
            except Exception:
                pass

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        _, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "MACRO CONTROL",
            "UMT-style Right / Down / Left / Up recoil patterns, adjustable "
            "delays, custom macros, RapidFire for pistol and DMR, auto clicker, "
            "INI/UMT import and export. Input is sent with Win32 SendInput only.",
        ))
        self.admin_banner = AdminBanner(self.win)
        lay.addWidget(self.admin_banner)
        lay.addWidget(self._warning())
        top = QHBoxLayout()
        self.status_pill = Pill("Idle")
        top.addWidget(self.status_pill)
        top.addStretch(1)
        self.save_btn = self._ghost("SAVE CONFIG")
        self.save_btn.clicked.connect(self._save)
        top.addWidget(self.save_btn)
        self.export_btn = self._ghost("EXPORT INI")
        self.export_btn.clicked.connect(self._export)
        top.addWidget(self.export_btn)
        self.import_btn = self._ghost("IMPORT INI")
        self.import_btn.clicked.connect(self._import)
        top.addWidget(self.import_btn)
        self.umt_import_btn = self._ghost("IMPORT UMT")
        self.umt_import_btn.clicked.connect(self._import_umt)
        top.addWidget(self.umt_import_btn)
        self.umt_export_btn = self._ghost("EXPORT UMT")
        self.umt_export_btn.clicked.connect(self._export_umt)
        top.addWidget(self.umt_export_btn)
        lay.addLayout(top)

        self._build_macros(lay)
        self._build_umt(lay)
        self._build_recoil(lay)
        self._build_rapidfire(lay)
        self._build_bindings(lay)
        self._build_live(lay)
        self._build_autoclicker(lay)
        self._build_actions(lay)
        self._build_exports(lay)

        self.op = OperationPanel("MACRO LOG")
        lay.addWidget(self.op)

        arm_row = QHBoxLayout()
        self.arm_btn = GlowButton("Arm macros")
        self.arm_btn.setMinimumHeight(46)
        self.arm_btn.clicked.connect(self._toggle_arm)
        arm_row.addWidget(self.arm_btn)
        lay.addLayout(arm_row)

        note = QLabel(
            "No anti-cheat bypass, no memory injection and no modified game "
            "files. The app reports only how many input events Windows "
            "accepted; it never claims the game reacted or that an account is "
            "safe. Disable automation before using Windows normally."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        lay.addWidget(note)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    @staticmethod
    def _warning() -> QLabel:
        label = QLabel(
            "USE AT YOUR OWN RISK - input automation may break game or "
            "emulator rules. No account-safety claim is made."
        )
        label.setObjectName("error")
        label.setWordWrap(True)
        label.setFont(font_for(8.0, 800))
        return label

    @staticmethod
    def _ghost(text: str):
        button = QPushButton(nice_label(text))
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(34)
        button.setFont(font_for(9.0, 600))
        return button

    def _section(self, title: str, subtitle: str):
        panel = Panel()
        body = panel.body()
        body.setSpacing(7)
        eyebrow = QLabel(title.upper())
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(8.2, 800, spacing=1.3))
        body.addWidget(eyebrow)
        sub = QLabel(subtitle)
        sub.setObjectName("sub")
        sub.setFont(font_for(8.3, 500))
        sub.setWordWrap(True)
        body.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        body.addLayout(grid)
        return panel, body, grid

    @staticmethod
    def _cell(label: str, widget: QWidget, hint: str = "") -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        title = QLabel(label)
        title.setObjectName("sub")
        title.setFont(font_for(8.5, 700))
        v.addWidget(title)
        v.addWidget(widget)
        if hint:
            note = QLabel(hint)
            note.setObjectName("faint")
            note.setFont(font_for(7.7, 500))
            note.setWordWrap(True)
            v.addWidget(note)
        return box

    @staticmethod
    def _spin(maximum: int = 5000, suffix: str = " ms") -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(0, maximum)
        spin.setSuffix(suffix)
        return spin

    def _build_macros(self, lay) -> None:
        panel, _, grid = self._section(
            "Macro list",
            "Create, rename, select and delete macros. One macro is active at a time.",
        )
        self.macro_list = QListWidget()
        self.macro_list.setMaximumHeight(130)
        self.macro_list.currentRowChanged.connect(self._on_macro_selected)
        grid.addWidget(self._cell("Saved macros", self.macro_list), 0, 0, 3, 1)
        buttons = QVBoxLayout()
        for text, slot in (
            ("ADD MACRO", self._add_macro), ("DELETE MACRO", self._delete_macro),
            ("SAVE MACRO", self._save), ("RESET LIST", self._reset_macros),
        ):
            button = self._ghost(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        grid.addLayout(buttons, 0, 1)

        self.macro_name = QLineEdit()
        self.macro_mode = QComboBox()
        for value, label in MODE_LABELS:
            self.macro_mode.addItem(label, value)
        self.macro_trigger = QLineEdit()
        self.macro_color = QComboBox()
        for label, value in COLOR_PRESETS:
            self.macro_color.addItem(label, value)
        grid.addWidget(self._cell("Macro name", self.macro_name), 1, 1)
        grid.addWidget(self._cell("Play mode", self.macro_mode,
                                  "No repeat plays once per press."), 2, 1)
        grid.addWidget(self._cell("Macro trigger key", self.macro_trigger,
                                  "Keyboard key or mouse button."), 3, 0)
        grid.addWidget(self._cell("Macro color", self.macro_color), 3, 1)
        self.mode_note = QLabel("")
        self.mode_note.setObjectName("faint")
        self.mode_note.setFont(font_for(7.8, 500))
        self.mode_note.setWordWrap(True)
        grid.addWidget(self.mode_note, 4, 0, 1, 2)
        lay.addWidget(panel)

    def _build_umt(self, lay) -> None:
        panel, _, grid = self._section(
            "UMT recoil pattern",
            "Per-macro Right / Down / Left / Up offsets and Delay, matching "
            "the UMT config format. Offsets are multiplied by the global "
            "movement strength below.",
        )
        self.umt_values: dict[str, QSpinBox] = {}
        self.umt_sliders: dict[str, QSlider] = {}
        specs = (
            ("left", "Left offset"), ("right", "Right offset"),
            ("up", "Up offset"), ("down", "Down offset"),
        )
        for index, (key, label) in enumerate(specs):
            slider = QSlider(Qt.Horizontal)
            slider.setRange(-50, 50)
            slider.setTickInterval(5)
            slider.setTickPosition(QSlider.TicksBelow)
            spin = QSpinBox()
            spin.setRange(-50, 50)
            spin.setFixedWidth(64)
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(self._umt_changed)
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(slider, 1)
            row.addWidget(spin)
            box = QWidget()
            row_widget = QVBoxLayout(box)
            row_widget.setContentsMargins(0, 0, 0, 0)
            row_widget.setSpacing(2)
            title = QLabel(label)
            title.setObjectName("sub")
            title.setFont(font_for(8.3, 700))
            row_widget.addWidget(title)
            row_widget.addLayout(row)
            grid.addWidget(box, index // 2, index % 2)
            self.umt_values[key] = spin
            self.umt_sliders[key] = slider
        self.umt_delay = QSpinBox()
        self.umt_delay.setRange(1, 1000)
        self.umt_delay.setSuffix(" ms")
        self.umt_delay.valueChanged.connect(self._umt_changed)
        grid.addWidget(self._cell(
            "Pattern delay", self.umt_delay,
            "Delay between each directional movement tick.",
        ), 2, 0)
        note = QLabel(
            "UMT offsets are signed: Right/Down are positive, Left/Up are "
            "negative. For example Down=2 with Up=-1 moves 1 pixel down per "
            "tick. All zeros fall back to the classic directional pulse mode."
        )
        note.setObjectName("faint")
        note.setFont(font_for(7.8, 500))
        note.setWordWrap(True)
        grid.addWidget(note, 2, 1)
        lay.addWidget(panel)

    def _umt_changed(self, *_args) -> None:
        if self._loading:
            return
        self._store_macro()

    def _load_umt(self, macro: me.Macro | None) -> None:
        if macro is None:
            return
        values = {
            "left": macro.recoil_left, "right": macro.recoil_right,
            "up": macro.recoil_up, "down": macro.recoil_down,
        }
        for key, value in values.items():
            self.umt_sliders[key].setValue(value)
            self.umt_values[key].setValue(value)
        self.umt_delay.setValue(max(1, macro.recoil_delay_ms))

    def _build_actions(self, lay) -> None:
        panel, _, grid = self._section(
            "Actions & recorder",
            "Key down/up, mouse down/up, clicks, movement, delay, text, launch "
            "app and system key combinations.",
        )
        self.action_list = QListWidget()
        self.action_list.setMaximumHeight(150)
        grid.addWidget(self._cell("Macro actions", self.action_list), 0, 0, 4, 1)
        self.action_kind = QComboBox()
        for kind in me.ACTION_KINDS:
            self.action_kind.addItem(kind.replace("_", " ").title(), kind)
        self.action_key = QLineEdit()
        self.action_value = QLineEdit()
        self.action_hold = self._spin(2000)
        self.action_dx = QSpinBox()
        self.action_dx.setRange(-200, 200)
        self.action_dy = QSpinBox()
        self.action_dy.setRange(-200, 200)
        grid.addWidget(self._cell("Action", self.action_kind), 0, 1)
        grid.addWidget(self._cell("Key / mouse button", self.action_key,
                                  "Example: C, F1, Right, G4"), 1, 1)
        grid.addWidget(self._cell("Text / path / combo", self.action_value,
                                  "For Text, Launch Application and System actions."), 2, 1)
        move_row = QHBoxLayout()
        move_row.addWidget(QLabel("ms / scroll"))
        move_row.addWidget(self.action_hold)
        move_row.addWidget(QLabel("dx"))
        move_row.addWidget(self.action_dx)
        move_row.addWidget(QLabel("dy"))
        move_row.addWidget(self.action_dy)
        grid.addLayout(move_row, 3, 1)
        action_buttons = QHBoxLayout()
        for text, slot in (
            ("ADD ACTION", self._add_action), ("DELETE ACTION", self._delete_action),
            ("CLEAR ACTIONS", self._clear_actions),
        ):
            button = self._ghost(text)
            button.clicked.connect(slot)
            action_buttons.addWidget(button)
        self.record_btn = self._ghost("RECORD KEYSTROKES")
        self.record_btn.setCheckable(True)
        self.record_btn.toggled.connect(self._toggle_record)
        action_buttons.addWidget(self.record_btn)
        grid.addLayout(action_buttons, 4, 0, 1, 2)
        lay.addWidget(panel)

    def _build_recoil(self, lay) -> None:
        panel, _, grid = self._section(
            "Recoil control",
            "Left, Right, Up and Down pulses applied while the AIM key is held.",
        )
        self.recoil_enabled = QCheckBox("Enable recoil control")
        self.recoil_crosshair = QCheckBox("Show built-in recoil crosshair")
        self.recoil_enabled.setCursor(Qt.PointingHandCursor)
        self.recoil_crosshair.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self.recoil_enabled, 0, 0)
        grid.addWidget(self.recoil_crosshair, 0, 1)
        self.recoil_aim = QLineEdit()
        self.recoil_delay = self._spin(500)
        self.recoil_strength = QSpinBox()
        self.recoil_strength.setRange(1, 60)
        grid.addWidget(self._cell("Custom AIM key", self.recoil_aim), 1, 0)
        grid.addWidget(self._cell("Recoil delay (ms)", self.recoil_delay), 1, 1)
        grid.addWidget(self._cell("Movement strength (pixels)", self.recoil_strength), 2, 0)
        directions = QHBoxLayout()
        self.recoil_left = QCheckBox("Left")
        self.recoil_right = QCheckBox("Right")
        self.recoil_up = QCheckBox("Up")
        self.recoil_down = QCheckBox("Down")
        for box in (self.recoil_left, self.recoil_right, self.recoil_up, self.recoil_down):
            box.setCursor(Qt.PointingHandCursor)
            directions.addWidget(box)
        grid.addLayout(directions, 2, 1)
        self.recoil_on = QLineEdit()
        self.recoil_off = QLineEdit()
        grid.addWidget(self._cell("Recoil ON key", self.recoil_on), 3, 0)
        grid.addWidget(self._cell("Recoil OFF key", self.recoil_off), 3, 1)
        lay.addWidget(panel)

    def _build_rapidfire(self, lay) -> None:
        panel, _, grid = self._section(
            "RapidFire",
            "Pistol and DMR profiles with separate adjustable delays and a custom AIM key.",
        )
        self.rapid_enabled = QCheckBox("Enable RapidFire")
        self.rapid_enabled.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self.rapid_enabled, 0, 0)
        self.rapid_weapon = QComboBox()
        self.rapid_weapon.addItem("Pistol", "pistol")
        self.rapid_weapon.addItem("DMR", "dmr")
        grid.addWidget(self._cell("Weapon profile", self.rapid_weapon), 0, 1)
        self.rapid_aim = QLineEdit()
        self.rapid_pistol_delay = self._spin(2000)
        self.rapid_dmr_delay = self._spin(2000)
        grid.addWidget(self._cell("Custom RapidFire AIM key", self.rapid_aim), 1, 0)
        grid.addWidget(self._cell("Pistol delay (ms)", self.rapid_pistol_delay), 1, 1)
        grid.addWidget(self._cell("DMR delay (ms)", self.rapid_dmr_delay), 2, 0)
        self.rapid_pistol_support = QCheckBox("Pistol support")
        self.rapid_dmr_support = QCheckBox("DMR support")
        grid.addWidget(self.rapid_pistol_support, 2, 1)
        grid.addWidget(self.rapid_dmr_support, 3, 1)
        lay.addWidget(panel)

    def _build_autoclicker(self, lay) -> None:
        panel, _, grid = self._section(
            "Auto clicker",
            "Holding the selected mouse button clicks repeatedly. Toggle mode "
            "starts and stops on each press.",
        )
        self.auto_enabled = QCheckBox("Enable auto clicker")
        self.auto_enabled.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self.auto_enabled, 0, 0)
        self.auto_button = QComboBox()
        for value, label in (
            ("left", "Left click"), ("right", "Right click"),
            ("middle", "Middle click"), ("g4", "Side G4"), ("g5", "Side G5"),
        ):
            self.auto_button.addItem(label, value)
        grid.addWidget(self._cell("Auto click button", self.auto_button), 0, 1)
        self.auto_delay = self._spin(5000)
        self.auto_mode = QComboBox()
        self.auto_mode.addItem("Repeat while holding", "hold")
        self.auto_mode.addItem("Toggle on/off", "toggle")
        grid.addWidget(self._cell("Auto click delay (ms)", self.auto_delay), 1, 0)
        grid.addWidget(self._cell("Auto click mode", self.auto_mode), 1, 1)
        lay.addWidget(panel)

    def _build_bindings(self, lay) -> None:
        panel, _, grid = self._section(
            "Bindings & menu",
            "In-game HUD, SHOW/HIDE bindings, delay defaults and key events.",
        )
        self.consent = QCheckBox(
            "I understand this sends real input, may violate rules, and is not "
            "guaranteed safe for my account."
        )
        self.consent.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self.consent, 0, 0, 1, 2)
        self.require_gameloop = QCheckBox("Only fire while GameLoop is foreground")
        self.in_game_menu = QCheckBox("Enable in-game status overlay")
        grid.addWidget(self.require_gameloop, 1, 0)
        grid.addWidget(self.in_game_menu, 1, 1)
        self.show_key = QLineEdit()
        self.hide_key = QLineEdit()
        self.global_aim = QLineEdit()
        grid.addWidget(self._cell("SHOW key", self.show_key), 2, 0)
        grid.addWidget(self._cell("HIDE key", self.hide_key), 2, 1)
        grid.addWidget(self._cell("Global AIM key", self.global_aim), 3, 0)
        self.use_standard = QCheckBox("Use standard delays")
        self.show_key_events = QCheckBox("Show key down / key up")
        grid.addWidget(self.use_standard, 3, 1)
        grid.addWidget(self.show_key_events, 4, 1)
        self.standard_delay = self._spin(2000)
        self.standard_status = QLabel("Currently using a 50 ms delay between actions")
        self.standard_status.setObjectName("faint")
        self.standard_status.setFont(font_for(7.8, 500))
        grid.addWidget(self._cell("Standard delay (ms)", self.standard_delay), 4, 0)
        grid.addWidget(self.standard_status, 5, 0, 1, 2)
        lay.addWidget(panel)

    def _build_live(self, lay) -> None:
        panel, _, grid = self._section(
            "Live status",
            "Current macro and newest input events from this session.",
        )
        self.macro_status = QLabel("Idle")
        self.macro_status.setFont(font_for(9.0, 800))
        self.macro_status.setWordWrap(True)
        self.current_macro = QLabel("Current macro: -")
        self.current_macro.setFont(font_for(8.6, 700))
        grid.addWidget(self._cell("Macro status", self.macro_status), 0, 0)
        grid.addWidget(self._cell("Current macro", self.current_macro), 0, 1)
        overlay_row = QHBoxLayout()
        self.overlay_btn = self._ghost("SHOW OVERLAY")
        self.overlay_btn.setCheckable(True)
        self.overlay_btn.toggled.connect(self._toggle_overlay)
        overlay_row.addWidget(self.overlay_btn)
        grid.addLayout(overlay_row, 1, 0, 1, 2)
        lay.addWidget(panel)

    def _build_exports(self, lay) -> None:
        panel, _, grid = self._section(
            "Exported INI files",
            "Exports are saved under the app data folder. Nothing is uploaded.",
        )
        self.export_list = QListWidget()
        self.export_list.setMaximumHeight(100)
        self.export_list.itemDoubleClicked.connect(self._reimport_exported)
        grid.addWidget(self.export_list, 0, 0, 2, 1)
        folder_btn = self._ghost("OPEN EXPORT FOLDER")
        folder_btn.clicked.connect(self._open_export_folder)
        reimport_btn = self._ghost("RE-IMPORT SELECTED")
        reimport_btn.clicked.connect(self._reimport_exported)
        grid.addWidget(folder_btn, 0, 1)
        grid.addWidget(reimport_btn, 1, 1)
        lay.addWidget(panel)

    # ------------------------------------------------------------------ state
    def _active_macro(self) -> me.Macro | None:
        index = self.current_row
        return self.config.macros[index] if 0 <= index < len(self.config.macros) else None

    @property
    def current_row(self) -> int:
        return self._current_index

    def _refresh_all(self) -> None:
        self._loading = True
        try:
            self.macro_list.clear()
            for macro in self.config.macros:
                self.macro_list.addItem("%s  [%s]  %s" % (
                    macro.name, macro.mode, macro.trigger or "-"
                ))
            if self.config.macros:
                row = next(
                    (i for i, m in enumerate(self.config.macros)
                     if m.name == self.config.active_name), 0
                )
                self.macro_list.setCurrentRow(row)
                self._current_index = row
                self._load_macro(self.config.macros[row])
            self._refresh_actions()
            self._load_sections()
            self._refresh_exports()
        finally:
            self._loading = False

    def _load_macro(self, macro: me.Macro | None) -> None:
        if macro is None:
            return
        self.macro_name.setText(macro.name)
        index = self.macro_mode.findData(macro.mode)
        self.macro_mode.setCurrentIndex(index if index >= 0 else 0)
        self.macro_trigger.setText(macro.trigger)
        index = self.macro_color.findData(macro.color)
        self.macro_color.setCurrentIndex(index if index >= 0 else 0)
        self._load_umt(macro)
        self._update_mode_note()

    def _update_mode_note(self) -> None:
        mode = str(self.macro_mode.currentData() or "once")
        text = next((label for value, label in MODE_LABELS if value == mode), "")
        if mode == "once":
            text += " - your macro will play once after you press the macro key."
        elif mode == "hold":
            text += " - your macro loops continuously while the key is pressed."
        elif mode == "toggle":
            text += " - loops until you press the key again to toggle it off."
        else:
            text += " - press to play, press and hold to repeat while holding."
        self.mode_note.setText(text)

    def _on_macro_selected(self, row: int) -> None:
        if self._loading or row < 0:
            return
        self._store_macro()
        self._current_index = row
        macro = self._active_macro()
        self.config.active_name = macro.name if macro else ""
        self._loading = True
        self._load_macro(macro)
        self._loading = False
        self._refresh_actions()

    def _store_macro(self) -> None:
        macro = self._active_macro()
        if macro is None or self._loading:
            return
        macro.name = self.macro_name.text().strip() or macro.name
        macro.mode = str(self.macro_mode.currentData() or "once")
        macro.trigger = self.macro_trigger.text().strip().upper()
        macro.color = str(self.macro_color.currentData() or "#22d3ee")
        macro.recoil_left = self.umt_values["left"].value()
        macro.recoil_right = self.umt_values["right"].value()
        macro.recoil_up = self.umt_values["up"].value()
        macro.recoil_down = self.umt_values["down"].value()
        macro.recoil_delay_ms = self.umt_delay.value()

    def _add_macro(self) -> None:
        if self._loading:
            return
        self._store_macro()
        macro = me.Macro(
            name="Macro %d" % (len(self.config.macros) + 1),
            mode="once", trigger="F%d" % min(12, len(self.config.macros) + 1),
        )
        self.config.macros.append(macro)
        self.config.active_name = macro.name
        self._refresh_all()
        self.op.add("Added %s" % macro.name, "ok")

    def _delete_macro(self) -> None:
        if self._loading or not self.config.macros:
            return
        answer = QMessageBox.question(
            self, "Delete macro", "Delete the selected macro?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.config.macros.pop(self.current_row)
        self.config.active_name = self.config.macros[0].name if self.config.macros else ""
        self._current_index = 0 if self.config.macros else -1
        self._refresh_all()
        self.op.add("Deleted macro", "warn")

    def _reset_macros(self) -> None:
        if self._loading:
            return
        answer = QMessageBox.question(
            self, "Reset macro list", "Replace the list with the default macro?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.config = me.default_config()
        self.runtime.config = self.config
        self._refresh_all()
        self.op.add("Macro list reset", "warn")

    def _refresh_actions(self) -> None:
        self._loading = True
        self.action_list.clear()
        macro = self._active_macro()
        if macro:
            for action in macro.actions:
                self.action_list.addItem(action.summary())
        self._loading = False

    def _add_action(self) -> None:
        macro = self._active_macro()
        if macro is None:
            return
        macro.actions.append(me.Action(
            kind=str(self.action_kind.currentData() or "tap"),
            key=self.action_key.text().strip().upper(),
            value=self.action_value.text(),
            ms=self.action_hold.value(),
            dx=self.action_dx.value(), dy=self.action_dy.value(),
        ))
        self._refresh_actions()
        self.op.add("Added action: %s" % macro.actions[-1].summary(), "ok")

    def _delete_action(self) -> None:
        macro = self._active_macro()
        row = self.action_list.currentRow()
        if macro is None or row < 0 or row >= len(macro.actions):
            return
        macro.actions.pop(row)
        self._refresh_actions()

    def _clear_actions(self) -> None:
        macro = self._active_macro()
        if macro is None:
            return
        macro.actions.clear()
        self._refresh_actions()
        self.op.add("Actions cleared", "warn")

    def _toggle_record(self, active: bool) -> None:
        self._recording = active
        self.record_btn.setText("Stop recording" if active else "Record keystrokes")
        if active:
            self.op.add("Recording keys - press keys or mouse buttons on this window", "step")

    def keyPressEvent(self, event):
        if self._recording and event.key() != Qt.Key_Escape:
            text = event.text().strip().upper()
            if not text:
                text = QKeySequenceText(event.key())
            macro = self._active_macro()
            if macro is not None:
                macro.actions.append(me.Action("tap", text, ms=20))
                self._refresh_actions()
                self.op.add("Recorded key: %s" % text, "step")
            if event.key() == Qt.Key_Return:
                self._toggle_record(False)
            return
        if self._recording and event.key() == Qt.Key_Escape:
            self._toggle_record(False)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self._recording:
            names = {
                Qt.LeftButton: "left", Qt.RightButton: "right",
                Qt.MiddleButton: "middle", Qt.XButton1: "g4", Qt.XButton2: "g5",
            }
            name = names.get(event.button())
            macro = self._active_macro()
            if name and macro is not None:
                macro.actions.append(me.Action("click", name, ms=20))
                self._refresh_actions()
                self.op.add("Recorded click: %s" % name, "step")
            return
        super().mousePressEvent(event)

    def _load_sections(self) -> None:
        config = self.config
        recoil, rapid, auto = config.recoil, config.rapidfire, config.autoclicker
        self.recoil_enabled.setChecked(recoil.enabled)
        self.recoil_crosshair.setChecked(recoil.crosshair)
        self.recoil_aim.setText(recoil.aim_key)
        self.recoil_delay.setValue(recoil.delay_ms)
        self.recoil_strength.setValue(recoil.strength)
        self.recoil_left.setChecked(recoil.left)
        self.recoil_right.setChecked(recoil.right)
        self.recoil_up.setChecked(recoil.up)
        self.recoil_down.setChecked(recoil.down)
        self.recoil_on.setText(recoil.on_key)
        self.recoil_off.setText(recoil.off_key)
        self.rapid_enabled.setChecked(rapid.enabled)
        index = self.rapid_weapon.findData(rapid.weapon)
        self.rapid_weapon.setCurrentIndex(index if index >= 0 else 0)
        self.rapid_aim.setText(rapid.aim_key)
        self.rapid_pistol_delay.setValue(rapid.pistol_delay_ms)
        self.rapid_dmr_delay.setValue(rapid.dmr_delay_ms)
        self.rapid_pistol_support.setChecked(rapid.pistol_support)
        self.rapid_dmr_support.setChecked(rapid.dmr_support)
        self.auto_enabled.setChecked(auto.enabled)
        index = self.auto_button.findData(auto.button)
        self.auto_button.setCurrentIndex(index if index >= 0 else 0)
        self.auto_delay.setValue(auto.delay_ms)
        index = self.auto_mode.findData(auto.mode)
        self.auto_mode.setCurrentIndex(index if index >= 0 else 0)
        self.consent.setChecked(config.consent)
        self.require_gameloop.setChecked(config.require_gameloop)
        self.in_game_menu.setChecked(config.in_game_menu)
        self._set_overlay_checked(config.in_game_menu)
        self.show_key.setText(config.show_key)
        self.hide_key.setText(config.hide_key)
        self.global_aim.setText(config.aim_key)
        self.use_standard.setChecked(config.use_standard_delays)
        self.show_key_events.setChecked(config.show_key_events)
        self.standard_delay.setValue(config.standard_delay_ms)
        self.standard_status.setText(
            "Currently using a %d ms delay between actions"
            % config.standard_delay_ms
        )

    def _read_form(self) -> None:
        self._store_macro()
        config = self.config
        active = self._active_macro()
        config.active_name = active.name if active else ""
        recoil, rapid, auto = config.recoil, config.rapidfire, config.autoclicker
        recoil.enabled = self.recoil_enabled.isChecked()
        recoil.crosshair = self.recoil_crosshair.isChecked()
        recoil.aim_key = self.recoil_aim.text().strip().upper()
        recoil.delay_ms = self.recoil_delay.value()
        recoil.strength = self.recoil_strength.value()
        recoil.left = self.recoil_left.isChecked()
        recoil.right = self.recoil_right.isChecked()
        recoil.up = self.recoil_up.isChecked()
        recoil.down = self.recoil_down.isChecked()
        recoil.on_key = self.recoil_on.text().strip().upper()
        recoil.off_key = self.recoil_off.text().strip().upper()
        rapid.enabled = self.rapid_enabled.isChecked()
        rapid.weapon = str(self.rapid_weapon.currentData() or "pistol")
        rapid.aim_key = self.rapid_aim.text().strip().upper()
        rapid.pistol_delay_ms = self.rapid_pistol_delay.value()
        rapid.dmr_delay_ms = self.rapid_dmr_delay.value()
        rapid.pistol_support = self.rapid_pistol_support.isChecked()
        rapid.dmr_support = self.rapid_dmr_support.isChecked()
        auto.enabled = self.auto_enabled.isChecked()
        auto.button = str(self.auto_button.currentData() or "left")
        auto.delay_ms = self.auto_delay.value()
        auto.mode = str(self.auto_mode.currentData() or "hold")
        config.consent = self.consent.isChecked()
        config.require_gameloop = self.require_gameloop.isChecked()
        config.in_game_menu = self.in_game_menu.isChecked()
        config.show_key = self.show_key.text().strip().upper()
        config.hide_key = self.hide_key.text().strip().upper()
        config.aim_key = self.global_aim.text().strip().upper()
        config.use_standard_delays = self.use_standard.isChecked()
        config.show_key_events = self.show_key_events.isChecked()
        config.standard_delay_ms = self.standard_delay.value()

    def _save(self) -> None:
        self._read_form()
        try:
            me.validate(self.config)
            me.save_config(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Macro", str(exc))
            return
        self.win.toast("Macro configuration saved")
        self.op.add("Macro configuration saved locally", "ok")

    # ------------------------------------------------------------------ export
    def _export_dir(self) -> Path:
        folder = data_dir() / "macro_exports"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _refresh_exports(self) -> None:
        self.export_list.clear()
        for path in sorted(self._export_dir().glob("*.ini"), key=lambda p: p.name):
            self.export_list.addItem(path.name)

    def _export(self) -> None:
        self._read_form()
        try:
            me.validate(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Macro", str(exc))
            return
        name, ok = QInputDialog.getText(
            self, "Export macro configuration",
            "Name for your .ini file:", text="macros",
        )
        if not ok or not name.strip():
            return
        filename = me.safe_ini_name(name)
        target = self._export_dir() / filename
        try:
            me.export_ini(self.config, target)
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        exports = list(self.win.state.get("macro_exports", []) or [])
        exports.append({
            "name": filename,
            "path": str(target),
            "created": datetime.now().isoformat(timespec="seconds"),
        })
        self.win.state.set("macro_exports", exports[-20:])
        self.win.state.save_settings()
        self._refresh_exports()
        self.win.toast("Exported %s" % filename)
        self.op.add("Exported %s" % filename, "ok")

    def _import_path(self, path: str) -> None:
        if not path:
            return
        try:
            imported = me.import_ini(path)
            me.save_config(imported)
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return
        self.config = imported
        self.runtime.config = imported
        self._refresh_all()
        self.win.toast("Imported macro configuration")
        self.op.add("Imported %s" % Path(path).name, "ok")

    def _import(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import macro INI", str(self._export_dir()), "INI files (*.ini)"
        )
        self._import_path(path)

    def _import_umt(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import UMT config", str(self._export_dir()), "INI files (*.ini)"
        )
        if not path:
            return
        if self.config.macros:
            answer = QMessageBox.question(
                self, "Import UMT config",
                "Replace the current macro list with the UMT sections from "
                "this file? Global recoil, RapidFire and binding settings are "
                "kept.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        try:
            imported = me.import_umt_ini(path, base=self.config)
            me.validate(imported)
            me.save_config(imported)
        except Exception as exc:
            QMessageBox.warning(self, "UMT import failed", str(exc))
            return
        self.config = imported
        self.runtime.config = imported
        self._refresh_all()
        self.win.toast("Imported %d UMT macro(s)" % len(imported.macros))
        self.op.add("Imported UMT config %s" % Path(path).name, "ok")

    def _export_umt(self) -> None:
        self._read_form()
        default = str(self._export_dir() / "umt.ini")
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export UMT config", default, "INI files (*.ini)"
        )
        if not path:
            return
        try:
            target = me.export_umt_ini(self.config, path)
        except Exception as exc:
            QMessageBox.warning(self, "UMT export failed", str(exc))
            return
        self.win.toast("UMT config exported")
        self.op.add("Exported UMT config %s" % target.name, "ok")

    def _reimport_exported(self, *_args) -> None:
        item = self.export_list.currentItem()
        if item is None:
            return
        name = item.text()
        target = self._export_dir() / name
        if target.is_file():
            self._import_path(str(target))

    def _open_export_folder(self) -> None:
        folder = self._export_dir()
        try:
            import os
            os.startfile(str(folder))  # noqa: S606 - opens Explorer on Windows
        except Exception as exc:
            self.op.add("Could not open folder: %s" % exc, "error")

    # ------------------------------------------------------------------ runtime
    def _collect_pressed(self) -> set[str]:
        candidates: list[str] = []
        for macro in self.config.macros:
            candidates.append(macro.trigger)
        candidates.extend([
            self.config.aim_key, self.config.show_key, self.config.hide_key,
            self.config.recoil.aim_key, self.config.recoil.on_key,
            self.config.recoil.off_key, self.config.rapidfire.aim_key,
            self.config.autoclicker.button,
        ])
        pressed: set[str] = set()
        for value in candidates:
            if not value:
                continue
            try:
                if input_sim.is_down(value):
                    pressed.add(me.normalize_key(value))
            except Exception:
                continue
        return pressed

    def _toggle_arm(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.runtime.stop()
            self.config.enabled = False
            self.status_pill.set_pill("Idle")
            self.arm_btn.setText("Arm macros")
            self.overlay.hide()
            self._set_overlay_checked(False)
            self.op.add("Macros disarmed", "warn")
            return
        self._read_form()
        try:
            me.validate(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Macro", str(exc))
            return
        if not self.config.consent:
            QMessageBox.warning(
                self, "Confirmation needed",
                "Tick the risk acknowledgement before arming input automation."
            )
            return
        self.config.enabled = True
        try:
            me.save_config(self.config)
        except Exception as exc:
            self.op.add("Could not save config: %s" % exc, "error")
        self.timer.start()
        self.status_pill.set_pill("Armed")
        self.arm_btn.setText("Disarm macros")
        if self.config.in_game_menu or self.config.recoil.crosshair:
            self.overlay.show()
            self._set_overlay_checked(True)
        self.op.add("Macros armed - GameLoop must be foreground by default", "ok")

    def _tick(self) -> None:
        allowed = not self.win.is_busy
        if allowed and self.config.require_gameloop:
            try:
                allowed = input_sim.is_gameloop_foreground()
            except Exception:
                allowed = False
        try:
            pressed = self._collect_pressed()
        except Exception as exc:
            self.macro_status.setText("Input read failed: %s" % exc)
            return
        events = self.runtime.update(pressed, allowed)
        for event in events:
            self.op.add(event, "step")
            if self.config.show_key_events and event.startswith(("Action:", "Pressed")):
                self.op.add(event, "muted")
            if event == "SHOW" and self.config.in_game_menu:
                self.overlay.show()
                self._set_overlay_checked(True)
            if event == "HIDE":
                self.overlay.hide()
                self._set_overlay_checked(False)
        self.macro_status.setText(self.runtime.status)
        self.current_macro.setText(
            "Current macro: %s" % (self.runtime.current or "-")
        )
        self.overlay.set_text(self.runtime.status, self.runtime.current)
        if not self.config.in_game_menu and not self.config.recoil.crosshair:
            self.overlay.hide()

    def _set_overlay_checked(self, active: bool) -> None:
        self.overlay_btn.blockSignals(True)
        self.overlay_btn.setChecked(active)
        self.overlay_btn.blockSignals(False)

    def _toggle_overlay(self, active: bool) -> None:
        self.config.in_game_menu = active
        if active:
            self.overlay.show()
        else:
            self.overlay.hide()

    def stop_inputs(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.runtime.stop()
            self.config.enabled = False
        self.overlay.hide()

    def on_shown(self):
        self.admin_banner.refresh()
        self.macro_status.setText(self.runtime.status)
        self.current_macro.setText(
            "Current macro: %s" % (self.runtime.current or "-")
        )


def QKeySequenceText(key: int) -> str:
    """Small fallback for non-text keys during recording."""
    try:
        from PySide6.QtGui import QKeySequence
        return QKeySequence(key).toString() or ("KEY-%d" % key)
    except Exception:
        return "KEY-%d" % key
