"""Dashboard — live status, quick actions and community links."""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices, QLinearGradient, QMovie, QPainter, QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)

from ... import AUTHOR, VERSION
from ...core import gameloop
from ...core.utils import resource_path
from ...engine import backups, tvm
from .. import icons, theme
from ..widgets import (
    InfoTile, Panel, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root

DISCORD_URL = "https://discord.gg/5W94sffEj"
YOUTUBE_URL = "https://www.youtube.com/@TDMxRUSH"
TIKTOK_URL = "https://www.tiktok.com/@7vxfps"


class SocialIcon(QWidget):
    """Animated brand GIF with a vector fallback if the asset is missing."""

    _GIFS = {
        "discord": "icons8-discord.gif",
        "youtube": "icons8-youtube.gif",
        "tiktok": "icons8-tiktok.gif",
    }

    def __init__(self, brand: str, size: int = 48, parent=None):
        super().__init__(parent)
        self.brand = brand.lower()
        self.setFixedSize(size, size)
        self._movie = None
        self._label = None

        filename = self._GIFS.get(self.brand)
        if filename:
            path = resource_path(os.path.join("assets", "social", filename))
            if os.path.exists(path):
                movie = QMovie(path)
                if movie.isValid():
                    movie.setScaledSize(QSize(size, size))
                    label = QLabel(self)
                    label.setGeometry(0, 0, size, size)
                    label.setAlignment(Qt.AlignCenter)
                    label.setStyleSheet("background: transparent;")
                    label.setMovie(movie)
                    movie.start()
                    self._movie = movie
                    self._label = label

    def paintEvent(self, event):
        if self._movie is not None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        rect = QRectF(1, 1, w - 2, h - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)

        if self.brand == "discord":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#5865F2"))
            grad.setColorAt(1.0, QColor("#404EED"))
        elif self.brand == "youtube":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#FF4D67"))
            grad.setColorAt(1.0, QColor("#FF0033"))
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#20202A"))
            grad.setColorAt(1.0, QColor("#07070B"))
        p.fillPath(path, grad)
        p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        p.drawPath(path)

        if self.brand == "discord":
            # Simplified controller face: side wings, rounded face, two eyes.
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(w * 0.11, h * 0.37, w * 0.15, h * 0.28), 4, 4)
            p.drawRoundedRect(QRectF(w * 0.74, h * 0.37, w * 0.15, h * 0.28), 4, 4)
            p.drawRoundedRect(QRectF(w * 0.20, h * 0.28, w * 0.60, h * 0.44), 9, 9)
            p.setBrush(QColor("#5865F2"))
            p.drawEllipse(QRectF(w * 0.345, h * 0.44, w * 0.10, h * 0.12))
            p.drawEllipse(QRectF(w * 0.555, h * 0.44, w * 0.10, h * 0.12))
        elif self.brand == "youtube":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            play = QPainterPath()
            play.moveTo(QPointF(w * 0.40, h * 0.32))
            play.lineTo(QPointF(w * 0.40, h * 0.68))
            play.lineTo(QPointF(w * 0.72, h * 0.50))
            play.closeSubpath()
            p.fillPath(play, QColor("#FFFFFF"))
        else:
            # Musical note with cyan / pink edge accents.
            for offset, color, width in (
                (-1.3, "#25F4EE", 3.6),
                (1.3, "#FE2C55", 3.6),
                (0.0, "#FFFFFF", 3.0),
            ):
                pen = QPen(QColor(color), width)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawLine(
                    QPointF(w * 0.58 + offset, h * 0.22),
                    QPointF(w * 0.58 + offset, h * 0.65),
                )
                flag = QPainterPath()
                flag.moveTo(QPointF(w * 0.58 + offset, h * 0.22))
                flag.cubicTo(
                    QPointF(w * 0.68 + offset, h * 0.22),
                    QPointF(w * 0.76 + offset, h * 0.28),
                    QPointF(w * 0.76 + offset, h * 0.38),
                )
                p.drawPath(flag)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QRectF(w * 0.36, h * 0.61, w * 0.21, h * 0.17))
        p.end()


