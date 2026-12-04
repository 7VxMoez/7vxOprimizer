"""Jump + Prone simultaneous-key page for GameLoop."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QSpinBox, QVBoxLayout, QWidget,
)

from ...engine import input_sim, jump_prone
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for
from . import BasePage, page_root


class JumpPronePage(BasePage):
    nav_id = "jump_prone"
    title = "Jump + Prone"
    subtitle = (
        "Press two chosen keys instantly together - plain Windows input, "
        "no game files and no anti-cheat bypass"
    )

    def __init__(self, win):
        super().__init__(win)
        self.config = jump_prone.load_config()
        self.runtime = jump_prone.JumpProneRuntime(self.config)
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        _, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "JUMP + PRONE",
            jump_prone.DEFAULT_NOTES,
        ))
        lay.addWidget(self._warning())

        top = QHBoxLayout()
        self.status_pill = Pill("Idle")
        top.addWidget(self.status_pill)
        top.addStretch(1)
        self.save_btn = self._ghost("SAVE CONFIG")
        self.save_btn.clicked.connect(self._save)
        top.addWidget(self.save_btn)
        lay.addLayout(top)

        panel, _, grid = self._section(
            "Key pair",
            "Type the exact letters you assigned in GameLoop key mapping.",
        )
        self.prone_edit = QLineEdit()
        self.prone_edit.setMaxLength(12)
        self.prone_edit.setAlignment(Qt.AlignCenter)
        self.prone_edit.setFont(font_for(11.0, 800))
        self.climb_edit = QLineEdit()
        self.climb_edit.setMaxLength(12)
        self.climb_edit.setAlignment(Qt.AlignCenter)
        self.climb_edit.setFont(font_for(11.0, 800))
        grid.addWidget(self._cell("Prone key in game", self.prone_edit,
                                  "Example: C"), 0, 0)
        grid.addWidget(self._cell("Climb / second jump key", self.climb_edit,
                                  "The unused letter you bound in GameLoop. Example: V"), 0, 1)

        self.trigger_combo = QComboBox()
        for value, label in (
            ("middle", "Middle mouse button"),
            ("right", "Right mouse button"),
            ("left", "Left mouse button"),
            ("g4", "Side button G4 (XB1)"),
            ("g5", "Side button G5 (XB2)"),
        ):
            self.trigger_combo.addItem(label, value)
        grid.addWidget(self._cell("Press this mouse button", self.trigger_combo,
                                  "Both letters are pressed at the same instant."), 1, 0)

        self.hold_spin = QSpinBox()
        self.hold_spin.setRange(5, 500)
        self.hold_spin.setSuffix(" ms")
        grid.addWidget(self._cell("How long keys stay down", self.hold_spin,
                                  "45 ms is a good starting point."), 1, 1)
        lay.addWidget(panel)

        safety, _, safety_grid = self._section(
            "Safety",
            "Input is sent with Win32 SendInput. The game can accept or ignore it.",
        )
        self.consent = QCheckBox(
            "I understand this sends real keystrokes, may violate game or "
            "emulator rules, and is not guaranteed to be safe for my account."
        )
        self.consent.setCursor(Qt.PointingHandCursor)
        safety_grid.addWidget(self.consent, 0, 0, 1, 2)
        self.require_gameloop = QCheckBox(
            "Only fire while GameLoop is the foreground window"
        )
        self.require_gameloop.setCursor(Qt.PointingHandCursor)
        safety_grid.addWidget(self.require_gameloop, 1, 0, 1, 2)
        lay.addWidget(safety)

        live, _, live_grid = self._section("Live status", "Updated every 30 ms.")
        self.live_label = QLabel("Idle")
        self.live_label.setWordWrap(True)
        self.live_label.setFont(font_for(9.0, 700))
        self.count_label = QLabel("Times fired: 0")
        self.count_label.setFont(font_for(8.5, 600))
        live_grid.addWidget(self.live_label, 0, 0)
        live_grid.addWidget(self.count_label, 0, 1)
        lay.addWidget(live)

        self.op = OperationPanel("INPUT LOG")
        lay.addWidget(self.op)

        arm_row = QHBoxLayout()
        self.arm_btn = GlowButton("ARM JUMP + PRONE")
        self.arm_btn.setMinimumHeight(46)
        self.arm_btn.clicked.connect(self._toggle_arm)
        arm_row.addWidget(self.arm_btn)
        lay.addLayout(arm_row)

        note = QLabel(
            "No game memory, anti-cheat component or save file is touched. "
            "Windows reports how many input events it accepted; the app never "
            "claims the game reacted. Press DISARM before using other programs."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        lay.addWidget(note)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    @staticmethod
    def _ghost(text: str):
        from PySide6.QtWidgets import QPushButton
        button = QPushButton(text)
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(30)
        button.setFont(font_for(8.0, 700))
        return button

    @staticmethod
    def _warning() -> QLabel:
        label = QLabel(
            "USE AT YOUR OWN RISK - this is input automation. It is not a "
            "safety tool, not an anti-cheat bypass, and no account-safety "
            "result is promised."
        )
        label.setObjectName("error")
        label.setWordWrap(True)
        label.setFont(font_for(8.0, 800))
        return label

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
        sub.setFont(font_for(8.4, 500))
        sub.setWordWrap(True)
        body.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)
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

    def _read_form(self) -> None:
        config = self.config
        config.prone_key = self.prone_edit.text().strip().upper()
        config.climb_key = self.climb_edit.text().strip().upper()
        config.trigger = str(self.trigger_combo.currentData() or "middle")
        config.hold_ms = self.hold_spin.value()
        config.consent = self.consent.isChecked()
        config.require_gameloop = self.require_gameloop.isChecked()

    def _refresh(self) -> None:
        config = self.config
        self.prone_edit.setText(config.prone_key)
        self.climb_edit.setText(config.climb_key)
        index = self.trigger_combo.findData(config.trigger)
        self.trigger_combo.setCurrentIndex(index if index >= 0 else 0)
        self.hold_spin.setValue(config.hold_ms)
        self.consent.setChecked(config.consent)
        self.require_gameloop.setChecked(config.require_gameloop)
        self.live_label.setText(self.runtime.status)
        self.count_label.setText("Times fired: %d" % self.runtime.count)
        self.status_pill.set_pill("Armed" if self.timer.isActive() else "Idle")
        self.arm_btn.setText("DISARM JUMP + PRONE" if self.timer.isActive()
                             else "ARM JUMP + PRONE")

    def _save(self) -> None:
        self._read_form()
        try:
            jump_prone.validate(self.config)
            jump_prone.save_config(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Jump + Prone", str(exc))
            return
        self.win.toast("Jump + Prone configuration saved")
        self.op.add("Configuration saved locally", "ok")

    def _toggle_arm(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.runtime.stop()
            self.config.enabled = False
            self.status_pill.set_pill("Idle")
            self.arm_btn.setText("ARM JUMP + PRONE")
            self.op.add("Disarmed", "warn")
            return
        self._read_form()
        try:
            jump_prone.validate(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Jump + Prone", str(exc))
            return
        if not self.config.consent:
            QMessageBox.warning(
                self, "Confirmation needed",
                "Tick the risk acknowledgement before arming input automation."
            )
            return
        self.config.enabled = True
        try:
            jump_prone.save_config(self.config)
        except Exception as exc:
            self.op.add(str(exc), "error")
        self.timer.start()
        self.status_pill.set_pill("Armed")
        self.arm_btn.setText("DISARM JUMP + PRONE")
        self.op.add("Armed - input will fire only while the chosen button is pressed", "ok")

    def _tick(self) -> None:
        allowed = not self.win.is_busy
        if allowed and self.config.require_gameloop:
            try:
                allowed = input_sim.is_gameloop_foreground()
            except Exception:
                allowed = False
        for event in self.runtime.update(allowed):
            self.op.add(event, "step")
        self.live_label.setText(self.runtime.status)
        self.count_label.setText("Times fired: %d" % self.runtime.count)

    def stop_inputs(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.runtime.stop()
            self.config.enabled = False

    def on_shown(self):
        self.live_label.setText(self.runtime.status)
