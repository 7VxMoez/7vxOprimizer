"""Graphics Editor — Lobby + Battle Active.sav configuration."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ...core.adb import PACKAGE, AdbError
from ...engine import sav
from ...engine.editor import EditorError
from .. import theme
from ..widgets import (
    GlowButton, InfoTile, OperationPanel, OptionCard, Panel, Pill,
    font_for, h_line,
)
from . import BasePage, page_root

PRESETS = (
    ("Ultra HD + 120", 6, 8),
    ("Balanced + 120", 3, 8),
    ("Super Smooth + 120", 1, 8),
    ("Ultra HD + 90", 6, 7),
)


class GraphicsSection(Panel):
    """One independent Lobby or Battle configuration card."""

    def __init__(self, page, letter: str, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.page = page
        self.body().setSpacing(9)
        self.groups: dict[str, QButtonGroup] = {}
        self.preset_buttons: list[QPushButton] = []
        self.loaded: tuple | None = None

        head = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(1)
        eyebrow = QLabel("SECTION %s" % letter)
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        heading = QLabel(title)
        heading.setFont(font_for(12.4, 800, spacing=0.2))
        left.addWidget(eyebrow)
        left.addWidget(heading)
        head.addLayout(left)
        head.addStretch(1)
        self.pill = Pill("Not loaded")
        head.addWidget(self.pill)
        self.body().addLayout(head)

        note = QLabel(subtitle)
        note.setObjectName("sub")
        note.setWordWrap(True)
        self.body().addWidget(note)
        self.body().addWidget(h_line())

        self._add_quality()
        self._add_fps()
        self._add_style()
        self._add_presets()
        self._add_selection_summary()

    # ------------------------------------------------------------------ selectors
    def _add_category_header(self, title: str, prop: str):
        row = QHBoxLayout()
        row.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        hint = QLabel(prop)
        hint.setObjectName("faint")
        hint.setFont(font_for(7.8, 500, mono=True))
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(hint)
        self.body().addLayout(row)

    def _add_grid(self, key: str, options, sub_builder, columns: int = 2) -> None:
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(6)
        for column in range(columns):
            grid.setColumnStretch(column, 1)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for index, (value, label) in enumerate(options):
            card = OptionCard(label, sub_builder(value), badge=str(value))
            group.addButton(card, value)
            grid.addWidget(card, index // columns, index % columns)
        group.buttonClicked.connect(lambda _button, s=self: s._changed())
        self.body().addLayout(grid)
        self.groups[key] = group

    def _add_quality(self):
        self._add_category_header("GRAPHICS QUALITY", "Quality value")
        self._add_grid(
            "quality", list(sav.QUALITY.items()),
            lambda value: "Quality preset",
        )

    def _add_fps(self):
        self._add_category_header("FRAME RATE", "Save value → target FPS")
        self._add_grid(
            "fps", [(value, data[0]) for value, data in sav.FPS.items()],
            lambda value: "%d FPS target" % sav.FPS[value][1],
        )

    def _add_style(self):
        self._add_category_header("RENDER STYLE", "Style value")
        self._add_grid(
            "style", list(sav.STYLE.items()),
            lambda value: "Render style", columns=3,
        )

    def _add_presets(self):
        self.body().addWidget(h_line())
        row = QHBoxLayout()
        label = QLabel("QUICK PRESETS")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        hint = QLabel("Changes this section only")
        hint.setObjectName("faint")
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(hint)
        self.body().addLayout(row)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        for index, (text, quality, fps) in enumerate(PRESETS):
            button = QPushButton(text)
            button.setObjectName("preset")
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(31)
            button.clicked.connect(
                lambda _checked=False, q=quality, f=fps: self._apply_preset(q, f)
            )
            grid.addWidget(button, index // 2, index % 2)
            self.preset_buttons.append(button)
        self.body().addLayout(grid)

    def _add_selection_summary(self):
        self.body().addWidget(h_line())
        eyebrow = QLabel("CURRENT SELECTION")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        self.body().addWidget(eyebrow)

        self.selected_label = QLabel("Choose quality, frame rate and style.")
        self.selected_label.setFont(font_for(9.2, 600))
        self.selected_label.setWordWrap(True)
        self.body().addWidget(self.selected_label)

        self.fps_label = QLabel("TARGET: —")
        self.fps_label.setObjectName("accent")
        self.fps_label.setFont(font_for(10.6, 800, mono=True, spacing=0.3))
        self.body().addWidget(self.fps_label)

        self.loaded_label = QLabel("No save loaded yet.")
        self.loaded_label.setObjectName("faint")
        self.loaded_label.setFont(font_for(8.3, 500))
        self.loaded_label.setWordWrap(True)
        self.body().addWidget(self.loaded_label)

    # ------------------------------------------------------------------ state
    def _apply_preset(self, quality: int, fps: int):
        self._set_group("quality", quality)
        self._set_group("fps", fps)
        self._changed()

    def _set_group(self, key: str, value: int):
        button = self.groups[key].button(value)
        if button is not None:
            button.setChecked(True)

    def set_values(self, quality: int, fps: int, style: int) -> list[str]:
        unknown = []
        for key, value in (("quality", quality), ("fps", fps), ("style", style)):
            button = self.groups[key].button(value)
            if button is None:
                unknown.append(key)
                self._clear_group(key)
            else:
                button.setChecked(True)
        self.loaded = (quality, fps, style)
        self.loaded_label.setText("Loaded from device: %s" % self._summary(quality, fps, style))
        self._refresh()
        if unknown:
            self.pill.set_pill("Unknown value")
        else:
            self.pill.set_pill("Loaded")
        return unknown

    def _clear_group(self, key: str):
        group = self.groups[key]
        group.setExclusive(False)
        for button in group.buttons():
            button.setChecked(False)
        group.setExclusive(True)

    def reset(self):
        for key in self.groups:
            self._clear_group(key)
        self.loaded = None
        self.loaded_label.setText("No save loaded yet.")
        self.selected_label.setText("Choose quality, frame rate and style.")
        self.fps_label.setText("TARGET: —")
        self.pill.set_pill("Not loaded")

    def selected(self) -> dict | None:
        quality = self.groups["quality"].checkedId()
        fps = self.groups["fps"].checkedId()
        style = self.groups["style"].checkedId()
        if quality < 0 or fps < 0 or style < 0:
            return None
        return {"quality": quality, "fps": fps, "style": style}

    def set_enabled(self, enabled: bool):
        for group in self.groups.values():
            for button in group.buttons():
                button.setEnabled(enabled)
        for button in self.preset_buttons:
            button.setEnabled(enabled)

    def _changed(self):
        self._refresh()
        self.page._on_selection_changed()

    def _refresh(self):
        selected = self.selected()
        if not selected:
            self.selected_label.setText("Choose quality, frame rate and style.")
            self.fps_label.setText("TARGET: —")
            if self.loaded:
                self.pill.set_pill("Choose values")
            else:
                self.pill.set_pill("Not loaded")
            return
        quality = selected["quality"]
        fps = selected["fps"]
        style = selected["style"]
        self.selected_label.setText("SELECTED  " + self._summary(quality, fps, style))
        self.fps_label.setText("TARGET: %d FPS" % sav.FPS[fps][1])
        if self.loaded:
            changed = (quality, fps, style) != self.loaded
            self.pill.set_pill("Unsaved changes" if changed else "Loaded")
        else:
            self.pill.set_pill("Ready")

    @staticmethod
    def _summary(quality: int, fps: int, style: int) -> str:
        q = "%s (%s)" % (sav.QUALITY.get(quality, "Unknown"), quality)
        fname, target = sav.FPS.get(fps, ("Unknown", "?"))
        f = "%s (%s / %s FPS)" % (fname, fps, target)
        s = "%s (%s)" % (sav.STYLE.get(style, "Unknown"), style)
        return "%s · %s · %s" % (q, f, s)


class GraphicsEditorPage(BasePage):
    nav_id = "editor"
    title = "Graphics Editor"
    subtitle = "PUBG Mobile Global · Lobby + Battle Active.sav configuration"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._auto_tried = False
        self._auto_task = False
        self._loaded_values: dict | None = None
        self._loaded_meta: dict | None = None
        self._build_ui()
        self._set_busy(False)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(self._build_status())
        lay.addLayout(self._build_sections())
        self.op = OperationPanel("OPERATION LOG")
        lay.addWidget(self.op)
        self.scroll = scroll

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

    def _build_status(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        head = QHBoxLayout()
        head.setSpacing(10)
        self.connect_btn = GlowButton("Connect device", size=(226, 52))
        self.connect_btn.clicked.connect(lambda: self._connect(auto=False))
        head.addWidget(self.connect_btn)

        self.reload_btn = QPushButton("Reload from device")
        self.reload_btn.setObjectName("ghost")
        self.reload_btn.setCursor(Qt.PointingHandCursor)
        self.reload_btn.setMinimumHeight(44)
        self.reload_btn.clicked.connect(self._reload_clicked)
        head.addWidget(self.reload_btn)
        head.addStretch(1)
        self.status_pill = Pill("Not Connected")
        head.addWidget(self.status_pill)
        body.addLayout(head)

        self.status_note = QLabel(
            "Connect a phone with USB debugging enabled. PUBG Mobile Global "
            "(%s) must be installed." % PACKAGE
        )
        self.status_note.setObjectName("sub")
        self.status_note.setWordWrap(True)
        body.addWidget(self.status_note)

        tiles = QHBoxLayout()
        tiles.setSpacing(9)
        self.tile_adb = InfoTile("ADB")
        self.tile_device = InfoTile("DEVICE")
        self.tile_save = InfoTile("ACTIVE.SAV")
        self.tile_game = InfoTile("GAME")
        for tile in (self.tile_adb, self.tile_device, self.tile_save, self.tile_game):
            tiles.addWidget(tile, 1)
        body.addLayout(tiles)
        self._update_tiles(None, None)
        return panel

    def _build_sections(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(13)
        self.lobby = GraphicsSection(
            self, "A", "LOBBY GRAPHICS",
            "LobbyRenderQuality · LobbyFPS · LobbyRenderStyle. "
            "Changes here never touch the Battle section.",
        )
        self.battle = GraphicsSection(
            self, "B", "BATTLE GRAPHICS",
            "BattleRenderQuality · BattleFPS · BattleRenderStyle. "
            "Changes here never touch the Lobby section.",
        )
        row.addWidget(self.lobby, 1)
        row.addWidget(self.battle, 1)
        return row

    def _build_apply(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(16)

        col = QVBoxLayout()
        col.setSpacing(3)
        eyebrow = QLabel("WRITE TO DEVICE")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        col.addWidget(eyebrow)
        self.apply_desc = QLabel(
            "A timestamped backup is created and verified before anything is written. "
            "PUBG Mobile is closed first, then reopened after a verified write."
        )
        self.apply_desc.setObjectName("sub")
        self.apply_desc.setWordWrap(True)
        col.addWidget(self.apply_desc)
        self.change_label = QLabel("No save loaded.")
        self.change_label.setObjectName("faint")
        self.change_label.setFont(font_for(8.5, 600))
        self.change_label.setWordWrap(False)
        self.change_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.change_label)
        row.addLayout(col, 1)

        self.apply_btn = GlowButton("Apply to Active.sav", size=(306, 58))
        self.apply_btn.clicked.connect(self._apply_clicked)
        row.addWidget(self.apply_btn)
        panel.body().addLayout(row)
        return panel

    # ------------------------------------------------------------------ connection
    def on_shown(self):
        self.on_connection_changed(self.session.connected, self.session.info)
        if not self._auto_tried:
            self._auto_tried = True
            if self.state.get("auto_connect", True) and not self.session.connected:
                QTimer.singleShot(350, lambda: self._connect(auto=True))

    def request_connect(self):
        if self._busy:
            return
        self._connect(auto=False)

    def _connect(self, auto: bool = False):
        if self._busy:
            return
        self._auto_task = auto
        self.op.clear()
        self._forget_loaded()
        self._set_busy(True)
        self.connect_btn.setText("CONNECTING\u2026")
        self.status_pill.set_pill("Working")
        self.status_note.setText("Locating ADB and checking the device\u2026")
        self._log("Connecting to the Android device\u2026", "step")
        self.op.set_status("Connecting\u2026", "accent")
        worker = self.win.start_task(
            self._task_connect, self._on_step, self._on_connect_done
        )
        if worker is None:
            self._reject_task()

    def _task_connect(self, step):
        info = self.editor.connect(progress=step)
        result = {"info": info}
        step("Connected. Reading Active.sav\u2026")
        try:
            result["loaded"] = self.editor.load(progress=step)
        except (EditorError, AdbError) as exc:
            result["load_error"] = self._error_text(exc)
        return result

    def _on_connect_done(self, status, result):
        auto = self._auto_task
        self._auto_task = False
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self.session.disconnect()
            self.win.update_connection(False, None)
            self.status_pill.set_pill("Not Connected")
            self.status_note.setText(message)
            self.op.set_status("Connection failed", "error")
            self._log(message, "error")
            self.connect_btn.setText("Connect device")
            self._update_tiles(None, None)
            if not auto:
                self.win.toast("Connection failed \u2014 see the operation log", "warn")
            self._update_apply_state()
            return

        info = result.get("info")
        self.win.update_connection(True, info)
        self.status_pill.set_pill("Connected")
        self.connect_btn.setText("Reconnect")
        self.reload_btn.setEnabled(True)
        self.op.set_status("Connected", "ok")
        self._log("Connected to %s (%s)." % (info.display_name, info.serial), "ok")

        loaded = result.get("loaded")
        if loaded:
            self._set_loaded(loaded)
            self.status_note.setText(
                "Connected to %s. Current Lobby and Battle values are loaded."
                % info.display_name
            )
            self.win.toast("Connected \u00b7 Active.sav loaded")
        else:
            message = result.get("load_error") or (
                "Connected, but Active.sav could not be read. Launch PUBG Mobile "
                "once, finish loading the lobby, then press Reload from device."
            )
            self.status_note.setText(message)
            self.op.set_status("Connected \u00b7 save not loaded", "warn")
            self._log(message, "warn")
            self._update_tiles(info, None, load_error=message)
            if not auto:
                self.win.toast("Connected, but Active.sav was not loaded", "warn")
        self._update_apply_state()

    def _reload_clicked(self):
        if self._busy:
            return
        if not self.session.connected:
            self._connect(auto=False)
            return
        self.op.clear()
        self._set_busy(True)
        self.status_pill.set_pill("Working")
        self.status_note.setText("Reading Active.sav from the device\u2026")
        self.op.set_status("Reading Active.sav\u2026", "accent")
        self._log("Reloading current values from the device\u2026", "step")
        worker = self.win.start_task(
            self.editor.load, self._on_step, self._on_reload_done
        )
        if worker is None:
            self._reject_task()

    def _on_reload_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self._forget_loaded()
            if not self.session.connected:
                self.win.update_connection(False, None)
                self._update_tiles(None, None)
            else:
                self._update_tiles(self.session.info, None, load_error=message)
            self.status_pill.set_pill(
                "Connected" if self.session.connected else "Not Connected"
            )
            self.status_note.setText(message)
            self.op.set_status("Reload failed", "error")
            self._log(message, "error")
            self.win.toast("Could not reload Active.sav", "warn")
            self._update_apply_state()
            return
        self._set_loaded(result)
        self.status_note.setText("Reloaded the current values from the device.")
        self.op.set_status("Loaded", "ok")
        self._log("Reloaded Active.sav.", "ok")
        self.win.toast("Active.sav reloaded")

    def _set_loaded(self, loaded: dict):
        values = loaded["values"]
        unknown_lobby = self.lobby.set_values(
            values["LobbyRenderQuality"], values["LobbyFPS"],
            values["LobbyRenderStyle"],
        )
        unknown_battle = self.battle.set_values(
            values["BattleRenderQuality"], values["BattleFPS"],
            values["BattleRenderStyle"],
        )
        self._loaded_values = dict(values)
        self._loaded_meta = dict(loaded)
        self._update_tiles(self.session.info, loaded)
        self._update_apply_state()
        if unknown_lobby or unknown_battle:
            message = (
                "The save contains a graphics value outside the supported list "
                "(%s). Choose a supported value before applying."
                % ", ".join(unknown_lobby + unknown_battle)
            )
            self.status_note.setText(message)
            self._log(message, "warn")
        if loaded.get("game_running"):
            self._log(
                "PUBG Mobile is currently running. Applying will close it and "
                "re-read the save before writing.", "warn",
            )

    def _forget_loaded(self):
        self._loaded_values = None
        self._loaded_meta = None
        self.lobby.reset()
        self.battle.reset()
        self._update_apply_state()

    # ------------------------------------------------------------------ tiles / apply state
    def _update_tiles(self, info=None, loaded=None, load_error=""):
        session = self.session
        if session.connected:
            self.tile_adb.set_value(
                "Ready", session.adb_version or "adb connected", "ok"
            )
        else:
            tone = "danger" if "not found" in (load_error or "").lower() else "muted"
            self.tile_adb.set_value("Not Connected", "Set ADB in Settings", tone)

        if info is not None or session.info is not None:
            dev = info or session.info
            self.tile_device.set_value(
                dev.display_name,
                "Android %s \u00b7 %s" % (dev.android or "?", dev.serial),
            )
        else:
            self.tile_device.set_value("No device", "USB debugging required", "muted")

        if loaded:
            kb = max(0.1, loaded.get("size", 0) / 1024.0)
            self.tile_save.set_value(
                "Found", "%.1f KB \u00b7 GVAS %s" % (
                    kb, ".".join(str(x) for x in loaded.get("engine", ())[:3]) or "save"
                ), "ok",
            )
        elif load_error:
            self.tile_save.set_value("Unavailable", load_error.splitlines()[0], "warn")
        elif session.connected and session.save_access_error:
            self.tile_save.set_value(
                "Access denied", session.save_access_error.splitlines()[0],
                "danger",
            )
        elif session.connected and not session.save_exists:
            self.tile_save.set_value(
                "Missing", "Launch PUBG once, finish loading", "danger"
            )
        else:
            self.tile_save.set_value("Not loaded", "Connect to read Active.sav", "muted")

        if session.game_running:
            self.tile_game.set_value(
                "Running", "Will close before applying", "ok"
            )
        else:
            self.tile_game.set_value("Stopped", "Ready to write", "muted")

    def _on_selection_changed(self):
        self._update_apply_state()

    def _update_apply_state(self):
        lobby = self.lobby.selected()
        battle = self.battle.selected()
        ready = bool(
            self.session.connected and self._loaded_values is not None
            and lobby and battle and not self._busy
        )
        self.apply_btn.setEnabled(ready)
        self.reload_btn.setEnabled(self.session.connected and not self._busy)

        if self._busy:
            self._set_change_text("Operation in progress\u2026", accent=True)
            return

        if not self.session.connected:
            self._set_change_text("No device connected.")
        elif self._loaded_values is None:
            self._set_change_text("No Active.sav loaded.")
        elif not lobby or not battle:
            self._set_change_text(
                "Choose a quality, frame rate and style in both sections."
            )
        else:
            target = {
                "LobbyRenderQuality": lobby["quality"],
                "LobbyRenderStyle": lobby["style"],
                "LobbyFPS": lobby["fps"],
                "BattleRenderQuality": battle["quality"],
                "BattleRenderStyle": battle["style"],
                "BattleFPS": battle["fps"],
            }
            changed = sum(
                1 for key, value in target.items()
                if self._loaded_values.get(key) != value
            )
            if changed:
                self._set_change_text("%d value%s will be written." % (
                    changed, "" if changed == 1 else "s"))
            else:
                self._set_change_text("Selections match the loaded save.")

    # ------------------------------------------------------------------ apply
    def _apply_clicked(self):
        if self._busy:
            return
        lobby = self.lobby.selected()
        battle = self.battle.selected()
        if not self.session.connected:
            self.win.toast("Connect a device first", "warn")
            return
        if self._loaded_values is None or not lobby or not battle:
            self.win.toast("Load Active.sav and choose all values first", "warn")
            return

        answer = QMessageBox.question(
            self,
            "Apply to Active.sav",
            "PUBG Mobile will close and reopen after the save is written and verified.\n\n"
            "A timestamped backup is created and read back before anything is written. "
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.op.clear()
        self._set_busy(True)
        self.status_pill.set_pill("Working")
        self.status_note.setText("Applying graphics settings\u2026")
        self.op.set_status("Applying\u2026", "accent")
        self._log("Apply started. Lobby and Battle selections will be written.", "step")
        fn = lambda step: self.editor.apply(lobby, battle, progress=step)
        worker = self.win.start_task(fn, self._on_step, self._on_apply_done)
        if worker is None:
            self._reject_task()

    def _on_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            backup_path = getattr(result, "backup_path", "")
            self.status_pill.set_pill("Connected" if self.session.connected else "Not Connected")
            self.status_note.setText(message)
            self.op.set_status("Apply failed", "error")
            self._log(message, "error")
            if not self.session.connected:
                self.win.update_connection(False, None)
            if getattr(result, "rollback_failed", False):
                self._forget_loaded()
                self._update_tiles(self.session.info, None)
                self.status_note.setText(
                    "The write and the automatic rollback both failed. Restore the "
                    "verified backup before launching PUBG Mobile."
                )
            else:
                self._update_tiles(self.session.info, self._loaded_meta)
            self._update_apply_state()
            self.win.toast("Apply failed \u2014 review the operation log", "error")
            self._show_error_dialog("Apply failed", message, backup_path)
            return

        values = result.values
        meta = dict(self._loaded_meta or {})
        meta.update({
            "values": values,
            "size": result.size,
            "sha256": result.sha256,
            "game_running": result.restarted,
            "save_exists": True,
            "device": self.session.info,
        })
        self._set_loaded(meta)
        if result.restarted:
            self.status_note.setText(
                "Applied and verified. PUBG Mobile was restarted with the new settings."
            )
            self.op.set_status("Applied \u00b7 game restarted", "ok")
            self._log("Applied, verified, and restarted PUBG Mobile.", "ok")
            self.win.toast("Applied \u00b7 PUBG Mobile restarted")
        else:
            self.status_note.setText(
                "Applied and verified, but PUBG Mobile was not detected after the "
                "launch command. Open it manually."
            )
            self.op.set_status("Applied \u00b7 restart not detected", "warn")
            self._log(
                "Applied and verified, but the game process was not detected after "
                "launch. Open PUBG Mobile manually.", "warn",
            )
            self.win.toast("Applied, but the game did not appear \u2014 open it manually", "warn")
        self._log("Verified backup: %s" % result.backup.name, "ok")
        self._update_apply_state()

    # ------------------------------------------------------------------ helpers
    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.connect_btn.setEnabled(not busy)
        self.reload_btn.setEnabled(self.session.connected and not busy)
        self.apply_btn.setText("Working\u2026" if busy else "Apply to Active.sav")
        loaded = self._loaded_values is not None
        self.lobby.set_enabled(loaded and not busy)
        self.battle.set_enabled(loaded and not busy)
        self.op.set_busy(busy)
        if busy:
            self.status_pill.set_pill("Working")
        elif self.session.connected:
            self.status_pill.set_pill("Connected")
        else:
            self.status_pill.set_pill("Not Connected")
        self._update_apply_state()

    def _reject_task(self):
        self._set_busy(False)
        self.connect_btn.setText(
            "Reconnect" if self.session.connected else "Connect device"
        )
        self.status_note.setText(
            "Another operation is already running. Wait for it to finish, "
            "then try again."
        )
        self.op.set_status("Busy", "warn")

    def _set_change_text(self, text: str, accent: bool = False):
        self.change_label.setText(text)
        self.change_label.setToolTip(text)
        color = theme.current().get("accent", "#FFC61A")
        self.change_label.setStyleSheet(
            ("color: %s;" % color) if accent else ""
        )

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")
        self.status_note.setText(text)
        self._set_change_text(text, accent=True)

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

    def _error_text(self, error) -> str:
        if isinstance(error, (EditorError, AdbError)):
            return str(error)
        return "%s: %s" % (type(error).__name__, error)

    def _show_error_dialog(self, title: str, message: str, backup_path: str):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(message)
        restore_button = None
        if backup_path:
            restore_button = box.addButton(
                "Restore Backup\u2026", QMessageBox.AcceptRole
            )
            box.setDetailedText("Verified backup:\n%s" % backup_path)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if restore_button is not None and box.clickedButton() is restore_button:
            self.win.pages["backups"].request_restore(backup_path)

    def on_connection_changed(self, connected, info=None):
        if connected:
            self.connect_btn.setText("Reconnect")
            self.reload_btn.setEnabled(not self._busy)
        else:
            self.connect_btn.setText("Connect device")
            self.reload_btn.setEnabled(False)
        self._update_tiles(info, self._loaded_meta if self._loaded_values else None)
        self._update_apply_state()
