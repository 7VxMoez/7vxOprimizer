"""Jump & Prone page: mouse-button key combos for GameLoop key mapping."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ...core import elevation
from ...engine import input_sim, jump_prone
from ..admin_banner import AdminBanner
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, nice_label
from . import BasePage, page_root

TRIGGER_LABELS = (
    ("middle", "Middle mouse button"),
    ("g4", "Side button G4 (back)"),
    ("g5", "Side button G5 (forward)"),
    ("right", "Right mouse button"),
    ("left", "Left mouse button"),
)
MODE_LABELS = (
    ("together", "All at the same instant"),
    ("sequence", "Very fast, one after another"),
    ("rolling", "Rolled (down in order, up together)"),
)
WHEN_LABELS = (
    ("press", "As the button is pressed"),
    ("release", "As the button is released"),
    ("while_held", "Hold keys while button is held"),
    ("repeat", "Repeat while button is held"),
)


class KeyTester(QLineEdit):
    """Click here, press your mouse button: shows which keys arrived and how
    many milliseconds apart."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Click here, then press your combo button - letters appear here")
        self.setMinimumHeight(38)
        self.setFont(font_for(11.0, 800))
        self._stamps: list[tuple[str, int]] = []
        self.report = QLabel("")
        self.report.setObjectName("faint")
        self.report.setFont(font_for(8.4, 600))
        self._flush = QTimer(self)
        self._flush.setSingleShot(True)
        self._flush.setInterval(250)
        self._flush.timeout.connect(self._summarise)

    def keyPressEvent(self, event):
        if not event.isAutoRepeat():
            text = event.text().upper() or input_sim.key_label(event.nativeVirtualKey())
            self._stamps.append((text, int(event.timestamp())))
            self._flush.start()
        super().keyPressEvent(event)

    def _summarise(self):
        if not self._stamps:
            return
        keys = [key for key, _stamp in self._stamps]
        spread = self._stamps[-1][1] - self._stamps[0][1]
        if len(keys) == 1:
            self.report.setText("Received %s" % keys[0])
        else:
            self.report.setText(
                "Received %s  -  %d ms from first to last key%s"
                % (" + ".join(keys), spread,
                   "  (same instant)" if spread <= 1 else "")
            )
        self._stamps.clear()
        if len(self.text()) > 40:
            self.setText(self.text()[-12:])


