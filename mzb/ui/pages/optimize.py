"""Performance & Boost page: reversible GameLoop priority, GPU and latency boosts.

Windows tweaks, startup apps, power plans and Windows tools live on the
Safe Tweaks page.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ...engine import optimizer
from .. import icons, theme
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class _Bridge(QObject):
    virtualization = Signal(str)


class TweakCard(Panel):
    def __init__(self, tweak: optimizer.Tweak, page, parent=None):
        super().__init__(parent)
        self.tweak = tweak
        self.page = page
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body = self.body()
        body.setSpacing(6)

        head = QHBoxLayout()
        category = QLabel(tweak.category)
        category.setObjectName("eyebrow")
        category.setFont(font_for(7.4, 800, spacing=1.2))
        head.addWidget(category)
        head.addStretch(1)
        self.status = Pill("Checking")
        head.addWidget(self.status)
        body.addLayout(head)

        title = QLabel(tweak.title)
        title.setFont(font_for(10.4, 800, spacing=0.1))
        title.setWordWrap(True)
        body.addWidget(title)

        desc = QLabel(tweak.description)
        desc.setObjectName("sub")
        desc.setFont(font_for(8.4, 500))
        desc.setWordWrap(True)
        desc.setMinimumHeight(58)
        body.addWidget(desc)

        foot = QHBoxLayout()
        self.check = QCheckBox("Select")
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.setFont(font_for(8.2, 700))
        foot.addWidget(self.check)
        foot.addStretch(1)
        if tweak.needs_admin:
            admin = QLabel("UAC")
            admin.setObjectName("faint")
            admin.setFont(font_for(7.6, 700))
            admin.setToolTip("This option needs one Windows administrator prompt.")
            foot.addWidget(admin)
        body.addLayout(foot)

    def set_state(self, state: str):
        text = {
            "applied": "Applied",
            "external": "Applied externally",
            "partial": "Partial",
            "off": "Off",
        }.get(state, "Off")
        self.status.set_pill(text)


class OptimizePage(BasePage):
    nav_id = "optimize"
    title = "Performance & Boost"
    subtitle = "Reversible GameLoop priority, GPU and latency boosts"

    def __init__(self, win):
        super().__init__(win)
        self.cards: dict[str, TweakCard] = {}
        self._busy = False
        self._virt_reading = False
        self._bridge = _Bridge(self)
        self._bridge.virtualization.connect(self._show_virtualization)
        self._build_ui()
        self._refresh_states()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "Performance & Boost",
            "Reversible GameLoop boosts for CPU priority, GPU preference, "
            "the multimedia scheduler, latency and background overhead.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_options())
        lay.addWidget(self._build_actions())
        lay.addWidget(self._build_moved_note())
        self.op = OperationPanel("BOOST LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(6)
        eyebrow = QLabel("SYSTEM PROFILE")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        left.addWidget(eyebrow)
        title = QLabel("Make Windows give the game a fair turn.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)
        copy = QLabel(
            "These are documented Windows and GameLoop registry values: CPU/GPU "
            "priority, DirectX preferences, the multimedia scheduler, Game DVR "
            "and Delivery Optimization. No anti-cheat, root, injection or "
            "unknown property is used.\n\n"
            "Each option saves its exact previous value first. Revert restores "
            "it or removes the value if it did not exist before."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.0, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)

        self.virt_label = QLabel("Virtualization: checking Windows...")
        self.virt_label.setObjectName("faint")
        self.virt_label.setFont(font_for(8.4, 500))
        self.virt_label.setWordWrap(True)
        left.addWidget(self.virt_label)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(7)
        right.addStretch(1)
        self.state_pill = Pill("Real registry")
        right.addWidget(self.state_pill, 0, Qt.AlignHCenter)
        self.backup_note = QLabel("No saved optimization backups yet.")
        self.backup_note.setObjectName("faint")
        self.backup_note.setFont(font_for(8.2, 500))
        self.backup_note.setWordWrap(True)
        self.backup_note.setAlignment(Qt.AlignCenter)
        right.addWidget(self.backup_note)
        right.addStretch(1)
        row.addLayout(right)
        body = panel.body()
        body.addLayout(row)

        self.restore_check = QCheckBox(
            "Create a System Restore point first (recommended)"
        )
        self.restore_check.setChecked(
            bool(self.state.get("optimizer_restore_point", True))
        )
        self.restore_check.toggled.connect(self._restore_toggled)
        body.addWidget(self.restore_check)
        return panel

    def _build_options(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("OPTIONS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        hint = QLabel("Select the rows you want, then choose “Apply selected” or “Revert selected”")
        hint.setObjectName("faint")
        hint.setFont(font_for(8.0, 500))
        head.addWidget(hint)
        body.addLayout(head)
        body.addWidget(h_line())

        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(9)
        for index, tweak in enumerate(optimizer.TWEAKS):
            card = TweakCard(tweak, self)
            self.cards[tweak.id] = card
            grid.addWidget(card, index // 2, index % 2)
        body.addWidget(host)
        return panel

    def _build_moved_note(self) -> QWidget:
        panel = Panel(row=True)
        row = QHBoxLayout()
        row.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(2)
        head = QLabel("Looking for Windows tweaks, startup apps or power plans?")
        head.setFont(font_for(9.6, 700))
        text.addWidget(head)
        sub = QLabel("They moved to Safe Tweaks, together with the new "
                     "7vx Optimized power plan.")
        sub.setObjectName("faint")
        sub.setFont(font_for(8.2, 500))
        sub.setWordWrap(True)
        text.addWidget(sub)
        row.addLayout(text, 1)
        self.safe_tweaks_btn = QPushButton("Open Safe Tweaks")
        self.safe_tweaks_btn.setObjectName("ghost")
        self.safe_tweaks_btn.setCursor(Qt.PointingHandCursor)
        self.safe_tweaks_btn.setMinimumHeight(38)
        icons.set_button_icon(self.safe_tweaks_btn, "safe_tweaks",
                              theme.current().get("accent", "#FFC61A"), 16)
        self.safe_tweaks_btn.clicked.connect(lambda: self.win._select("safe_tweaks"))
        row.addWidget(self.safe_tweaks_btn)
        panel.body().addLayout(row)
        return panel

    def _build_actions(self) -> QWidget:
        panel = Panel(row=True)
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.apply_btn = GlowButton("Apply selected", size=(210, 46))
        self.apply_btn.clicked.connect(self._apply_selected)
        row.addWidget(self.apply_btn)
        self.revert_btn = QPushButton("Revert selected")
        self.revert_btn.setObjectName("ghost")
        self.revert_btn.setCursor(Qt.PointingHandCursor)
        self.revert_btn.setMinimumHeight(42)
        self.revert_btn.clicked.connect(self._revert_selected)
        row.addWidget(self.revert_btn)
        self.refresh_btn = QPushButton("Refresh status")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(42)
        self.refresh_btn.clicked.connect(self._refresh_states)
        row.addWidget(self.refresh_btn)
        self.select_btn = QPushButton("Select all")
        self.select_btn.setObjectName("ghost")
        self.select_btn.setCursor(Qt.PointingHandCursor)
        self.select_btn.setMinimumHeight(42)
        self.select_btn.clicked.connect(self._select_all)
        row.addWidget(self.select_btn)
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setMinimumHeight(42)
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_states()
        self._refresh_virtualization()

    def _restore_toggled(self, checked: bool):
        self.state.set("optimizer_restore_point", bool(checked))
        self.state.save_settings()

    def _refresh_states(self):
        if self._busy:
            return
        for tweak in optimizer.TWEAKS:
            self.cards[tweak.id].set_state(optimizer.tweak_state(tweak.id))
        backups = optimizer.registry.load_backups().get("tweaks", {})
        count = len(backups) if isinstance(backups, dict) else 0
        if count:
            self.backup_note.setText(
                "%d option%s saved previous values. Revert restores them."
                % (count, " has" if count == 1 else "s have")
            )
        else:
            self.backup_note.setText("No saved optimization backups yet.")
        self.state_pill.set_pill("Reversible")

    def _refresh_virtualization(self):
        # PowerShell can take seconds; never block the UI thread on it.
        if self._virt_reading:
            return
        self._virt_reading = True

        def work():
            try:
                text = optimizer.virtualization_status()
            except Exception as exc:  # pragma: no cover - Windows specific
                text = "Windows could not report the hypervisor state: %s" % exc
            self._bridge.virtualization.emit(text)

        threading.Thread(target=work, daemon=True).start()

    def _show_virtualization(self, text: str):
        self._virt_reading = False
        self.virt_label.setText("Virtualization: " + text)

    def _selected_ids(self) -> list[str]:
        return [
            tweak.id for tweak in optimizer.TWEAKS
            if self.cards[tweak.id].check.isChecked()
        ]

    def _select_all(self):
        for card in self.cards.values():
            card.check.setChecked(True)

    def _clear(self):
        for card in self.cards.values():
            card.check.setChecked(False)

    # ------------------------------------------------------------------ actions
    def _apply_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one optimization option", "warn")
            return
        restore = self.restore_check.isChecked()
        if restore:
            answer = QMessageBox.question(
                self, "Create a restore point?",
                "Windows will ask for administrator permission to create a "
                "System Restore point, then the selected tweaks may ask again "
                "if they touch HKLM.\n\nContinue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying selected options...", "accent")
        self._log("Selected: %s" % ", ".join(
            optimizer.TWEAK_MAP[i].title for i in ids), "step")
        worker = self.win.start_task(
            lambda step: optimizer.apply_tweaks(
                ids, step, restore_point_first=restore),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _revert_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one optimization option", "warn")
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Reverting selected options...", "accent")
        worker = self.win.start_task(
            lambda step: optimizer.revert_tweaks(ids, step),
            self._on_step, self._on_revert_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _on_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Apply failed", "error")
            self._log(str(result), "error")
            self.win.toast("Optimization was not applied", "error")
            QMessageBox.warning(self, "Optimization not applied", str(result))
            self._refresh_states()
            return
        self.op.set_status("Applied and verified", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_states()

    def _on_revert_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Revert failed", "error")
            self._log(str(result), "error")
            self.win.toast("The previous values were not restored", "error")
            QMessageBox.warning(self, "Revert failed", str(result))
            self._refresh_states()
            return
        self.op.set_status("Previous values restored", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_states()

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self.apply_btn.setEnabled(not busy)
        self.revert_btn.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.select_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)
        for card in self.cards.values():
            card.check.setEnabled(not busy)

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)
