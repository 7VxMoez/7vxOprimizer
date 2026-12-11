"""Backup & Restore — timestamped Active.sav snapshots, verification, restore."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from ...core.adb import AdbError
from ...engine import backups, sav
from ...engine.editor import EditorError
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for,
)
from . import BasePage, page_root


class BackupsPage(BasePage):
    nav_id = "backups"
    title = "Backup & Restore"
    subtitle = "Timestamped Active.sav snapshots · verified · never auto-deleted"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._restoring_info: backups.BackupInfo | None = None
        self._rows: list[tuple[backups.BackupInfo, QPushButton, QPushButton]] = []
        self._build_ui()
        self._set_busy(False)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "BACKUP & RESTORE",
            "Every apply and restore creates a verified backup first. The tool "
            "never overwrites or deletes an older backup.",
        ))
        lay.addWidget(self._build_actions())

        self.op = OperationPanel("BACKUP / RESTORE LOG")
        lay.addWidget(self.op)

        header = QHBoxLayout()
        eyebrow = QLabel("SAVED BACKUPS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        self.count_label = QLabel("No backups")
        self.count_label.setObjectName("faint")
        self.count_label.setFont(font_for(8.4, 500))
        header.addWidget(eyebrow)
        header.addStretch(1)
        header.addWidget(self.count_label)
        lay.addLayout(header)

        self.list_widget = QWidget()
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(8)
        lay.addWidget(self.list_widget)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self._refresh_list()

    def _build_actions(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        row = QHBoxLayout()
        row.setSpacing(9)
        self.create_btn = GlowButton("Create backup now", size=(244, 52))
        self.create_btn.clicked.connect(self._create_clicked)
        row.addWidget(self.create_btn)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(42)
        self.refresh_btn.clicked.connect(self._refresh_list)
        row.addWidget(self.refresh_btn)

        self.open_btn = QPushButton("Open backup folder")
        self.open_btn.setObjectName("ghost")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.setMinimumHeight(42)
        self.open_btn.clicked.connect(self._open_folder)
        row.addWidget(self.open_btn)
        row.addStretch(1)
        self.status_pill = Pill("Idle")
        row.addWidget(self.status_pill)
        body.addLayout(row)

        path = QLabel("Folder: %s" % backups.backup_dir())
        path.setObjectName("faint")
        path.setFont(font_for(8.2, 500, mono=True))
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path.setWordWrap(True)
        body.addWidget(path)
        return panel

    # ------------------------------------------------------------------ list
    def on_shown(self):
        self._refresh_list()
        self.on_connection_changed(self.session.connected, self.session.info)

    def on_connection_changed(self, connected, info=None):
        if self._busy:
            return
        if connected:
            self.status_pill.set_pill("Connected")
        else:
            self.status_pill.set_pill("Not connected")

    def _clear_list(self):
        self._rows.clear()
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _refresh_list(self):
        if self._busy:
            return
        self._clear_list()
        try:
            items = backups.list_backups()
        except Exception as exc:
            self.count_label.setText("Could not read the backup folder")
            self._add_empty(
                "Backup folder error",
                str(exc),
            )
            return

        if not items:
            self.count_label.setText("No backups yet")
            self._add_empty(
                "No backups yet",
                "A verified backup is created automatically before every apply. "
                "You can also choose “Create backup now”.",
            )
            return

        total = sum(item.size for item in items)
        self.count_label.setText(
            "%d backup%s · %.1f KB" % (len(items), "" if len(items) == 1 else "s",
                                      total / 1024.0)
        )
        for info in items:
            self._add_row(info)
        self.list_layout.addStretch(1)

    def _add_empty(self, title: str, body_text: str):
        panel = Panel()
        box = panel.body()
        box.setContentsMargins(24, 26, 24, 26)
        title_label = QLabel(title)
        title_label.setFont(font_for(12.0, 700))
        title_label.setAlignment(Qt.AlignCenter)
        body = QLabel(body_text)
        body.setObjectName("sub")
        body.setAlignment(Qt.AlignCenter)
        body.setWordWrap(True)
        box.addWidget(title_label)
        box.addWidget(body)
        self.list_layout.addWidget(panel)
        self.list_layout.addStretch(1)

    def _add_row(self, info: backups.BackupInfo):
        panel = Panel(row=True)
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(2)
        when = QLabel(info.when)
        when.setFont(font_for(10.2, 700))
        left.addWidget(when)

        meta_bits = [info.name]
        if info.reason:
            meta_bits.append(info.reason)
        meta_bits.append("%.1f KB" % (info.size / 1024.0))
        if info.sha256:
            meta_bits.append(info.sha256[:12])
        meta = QLabel(" · ".join(meta_bits))
        meta.setObjectName("faint")
        meta.setFont(font_for(8.0, 500, mono=True))
        meta.setWordWrap(True)
        left.addWidget(meta)

        summary = QLabel(info.summary)
        summary.setObjectName("sub")
        summary.setFont(font_for(8.8, 500))
        summary.setWordWrap(True)
        left.addWidget(summary)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(5)
        pill = Pill("Verified" if info.valid else "Unreadable")
        right.addWidget(pill, 0, Qt.AlignRight)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        verify = QPushButton("Verify")
        verify.setObjectName("ghost")
        verify.setCursor(Qt.PointingHandCursor)
        verify.setMinimumHeight(30)
        verify.clicked.connect(
            lambda _checked=False, item=info: self._verify_clicked(item)
        )
        buttons.addWidget(verify)

        restore = QPushButton("Restore")
        restore.setObjectName("ghost")
        restore.setCursor(Qt.PointingHandCursor)
        restore.setMinimumHeight(30)
        restore.setEnabled(info.valid)
        restore.clicked.connect(
            lambda _checked=False, item=info: self._restore_clicked(item)
        )
        buttons.addWidget(restore)
        right.addLayout(buttons)
        row.addLayout(right)
        body.addLayout(row)
        self.list_layout.addWidget(panel)
        self._rows.append((info, restore, verify))

    # ------------------------------------------------------------------ create
    def _create_clicked(self):
        if self._busy:
            return
        self._start_create(stop=False)

    def _start_create(self, stop: bool):
        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Creating backup…", "accent")
        self._log("Reading the live Active.sav and creating a verified backup…", "step")
        fn = lambda step: self.editor.create_backup_now(
            progress=step, stop_if_running=stop
        )
        worker = self.win.start_task(fn, self._on_step, self._on_create_done)
        if worker is None:
            self._set_busy(False)
            self.op.set_status("Busy", "warn")
            self._log(
                "Another operation is already running. Wait for it to finish.",
                "warn",
            )

    def _on_create_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            if "running" in message.lower() and "pubg" in message.lower():
                self.op.set_status("Waiting for game to close", "warn")
                self._log(message, "warn")
                answer = QMessageBox.question(
                    self,
                    "Close PUBG Mobile?",
                    "PUBG Mobile is running. It must be closed for a consistent "
                    "backup.\n\nClose it now and create the backup?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if answer == QMessageBox.Yes:
                    self._start_create(stop=True)
                else:
                    self.op.set_status("Backup cancelled", "muted")
                    self._log("Backup cancelled; the game was left running.", "muted")
                return
            self.op.set_status("Backup failed", "error")
            self._log(message, "error")
            if not self.session.connected:
                self.win.update_connection(False, None)
            self.status_pill.set_pill("Not connected" if not self.session.connected else "Ready")
            self.win.toast("Backup failed — see the operation log", "error")
            self._show_error("Backup failed", message)
            return

        self.op.set_status("Backup saved", "ok")
        self._log("Backup saved: %s" % result.path, "ok")
        self.status_pill.set_pill("Backup saved")
        self.win.update_connection(self.session.connected, self.session.info)
        self.win.toast("Backup saved · %s" % result.name)
        self._refresh_list()

    # ------------------------------------------------------------------ restore
    def request_restore(self, path: str):
        info = next((row for row in backups.list_backups() if row.path == path), None)
        if info is None:
            info = backups.inspect_backup(path)
        self.win._select("backups")
        QTimer.singleShot(140, lambda: self._restore_clicked(info))

    def _restore_clicked(self, info: backups.BackupInfo):
        if self._busy:
            return
        if not info.valid:
            self._show_error("Cannot restore", info.error or "This backup is unreadable.")
            return
        answer = QMessageBox.question(
            self,
            "Restore this backup?",
            "Restore the backup from %s?\n\n%s\n\n"
            "PUBG Mobile will close and reopen. The current save is backed up "
            "first, so this restore is itself reversible." % (
                info.when, info.summary,
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.op.clear()
        self._restoring_info = info
        self._set_busy(True)
        self.op.set_status("Restoring…", "accent")
        self._log("Restoring %s…" % info.name, "step")
        fn = lambda step: self.editor.restore(info, progress=step)
        worker = self.win.start_task(fn, self._on_step, self._on_restore_done)
        if worker is None:
            self._set_busy(False)
            self._restoring_info = None
            self.op.set_status("Busy", "warn")
            self._log(
                "Another operation is already running. Wait for it to finish.",
                "warn",
            )

    def _on_restore_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            message = self._error_text(result)
            self.op.set_status("Restore failed", "error")
            self._log(message, "error")
            if not self.session.connected:
                self.win.update_connection(False, None)
            self.status_pill.set_pill("Connected" if self.session.connected else "Not connected")
            self.win.toast("Restore failed — see the operation log", "error")
            if getattr(result, "rollback_failed", False):
                editor = self.win.pages["editor"]
                editor._forget_loaded()
                editor._update_tiles(self.session.info, None)
                editor.status_note.setText(
                    "The restore and its automatic rollback both failed. Restore "
                    "a verified backup before launching PUBG Mobile."
                )
            self._restoring_info = None
            backup_path = getattr(result, "backup_path", "")
            self._show_error("Restore failed", message, backup_path)
            return

        self.op.set_status("Restored", "ok")
        self._log("Backup restored and verified.", "ok")
        if result.pre_restore_backup is not None:
            self._log(
                "Previous save backed up first: %s" % result.pre_restore_backup.name,
                "ok",
            )
        if result.restarted:
            self._log("PUBG Mobile restarted.", "ok")
            self.status_pill.set_pill("Restored")
            self.win.toast("Backup restored · PUBG Mobile restarted")
        else:
            self._log(
                "Restored and verified, but the game process was not detected. "
                "Open PUBG Mobile manually.", "warn",
            )
            self.status_pill.set_pill("Restored")
            self.win.toast("Backup restored, but the game did not appear", "warn")
        self.win.update_connection(self.session.connected, self.session.info)

        # Keep the Graphics Editor in sync with the restore instead of leaving
        # stale pre-restore values on screen.
        restore_info = self._restoring_info
        editor = self.win.pages["editor"]
        meta = dict(editor._loaded_meta or {})
        meta.update({
            "values": result.values,
            "size": restore_info.size if restore_info else 0,
            "sha256": restore_info.sha256 if restore_info else "",
            "game_running": result.restarted,
            "save_exists": True,
            "device": self.session.info,
        })
        if restore_info:
            try:
                parsed = sav.parse(backups.read_backup(restore_info.path))
                meta["engine"] = parsed.engine
                meta["branch"] = parsed.branch
            except (OSError, sav.SavError):
                pass
        editor._set_loaded(meta)
        editor.status_note.setText(
            "Backup restored and verified. The editor now shows the restored values."
        )
        self._restoring_info = None
        self._refresh_list()

    # ------------------------------------------------------------------ verify / folder
    def _verify_clicked(self, info: backups.BackupInfo):
        fresh = backups.inspect_backup(info.path)
        if fresh.valid:
            text = (
                "This backup is a valid PUBG Mobile Active.sav.\n\n"
                "%s\n\n"
                "File: %s\n"
                "Size: %s bytes\n"
                "SHA-256: %s\n"
                "Created: %s"
            ) % (
                fresh.summary, fresh.name, fresh.size, fresh.sha256, fresh.when,
            )
            details = ""
        else:
            text = "This backup could not be parsed as a valid Active.sav."
            details = fresh.error
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information if fresh.valid else QMessageBox.Warning)
        box.setWindowTitle("Backup verification")
        box.setText("Verified" if fresh.valid else "Invalid backup")
        box.setInformativeText(text)
        if details:
            box.setDetailedText(details)
        box.exec()

    def _open_folder(self):
        try:
            os.startfile(backups.backup_dir())
        except Exception as exc:
            self.win.toast("Could not open the folder: %s" % exc, "warn")

    # ------------------------------------------------------------------ state
    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.create_btn.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.open_btn.setEnabled(not busy)
        for _info, restore, verify in self._rows:
            restore.setEnabled(not busy and _info.valid)
            verify.setEnabled(not busy)
        self.op.set_busy(busy)
        if busy:
            self.status_pill.set_pill("Working")
        elif self.session.connected:
            self.status_pill.set_pill("Connected")
        else:
            self.status_pill.set_pill("Not connected")

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

    def _error_text(self, error) -> str:
        if isinstance(error, (EditorError, AdbError)):
            return str(error)
        return "%s: %s" % (type(error).__name__, error)

    def _show_error(self, title: str, message: str, backup_path: str = ""):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(message)
        restore_button = None
        if backup_path:
            restore_button = box.addButton("Restore Backup…", QMessageBox.AcceptRole)
            box.setDetailedText("Verified backup:\n%s" % backup_path)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if restore_button is not None and box.clickedButton() is restore_button:
            self.request_restore(backup_path)