class SocialCard(Panel):
    """A community card with a real external-link button."""

    def __init__(self, page, brand: str, title: str, handle: str,
                 display_url: str, url: str, parent=None):
        super().__init__(parent)
        self.page = page
        self.url = url
        self.body().setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(SocialIcon(brand, 46))
        col = QVBoxLayout()
        col.setSpacing(0)
        title_label = QLabel(title)
        title_label.setFont(font_for(11.0, 600, heading=True))
        handle_label = QLabel(handle)
        handle_label.setObjectName("faint")
        handle_label.setFont(font_for(8.4, 600))
        col.addWidget(title_label)
        col.addWidget(handle_label)
        head.addLayout(col, 1)
        self.body().addLayout(head)

        link = QLabel(display_url)
        link.setObjectName("faint")
        link.setFont(font_for(8.0, 500, mono=True))
        link.setWordWrap(True)
        link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body().addWidget(link)

        self.open_btn = QPushButton("Open link")
        self.open_btn.setObjectName("ghost")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.setMinimumHeight(34)
        self.open_btn.setFont(font_for(9.2, 600))
        icons.set_button_icon(self.open_btn, "external", theme.current()["muted"], 15)
        self.open_btn.clicked.connect(self._open)
        self.body().addWidget(self.open_btn)

    def _open(self):
        if not QDesktopServices.openUrl(QUrl(self.url)):
            QMessageBox.warning(
                self,
                "Could not open link",
                "Open this link in your browser:\n\n%s" % self.url,
            )
            return
        self.page.win.toast("Opening %s" % self.url)


