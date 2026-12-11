"""Joystick Speed Editor — GameLoop TVM_100.xml WASD speed values.

This page edits only the four lower-case ``speed`` attributes attached to the
WASD CrossKey entries in ``%APPDATA%\\AndroidTbox\\TVM_100.xml``.  Every write
is preceded by a verified timestamped backup and is read back afterwards.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSizePolicy,
    QSpinBox, QVBoxLayout, QWidget,
)

from ...core import gameloop
from ...engine import tvm
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class SpeedCard(Panel):
    """One editable joystick speed card."""

    def __init__(self, page, index: int, parent=None):
        super().__init__(parent)
        self.page = page
        self.index = index
        self.entry: tvm.SpeedEntry | None = None
        self.body().setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.mode_tag = QLabel("MODE %02d" % (index + 1))
        self.mode_tag.setObjectName("eyebrow")
        self.mode_tag.setFont(font_for(7.4, 800, spacing=1.3))
        head.addWidget(self.mode_tag)
        head.addStretch(1)
        self.type_pill = Pill("WASD")
        self.type_pill.setToolTip("WASD · CrossKey joystick speed")
        head.addWidget(self.type_pill)
        self.body().addLayout(head)

        self.mode_label = QLabel("Loading…")
        self.mode_label.setFont(font_for(15.0, 700))
        self.mode_label.setWordWrap(True)
        self.body().addWidget(self.mode_label)

        self.current_label = QLabel("CURRENT —")
        self.current_label.setObjectName("faint")
        self.current_label.setFont(font_for(8.2, 600, mono=True))
        self.body().addWidget(self.current_label)

        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel("NEW SPEED")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.4, 800, spacing=1.2))
        row.addWidget(label)
        row.addStretch(1)
        self.body().addLayout(row)

        self.spin = QSpinBox()
        self.spin.setRange(tvm.MIN_SPEED, tvm.MAX_SPEED)
        self.spin.setSingleStep(10)
        self.spin.setAccelerated(True)
        self.spin.setAlignment(Qt.AlignRight)
        self.spin.setMinimumWidth(90)
        self.spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.spin.setMinimumHeight(48)
        self.spin.setFont(font_for(16.0, 700))
        self.spin.setToolTip(
            "Custom joystick speed. Recommended value: %d. Default: %d."
            % (tvm.RECOMMENDED_SPEED, tvm.DEFAULT_SPEED)
        )
        self.spin.valueChanged.connect(self._value_changed)
        self.body().addWidget(self.spin)

        self.delta_label = QLabel("Recommended %d" % tvm.RECOMMENDED_SPEED)
        self.delta_label.setObjectName("faint")
        self.delta_label.setFont(font_for(8.2, 500))
        self.body().addWidget(self.delta_label)

    def set_entry(self, entry: tvm.SpeedEntry):
        self.entry = entry
        self.mode_label.setText(entry.mode_name or (
            "Mode %s" % entry.mode_id if entry.mode_id else "WASD mode"
        ))
        self.current_label.setText("CURRENT %d" % entry.speed)
        self.spin.blockSignals(True)
        self.spin.setValue(entry.speed)
        self.spin.blockSignals(False)
        self.spin.setEnabled(True)
        self._update_delta(entry.speed)

    def set_unavailable(self, reason: str = "TVM_100.xml is not loaded"):
        self.entry = None
        self.mode_label.setText("Unavailable")
        self.current_label.setText("CURRENT —")
        self.spin.blockSignals(True)
        self.spin.setValue(0)
        self.spin.blockSignals(False)
        self.spin.setEnabled(False)
        self.delta_label.setText(reason)

    def value(self) -> int:
        return int(self.spin.value())

    def set_value(self, value: int):
        self.spin.setValue(int(value))

    def _value_changed(self, value: int):
        self._update_delta(int(value))
        self.page._update_apply_state()

    def _update_delta(self, value: int):
        if self.entry is None:
            return
        if value == self.entry.speed:
            self.delta_label.setText(
                "No change · recommended %d" % tvm.RECOMMENDED_SPEED
            )
        else:
            self.delta_label.setText(
                "%d → %d · recommended %d"
                % (self.entry.speed, value, tvm.RECOMMENDED_SPEED)
            )


class JoystickSpeedPage(BasePage):
    nav_id = "joystick"
    title = "Joystick Speed Editor"
    subtitle = "GameLoop TVM_100.xml · four WASD speeds · recommended 150"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._entries: list[tvm.SpeedEntry] = []
        self._current_speeds: list[int] = []
        self._latest_backup: tvm.BackupInfo | None = None
        self._game_running = False
        self._build_ui()
        self._refresh_status(quiet=True)
        self._set_busy(False)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "JOYSTICK SPEED EDITOR",
            "Tune the four WASD joystick speeds stored in GameLoop's "
            "%APPDATA%\\AndroidTbox\\TVM_100.xml. Recommended speed: 150. "
            "Only those four speed values are changed.",
        ))
        lay.addWidget(self._build_hero())
        lay.addLayout(self._build_cards())
        lay.addWidget(self._build_file_panel())
        lay.addWidget(self._build_backup_panel())

        self.op = OperationPanel("JOYSTICK LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)

        bottom = QWidget()
        bottom_lay = QVBoxLayout(bottom)
        bottom_lay.setContentsMargins(24, 0, 24, 14)
        bottom_lay.setSpacing(0)
        bottom_lay.addWidget(self._build_apply())
        outer.addWidget(bottom)
        self.scroll = scroll

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        eyebrow = QLabel("GAMELOOP KEY MAPPING")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        left.addWidget(eyebrow)

        title = QLabel("Four joystick speeds. One clean edit.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)

        copy = QLabel(
            "The file contains four WASD CrossKey entries, one for each "
            "GameLoop key-map mode. Set a custom number for each mode, or "
            "use the recommended 150 on all four.\n\n"
            "Every apply creates a verified backup first and writes only the "
            "four lower-case speed values. The rest of the XML is preserved "
            "byte for byte."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.2, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.addStretch(1)

        badge = Panel()
        badge.setFixedWidth(250)
        badge.body().setSpacing(3)
        big = QLabel("150")
        big.setAlignment(Qt.AlignCenter)
        big.setFont(font_for(34.0, 800, spacing=1.0))
        badge.body().addWidget(big)
        recommended = QLabel("RECOMMENDED SPEED")
        recommended.setObjectName("eyebrow")
        recommended.setAlignment(Qt.AlignCenter)
        recommended.setFont(font_for(7.6, 800, spacing=1.6))
        badge.body().addWidget(recommended)
        hint = QLabel("Fill all four fields with one click.")
        hint.setObjectName("faint")
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setFont(font_for(8.2, 500))
        badge.body().addWidget(hint)
        right.addWidget(badge)

        self.recommended_btn = GlowButton("Use recommended 150", size=(250, 50))
        self.recommended_btn.clicked.connect(
            lambda: self._set_all(tvm.RECOMMENDED_SPEED)
        )
        right.addWidget(self.recommended_btn)

        self.default_btn = QPushButton("Reset all to default 0")
        self.default_btn.setObjectName("ghost")
        self.default_btn.setCursor(Qt.PointingHandCursor)
        self.default_btn.setMinimumHeight(38)
        self.default_btn.clicked.connect(lambda: self._set_all(tvm.DEFAULT_SPEED))
        right.addWidget(self.default_btn)
        right.addStretch(1)
        row.addLayout(right)

        panel.body().addLayout(row)
        return panel

    def _build_file_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("GAMELOOP KEY-MAP FILE")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.file_pill = Pill("Checking…")
        head.addWidget(self.file_pill)
        body.addLayout(head)

        self.path_label = QLabel(str(tvm.default_path()))
        self.path_label.setObjectName("faint")
        self.path_label.setFont(font_for(8.4, 500, mono=True))
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.path_label)

        self.file_note = QLabel("Reading the GameLoop key-mapping file…")
        self.file_note.setObjectName("sub")
        self.file_note.setFont(font_for(8.5, 500))
        self.file_note.setWordWrap(True)
        body.addWidget(self.file_note)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.modes_pill = Pill("4 / 4 speeds")
        self.game_pill = Pill("GameLoop closed")
        status_row.addWidget(self.modes_pill)
        status_row.addWidget(self.game_pill)
        status_row.addStretch(1)
        body.addLayout(status_row)
        body.addWidget(h_line())

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.reload_btn = QPushButton("Reload file")
        self.reload_btn.setObjectName("ghost")
        self.reload_btn.setCursor(Qt.PointingHandCursor)
        self.reload_btn.setMinimumHeight(38)
        self.reload_btn.clicked.connect(self._reload_clicked)
        buttons.addWidget(self.reload_btn)

        self.open_file_btn = QPushButton("Open file folder")
        self.open_file_btn.setObjectName("ghost")
        self.open_file_btn.setCursor(Qt.PointingHandCursor)
        self.open_file_btn.setMinimumHeight(38)
        self.open_file_btn.clicked.connect(self._open_file_folder)
        buttons.addWidget(self.open_file_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)
        return panel

    def _build_cards(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(13)
        grid.setVerticalSpacing(13)
        self.cards: list[SpeedCard] = []
        for index in range(tvm.EXPECTED_TARGETS):
            card = SpeedCard(self, index)
            self.cards.append(card)
            grid.addWidget(card, 0, index)
        return grid

    def _build_backup_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("TVM BACKUP")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.backup_pill = Pill("None yet")
        head.addWidget(self.backup_pill)
        body.addLayout(head)

        self.backup_label = QLabel("No joystick backup yet")
        self.backup_label.setFont(font_for(11.0, 700))
        self.backup_label.setWordWrap(True)
        body.addWidget(self.backup_label)

        self.backup_detail = QLabel(
            "A verified backup is created automatically before every apply "
            "and restore. Backups are never automatically deleted."
        )
        self.backup_detail.setObjectName("sub")
        self.backup_detail.setFont(font_for(8.5, 500))
        self.backup_detail.setWordWrap(True)
        body.addWidget(self.backup_detail)
        body.addWidget(h_line())

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.restore_btn = QPushButton("Restore latest backup")
        self.restore_btn.setObjectName("ghost")
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.setMinimumHeight(38)
        self.restore_btn.clicked.connect(self._restore_clicked)
        buttons.addWidget(self.restore_btn)

        self.open_backup_btn = QPushButton("Open backup folder")
        self.open_backup_btn.setObjectName("ghost")
        self.open_backup_btn.setCursor(Qt.PointingHandCursor)
        self.open_backup_btn.setMinimumHeight(38)
        self.open_backup_btn.clicked.connect(self._open_backup_folder)
        buttons.addWidget(self.open_backup_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)
        return panel

    def _build_apply(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(16)

        col = QVBoxLayout()
        col.setSpacing(3)
        eyebrow = QLabel("WRITE TO GAMELOOP KEY MAP")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        col.addWidget(eyebrow)
        self.apply_desc = QLabel(
            "A timestamped backup is created and verified before anything is "
            "written. Only the four WASD speed values change. If GameLoop is "
            "running, close it first so it cannot overwrite the file when it "
            "exits."
        )
        self.apply_desc.setObjectName("sub")
        self.apply_desc.setWordWrap(True)
        col.addWidget(self.apply_desc)
        self.change_label = QLabel("No file loaded.")
        self.change_label.setObjectName("faint")
        self.change_label.setFont(font_for(8.5, 600))
        self.change_label.setWordWrap(False)
        self.change_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.change_label)
        row.addLayout(col, 1)

        self.apply_btn = GlowButton("Apply to TVM_100.xml", size=(306, 58))
        self.apply_btn.clicked.connect(self._apply_clicked)
        row.addWidget(self.apply_btn)
        panel.body().addLayout(row)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        if not self._busy:
            self._refresh_status(quiet=True)

    def _refresh_status(self, quiet: bool = False):
        if self._busy:
            return
        self._path = tvm.default_path()
        self.path_label.setText(str(self._path))
        self._game_running = gameloop.is_running()

        try:
            data = tvm.read(self._path)
            entries = tvm.parse(data)
            self._entries = entries
            self._current_speeds = [entry.speed for entry in entries]
            self._update_cards(entries)
            self.file_pill.set_pill("Found")
            self.modes_pill.set_pill(
                "%d / %d speeds" % (len(entries), tvm.EXPECTED_TARGETS)
            )
            if self._game_running:
                self.file_note.setText(
                    "%.1f KB · GameLoop appears to be running. Close it before "
                    "applying so GameLoop cannot overwrite TVM_100.xml when it "
                    "exits." % (len(data) / 1024.0)
                )
            else:
                self.file_note.setText(
                    "%.1f KB · GameLoop is not running. The key-map file is "
                    "ready to edit." % (len(data) / 1024.0)
                )
            if not quiet:
                self._log(
                    "Loaded %d WASD speeds: %s"
                    % (len(entries), ", ".join(str(v) for v in self._current_speeds)),
                    "ok",
                )
        except (tvm.TvmError, OSError) as exc:
            self._entries = []
            self._current_speeds = []
            self.file_pill.set_pill(
                "Missing" if not self._path.exists() else "Not loaded"
            )
            self.modes_pill.set_pill("0 / %d speeds" % tvm.EXPECTED_TARGETS)
            self.file_note.setText(str(exc))
            for card in self.cards:
                card.set_unavailable("TVM_100.xml is not loaded")
            if not quiet:
                self._log(str(exc), "error")

        self.game_pill.set_pill(
            "GameLoop detected" if self._game_running else "GameLoop closed"
        )
        self._refresh_latest_backup()
        self._update_apply_state()

    def _update_cards(self, entries: list[tvm.SpeedEntry]):
        for index, card in enumerate(self.cards):
            if index < len(entries):
                card.set_entry(entries[index])
            else:
                card.set_unavailable("No matching WASD mode")

    def _refresh_latest_backup(self):
        try:
            info = tvm.latest_backup()
        except Exception as exc:
            self._latest_backup = None
            self.backup_pill.set_pill("Error")
            self.backup_label.setText("Could not read the joystick backup folder")
            self.backup_detail.setText(str(exc))
            self.restore_btn.setEnabled(False)
            return

        self._latest_backup = info
        if info is None:
            self.backup_pill.set_pill("None yet")
            self.backup_label.setText("No joystick backup yet")
            self.backup_detail.setText(
                "A verified backup is created automatically before every apply "
                "and restore. Backups are never automatically deleted."
            )
            self.restore_btn.setEnabled(False)
            return

        self.backup_pill.set_pill("Verified" if info.valid else "Unreadable")
        self.backup_label.setText(info.when)
        if info.valid:
            self.backup_detail.setText(
                "%s · speeds %s · %.1f KB\n%s"
                % (
                    info.name,
                    ", ".join(str(value) for value in info.speeds or []),
                    info.size / 1024.0,
                    info.path,
                )
            )
        else:
            self.backup_detail.setText(info.error or "This backup is unreadable.")
        self.restore_btn.setEnabled(bool(info.valid) and not self._busy)

    def _set_all(self, value: int):
        if self._busy or not self._entries:
            return
        for card in self.cards:
            card.set_value(value)
        self._update_apply_state()

    def _update_apply_state(self):
        has_file = bool(self._entries) and not self._busy
        self.recommended_btn.setEnabled(has_file)
        self.default_btn.setEnabled(has_file)
        if self._busy:
            self.apply_btn.setEnabled(False)
            self.change_label.setText("Working…")
            return
        if not self._entries:
            self.apply_btn.setEnabled(False)
            self.change_label.setText("No TVM_100.xml loaded.")
            return
        values = [card.value() for card in self.cards]
        changes = sum(
            1 for current, value in zip(self._current_speeds, values)
            if current != value
        )
        if changes == 0:
            self.apply_btn.setEnabled(False)
            self.change_label.setText("No changes. Recommended speed is 150.")
        else:
            self.apply_btn.setEnabled(True)
            self.change_label.setText(
                "%d of %d speeds will change — backup, write and verify."
                % (changes, len(values))
            )

    def _set_busy(self, busy: bool):
        self._busy = busy
        for widget in (
            self.recommended_btn, self.default_btn, self.reload_btn,
            self.open_file_btn, self.open_backup_btn,
        ):
            widget.setEnabled(not busy)
        for card in self.cards:
            if card.entry is not None:
                card.spin.setEnabled(not busy)
        self.restore_btn.setEnabled(
            not busy and self._latest_backup is not None
            and self._latest_backup.valid
        )
        self.op.set_busy(busy)
        self._update_apply_state()

    # ------------------------------------------------------------------ actions
    def _reload_clicked(self):
        if self._busy:
            return
        self.op.clear()
        self.op.set_status("Reloading…", "accent")
        self._refresh_status(quiet=False)
        if self._entries:
            self.op.set_status("File loaded", "ok")
        else:
            self.op.set_status("File not loaded", "error")

    def _open_file_folder(self):
        parent = tvm.default_path().parent
        if not parent.exists():
            QMessageBox.warning(
                self,
                "Folder not found",
                "GameLoop's AndroidTbox folder does not exist yet:\n%s\n\n"
                "Start GameLoop once so it creates the key-mapping file." % parent,
            )
            return
        self._open_folder(str(parent), "Could not open the GameLoop folder")

    def _open_backup_folder(self):
        self._open_folder(str(tvm.backup_dir()), "Could not open the backup folder")

    def _open_folder(self, path: str, error_title: str):
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:
            QMessageBox.warning(self, error_title, "%s\n\n%s" % (path, exc))

    def _apply_clicked(self):
        if self._busy:
            return
        if not self._entries:
            self._show_error("Cannot apply", "TVM_100.xml is not loaded.")
            return
        speeds = [card.value() for card in self.cards]
        if speeds == self._current_speeds:
            self.win.toast("No changes to apply", "warn")
            return
        if not self._confirm_game_loop_closed(
            "Apply joystick speeds while GameLoop is running?"
        ):
            return

        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Applying…", "accent")
        self._log(
            "Writing %s to TVM_100.xml…"
            % ", ".join(str(value) for value in speeds),
            "step",
        )
        worker = self.win.start_task(
            lambda step: tvm.JoystickEditor(self._path).apply(speeds, progress=step),
            self._on_step,
            self._on_apply_done,
        )
        if worker is None:
            self._reject_task()

    def _on_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self.op.set_status("Apply failed", "error")
            self._log(message, "error")
            self._refresh_status(quiet=True)
            self.win.toast("Joystick apply failed — see the log", "error")
            self._show_error(
                "Joystick apply failed", message,
                getattr(result, "backup_path", ""),
            )
            return

        self._entries = list(result.entries)
        self._current_speeds = [entry.speed for entry in result.entries]
        self._update_cards(result.entries)
        self._refresh_latest_backup()
        self.op.set_status("Applied and verified", "ok")
        self._log(
            "WASD speeds written and verified: %s"
            % ", ".join(str(value) for value in self._current_speeds),
            "ok",
        )
        self._log("Verified backup: %s" % result.backup.path, "ok")
        self.win.toast("Joystick speeds applied · backup verified")
        self._update_apply_state()

    def _restore_clicked(self):
        if self._busy:
            return
        info = self._latest_backup
        if info is None or not info.valid:
            self._show_error(
                "Cannot restore", "There is no verified joystick backup yet."
            )
            return
        if not self._confirm_game_loop_closed(
            "Restore a TVM_100.xml backup while GameLoop is running?"
        ):
            return
        answer = QMessageBox.question(
            self,
            "Restore this joystick backup?",
            "Restore the backup from %s?\n\nThe current TVM_100.xml is backed "
            "up first, so this restore is itself reversible.\n\nSpeeds: %s"
            % (info.when, ", ".join(str(v) for v in info.speeds or [])),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Restoring…", "accent")
        self._log("Restoring %s…" % info.name, "step")
        worker = self.win.start_task(
            lambda step: tvm.JoystickEditor(self._path).restore(
                info.path, progress=step
            ),
            self._on_step,
            self._on_restore_done,
        )
        if worker is None:
            self._reject_task()

    def _on_restore_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self.op.set_status("Restore failed", "error")
            self._log(message, "error")
            self._refresh_status(quiet=True)
            self.win.toast("Joystick restore failed — see the log", "error")
            self._show_error(
                "Joystick restore failed", message,
                getattr(result, "backup_path", ""),
            )
            return

        self._entries = list(result.entries)
        self._current_speeds = [entry.speed for entry in result.entries]
        self._update_cards(result.entries)
        self._refresh_latest_backup()
        self.op.set_status("Restored and verified", "ok")
        self._log(
            "TVM_100.xml restored and verified: %s"
            % ", ".join(str(value) for value in self._current_speeds),
            "ok",
        )
        if result.pre_restore_backup is not None:
            self._log(
                "Current file backed up first: %s"
                % result.pre_restore_backup.path,
                "ok",
            )
        self.win.toast("Joystick backup restored · verified")
        self._update_apply_state()

    # ------------------------------------------------------------------ helpers
    def _confirm_game_loop_closed(self, title: str) -> bool:
        # Re-check instead of trusting the status from the last page refresh.
        self._game_running = gameloop.is_running()
        self.game_pill.set_pill(
            "GameLoop detected" if self._game_running else "GameLoop closed"
        )
        if not self._game_running:
            return True
        answer = QMessageBox.warning(
            self,
            title,
            "GameLoop appears to be running.\n\n"
            "GameLoop can overwrite TVM_100.xml when it exits, so changes may "
            "be lost. Close GameLoop and press RELOAD FILE first for the safest "
            "result.\n\nContinue anyway?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def _on_step(self, text: str):
        self._log(text, "step")

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

    def _reject_task(self):
        self._set_busy(False)
        self.op.set_status("Busy", "warn")
        self._log(
            "Another operation is already running. Wait for it to finish.",
            "warn",
        )

    def _error_text(self, exc) -> str:
        if isinstance(exc, tvm.TvmError):
            return exc.message
        return str(exc)

    def _show_error(self, title: str, message: str, backup_path: str = ""):
        if backup_path:
            message = "%s\n\nVerified backup:\n%s" % (message, backup_path)
        QMessageBox.critical(self, title, message)
