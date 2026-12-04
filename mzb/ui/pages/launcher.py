"""GameLoop / PUBG Mobile launcher page.

This page starts the installed GameLoop Android VM with the requested
``-vm 100`` profile.  It reports a real process state and never invents a
successful launch.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
    QWidget,
)

from ...core import display, gameloop
from ...core.adb import AdbError
from ...engine.editor import EditorError
from ..widgets import (
    GlowButton, InfoTile, OperationPanel, Panel, Pill, SectionTitle, font_for,
    h_line,
)
from . import BasePage, page_root


class GameLoopLauncherPage(BasePage):
    nav_id = "launcher"
    title = "GameLoop / PUBG Mobile Launcher"
    subtitle = "Start GameLoop's Android VM with the -vm 100 performance profile"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._path = ""
        self._running = False
        self._build_ui()
        self._refresh_status()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "GAMELOOP LAUNCHER",
            "Start the Android VM directly from 7vxOptimizer. This page "
            "uses your real GameLoop installation and the -vm 100 launch profile.",
        ))

        lay.addWidget(self._build_hero())
        lay.addLayout(self._build_tiles())
        lay.addWidget(self._build_path_panel())
        lay.addWidget(self._build_notes())

        self.op = OperationPanel("LAUNCH LOG")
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

        eyebrow = QLabel("PERFORMANCE START")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        left.addWidget(eyebrow)

        title = QLabel("Launch GameLoop with VM 100")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(20.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)

        copy = QLabel(
            "This starts your installed GameLoop Android VM with the "
            "-vm 100 profile. It is built for a smoother, more responsive "
            "PUBG Mobile session by giving the emulator a stronger launch "
            "configuration from the start.\n\n"
            "Your real FPS still depends on your PC, GPU driver, GameLoop "
            "settings and the in-game graphics you choose. No performance "
            "number is promised or invented here."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.2, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)

        points = QHBoxLayout()
        points.setSpacing(10)
        for heading, body in (
            ("REAL LAUNCH", "Runs AndroidEmulatorEn.exe directly"),
            ("VM 100", "Uses the -vm 100 argument"),
            ("HONEST STATUS", "Success only when the VM process appears"),
        ):
            box = Panel()
            box.body().setSpacing(2)
            h = QLabel(heading)
            h.setObjectName("eyebrow")
            h.setFont(font_for(7.4, 800, spacing=1.2))
            box.body().addWidget(h)
            b = QLabel(body)
            b.setObjectName("sub")
            b.setFont(font_for(8.2, 500))
            b.setWordWrap(True)
            box.body().addWidget(b)
            points.addWidget(box, 1)
        left.addLayout(points)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.addStretch(1)
        self.launch_btn = GlowButton("LAUNCH GAMELOOP", size=(292, 58))
        self.launch_btn.clicked.connect(self._launch_clicked)
        right.addWidget(self.launch_btn)

        self.status_pill = Pill("Checkingâ€¦")
        right.addWidget(self.status_pill, 0, Qt.AlignHCenter)

        self.status_note = QLabel("Checking the installed GameLoop executableâ€¦")
        self.status_note.setObjectName("faint")
        self.status_note.setFont(font_for(8.3, 500))
        self.status_note.setWordWrap(True)
        self.status_note.setAlignment(Qt.AlignCenter)
        right.addWidget(self.status_note)
        right.addStretch(1)
        row.addLayout(right)

        panel.body().addLayout(row)
        return panel

    def _build_tiles(self) -> QHBoxLayout:
        tiles = QHBoxLayout()
        tiles.setSpacing(9)
        self.tile_game = InfoTile("GAMELOOP")
        self.tile_vm = InfoTile("VM PROFILE")
        self.tile_process = InfoTile("PROCESS")
        self.tile_service = InfoTile("DAEMON / SERVICE")
        for tile in (
            self.tile_game, self.tile_vm, self.tile_process, self.tile_service,
        ):
            tiles.addWidget(tile, 1)
        return tiles

    def _build_path_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("GAMELOOP EXECUTABLE")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.path_pill = Pill("Not found")
        head.addWidget(self.path_pill)
        body.addLayout(head)

        self.path_label = QLabel("Not detected")
        self.path_label.setObjectName("faint")
        self.path_label.setFont(font_for(8.4, 500, mono=True))
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.path_label)
        body.addWidget(h_line())

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.browse_btn = QPushButton("BROWSE")
        self.browse_btn.setObjectName("ghost")
        self.browse_btn.setCursor(Qt.PointingHandCursor)
        self.browse_btn.setMinimumHeight(38)
        self.browse_btn.clicked.connect(self._browse_clicked)
        buttons.addWidget(self.browse_btn)

        self.detect_btn = QPushButton("AUTO-DETECT")
        self.detect_btn.setObjectName("ghost")
        self.detect_btn.setCursor(Qt.PointingHandCursor)
        self.detect_btn.setMinimumHeight(38)
        self.detect_btn.clicked.connect(self._detect_clicked)
        buttons.addWidget(self.detect_btn)

        self.daemon_btn = QPushButton("START DAEMON")
        self.daemon_btn.setObjectName("ghost")
        self.daemon_btn.setCursor(Qt.PointingHandCursor)
        self.daemon_btn.setMinimumHeight(38)
        self.daemon_btn.setToolTip(
            "Start GameLoop's QMEmulatorService if KILL GAMELOOP stopped it."
        )
        self.daemon_btn.clicked.connect(self._start_daemon_clicked)
        buttons.addWidget(self.daemon_btn)

        self.refresh_btn = QPushButton("REFRESH STATUS")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(38)
        self.refresh_btn.clicked.connect(self._refresh_status)
        buttons.addWidget(self.refresh_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)
        return panel

    def _build_notes(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        title = QLabel("WHAT THIS DOES")
        title.setObjectName("eyebrow")
        title.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(title)
        for text in (
            "Starts your real GameLoop installation with AndroidEmulatorEn.exe "
            "-vm 100.",
            "Leaves the GameLoop process running when you close 7vxOptimizer.",
            "Does not require an ADB device; it starts GameLoop directly.",
            "If KILL GAMELOOP stopped QMEmulatorService, this page starts it "
            "again before launch. That service is the daemon GameLoop reports "
            "when it is stopped.",
            "Windows may ask for administrator permission. Choose Yes so "
            "GameLoop can start; the editor itself stays non-elevated.",
            "Never starts a fake emulator or reports a fake success.",
            "If GameLoop is already running, close it first; this page will not "
            "silently create a second VM.",
        ):
            line = QLabel("â€¢  " + text)
            line.setObjectName("sub")
            line.setFont(font_for(8.8, 500))
            line.setWordWrap(True)
            body.addWidget(line)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_status()

    def on_connection_changed(self, connected, info=None):
        if self.isVisible():
            self._refresh_status()

    def _refresh_status(self):
        if self._busy:
            return
        override = str(self.state.get("gameloop_path", "") or "")
        try:
            self._path = gameloop.locate(override)
            self.path_label.setText(self._path)
            self.path_label.setToolTip(self._path)
            self.path_pill.set_pill("Found")
            self.tile_game.set_value(
                "Found", os.path.basename(self._path), "ok",
            )
        except gameloop.GameLoopError as exc:
            self._path = ""
            self.path_label.setText("Not detected â€” use BROWSE or AUTO-DETECT")
            self.path_label.setToolTip(str(exc))
            self.path_pill.set_pill("Not found")
            self.tile_game.set_value(
                "Not found", "Install GameLoop or browse for the exe", "danger",
            )

        self.tile_vm.set_value("-vm 100", "Performance launch profile", "accent")
        self._running = gameloop.is_running()
        daemon = gameloop.service_state()
        if daemon == "running":
            self.tile_service.set_value(
                "Running", "QMEmulatorService is ready", "ok",
            )
        elif daemon == "stopped":
            self.tile_service.set_value(
                "Stopped", "Launch starts it automatically", "warn",
            )
        else:
            self.tile_service.set_value(
                "Not found", "This GameLoop install has no service", "muted",
            )
        if self._running:
            self.tile_process.set_value(
                "Running", "AndroidEmulator process detected", "ok",
            )
            self.status_pill.set_pill("GameLoop running")
            self.status_note.setText(
                "GameLoop is already running. Close the current VM before "
                "launching a new one."
            )
        elif self._path:
            self.tile_process.set_value(
                "Stopped", "Ready to launch", "muted",
            )
            self.status_pill.set_pill("Ready")
            self.status_note.setText(
                "Ready. Press LAUNCH GAMELOOP to start the -vm 100 VM."
            )
        else:
            self.tile_process.set_value(
                "Unknown", "GameLoop executable not found", "muted",
            )
            self.status_pill.set_pill("Not found")
            self.status_note.setText(
                "GameLoop was not found. Use BROWSE to select "
                "AndroidEmulatorEn.exe."
            )
        self._update_buttons()

    def _update_buttons(self):
        ready = bool(self._path) and not self._running and not self._busy
        self.launch_btn.setEnabled(ready)
        self.browse_btn.setEnabled(not self._busy)
        self.detect_btn.setEnabled(not self._busy)
        self.refresh_btn.setEnabled(not self._busy)
        self.daemon_btn.setEnabled(
            not self._busy and gameloop.service_state() == "stopped"
        )

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        if busy:
            self.launch_btn.setText("STARTINGâ€¦")
            self.status_pill.set_pill("Working")
            self.status_note.setText("Starting GameLoop and waiting for the VMâ€¦")
        else:
            self.launch_btn.setText("LAUNCH GAMELOOP")
        self._update_buttons()

    # ------------------------------------------------------------------ actions
    def _launch_clicked(self):
        if self._busy:
            return
        if self._running:
            self.win.toast("GameLoop is already running", "warn")
            self._refresh_status()
            return
        if not self._path:
            self.win.toast("Select the GameLoop executable first", "warn")
            self._browse_clicked()
            return
        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Starting GameLoopâ€¦", "accent")
        self._log("Starting %s -vm 100" % os.path.basename(self._path), "step")
        worker = self.win.start_task(
            self._launch_task, self._on_step, self._on_launch_done,
        )
        if worker is None:
            self._set_busy(False)
            self.status_note.setText(
                "Another operation is already running. Finish it, then try again."
            )

    def _launch_task(self, step):
        if bool(self.state.get("match_desktop_resolution", False)):
            step("Matching the selected desktop resolution before launch...")
            display.match_desktop_resolution(
                str(self.state.get("target_monitor", "") or ""), progress=step,
            )
        return gameloop.launch(self._path, progress=step)

    def _on_launch_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self.op.set_status("Launch failed", "error")
            self._log(message, "error")
            self.win.toast("GameLoop could not be started", "error")
            self._refresh_status()
            if not self._running:
                self.status_pill.set_pill("Launch failed")
            self.status_note.setText(message)
            QMessageBox.warning(self, "GameLoop launch failed", message)
            return

        self._refresh_status()
        if result.running:
            self.op.set_status("GameLoop running", "ok")
            self._log(result.message, "ok")
            self.win.toast("GameLoop launched Â· VM 100")
            self.status_note.setText(
                "GameLoop started with -vm 100. The Android VM is running."
            )
        else:
            self.op.set_status("Launch not confirmed", "warn")
            self._log(result.message, "warn")
            self.win.toast("Launch command sent, but the VM was not detected", "warn")
            if not self._running:
                self.status_pill.set_pill("Not confirmed")
            self.status_note.setText(result.message)

    def _start_daemon_clicked(self):
        if self._busy:
            return
        if gameloop.service_running():
            self.win.toast("QMEmulatorService is already running")
            self._refresh_status()
            return
        if gameloop.service_state() == "missing":
            self.win.toast("QMEmulatorService is not installed", "warn")
            self._refresh_status()
            return
        self.op.clear()
        self._set_busy(True)
        self.launch_btn.setText("STARTING DAEMON...")
        self.status_pill.set_pill("Daemon")
        self.status_note.setText(
            "Waiting for QMEmulatorService. Choose Yes on the Windows prompt."
        )
        self.op.set_status("Starting GameLoop daemon...", "accent")
        self._log("Starting QMEmulatorService. Choose Yes on the Windows prompt.", "step")
        worker = self.win.start_task(
            lambda step: gameloop.ensure_service(step),
            self._on_step, self._on_daemon_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_daemon_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Daemon start failed", "error")
            self._log(str(result), "error")
            self.win.toast("GameLoop daemon could not be started", "error")
            QMessageBox.warning(self, "GameLoop daemon", str(result))
            self._refresh_status()
            return
        self.op.set_status("Daemon running", "ok")
        if result:
            self._log("QMEmulatorService is running.", "ok")
            self.win.toast("GameLoop daemon is running")
        else:
            self._log("QMEmulatorService was already running.", "ok")
            self.win.toast("QMEmulatorService is already running")
        self._refresh_status()

    def _browse_clicked(self):
        if self._busy:
            return
        start = os.path.dirname(self._path) if self._path else os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "TxGameAssistant", "ui",
        )
        path, _ = QFileDialog.getOpenFileName(
            self, "Select GameLoop AndroidEmulatorEn.exe", start,
            "GameLoop executable (*.exe);;All files (*.*)",
        )
        if not path:
            return
        if "androidemulator" not in os.path.basename(path).lower():
            answer = QMessageBox.question(
                self,
                "Use this executable?",
                "The selected file does not look like GameLoop's "
                "AndroidEmulatorEn.exe.\n\nUse it anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self.state.set("gameloop_path", path)
        self.state.save_settings()
        self._refresh_status()
        self.win.toast("GameLoop path saved")

    def _detect_clicked(self):
        if self._busy:
            return
        self.state.set("gameloop_path", "")
        self.state.save_settings()
        self._refresh_status()
        if self._path:
            self.win.toast("GameLoop detected")
        else:
            self.win.toast("GameLoop was not found in the usual locations", "warn")

    # ------------------------------------------------------------------ helpers
    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

    def _error_text(self, error) -> str:
        if isinstance(error, (EditorError, AdbError, gameloop.GameLoopError)):
            return str(error)
        return "%s: %s" % (type(error).__name__, error)