class DashboardPage(BasePage):
    nav_id = "dashboard"
    title = "Overview"
    subtitle = "Live status, quick actions and the 7vx community"

    def __init__(self, win):
        super().__init__(win)
        self._build_ui()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "OVERVIEW",
            "Everything in one place: device status, graphics, GameLoop, "
            "joystick, backups and safe cleanup.",
        ))
        lay.addWidget(self._build_hero())
        lay.addLayout(self._build_tiles())
        lay.addWidget(self._build_quick_actions())
        lay.addWidget(self._build_social())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        eyebrow = QLabel("COMMAND CENTER")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        left.addWidget(eyebrow)

        title = QLabel("Your PUBG Mobile control room.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 600, heading=True))
        title.setWordWrap(True)
        left.addWidget(title)

        copy = QLabel(
            "Read the real Active.sav, tune Lobby and Battle graphics, edit "
            "GameLoop WASD speeds, launch the Android VM and keep verified "
            "backups — without root or fake results.\n\n"
            "Use the quick actions below or the sidebar to move between tools."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.2, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)

        version = QLabel("v%s · by %s" % (VERSION, AUTHOR))
        version.setObjectName("faint")
        version.setFont(font_for(8.2, 600, mono=True))
        left.addWidget(version)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(7)
        right.addStretch(1)

        anti_label = QLabel("SESSION SWITCH")
        anti_label.setObjectName("eyebrow")
        anti_label.setFont(font_for(7.6, 800, spacing=1.4))
        anti_label.setAlignment(Qt.AlignCenter)
        right.addWidget(anti_label)

        self.anti_btn = QPushButton("Anti crash   Off")
        self.anti_btn.setObjectName("ghost")
        self.anti_btn.setCheckable(True)
        self.anti_btn.setCursor(Qt.PointingHandCursor)
        self.anti_btn.setMinimumSize(248, 48)
        self.anti_btn.setFont(font_for(10.0, 600))
        self.anti_btn.toggled.connect(self._anti_toggled)
        right.addWidget(self.anti_btn)

        self.anti_note = QLabel("OFF")
        self.anti_note.setObjectName("faint")
        self.anti_note.setFont(font_for(8.0, 600))
        self.anti_note.setAlignment(Qt.AlignCenter)
        right.addWidget(self.anti_note)

        self.kill_btn = QPushButton("Kill GameLoop")
        self.kill_btn.setObjectName("danger")
        self.kill_btn.setCursor(Qt.PointingHandCursor)
        self.kill_btn.setMinimumSize(248, 44)
        self.kill_btn.setFont(font_for(9.6, 600))
        self.kill_btn.setToolTip(
            "One click: stop GameLoop processes and QMEmulatorService. "
            "Windows may ask for administrator permission for the service."
        )
        icons.set_button_icon(self.kill_btn, "power", theme.current()["danger"],
                              16, disabled_color=theme.current()["faint"])
        self.kill_btn.clicked.connect(self._kill_gameloop)
        right.addWidget(self.kill_btn)

        self.refresh_btn = QPushButton("Refresh status")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(36)
        self.refresh_btn.setFont(font_for(9.2, 600))
        icons.set_button_icon(self.refresh_btn, "refresh", theme.current()["muted"], 15)
        self.refresh_btn.clicked.connect(self._refresh)
        right.addWidget(self.refresh_btn)
        right.addStretch(1)
        row.addLayout(right)

        panel.body().addLayout(row)
        return panel

    def _build_tiles(self) -> QHBoxLayout:
        tiles = QHBoxLayout()
        tiles.setSpacing(9)
        self.tile_device = InfoTile("DEVICE", accent="#38BDF8")
        self.tile_gameloop = InfoTile("GAMELOOP", accent="#FFC61A")
        self.tile_backups = InfoTile("SAVE BACKUPS", accent="#3FD68A")
        self.tile_joystick = InfoTile("JOYSTICK", accent="#F472B6")
        for tile in (
            self.tile_device, self.tile_gameloop,
            self.tile_backups, self.tile_joystick,
        ):
            tiles.addWidget(tile, 1)
        return tiles

    def _build_quick_actions(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("QUICK ACTIONS")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        hint = QLabel("Every action opens a real tool")
        hint.setObjectName("faint")
        hint.setFont(font_for(8.0, 500))
        head.addWidget(hint)
        body.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        actions = (
            ("Graphics Editor", "editor"),
            ("Joystick Speed", "joystick"),
            ("GameLoop Res", "resolution"),
            ("Performance", "optimize"),
            ("Safe Tweaks", "safe_tweaks"),
            ("ADB Boost", "adb_boost"),
        )
        for text, nav_id in actions:
            button = QPushButton(text)
            button.setObjectName("ghost")
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(40)
            button.setFont(font_for(9.2, 600))
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            icons.set_button_icon(button, nav_id, theme.current()["accent"], 16)
            button.clicked.connect(
                lambda _checked=False, name=nav_id: self.win._select(name)
            )
            row.addWidget(button, 1)
        body.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        for text, nav_id in (
            ("Display Resolution", "display_resolution"),
            ("Launcher", "launcher"),
            ("RAM Cleaner", "ram_cleaner"),
            ("Storage Clean", "clean"),
            ("Snapshots", "backups"),
            ("Settings", "settings"),
        ):
            button = QPushButton(text)
            button.setObjectName("ghost")
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(40)
            button.setFont(font_for(9.2, 600))
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            icons.set_button_icon(button, nav_id, theme.current()["accent"], 16)
            button.clicked.connect(
                lambda _checked=False, name=nav_id: self.win._select(name)
            )
            row2.addWidget(button, 1)
        body.addLayout(row2)
        return panel

    def _build_social(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("7VX COMMUNITY")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        hint = QLabel("Follow 7Vx MOEZ")
        hint.setObjectName("faint")
        hint.setFont(font_for(8.0, 500))
        head.addWidget(hint)
        body.addLayout(head)
        body.addWidget(h_line())

        row = QHBoxLayout()
        row.setSpacing(9)
        row.addWidget(SocialCard(
            self, "discord", "Discord", "Join the community",
            "discord.gg/5W94sffEj", DISCORD_URL,
        ), 1)
        row.addWidget(SocialCard(
            self, "youtube", "YouTube", "@TDMxRUSH",
            "youtube.com/@TDMxRUSH", YOUTUBE_URL,
        ), 1)
        row.addWidget(SocialCard(
            self, "tiktok", "TikTok", "@7vxfps",
            "tiktok.com/@7vxfps", TIKTOK_URL,
        ), 1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh()

    def on_connection_changed(self, connected, info=None):
        if self.isVisible():
            self._refresh(connected, info)

    def _refresh(self, connected=None, info=None):
        if connected is None:
            connected = self.session.connected
            info = self.session.info

        if connected and info is not None:
            self.tile_device.set_value(
                "Connected",
                "%s · %s" % (info.display_name, info.serial),
                "ok",
            )
        else:
            self.tile_device.set_value(
                "Not connected", "Use Connect or open the Graphics Editor", "muted",
            )

        try:
            running = gameloop.is_running()
        except Exception:
            running = False
        try:
            active = running or gameloop.has_game_loop_processes()
        except Exception:
            active = running
        try:
            self.kill_btn.setEnabled(bool(active))
        except Exception:
            pass
        if running:
            self.tile_gameloop.set_value(
                "Running", "Android VM -vm 100", "ok",
            )
        elif active:
            self.tile_gameloop.set_value(
                "Helpers running", "Use Kill GameLoop to stop all services",
                "warn",
            )
        else:
            self.tile_gameloop.set_value(
                "Stopped", "Ready to launch from the launcher page", "muted",
            )

        try:
            count = backups.count()
        except Exception:
            count = 0
        self.tile_backups.set_value(
            "%d backup%s" % (count, "" if count == 1 else "s"),
            "Timestamped Active.sav snapshots",
            "ok" if count else "muted",
        )

        try:
            data = tvm.read(tvm.default_path())
            entries = tvm.parse(data)
            speeds = ", ".join(str(entry.speed) for entry in entries)
            self.tile_joystick.set_value(
                "Loaded", "%d WASD speeds · %s" % (len(entries), speeds), "ok",
            )
        except Exception:
            self.tile_joystick.set_value(
                "Not loaded", "TVM_100.xml is missing or unreadable", "muted",
            )

    def _anti_toggled(self, checked: bool):
        self.anti_btn.setText("Anti crash   On" if checked else "Anti crash   Off")
        self.anti_note.setText("ON" if checked else "OFF")

    # ------------------------------------------------------------------ GameLoop killer
    def _kill_gameloop(self):
        if self.win.is_busy:
            self.win.toast("Wait for the current operation to finish", "warn")
            return
        self.kill_btn.setEnabled(False)
        self.kill_btn.setText("Killing GameLoop...")
        worker = self.win.start_task(
            lambda step: gameloop.kill_all(step),
            self._on_kill_step,
            self._on_kill_done,
        )
        if worker is None:
            self.kill_btn.setText("Kill GameLoop")
            self._refresh()

    def _on_kill_step(self, text: str):
        self.kill_btn.setText(text[:33])

    def _on_kill_done(self, status, result):
        self.kill_btn.setText("Kill GameLoop")
        if status != "ok":
            self.kill_btn.setEnabled(True)
            self.win.toast(str(result), "error")
            QMessageBox.warning(self, "GameLoop cleanup", str(result))
            self._refresh()
            return
        message = getattr(result, "message", "GameLoop cleanup finished.")
        self.win.toast(message, "ok" if not result.remaining else "warn")
        if result.remaining:
            QMessageBox.warning(
                self, "GameLoop still running",
                message + "\n\nTry closing GameLoop manually, or run 7vxOptimizer "
                "BOOSTER as administrator.",
            )
        self._refresh()