class BindingCard(QWidget):
    """Editor for one trigger -> keys combo."""

    def __init__(self, page, binding: jump_prone.KeyBinding, parent=None):
        super().__init__(parent)
        self.page = page
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.enabled = QCheckBox()
        self.enabled.setCursor(Qt.PointingHandCursor)
        self.enabled.setToolTip("Turn this combo on or off")
        head.addWidget(self.enabled)
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.name.setPlaceholderText("Combo name")
        self.name.setFont(font_for(9.4, 800))
        head.addWidget(self.name, 1)
        self.describe = QLabel("")
        self.describe.setObjectName("faint")
        self.describe.setFont(font_for(8.0, 600))
        head.addWidget(self.describe, 2)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setObjectName("ghost")
        self.remove_btn.setCursor(Qt.PointingHandCursor)
        self.remove_btn.setFixedHeight(30)
        self.remove_btn.clicked.connect(lambda: page.remove_binding(self))
        head.addWidget(self.remove_btn)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        for column in range(4):
            grid.setColumnStretch(column, 1)
        self.trigger_combo = QComboBox()
        for value, label in TRIGGER_LABELS:
            self.trigger_combo.addItem(label, value)
        grid.addWidget(page.cell("Mouse button", self.trigger_combo), 0, 0)
        self.keys_edit = QLineEdit()
        self.keys_edit.setMaxLength(40)
        self.keys_edit.setAlignment(Qt.AlignCenter)
        self.keys_edit.setFont(font_for(12.0, 800))
        self.keys_edit.setPlaceholderText("kz")
        self.keys_edit.setToolTip(
            "Letters to send: kz = K and Z.\n"
            "Key names work too: SPACE, CTRL, SHIFT, F1-F12, {SPACE} c"
        )
        grid.addWidget(page.cell("Keys to send", self.keys_edit,
                                 "kz = K + Z. SPACE, CTRL, F5 also work."), 0, 1)
        self.mode_combo = QComboBox()
        for value, label in MODE_LABELS:
            self.mode_combo.addItem(label, value)
        grid.addWidget(page.cell("How the keys go out", self.mode_combo), 0, 2)
        self.when_combo = QComboBox()
        for value, label in WHEN_LABELS:
            self.when_combo.addItem(label, value)
        grid.addWidget(page.cell("When", self.when_combo), 0, 3)
        self.hold_spin = QSpinBox()
        self.hold_spin.setRange(1, 500)
        self.hold_spin.setSuffix(" ms")
        grid.addWidget(page.cell("Keys stay down", self.hold_spin,
                                 "GameLoop likes 30-60 ms."), 1, 0)
        self.gap_spin = QSpinBox()
        self.gap_spin.setRange(0, 200)
        self.gap_spin.setSuffix(" ms")
        grid.addWidget(page.cell("Gap between keys", self.gap_spin,
                                 "Only for fast / rolled modes."), 1, 1)
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(20, 2000)
        self.repeat_spin.setSuffix(" ms")
        grid.addWidget(page.cell("Repeat every", self.repeat_spin,
                                 "Only for Repeat while held."), 1, 2)
        lay.addLayout(grid)

        self.set_binding(binding)
        for signal in (
            self.enabled.toggled, self.name.textChanged, self.keys_edit.textChanged,
            self.trigger_combo.currentIndexChanged, self.mode_combo.currentIndexChanged,
            self.when_combo.currentIndexChanged, self.hold_spin.valueChanged,
            self.gap_spin.valueChanged, self.repeat_spin.valueChanged,
        ):
            signal.connect(self._refresh_text)

    def set_binding(self, binding: jump_prone.KeyBinding):
        self.enabled.setChecked(binding.enabled)
        self.name.setText(binding.name)
        self.keys_edit.setText(binding.keys)
        for combo, value in ((self.trigger_combo, binding.trigger),
                             (self.mode_combo, binding.mode),
                             (self.when_combo, binding.when)):
            combo.setCurrentIndex(max(0, combo.findData(value)))
        self.hold_spin.setValue(binding.hold_ms)
        self.gap_spin.setValue(binding.gap_ms)
        self.repeat_spin.setValue(binding.repeat_ms)
        self._refresh_text()

    def binding(self) -> jump_prone.KeyBinding:
        return jump_prone.KeyBinding.from_dict({
            "name": self.name.text().strip() or "Combo",
            "trigger": self.trigger_combo.currentData(),
            "keys": self.keys_edit.text().strip(),
            "mode": self.mode_combo.currentData(),
            "when": self.when_combo.currentData(),
            "hold_ms": self.hold_spin.value(),
            "gap_ms": self.gap_spin.value(),
            "repeat_ms": self.repeat_spin.value(),
            "enabled": self.enabled.isChecked(),
        })

    def _refresh_text(self, *_args):
        binding = self.binding()
        try:
            binding.codes()
            self.describe.setText(binding.describe())
            self.describe.setObjectName("faint")
        except input_sim.InputError as exc:
            self.describe.setText(str(exc))
            self.describe.setObjectName("error")
        self.describe.style().unpolish(self.describe)
        self.describe.style().polish(self.describe)
        self.page.mark_dirty()


