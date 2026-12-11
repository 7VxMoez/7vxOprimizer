"""ADB Boost page: select real in-VM Android boosts and apply after launch."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ...core import display, gameloop
from ...core.adb import AdbError
from ...engine import adb_boost
from .. import theme
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class BoostCard(Panel):
    def __init__(self, boost: adb_boost.Boost, page, parent=None):
        super().__init__(parent)
        self.boost = boost
        self.page = page
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body = self.body()
        body.setSpacing(6)

        head = QHBoxLayout()
        category = QLabel(boost.category)
        category.setObjectName("eyebrow")
        category.setFont(font_for(7.4, 800, spacing=1.2))
        head.addWidget(category)
        head.addStretch(1)
        self.status = Pill("Not selected")
        head.addWidget(self.status)
        body.addLayout(head)

        title = QLabel(boost.title)
        title.setFont(font_for(10.2, 800, spacing=0.1))
        title.setWordWrap(True)
        body.addWidget(title)

        desc = QLabel(boost.description)
        desc.setObjectName("sub")
        desc.setFont(font_for(8.4, 500))
        desc.setWordWrap(True)
        desc.setMinimumHeight(72)
        body.addWidget(desc)

        self.check = QCheckBox("Enable this boost")
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.setFont(font_for(8.2, 700))
        self.check.toggled.connect(self._toggle)
        body.addWidget(self.check)

    def _toggle(self, checked: bool):
        self.status.set_pill("Selected" if checked else "Not selected")
        self.page._selection_changed()

    def set_checked(self, checked: bool):
        self.check.setChecked(bool(checked))
        self.status.set_pill("Selected" if checked else "Not selected")


class AdbBoostPage(BasePage):
    nav_id = "adb_boost"
    title = "ADB Boost"
    subtitle = "Real in-VM Android boosts applied automatically after launch"

    def __init__(self, win):
        super().__init__(win)
        self.cards: dict[str, BoostCard] = {}
        self._step_badges: list[QLabel] = []
        self._busy = False
        self._build_ui()
        self._load_selection()
        self._refresh_device()

    def refresh_theme(self):
        badges = getattr(self, "_step_badges", [])
        if not badges:
            return
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        style = (
            "background: rgba(%d,%d,%d,0.16); border: 1px solid "
            "rgba(%d,%d,%d,0.42); border-radius: 12px; color: %s; "
            "font-weight: 800;"
            % (accent.red(), accent.green(), accent.blue(),
               accent.red(), accent.green(), accent.blue(),
               pal.get("accent_hi", "#FFE08A"))
        )
        for badge in badges:
            badge.setStyleSheet(style)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "ADB BOOST",
            "Pick the in-VM Android boosts you want and SAVE. They apply "
            "automatically \u2014 you never touch the emulator while it's running.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_how_it_works())
        lay.addWidget(self._build_options())
        lay.addWidget(self._build_actions())
        self.op = OperationPanel("ADB BOOST LOG")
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
        eyebrow = QLabel("IN-VM ANDROID")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        left.addWidget(eyebrow)
        title = QLabel("Tune the Android VM, not a mockup.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)
        copy = QLabel(
            "These are real Android settings/getprop/cmd commands sent through "
            "ADB. Android builds differ, so unsupported commands are reported "
            "as failed or optional instead of being faked.\n\n"
            "No root, no anti-cheat bypass, no invented properties."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.0, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(7)
        right.addStretch(1)
        self.device_pill = Pill("Not connected")
        right.addWidget(self.device_pill, 0, Qt.AlignHCenter)
        self.device_note = QLabel("No ADB device selected.")
        self.device_note.setObjectName("faint")
        self.device_note.setFont(font_for(8.2, 500))
        self.device_note.setWordWrap(True)
        self.device_note.setAlignment(Qt.AlignCenter)
        right.addWidget(self.device_note)
        self.launch_btn = GlowButton("Launch optimized engine", size=(290, 54))
        self.launch_btn.clicked.connect(self._launch_optimized)
        right.addWidget(self.launch_btn)
        right.addStretch(1)
        row.addLayout(right)
        panel.body().addLayout(row)
        return panel

    def _build_how_it_works(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("HOW IT WORKS")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        body.addLayout(head)
        body.addWidget(h_line())
        pal = theme.current()
        accent = QColor(pal.get("accent", "#FFC61A"))
        hi = pal.get("accent_hi", "#FFE08A")
        for number, text in (
            ("1", "Toggle the boosts you want below \u2192 SAVE."),
            ("2", "Control Panel \u2192 turn ON the ADB bridge in GameLoop."),
            ("3", "Press LAUNCH OPTIMIZED ENGINE. Your boosts apply on their "
                  "own the moment the game boots."),
        ):
            row = QHBoxLayout()
            row.setSpacing(10)
            badge = QLabel(number)
            badge.setFixedSize(24, 24)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                "background: rgba(%d,%d,%d,0.16); border: 1px solid "
                "rgba(%d,%d,%d,0.42); border-radius: 12px; color: %s; "
                "font-weight: 800;"
                % (accent.red(), accent.green(), accent.blue(),
                   accent.red(), accent.green(), accent.blue(), hi)
            )
            self._step_badges.append(badge)
            row.addWidget(badge)
            line = QLabel(text)
            line.setObjectName("sub")
            line.setFont(font_for(8.9, 500))
            line.setWordWrap(True)
            row.addWidget(line, 1)
            body.addLayout(row)
        note = QLabel(
            "The first ADB connection can take a few seconds while Android "
            "finishes booting. Commands that the VM does not expose are shown "
            "in the log, not hidden."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.2, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    def _build_options(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("ANDROID BOOSTS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        hint = QLabel("Selected boosts are stored in settings.json")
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
        for index, boost in enumerate(adb_boost.BOOSTS):
            card = BoostCard(boost, self)
            self.cards[boost.id] = card
            grid.addWidget(card, index // 2, index % 2)
        body.addWidget(host)
        return panel

    def _build_actions(self) -> QWidget:
        panel = Panel(row=True)
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.save_btn = QPushButton("Save selected")
        self.save_btn.setObjectName("ghost")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setMinimumHeight(42)
        self.save_btn.clicked.connect(self._save_selected)
        row.addWidget(self.save_btn)
        self.apply_btn = QPushButton("Apply now")
        self.apply_btn.setObjectName("ghost")
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.setMinimumHeight(42)
        self.apply_btn.clicked.connect(self._apply_now)
        row.addWidget(self.apply_btn)
        self.refresh_btn = QPushButton("Refresh device")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(42)
        self.refresh_btn.clicked.connect(self._refresh_device)
        row.addWidget(self.refresh_btn)
        self.clear_btn = QPushButton("Clear selection")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setMinimumHeight(42)
        self.clear_btn.clicked.connect(self._clear_selection)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ selection
    def _load_selection(self):
        selected = set(adb_boost.selected_from_state(self.state))
        for boost_id, card in self.cards.items():
            card.set_checked(boost_id in selected)

    def _selected_ids(self) -> list[str]:
        return [
            boost.id for boost in adb_boost.BOOSTS
            if self.cards[boost.id].check.isChecked()
        ]

    def _selection_changed(self):
        # Saving is an explicit action; this keeps the state honest while the
        # user is still deciding.
        pass

    def _save_selected(self):
        selected = self._selected_ids()
        self.state.set("adb_boost_selected", selected)
        self.state.save_settings()
        self.win.toast(
            "Saved %d Android boost%s" % (
                len(selected), "" if len(selected) == 1 else "s",
            )
        )

    def _clear_selection(self):
        for card in self.cards.values():
            card.set_checked(False)
        self.state.set("adb_boost_selected", [])
        self.state.save_settings()
        self.win.toast("ADB Boost selection cleared")

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_device()

    def on_connection_changed(self, connected, info=None):
        if self.isVisible():
            self._refresh_device(connected, info)

    def _refresh_device(self, connected=None, info=None):
        if connected is None:
            connected = self.session.connected
            info = self.session.info
        if connected and info is not None:
            self.device_pill.set_pill("Connected")
            self.device_note.setText(
                "%s \u00b7 %s" % (info.display_name, info.serial)
            )
            self.apply_btn.setEnabled(not self._busy)
        else:
            self.device_pill.set_pill("Not connected")
            self.device_note.setText(
                "No ADB device selected. LAUNCH OPTIMIZED ENGINE starts the VM "
                "and connects automatically."
            )
            self.apply_btn.setEnabled(False)
        self.launch_btn.setEnabled(not self._busy)
        self.refresh_btn.setEnabled(not self._busy)
        self.save_btn.setEnabled(not self._busy)
        self.clear_btn.setEnabled(not self._busy)

    # ------------------------------------------------------------------ launch/apply
    def _launch_optimized(self):
        if self._busy:
            return
        selected = self._selected_ids()
        self.state.set("adb_boost_selected", selected)
        self.state.save_settings()
        self._busy = True
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Starting optimized engine...", "accent")
        worker = self.win.start_task(
            lambda step: self._launch_task(step, selected),
            self._on_step, self._on_launch_done,
        )
        if worker is None:
            self._set_busy(False)

    def _apply_now(self):
        if self._busy:
            return
        if not self.session.connected:
            self.win.toast("Connect a device first, or use LAUNCH OPTIMIZED ENGINE",
                           "warn")
            return
        selected = self._selected_ids()
        if not selected:
            self.win.toast("Select at least one boost first", "warn")
            return
        self.state.set("adb_boost_selected", selected)
        self.state.save_settings()
        self._busy = True
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying selected boosts...", "accent")
        worker = self.win.start_task(
            lambda step: self._apply_task(step, selected),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _launch_task(self, step, selected: list[str]) -> dict:
        launched = None
        if not gameloop.is_running():
            if bool(self.state.get("match_desktop_resolution", False)):
                step("Matching the selected desktop resolution before launch...")
                display.match_desktop_resolution(
                    str(self.state.get("target_monitor", "") or ""),
                    progress=step,
                )
            step("Starting GameLoop with the -vm 100 profile...")
            launched = gameloop.launch(
                str(self.state.get("gameloop_path", "") or ""),
                progress=step,
            )
            if not launched.running:
                raise AdbError(
                    "GameLoop launch was sent, but no AndroidEmulator process "
                    "appeared. No ADB boosts were applied."
                )
        else:
            step("GameLoop is already running; using the current VM.")

        if not self.session.connected:
            step("Connecting to GameLoop's ADB endpoint...")
            info = self.session.connect(
                progress=step,
                prefer_serial=str(self.state.get("last_serial", "") or ""),
                wait_for_emulator=60.0,
            )
            self.state.set("last_serial", info.serial)
            self.state.save_settings()
        else:
            info = self.session.info

        results = []
        if selected:
            step("Applying %d selected Android boost%s..."
                 % (len(selected), "" if len(selected) == 1 else "s"))
            results = adb_boost.apply_selected(
                self.session, selected, progress=step)
        else:
            step("No Android boosts selected; the engine was launched without "
                 "extra changes.")
        return {"launched": launched, "info": info, "results": results}

    def _apply_task(self, step, selected: list[str]) -> list:
        step("Applying selected Android boosts...")
        return adb_boost.apply_selected(self.session, selected, progress=step)

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _on_launch_done(self, status, result):
        self._busy = False
        self._set_busy(False)
        self._refresh_device()
        if status != "ok":
            self.op.set_status("Launch/boost failed", "error")
            self._log(str(result), "error")
            self.win.toast("Optimized launch failed", "error")
            QMessageBox.warning(self, "Optimized launch failed", str(result))
            return
        self.win.update_connection(True, self.session.info)
        results = result.get("results", []) if isinstance(result, dict) else []
        ok, total = adb_boost.summary(results) if results else (0, 0)
        if results:
            for item in results:
                for line in item.passed:
                    self._log("%s \u00b7 %s" % (item.boost_id, line), "ok")
                for line in item.failed:
                    self._log("%s \u00b7 %s" % (item.boost_id, line), "error")
                for line in item.warnings:
                    self._log("%s \u00b7 optional: %s" % (item.boost_id, line),
                              "warn")
            if ok == total:
                self.op.set_status("Boosts applied", "ok")
                self.win.toast(
                    "Engine launched \u00b7 %d/%d boosts applied" % (ok, total)
                )
            else:
                self.op.set_status("Partially applied", "warn")
                self.win.toast(
                    "%d/%d Android boosts applied; see the log" % (ok, total),
                    "warn",
                )
        else:
            self.op.set_status("Engine launched", "ok")
            self.win.toast("Optimized engine launched")
        self._refresh_device()

    def _on_apply_done(self, status, result):
        self._busy = False
        self._set_busy(False)
        self._refresh_device()
        if status != "ok":
            self.op.set_status("Boost apply failed", "error")
            self._log(str(result), "error")
            self.win.toast("Android boosts were not applied", "error")
            QMessageBox.warning(self, "Boost apply failed", str(result))
            return
        results = result if isinstance(result, list) else []
        ok, total = adb_boost.summary(results)
        for item in results:
            for line in item.passed:
                self._log("%s \u00b7 %s" % (item.boost_id, line), "ok")
            for line in item.failed:
                self._log("%s \u00b7 %s" % (item.boost_id, line), "error")
            for line in item.warnings:
                self._log("%s \u00b7 optional: %s" % (item.boost_id, line),
                          "warn")
        if total and ok == total:
            self.op.set_status("Boosts applied", "ok")
            self.win.toast("%d/%d Android boosts applied" % (ok, total))
        elif total:
            self.op.set_status("Partially applied", "warn")
            self.win.toast(
                "%d/%d Android boosts applied; see the log" % (ok, total),
                "warn",
            )
        else:
            self.op.set_status("Nothing selected", "warn")

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self.launch_btn.setEnabled(not busy)
        self.save_btn.setEnabled(not busy)
        self.apply_btn.setEnabled(not busy and self.session.connected)
        self.refresh_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)
        for card in self.cards.values():
            card.check.setEnabled(not busy)

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)
