"""Settings — ADB connection, appearance, safety and about."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)

from ... import APP_NAME, AUTHOR, VERSION
from ...core import adb
from ...core.adb import ACTIVE_SAV_REMOTE, PACKAGE, AdbError
from ...engine import backups
from ..widgets import (
    BrandMark, GlowButton, Panel, Pill, SectionTitle, SegmentedControl,
    font_for, h_line,
)
from . import BasePage, page_root

ACCENTS = (
    ("amber", "Amber", "#FFC61A", "#F59E0B"),
    ("violet", "Violet", "#A855F7", "#7C3AED"),
    ("cyan", "Cyan", "#22D3EE", "#0891B2"),
    ("blue", "Blue", "#60A5FA", "#3B82F6"),
    ("emerald", "Emerald", "#34D399", "#10B981"),
)


class SettingsPage(BasePage):
    nav_id = "settings"
    title = "Settings"
    subtitle = "ADB connection, appearance, backups and safety"

    def __init__(self, win):
        super().__init__(win)
        self._swatches: dict[str, QPushButton] = {}
        self._build_ui()
        self._refresh_connection()
        self._refresh_swatches()
        self.accent_control.currentIndexChanged.connect(
            self._accent_index_changed
        )

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "SETTINGS",
            "Configure the real ADB connection and keep the editor transparent, "
            "reversible and free of unrelated system tweaks.",
        ))
        lay.addWidget(self._build_connection())
        lay.addWidget(self._build_appearance())
        lay.addWidget(self._build_safety())
        lay.addWidget(self._build_about())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_connection(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        head = QHBoxLayout()
        eyebrow = QLabel("CONNECTION")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.conn_pill = Pill("Not connected")
        head.addWidget(self.conn_pill)
        body.addLayout(head)

        self.conn_details = QLabel("No Android device connected.")
        self.conn_details.setObjectName("sub")
        self.conn_details.setWordWrap(True)
        body.addWidget(self.conn_details)

        buttons = QHBoxLayout()
        buttons.setSpacing(9)
        self.connect_btn = GlowButton("Connect device", size=(220, 44))
        self.connect_btn.clicked.connect(self._connect_clicked)
        buttons.addWidget(self.connect_btn)

        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.setObjectName("ghost")
        self.disconnect_btn.setCursor(Qt.PointingHandCursor)
        self.disconnect_btn.setMinimumHeight(40)
        self.disconnect_btn.clicked.connect(self._disconnect_clicked)
        buttons.addWidget(self.disconnect_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)

        body.addWidget(h_line())

        adb_label = QLabel("ADB EXECUTABLE")
        adb_label.setObjectName("eyebrow")
        adb_label.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(adb_label)

        adb_row = QHBoxLayout()
        adb_row.setSpacing(7)
        self.adb_edit = QLineEdit()
        self.adb_edit.setPlaceholderText(
            "Leave empty to auto-detect adb.exe (PATH / Android SDK / GameLoop)"
        )
        self.adb_edit.setText(str(self.state.get("adb_path", "") or ""))
        self.adb_edit.setFixedHeight(40)
        self.adb_edit.returnPressed.connect(self._save_adb)
        adb_row.addWidget(self.adb_edit, 1)

        browse = QPushButton("Browse")
        browse.setObjectName("ghost")
        browse.setCursor(Qt.PointingHandCursor)
        browse.setFixedHeight(40)
        browse.clicked.connect(self._browse_adb)
        adb_row.addWidget(browse)

        detect = QPushButton("Auto-detect")
        detect.setObjectName("ghost")
        detect.setCursor(Qt.PointingHandCursor)
        detect.setFixedHeight(40)
        detect.clicked.connect(self._detect_adb)
        adb_row.addWidget(detect)

        save = QPushButton("Save")
        save.setObjectName("ghost")
        save.setCursor(Qt.PointingHandCursor)
        save.setFixedHeight(40)
        save.clicked.connect(self._save_adb)
        adb_row.addWidget(save)
        body.addLayout(adb_row)

        helper = QLabel(
            "The tool uses the platform-tools adb.exe directly. No wrapper, no "
            "root, and no hardcoded device serial. If another Android tool has "
            "grabbed the adb server, reconnect once and the editor will recover."
        )
        helper.setObjectName("faint")
        helper.setFont(font_for(8.4, 500))
        helper.setWordWrap(True)
        body.addWidget(helper)

        body.addWidget(h_line())
        package = QLabel("PACKAGE  %s" % PACKAGE)
        package.setObjectName("faint")
        package.setFont(font_for(8.2, 600, mono=True))
        body.addWidget(package)
        remote = QLabel("SAVE     %s" % ACTIVE_SAV_REMOTE)
        remote.setObjectName("faint")
        remote.setFont(font_for(8.2, 500, mono=True))
        remote.setWordWrap(True)
        remote.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(remote)
        return panel

    def _build_appearance(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        eyebrow = QLabel("APPEARANCE")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)

        note = QLabel(
            "Amber on graphite is the default look. The segmented control "
            "previews the highlight used across every page; switching it "
            "updates the whole workspace instantly."
        )
        note.setObjectName("sub")
        note.setWordWrap(True)
        body.addWidget(note)

        self.accent_control = SegmentedControl(
            [label for _name, label, _color, _color2 in ACCENTS]
        )
        self.accent_control.setMinimumHeight(48)
        body.addWidget(self.accent_control)

        helper = QLabel(
            "Tip: click a segment or use the arrow keys while the control is "
            "focused. The selection is saved immediately."
        )
        helper.setObjectName("faint")
        helper.setFont(font_for(8.4, 500))
        helper.setWordWrap(True)
        body.addWidget(helper)

        self.auto_check = QCheckBox(
            "Connect automatically when the editor opens"
        )
        self.auto_check.setChecked(bool(self.state.get("auto_connect", True)))
        self.auto_check.toggled.connect(self._toggle_auto_connect)
        body.addWidget(self.auto_check)
        return panel

    def _build_safety(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("SAFETY MODEL")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)

        items = (
            ("Verified backup before every write",
             "The live save is pulled, backed up under the backup folder, and "
             "read back from disk before Active.sav is modified."),
            ("Byte-for-byte write verification",
             "After pushing, the tool pulls Active.sav again and compares every "
             "byte. A mismatch triggers an automatic rollback."),
            ("Only six documented values are touched",
             "LobbyRenderQuality, LobbyRenderStyle, LobbyFPS, BattleRenderQuality, "
             "BattleRenderStyle and BattleFPS. Everything else is preserved."),
            ("No root and no anti-cheat changes",
             "Access is through normal ADB. The editor does not bypass device "
             "protections, inject code, or modify anti-cheat."),
            ("Older backups are never deleted automatically",
             "Every apply and restore leaves another timestamped snapshot in the "
             "backup folder."),
        )
        for title, text in items:
            row = QHBoxLayout()
            row.setSpacing(9)
            dot = QLabel("●")
            dot.setStyleSheet("color:#34D399; font-size:9px;")
            dot.setAlignment(Qt.AlignTop)
            row.addWidget(dot)
            col = QVBoxLayout()
            col.setSpacing(1)
            heading = QLabel(title)
            heading.setFont(font_for(9.4, 700))
            detail = QLabel(text)
            detail.setObjectName("sub")
            detail.setFont(font_for(8.6, 500))
            detail.setWordWrap(True)
            col.addWidget(heading)
            col.addWidget(detail)
            row.addLayout(col, 1)
            body.addLayout(row)

        warning = QLabel(
            "Android 11+ may protect app-specific folders on some physical "
            "devices. If ADB reports permission denied, the tool will stop "
            "safely rather than use root or an unsafe workaround."
        )
        warning.setObjectName("faint")
        warning.setFont(font_for(8.4, 500))
        warning.setWordWrap(True)
        body.addWidget(h_line())
        body.addWidget(warning)
        return panel

    def _build_about(self) -> QWidget:
        panel = Panel(row=True)
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(BrandMark(40))
        col = QVBoxLayout()
        col.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setFont(font_for(10.4, 800, spacing=0.3))
        subtitle = QLabel("PUBG Mobile Graphics Editor")
        subtitle.setObjectName("sub")
        subtitle.setFont(font_for(8.8, 500))
        col.addWidget(title)
        col.addWidget(subtitle)
        row.addLayout(col, 1)

        right = QVBoxLayout()
        right.setSpacing(1)
        version = QLabel("v%s" % VERSION)
        version.setObjectName("faint")
        version.setFont(font_for(8.2, 600, mono=True))
        version.setAlignment(Qt.AlignRight)
        author = QLabel("by %s" % AUTHOR)
        author.setObjectName("faint")
        author.setFont(font_for(8.4, 600))
        author.setAlignment(Qt.AlignRight)
        right.addWidget(version)
        right.addWidget(author)
        row.addLayout(right)
        body.addLayout(row)

        note = QLabel(
            "UE4 GVAS · SettingConfig_C · direct Active.sav editing. Backups: %s"
            % backups.backup_dir()
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500, mono=True))
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(note)
        return panel

    # ------------------------------------------------------------------ connection
    def on_shown(self):
        self._refresh_connection()
        self._refresh_swatches()

    def on_connection_changed(self, connected, info=None):
        self._refresh_connection(connected, info)

    def _refresh_connection(self, connected=None, info=None):
        if connected is None:
            connected = self.session.connected
            info = self.session.info
        if connected and info is not None:
            self.conn_pill.set_pill("Connected")
            self.conn_details.setText(
                "%s\n%s · Android %s" % (
                    info.display_name, info.serial, info.android or "unknown",
                )
            )
            self.connect_btn.setText("Reconnect")
            self.disconnect_btn.setEnabled(True)
        else:
            self.conn_pill.set_pill("Not connected")
            self.conn_details.setText(
                "No Android device connected. Enable Developer options → USB "
                "debugging, connect the USB cable, then accept the authorization "
                "prompt on the phone."
            )
            self.connect_btn.setText("Connect device")
            self.disconnect_btn.setEnabled(False)

    def _connect_clicked(self):
        if self.win.is_busy:
            self.win.toast("Wait for the current operation to finish", "warn")
            return
        self.win.connect_device()

    def _disconnect_clicked(self):
        if self.win.is_busy:
            self.win.toast("Wait for the current operation to finish", "warn")
            return
        self.session.disconnect()
        self.win.update_connection(False, None)
        self.win.toast("Device disconnected")
        self._refresh_connection()

    # ------------------------------------------------------------------ adb path
    def _browse_adb(self):
        start = self.adb_edit.text().strip() or os.environ.get("LOCALAPPDATA", "")
        path, _ = QFileDialog.getOpenFileName(
            self, "Select adb.exe", start, "adb.exe (adb.exe);;Executable (*.exe)"
        )
        if path:
            self.adb_edit.setText(path)
            self._save_adb()

    def _detect_adb(self):
        try:
            path = adb.locate_adb("")
        except AdbError as exc:
            QMessageBox.warning(self, "ADB not found", str(exc))
            return
        self.adb_edit.setText(path)
        self._save_adb()

    def _save_adb(self):
        path = self.adb_edit.text().strip()
        if path:
            try:
                path = adb.locate_adb(path)
            except AdbError as exc:
                QMessageBox.warning(self, "ADB path is not working", str(exc))
                return
        self.state.set("adb_path", path)
        self.state.save_settings()
        self.session.adb_path_override = path
        self.session.disconnect()
        self.session.adb_path = ""
        self.session.adb_version = ""
        self.win.update_connection(False, None)
        self._refresh_connection()
        self.win.toast(
            "ADB path saved. Press Connect device to reconnect.",
        )

    # ------------------------------------------------------------------ appearance
    def _set_accent(self, name: str):
        self.state.set("accent", name)
        self.state.save_settings()
        self.win.apply_accent(name)
        self._refresh_swatches()
        self.win.toast("%s accent applied" % name.title())

    def _refresh_swatches(self):
        selected = str(self.state.get("accent", "amber"))
        index = next(
            (i for i, item in enumerate(ACCENTS) if item[0] == selected), 0
        )
        control = getattr(self, "accent_control", None)
        if control is not None:
            control.setCurrentIndex(index, animate=False)

    def _accent_index_changed(self, index: int):
        if 0 <= index < len(ACCENTS):
            name = ACCENTS[index][0]
            if name != str(self.state.get("accent", "")):
                self._set_accent(name)

    def _toggle_auto_connect(self, checked: bool):
        self.state.set("auto_connect", bool(checked))
        self.state.save_settings()