class JumpPronePage(BasePage):
    nav_id = "jump_prone"
    title = "Jump & Prone"
    subtitle = "Mouse button -> several keys at the same instant"

    def __init__(self, win):
        super().__init__(win)
        self.config = jump_prone.load_config()
        self.runtime = jump_prone.JumpProneRuntime(self.config)
        self.cards: list[BindingCard] = []
        self._dirty = False
        self._building = True
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self._building = False
        self._refresh()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        _, lay, scroll = page_root()
        lay.addWidget(SectionTitle("Jump & Prone", jump_prone.DEFAULT_NOTES, icon="jump_prone"))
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
        lay.addLayout(top)

        combos = Panel()
        self.combo_body = combos.body()
        self.combo_body.setSpacing(10)
        head = QHBoxLayout()
        eyebrow = QLabel("COMBOS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(8.2, 800, spacing=1.3))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.add_btn = self._ghost("+ Add combo")
        self.add_btn.clicked.connect(self.add_binding)
        head.addWidget(self.add_btn)
        self.combo_body.addLayout(head)
        self.cards_host = QVBoxLayout()
        self.cards_host.setSpacing(14)
        self.combo_body.addLayout(self.cards_host)
        for binding in self.config.bindings:
            self._add_card(binding)
        lay.addWidget(combos)

        safety, _, safety_grid = self._section(
            "Safety",
            "Keys are sent with Win32 SendInput using hardware scan codes, "
            "which GameLoop's key mapping reads. The game can still ignore them.",
        )
        self.consent = QCheckBox(
            "I understand this sends real keystrokes, may violate game or "
            "emulator rules, and is not guaranteed to be safe for my account."
        )
        self.consent.setCursor(Qt.PointingHandCursor)
        safety_grid.addWidget(self.consent, 0, 0, 1, 2)
        self.require_gameloop = QCheckBox(
            "Only fire while GameLoop is the foreground window (the tester box "
            "below always works)"
        )
        self.require_gameloop.setCursor(Qt.PointingHandCursor)
        safety_grid.addWidget(self.require_gameloop, 1, 0, 1, 2)
        lay.addWidget(safety)

        live, body, live_grid = self._section(
            "Live status and tester",
            "Arm, click inside the box, then press your mouse button.",
        )
        self.tester = KeyTester()
        live_grid.addWidget(self.tester, 0, 0, 1, 2)
        live_grid.addWidget(self.tester.report, 1, 0, 1, 2)
        self.live_label = QLabel("Idle")
        self.live_label.setWordWrap(True)
        self.live_label.setFont(font_for(9.0, 700))
        self.count_label = QLabel("Times fired: 0")
        self.count_label.setFont(font_for(8.5, 600))
        live_grid.addWidget(self.live_label, 2, 0)
        live_grid.addWidget(self.count_label, 2, 1)
        lay.addWidget(live)

        self.op = OperationPanel("INPUT LOG")
        lay.addWidget(self.op)

        arm_row = QHBoxLayout()
        self.arm_btn = GlowButton("Arm combos")
        self.arm_btn.setMinimumHeight(46)
        self.arm_btn.clicked.connect(self._toggle_arm)
        arm_row.addWidget(self.arm_btn)
        lay.addLayout(arm_row)

        note = QLabel(
            "No game memory, anti-cheat component or save file is touched. "
            "Windows reports how many input events it accepted; the app never "
            "claims the game reacted. Disarm before using other programs."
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
        button = QPushButton(nice_label(text))
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(34)
        button.setFont(font_for(9.0, 600))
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
    def cell(label: str, widget: QWidget, hint: str = "") -> QWidget:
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

    # ------------------------------------------------------------------ cards
    def _add_card(self, binding: jump_prone.KeyBinding) -> BindingCard:
        card = BindingCard(self, binding)
        if self.cards:
            line = QLabel()
            line.setFixedHeight(1)
            line.setStyleSheet("background: rgba(255,255,255,0.07);")
            card.layout().insertWidget(0, line)
        self.cards.append(card)
        self.cards_host.addWidget(card)
        self._update_card_buttons()
        return card

    def _update_card_buttons(self):
        for card in self.cards:
            card.remove_btn.setEnabled(len(self.cards) > 1)
        if hasattr(self, "add_btn"):
            self.add_btn.setEnabled(len(self.cards) < jump_prone.MAX_BINDINGS)

    def add_binding(self):
        if len(self.cards) >= jump_prone.MAX_BINDINGS:
            return
        used = {card.binding().trigger for card in self.cards}
        free = next((value for value, _label in TRIGGER_LABELS if value not in used), "g4")
        self._add_card(jump_prone.KeyBinding(name="Combo %d" % (len(self.cards) + 1),
                                             trigger=free, keys=""))
        self.mark_dirty()

    def remove_binding(self, card: BindingCard):
        if len(self.cards) <= 1 or card not in self.cards:
            return
        self.cards.remove(card)
        self.cards_host.removeWidget(card)
        card.deleteLater()
        self._update_card_buttons()
        self.mark_dirty()

    def mark_dirty(self):
        if getattr(self, "_building", False):
            return
        self._dirty = True
        if self.runtime.running:
            self.live_label.setText("Changes apply after you re-arm (or Save).")

    # ------------------------------------------------------------------ state
    def _read_form(self) -> None:
        config = self.config
        config.bindings = [card.binding() for card in self.cards]
        config.consent = self.consent.isChecked()
        config.require_gameloop = self.require_gameloop.isChecked()

    def _refresh(self) -> None:
        config = self.config
        self.consent.setChecked(config.consent)
        self.require_gameloop.setChecked(config.require_gameloop)
        self.live_label.setText(self.runtime.status)
        self.count_label.setText("Times fired: %d" % self.runtime.count)
        armed = self.runtime.running
        self.status_pill.set_pill("Armed" if armed else "Idle")
        self.arm_btn.setText("Disarm combos" if armed else "Arm combos")

    def _save(self) -> None:
        self._read_form()
        try:
            jump_prone.validate(self.config)
            jump_prone.save_config(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Jump & Prone", str(exc))
            return
        self._dirty = False
        if self.runtime.running:
            self.runtime.config = self.config
        self.win.toast("Jump & Prone combos saved")
        self.op.add("Configuration saved locally", "ok")

    def _allowed(self) -> bool:
        """Runs on the input thread: gate firing to GameLoop or the tester."""
        if self.win.is_busy:
            return False
        if self._tester_focused:
            return True
        if not self.config.require_gameloop:
            return True
        try:
            return input_sim.is_gameloop_foreground()
        except Exception:
            return False

    def _toggle_arm(self) -> None:
        if self.runtime.running:
            self.stop_inputs()
            self._refresh()
            self.op.add("Disarmed", "warn")
            return
        self._read_form()
        try:
            jump_prone.validate(self.config)
        except Exception as exc:
            QMessageBox.warning(self, "Jump & Prone", str(exc))
            return
        if not self.config.consent:
            QMessageBox.warning(
                self, "Confirmation needed",
                "Tick the risk acknowledgement before arming input automation."
            )
            return
        if elevation.input_blocked():
            self.admin_banner.refresh()
            answer = QMessageBox.question(
                self, "GameLoop runs as administrator",
                "GameLoop is running as administrator, so Windows will drop the "
                "keys this app sends.\n\nRestart 7vxOptimizer as administrator now?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if answer == QMessageBox.Yes:
                self.win.restart_as_admin()
                return
            self.op.add("Armed without admin rights - GameLoop will ignore the keys", "warn")
        self.config.enabled = True
        try:
            jump_prone.save_config(self.config)
            self._dirty = False
        except Exception as exc:
            self.op.add(str(exc), "error")
        self.runtime.config = self.config
        self._tester_focused = False
        self.runtime.start(self._allowed)
        self.timer.start()
        self._refresh()
        for binding in self.config.bindings:
            if binding.enabled:
                self.op.add("Armed: %s" % binding.describe(), "ok")

    _tester_focused = False

    def _tick(self) -> None:
        self._tester_focused = self.tester.hasFocus() and self.isActiveWindow()
        for event in self.runtime.drain_events():
            self.op.add(event, "step")
        status = self.runtime.status
        if self.runtime.last_latency_ms:
            status += "  ·  last combo took %.0f ms" % self.runtime.last_latency_ms
        self.live_label.setText(status)
        self.count_label.setText("Times fired: %d" % self.runtime.count)

    def stop_inputs(self) -> None:
        self.timer.stop()
        self.runtime.stop()
        self.config.enabled = False

    def on_shown(self):
        self.live_label.setText(self.runtime.status)
        self.admin_banner.refresh()
