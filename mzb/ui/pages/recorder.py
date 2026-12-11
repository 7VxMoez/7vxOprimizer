"""Screen Recorder page: record, instant replay, screenshots and shortcuts."""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from ...engine import performance_monitor as pm
from ...engine import screen_recorder as sr
from .. import icons, theme
from ..hotkey_field import HotkeyField
from ..notice_overlay import RecIndicator, ScreenNotice
from ..widgets import GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line
from . import BasePage, page_root

VIDEO_EXTS = (".mp4", ".mkv", ".png")


class _Bridge(QObject):
    caps = Signal(object)
    shot = Signal(object, object)


def _eyebrow(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("eyebrow")
    label.setFont(font_for(7.8, 800, spacing=1.4))
    return label


def _ghost(text: str, icon: str = "", height: int = 36) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("ghost")
    button.setCursor(Qt.PointingHandCursor)
    button.setMinimumHeight(height)
    button.setFont(font_for(9.0, 600))
    if icon:
        icons.set_button_icon(button, icon, theme.current().get("text", "#F3F1EA"), 15)
    return button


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


def screen_physical_size(screen) -> tuple[int, int]:
    geo = screen.geometry()
    dpr = screen.devicePixelRatio() or 1.0
    return int(round(geo.width() * dpr)), int(round(geo.height() * dpr))


class RecorderPage(BasePage):
    nav_id = "recorder"
    title = "Screen Recorder"
    subtitle = "Record, instant replay and screenshots with your own shortcuts"

    def __init__(self, win):
        super().__init__(win)
        self.config = sr.load_config()
        self.caps = sr.FfmpegCaps()
        self.recorder = sr.Recorder(self.caps)
        self._loading = False
        self._detecting = False
        self._pending_replay = False
        self._bridge = _Bridge(self)
        self._bridge.caps.connect(self._caps_ready)
        self._bridge.shot.connect(self._shot_done)
        self.notice = ScreenNotice()
        self.rec_badge = RecIndicator()
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self._sync_controls()
        self._detect()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        _, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "Screen Recorder",
            "Desktop Duplication capture with your GPU's video encoder - "
            "light on the game. Nothing touches the game itself.",
            icon="recorder",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_capture())
        lay.addWidget(self._build_replay())
        lay.addWidget(self._build_shortcuts())
        lay.addWidget(self._build_files())
        lay.addWidget(self._build_ffmpeg())
        self.op = OperationPanel("RECORDER LOG")
        lay.addWidget(self.op)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_hero(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(18)
        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(_eyebrow("NOW"))
        status = QHBoxLayout()
        self.rec_pill = Pill("Idle")
        status.addWidget(self.rec_pill)
        self.replay_pill = Pill("Replay off")
        status.addWidget(self.replay_pill)
        status.addStretch(1)
        left.addLayout(status)
        self.time_label = QLabel("00:00")
        self.time_label.setObjectName("sectionTitle")
        self.time_label.setFont(font_for(28.0, 800, heading=True))
        left.addWidget(self.time_label)
        self.detail_label = QLabel("Checking FFmpeg...")
        self.detail_label.setObjectName("faint")
        self.detail_label.setFont(font_for(8.4, 500))
        self.detail_label.setWordWrap(True)
        left.addWidget(self.detail_label)
        row.addLayout(left, 1)

        right = QGridLayout()
        right.setHorizontalSpacing(8)
        right.setVerticalSpacing(8)
        self.record_btn = GlowButton("Start recording", size=(256, 48))
        self.record_btn.set_glyph("record")
        self.record_btn.clicked.connect(self.toggle_recording)
        right.addWidget(self.record_btn, 0, 0, 1, 2)
        self.replay_btn = _ghost("Turn instant replay on", "replay")
        self.replay_btn.clicked.connect(self.toggle_replay)
        right.addWidget(self.replay_btn, 1, 0, 1, 2)
        self.save_replay_btn = _ghost("Save replay", "replay")
        self.save_replay_btn.clicked.connect(self.save_replay)
        right.addWidget(self.save_replay_btn, 2, 0)
        self.shot_btn = _ghost("Screenshot", "camera")
        self.shot_btn.clicked.connect(self.screenshot)
        right.addWidget(self.shot_btn, 2, 1)
        row.addLayout(right)
        body.addLayout(row)
        return panel

    def _build_capture(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("CAPTURE"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        for column in range(3):
            grid.setColumnStretch(column, 1)

        self.monitor_combo = QComboBox()
        grid.addWidget(_cell("Monitor", self.monitor_combo,
                             "The screen GameLoop is on."), 0, 0)
        self.res_combo = QComboBox()
        for key, label in sr.RESOLUTIONS.items():
            self.res_combo.addItem(label, key)
        grid.addWidget(_cell("Resolution", self.res_combo,
                             "Native keeps every pixel and costs the least."), 0, 1)
        self.fps_combo = QComboBox()
        for fps in sr.FPS_CHOICES:
            self.fps_combo.addItem("%d FPS" % fps, fps)
        grid.addWidget(_cell("Frame rate", self.fps_combo,
                             "60 FPS is smooth; 120+ for high refresh clips."), 0, 2)

        self.quality_combo = QComboBox()
        for key, label in sr.QUALITIES.items():
            self.quality_combo.addItem(label, key)
        grid.addWidget(_cell("Quality", self.quality_combo,
                             "High is close to what you see; Ultra for editing."), 1, 0)
        self.encoder_combo = QComboBox()
        grid.addWidget(_cell("Encoder", self.encoder_combo,
                             "Auto picks your GPU encoder (NVENC, Quick Sync, AMF)."), 1, 1)
        self.format_combo = QComboBox()
        self.format_combo.addItem("MP4 (plays everywhere)", "mp4")
        self.format_combo.addItem("MKV (safe if the PC crashes)", "mkv")
        grid.addWidget(_cell("File type", self.format_combo), 1, 2)

        self.limit_combo = QComboBox()
        for minutes in sr.LIMIT_CHOICES:
            self.limit_combo.addItem(
                "No limit" if not minutes else "Stop after %d min" % minutes, minutes
            )
        grid.addWidget(_cell("How long to record", self.limit_combo,
                             "Recording stops and saves by itself."), 2, 0)
        self.audio_combo = QComboBox()
        grid.addWidget(_cell("Microphone", self.audio_combo,
                             "Game sound needs a loopback device such as Stereo Mix."), 2, 1)
        checks = QWidget()
        cv = QVBoxLayout(checks)
        cv.setContentsMargins(0, 18, 0, 0)
        cv.setSpacing(6)
        self.mouse_check = QCheckBox("Show mouse pointer")
        self.mouse_check.setCursor(Qt.PointingHandCursor)
        cv.addWidget(self.mouse_check)
        self.badge_check = QCheckBox("Show REC badge on screen")
        self.badge_check.setCursor(Qt.PointingHandCursor)
        self.badge_check.setToolTip("The badge is hidden from the recording itself.")
        cv.addWidget(self.badge_check)
        grid.addWidget(checks, 2, 2)
        body.addLayout(grid)

        for combo in (self.monitor_combo, self.res_combo, self.fps_combo,
                      self.quality_combo, self.encoder_combo, self.format_combo,
                      self.limit_combo, self.audio_combo):
            combo.currentIndexChanged.connect(self._changed)
        self.mouse_check.toggled.connect(self._changed)
        self.badge_check.toggled.connect(self._changed)
        return panel

    def _build_replay(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("INSTANT REPLAY"))
        copy = QLabel(
            "Keeps the last moments in a rolling buffer. Press your Save replay "
            "shortcut after a great play and the clip is written in about a second."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(8.6, 500))
        copy.setWordWrap(True)
        body.addWidget(copy)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        self.replay_combo = QComboBox()
        for seconds in sr.REPLAY_CHOICES:
            text = "%d seconds" % seconds if seconds < 60 else (
                "%d minute%s" % (seconds // 60, "" if seconds == 60 else "s")
                if seconds % 60 == 0 else "%d:%02d minutes" % divmod(seconds, 60)
            )
            self.replay_combo.addItem(text, seconds)
        self.replay_combo.currentIndexChanged.connect(self._changed)
        grid.addWidget(_cell("Replay length", self.replay_combo,
                             "Changing it restarts the buffer."), 0, 0)
        self.replay_start_check = QCheckBox("Turn instant replay on when the app opens")
        self.replay_start_check.setCursor(Qt.PointingHandCursor)
        self.replay_start_check.toggled.connect(self._changed)
        grid.addWidget(self.replay_start_check, 0, 1, 1, 2)
        body.addLayout(grid)
        self.buffer_label = QLabel("Buffer: off")
        self.buffer_label.setObjectName("faint")
        self.buffer_label.setFont(font_for(8.2, 600))
        body.addWidget(self.buffer_label)
        return panel

    def _build_shortcuts(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("SHORTCUTS"))
        sub = QLabel(
            "System-wide keys that work while GameLoop is in front. Click a box "
            "and press the combo you want."
        )
        sub.setObjectName("sub")
        sub.setFont(font_for(8.6, 500))
        sub.setWordWrap(True)
        body.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.hotkey_fields: dict[str, HotkeyField] = {}
        for index, (action, attr, label) in enumerate((
            ("record", "hotkey_record", "Start / stop recording"),
            ("replay_save", "hotkey_replay_save", "Save instant replay"),
            ("replay_toggle", "hotkey_replay_toggle", "Instant replay on / off"),
            ("screenshot", "hotkey_screenshot", "Screenshot"),
        )):
            field = HotkeyField(self.win, action, label, getattr(self.config, attr))
            field.changed.connect(lambda text, a=attr: self._hotkey_changed(a, text))
            self.hotkey_fields[action] = field
            grid.addWidget(field, index // 2, index % 2)
        body.addLayout(grid)
        return panel

    def _build_files(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        head.addWidget(_eyebrow("SAVE FOLDER"))
        head.addStretch(1)
        body.addLayout(head)
        row = QHBoxLayout()
        self.folder_label = QLabel("")
        self.folder_label.setObjectName("mono")
        self.folder_label.setFont(font_for(8.4, 600, mono=True))
        self.folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.folder_label, 1)
        self.browse_btn = _ghost("Choose folder", "folder")
        self.browse_btn.clicked.connect(self._choose_folder)
        row.addWidget(self.browse_btn)
        self.open_btn = _ghost("Open folder", "external")
        self.open_btn.clicked.connect(self._open_folder)
        row.addWidget(self.open_btn)
        body.addLayout(row)
        body.addWidget(h_line())
        body.addWidget(_eyebrow("RECENT CLIPS"))
        self.recent_list = QListWidget()
        self.recent_list.setMinimumHeight(150)
        self.recent_list.setMaximumHeight(210)
        self.recent_list.itemDoubleClicked.connect(self._open_item)
        self.recent_list.setToolTip("Double-click to play")
        body.addWidget(self.recent_list)
        return panel

    def _build_ffmpeg(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        body.addWidget(_eyebrow("VIDEO ENGINE (FFMPEG)"))
        self.ffmpeg_label = QLabel("Looking for ffmpeg.exe...")
        self.ffmpeg_label.setObjectName("sub")
        self.ffmpeg_label.setFont(font_for(8.6, 600))
        self.ffmpeg_label.setWordWrap(True)
        self.ffmpeg_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.ffmpeg_label)
        row = QHBoxLayout()
        self.ffmpeg_pick_btn = _ghost("Use another ffmpeg.exe", "folder")
        self.ffmpeg_pick_btn.clicked.connect(self._pick_ffmpeg)
        row.addWidget(self.ffmpeg_pick_btn)
        self.ffmpeg_scan_btn = _ghost("Scan again", "refresh")
        self.ffmpeg_scan_btn.clicked.connect(lambda: self._detect(refresh=True))
        row.addWidget(self.ffmpeg_scan_btn)
        self.ffmpeg_install_btn = _ghost("Install FFmpeg with WinGet", "external")
        self.ffmpeg_install_btn.setToolTip(
            "Opens a terminal running: winget install --id Gyan.FFmpeg -e"
        )
        self.ffmpeg_install_btn.clicked.connect(self._install_ffmpeg)
        row.addWidget(self.ffmpeg_install_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ config sync
    def _screens(self):
        return list(QGuiApplication.screens())

    def _fill_monitors(self):
        self.monitor_combo.blockSignals(True)
        self.monitor_combo.clear()
        primary = QGuiApplication.primaryScreen()
        for number, screen in enumerate(self._screens(), 1):
            width, height = screen_physical_size(screen)
            name = screen.name().replace("\\\\.\\", "") or "Monitor %d" % number
            label = "%s  -  %dx%d @ %d Hz%s" % (
                name, width, height, int(round(screen.refreshRate() or 60)),
                "  (main)" if screen is primary else "",
            )
            self.monitor_combo.addItem(label, screen.name())
        index = self.monitor_combo.findData(self.config.monitor)
        if index < 0:
            index = max(0, self.monitor_combo.findData(primary.name() if primary else ""))
        self.monitor_combo.setCurrentIndex(index)
        self.monitor_combo.blockSignals(False)

    def _fill_caps_combos(self):
        self.encoder_combo.blockSignals(True)
        self.encoder_combo.clear()
        self.encoder_combo.addItem(sr.ENCODER_LABELS["auto"], "auto")
        for name in self.caps.working:
            self.encoder_combo.addItem(sr.ENCODER_LABELS.get(name, name), name)
        index = self.encoder_combo.findData(self.config.encoder)
        self.encoder_combo.setCurrentIndex(max(0, index))
        self.encoder_combo.blockSignals(False)

        self.audio_combo.blockSignals(True)
        self.audio_combo.clear()
        self.audio_combo.addItem("No microphone", "")
        for device in self.caps.audio_devices:
            self.audio_combo.addItem(device, device)
        index = self.audio_combo.findData(self.config.audio_device)
        self.audio_combo.setCurrentIndex(max(0, index))
        self.audio_combo.blockSignals(False)

    def _sync_controls(self):
        self._loading = True
        try:
            config = self.config
            self._fill_monitors()
            self._fill_caps_combos()
            for combo, value in (
                (self.res_combo, config.resolution),
                (self.fps_combo, config.fps),
                (self.quality_combo, config.quality),
                (self.format_combo, config.container),
                (self.limit_combo, config.limit_minutes),
                (self.replay_combo, config.replay_seconds),
            ):
                index = combo.findData(value)
                combo.setCurrentIndex(max(0, index))
            self.mouse_check.setChecked(config.draw_mouse)
            self.badge_check.setChecked(bool(self.state.get("recorder_badge", True)))
            self.replay_start_check.setChecked(config.replay_on_start)
            self.folder_label.setText(self._display_folder())
        finally:
            self._loading = False

    def _display_folder(self) -> str:
        folder = self.config.folder
        home = str(Path.home())
        if folder.lower().startswith(home.lower()):
            return "~" + folder[len(home):]
        return folder

    def _changed(self, *_args):
        if self._loading:
            return
        config = self.config
        old_replay = (config.replay_seconds, config.monitor, config.fps,
                      config.quality, config.resolution, config.encoder,
                      config.draw_mouse, config.audio_device)
        config.monitor = str(self.monitor_combo.currentData() or "")
        config.resolution = str(self.res_combo.currentData() or "native")
        config.fps = int(self.fps_combo.currentData() or 60)
        config.quality = str(self.quality_combo.currentData() or "high")
        config.encoder = str(self.encoder_combo.currentData() or "auto")
        config.container = str(self.format_combo.currentData() or "mp4")
        config.limit_minutes = int(self.limit_combo.currentData() or 0)
        config.audio_device = str(self.audio_combo.currentData() or "")
        config.draw_mouse = self.mouse_check.isChecked()
        config.replay_seconds = int(self.replay_combo.currentData() or 30)
        config.replay_on_start = self.replay_start_check.isChecked()
        self.state.set("recorder_badge", self.badge_check.isChecked())
        try:
            self.state.save_settings()
        except Exception:
            pass
        sr.save_config(config)
        new_replay = (config.replay_seconds, config.monitor, config.fps,
                      config.quality, config.resolution, config.encoder,
                      config.draw_mouse, config.audio_device)
        if self.recorder.replay_running and new_replay != old_replay:
            self.recorder.stop_replay()
            self._start_replay(quiet=True)
            self.op.add("Instant replay restarted with the new settings", "ok")
        self._update_detail()

    def _hotkey_changed(self, attr: str, text: str):
        setattr(self.config, attr, text)
        sr.save_config(self.config)
        self.op.add("Shortcut saved: %s" % (text or "off"), "ok")

    # ------------------------------------------------------------------ ffmpeg
    def _detect(self, refresh: bool = False):
        if self._detecting:
            return
        self._detecting = True
        self.ffmpeg_label.setText("Looking for ffmpeg.exe and testing encoders...")
        self.rec_pill.set_pill("Checking")
        explicit = self.config.ffmpeg_path

        def work():
            try:
                caps = sr.detect(explicit, refresh=refresh)
            except Exception:
                caps = sr.FfmpegCaps()
            self._bridge.caps.emit(caps)

        threading.Thread(target=work, daemon=True).start()

    def _caps_ready(self, caps):
        self._detecting = False
        self.caps = caps
        self.recorder.caps = caps
        self._loading = True
        try:
            self._fill_caps_combos()
        finally:
            self._loading = False
        if caps.usable:
            home = str(Path.home())
            path = caps.path
            if path.lower().startswith(home.lower()):
                path = "~" + path[len(home):]
            version = caps.version.split(" Copyright")[0].replace("ffmpeg version ", "FFmpeg ")
            self.ffmpeg_label.setText(
                "%s  ·  %s\nEncoders that work here: %s"
                % (version, path,
                   ", ".join(sr.ENCODER_LABELS.get(e, e) for e in caps.working))
            )
            self.rec_pill.set_pill("Idle" if not self.recorder.recording else "Recording")
            self.ffmpeg_install_btn.setVisible(False)
        else:
            self.ffmpeg_label.setText(
                "No usable ffmpeg.exe was found (it needs FFmpeg 6.0+ with "
                "ddagrab). Install it with the button below, or pick one you "
                "already have."
                if not caps.path else
                "Found %s but it cannot record here: %s"
                % (caps.path, sr.describe_caps(caps))
            )
            self.rec_pill.set_pill("FFmpeg missing")
            self.ffmpeg_install_btn.setVisible(True)
        self._update_detail()
        self._refresh_recent()
        if self._pending_replay and caps.usable:
            self._pending_replay = False
            self._start_replay(quiet=True)

    def _pick_ffmpeg(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose ffmpeg.exe", "C:\\", "ffmpeg.exe (ffmpeg.exe)"
        )
        if not path:
            return
        self.config.ffmpeg_path = path
        sr.save_config(self.config)
        self._detect(refresh=True)

    def _install_ffmpeg(self):
        try:
            subprocess.Popen(
                ["cmd.exe", "/k", "winget install --id Gyan.FFmpeg -e && "
                 "echo. && echo Done - go back to 7vxOptimizer and press Scan again."],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            self.op.add("Opened a terminal running WinGet for FFmpeg", "ok")
        except Exception as exc:
            self.op.add("Could not start WinGet: %s" % exc, "error")

    # ------------------------------------------------------------------ helpers
    def _target(self):
        """(output index, physical size, QScreen) for the chosen monitor."""
        screens = self._screens()
        chosen = None
        for screen in screens:
            if screen.name() == self.config.monitor:
                chosen = screen
                break
        if chosen is None:
            chosen = QGuiApplication.primaryScreen()
        size = screen_physical_size(chosen) if chosen is not None else None
        fallback = screens.index(chosen) if chosen in screens else 0
        return sr.output_index_for(size, self.caps, fallback), size, chosen

    def _update_detail(self):
        if not self.caps.usable:
            self.detail_label.setText("Recording needs FFmpeg - see Video engine below.")
            return
        _index, size, _screen = self._target()
        try:
            encoder = sr.choose_encoder(self.config, self.caps)
        except sr.RecorderError:
            encoder = "?"
        height = sr.target_height(self.config, size)
        res = "%dx%d" % size if size and not height else "%dp" % height if height else "native"
        self.detail_label.setText(
            "%s  ·  %d FPS  ·  %s  ·  %s  ·  %s" % (
                res, self.config.fps, sr.QUALITIES[self.config.quality],
                sr.ENCODER_LABELS.get(encoder, encoder),
                self.config.container.upper(),
            )
        )

    def _flash(self, text: str, kind: str = "ok"):
        _index, _size, screen = self._target()
        self.notice.flash(text, kind, screen)

    # ------------------------------------------------------------------ actions
    def run_hotkey(self, action: str):
        if action == "record":
            self.toggle_recording()
        elif action == "replay_save":
            self.save_replay()
        elif action == "replay_toggle":
            self.toggle_replay()
        elif action == "screenshot":
            self.screenshot()

    def toggle_recording(self):
        if self.recorder.recording:
            path = self.recorder.stop_recording()
            self._recording_finished(path)
            return
        if not self.caps.usable:
            self.win.toast("FFmpeg is needed to record - see Video engine", "error")
            return
        index, size, _screen = self._target()
        try:
            path = self.recorder.start_recording(self.config, index, size)
        except Exception as exc:
            self.op.add(str(exc), "error")
            self._flash("Recording failed", "error")
            self.win.toast(str(exc)[:120], "error")
            return
        self.op.add("Recording to %s" % path.name, "ok")
        self._flash("Recording started", "rec")
        self.rec_pill.set_pill("Recording")
        self.record_btn.setText("Stop recording")
        self.timer.start()
        self._tick()

    def _recording_finished(self, path):
        self.rec_pill.set_pill("Idle")
        self.record_btn.setText("Start recording")
        self.time_label.setText("00:00")
        if not self.recorder.replay_running:
            self.rec_badge.hide()
        if path:
            size = pm.format_bytes(path.stat().st_size)
            self.op.add("Saved %s (%s)" % (path.name, size), "ok")
            self._flash("Recording saved  ·  %s" % size)
            self.win.toast("Recording saved: %s" % path.name, "ok")
        else:
            self.op.add("Recording failed: %s" % (self.recorder.last_error or "no file"), "error")
            self._flash("Recording failed", "error")
        self._refresh_recent()
        if not self.recorder.replay_running:
            self.timer.stop()

    def toggle_replay(self):
        if self.recorder.replay_running:
            self.recorder.stop_replay()
            self.replay_pill.set_pill("Replay off")
            self.replay_btn.setText("Turn instant replay on")
            self.buffer_label.setText("Buffer: off")
            self.op.add("Instant replay turned off", "warn")
            self._flash("Instant replay off", "muted")
            if not self.recorder.recording:
                self.timer.stop()
                self.rec_badge.hide()
            return
        self._start_replay()

    def _start_replay(self, quiet: bool = False):
        if not self.caps.usable:
            if not quiet:
                self.win.toast("FFmpeg is needed for instant replay", "error")
            return
        index, size, _screen = self._target()
        try:
            self.recorder.start_replay(self.config, index, size)
        except Exception as exc:
            self.op.add(str(exc), "error")
            if not quiet:
                self.win.toast(str(exc)[:120], "error")
            return
        self.replay_pill.set_pill("Replay on")
        self.replay_btn.setText("Turn instant replay off")
        self.op.add("Instant replay on - keeping the last %d s" % self.config.replay_seconds, "ok")
        if not quiet:
            self._flash("Instant replay on  ·  last %d s" % self.config.replay_seconds)
        self.timer.start()
        self._tick()

    def autostart_replay(self):
        if self.caps.usable:
            self._start_replay(quiet=True)
        else:
            self._pending_replay = True

    def save_replay(self):
        if not self.recorder.replay_running:
            self._flash("Instant replay is off", "muted")
            self.win.toast("Turn instant replay on first", "muted")
            return
        try:
            path = self.recorder.save_replay(self.config.folder, self.config.container)
        except Exception as exc:
            self.op.add(str(exc), "error")
            self._flash("Replay not saved", "error")
            return
        self.op.add("Replay saved: %s" % path.name, "ok")
        self._flash("Replay saved  ·  last %d s" % self.config.replay_seconds)
        self.win.toast("Replay saved: %s" % path.name, "ok")
        self._refresh_recent()

    def screenshot(self):
        if not self.caps.usable:
            self.win.toast("FFmpeg is needed for screenshots", "error")
            return
        index, _size, _screen = self._target()
        folder = self.config.folder

        def work():
            try:
                path = self.recorder.screenshot(folder, index)
                self._bridge.shot.emit(path, None)
            except Exception as exc:
                self._bridge.shot.emit(None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _shot_done(self, path, error):
        if error is not None or path is None:
            self.op.add("Screenshot failed: %s" % error, "error")
            self._flash("Screenshot failed", "error")
            return
        self.op.add("Screenshot saved: %s" % path.name, "ok")
        self._flash("Screenshot saved")
        self._refresh_recent()

    # ------------------------------------------------------------------ timer
    def _tick(self):
        rec = self.recorder
        finished = rec.poll_recording()
        if finished is not None or (rec.record is None and self.rec_pill.text() == "Recording"):
            self._recording_finished(finished)
        if rec.recording:
            elapsed = rec.record_elapsed()
            self.time_label.setText(pm.format_duration(elapsed))
            self.detail_label.setText(
                "Recording  ·  %s written" % pm.format_bytes(rec.record_size())
            )
        if rec.replay_running:
            self.buffer_label.setText(
                "Buffer: %.0f / %d s ready  ·  temp files in your TEMP folder"
                % (rec.buffered_seconds(), rec.replay_seconds)
            )
        elif self.replay_pill.text() == "Replay on":
            self.replay_pill.set_pill("Replay off")
            self.replay_btn.setText("Turn instant replay on")
            self.buffer_label.setText("Buffer: stopped (%s)" % (
                rec.replay.error_text() if rec.replay else "ffmpeg ended"))
        show_badge = self.badge_check.isChecked() and (rec.recording or rec.replay_running)
        if show_badge:
            _index, _size, screen = self._target()
            self.rec_badge.place(screen)
            if rec.recording:
                self.rec_badge.set_state("REC %s" % pm.format_duration(rec.record_elapsed()))
            else:
                self.rec_badge.set_state("REPLAY %ds" % rec.replay_seconds, replay=True)
        else:
            self.rec_badge.hide()
        if not rec.recording and not rec.replay_running:
            self.timer.stop()

    # ------------------------------------------------------------------ files
    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Save videos to", self.config.folder)
        if not folder:
            return
        self.config.folder = os.path.normpath(folder)
        sr.save_config(self.config)
        self.folder_label.setText(self._display_folder())
        self.op.add("Videos will be saved to %s" % self._display_folder(), "ok")
        self._refresh_recent()

    def _open_folder(self):
        try:
            Path(self.config.folder).mkdir(parents=True, exist_ok=True)
            os.startfile(self.config.folder)
        except Exception as exc:
            self.op.add("Could not open the folder: %s" % exc, "error")

    def _refresh_recent(self):
        self.recent_list.clear()
        folder = Path(self.config.folder)
        try:
            files = sorted(
                (p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXTS),
                key=lambda p: p.stat().st_mtime, reverse=True,
            )[:12]
        except OSError:
            files = []
        if not files:
            item = QListWidgetItem("No clips yet - record, save a replay or take a screenshot.")
            item.setFlags(Qt.NoItemFlags)
            self.recent_list.addItem(item)
            return
        for path in files:
            try:
                size = pm.format_bytes(path.stat().st_size)
            except OSError:
                size = "?"
            item = QListWidgetItem("%s    %s" % (path.name, size))
            item.setData(Qt.UserRole, str(path))
            self.recent_list.addItem(item)

    def _open_item(self, item):
        path = item.data(Qt.UserRole)
        if path:
            try:
                os.startfile(path)
            except Exception as exc:
                self.op.add("Could not open %s: %s" % (path, exc), "error")

    # ------------------------------------------------------------------ lifecycle
    def on_shown(self):
        self._loading = True
        try:
            self._fill_monitors()
        finally:
            self._loading = False
        for field in self.hotkey_fields.values():
            field.refresh_state()
        self._refresh_recent()
        self._update_detail()

    def stop_overlays(self):
        self.timer.stop()
        self.recorder.shutdown()
        self.rec_badge.hide()
        self.notice.hide()
