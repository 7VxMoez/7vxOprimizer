"""Main window: sidebar, top bar, page stack, task runner and toasts."""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

from PySide6.QtCore import (
    QEasingCurve, QEvent, QParallelAnimationGroup, QPoint, QPropertyAnimation,
    QSize, QThread, QTimer, Qt, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QFrame, QGraphicsOpacityEffect,
    QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QPushButton,
    QScrollArea, QScrollBar, QSizePolicy, QStackedWidget, QSystemTrayIcon,
    QVBoxLayout, QWidget,
)

from .. import VERSION
from ..core.adb import DeviceSession
from ..engine import hotkeys as hotkeys_engine
from ..engine.editor import ActiveEditor
from ..engine.state import AppState
from . import theme
from . import icons
from .widgets import (
    AuroraBackground, BrandMark, ElidedLabel, NavButton, NavList, Panel, Pill,
    Toast, ToolButton, WindowButton, font_for, h_line, reduced_motion,
)
from .pages import adb_boost as adb_boost_page
from .pages import backups as backups_page
from .pages import crosshair as crosshair_page
from .pages import dashboard as dashboard_page
from .pages import deep_clean as deep_clean_page
from .pages import display_resolution as display_resolution_page
from .pages import display_studio as display_studio_page
from .pages import editor as editor_page
from .pages import gameloop_settings as gameloop_settings_page
from .pages import joystick as joystick_page
from .pages import jump_prone as jump_prone_page
from .pages import launcher as launcher_page
from .pages import macro as macro_page
from .pages import mouse_dpi as mouse_dpi_page
from .pages import optimize as optimize_page
from .pages import ram_cleaner as ram_cleaner_page
from .pages import recorder as recorder_page
from .pages import resolution as resolution_page
from .pages import safe_tweaks as safe_tweaks_page
from .pages import settings as settings_page

NAV_GROUPS = [
    ("Gameplay", (
        ("dashboard", "Overview"),
        ("editor", "Graphics Editor"),
        ("joystick", "Joystick Speed"),
        ("resolution", "GameLoop Resolution"),
        ("display_resolution", "Display Resolution"),
        ("gameloop_settings", "GameLoop Settings"),
    )),
    ("Tuning", (
        ("mouse_dpi", "Mouse Studio"),
        ("display_studio", "FPS Overlay & Visuals"),
        ("crosshair", "Crosshair"),
        ("recorder", "Screen Recorder"),
        ("jump_prone", "Jump & Prone"),
        ("macro", "Macro & Recoil"),
        ("ram_cleaner", "RAM Cleaner"),
        ("optimize", "Performance & Boost"),
        ("safe_tweaks", "Safe Tweaks"),
        ("adb_boost", "ADB Boost"),
    )),
    ("System", (
        ("launcher", "Launcher"),
        ("clean", "Storage Clean"),
        ("backups", "Snapshots & Recovery"),
        ("settings", "Settings"),
    )),
]

NAV = [(nav_id, label) for _group, items in NAV_GROUPS for nav_id, label in items]

HOTKEY_SETTINGS = 0x7A01
HOTKEY_MONITOR = 0x7A02
HOTKEY_FILTER = 0x7A03
WM_HOTKEY = 0x0312
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_TAB = 0x09
VK_F5 = 0x74
VK_F10 = 0x79

# User-chosen shortcuts (Screen Recorder, Crosshair, FPS benchmark).
ACTION_HOTKEY_BASE = 0x7A20
ACTION_HOTKEYS = (
    "record", "replay_save", "replay_toggle", "screenshot", "crosshair",
    "benchmark",
)
ACTION_LABELS = {
    "record": "Start / stop recording",
    "replay_save": "Save instant replay",
    "replay_toggle": "Instant replay on / off",
    "screenshot": "Screenshot",
    "crosshair": "Crosshair on / off",
    "benchmark": "60-second benchmark",
}

PAGES = {
    "dashboard": dashboard_page.DashboardPage,
    "editor": editor_page.GraphicsEditorPage,
    "joystick": joystick_page.JoystickSpeedPage,
    "resolution": resolution_page.ResolutionPage,
    "display_resolution": display_resolution_page.DisplayResolutionPage,
    "gameloop_settings": gameloop_settings_page.GameLoopSettingsPage,
    "mouse_dpi": mouse_dpi_page.MouseDpiPage,
    "display_studio": display_studio_page.DisplayStudioPage,
    "crosshair": crosshair_page.CrosshairPage,
    "recorder": recorder_page.RecorderPage,
    "jump_prone": jump_prone_page.JumpPronePage,
    "macro": macro_page.MacroPage,
    "ram_cleaner": ram_cleaner_page.RamCleanerPage,
    "optimize": optimize_page.OptimizePage,
    "safe_tweaks": safe_tweaks_page.SafeTweaksPage,
    "adb_boost": adb_boost_page.AdbBoostPage,
    "launcher": launcher_page.GameLoopLauncherPage,
    "clean": deep_clean_page.DeepCleanPage,
    "backups": backups_page.BackupsPage,
    "settings": settings_page.SettingsPage,
}


def resource_path(rel: str) -> str:
    base = getattr(
        sys, "_MEIPASS",
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    )
    return os.path.join(base, rel)


def make_app_icon() -> QIcon:
    path = resource_path(os.path.join("assets", "app.ico"))
    if os.path.exists(path):
        return QIcon(path)
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    shape = QPainterPath()
    shape.addRoundedRect(4, 4, 120, 120, 28, 28)
    grad = QLinearGradient(4, 4, 124, 124)
    grad.setColorAt(0.0, QColor("#FFE08A"))
    grad.setColorAt(0.45, QColor("#FFC61A"))
    grad.setColorAt(1.0, QColor("#F59E0B"))
    p.fillPath(shape, grad)
    p.setPen(QPen(QColor(255, 255, 255, 80), 2))
    p.drawPath(shape)
    bolt = QPainterPath()
    bolt.moveTo(76, 18)
    bolt.lineTo(34, 66)
    bolt.lineTo(62, 66)
    bolt.lineTo(52, 110)
    bolt.lineTo(96, 54)
    bolt.lineTo(66, 54)
    bolt.closeSubpath()
    p.fillPath(bolt, QColor("#071018"))
    p.end()
    return QIcon(pm)


class TaskWorker(QThread):
    """Runs one ADB/save operation off the UI thread."""

    step = Signal(str)
    done = Signal(str, object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn(self.step.emit)
        except Exception as exc:  # shown by the owning page
            self.done.emit("error", exc)
        else:
            self.done.emit("ok", result)


class MainWindow(QMainWindow):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.session = DeviceSession(
            adb_path_override=str(state.get("adb_path", "") or "")
        )
        self.editor = ActiveEditor(self.session, state)
        self.pages: dict[str, QWidget] = {}
        self._page_classes = dict(PAGES)
        self.task: TaskWorker | None = None
        self._toast_anim = None
        self._toasts: list[Toast] = []
        self._page_anim = None
        self._page_effect = None
        self._page_anim_token = 0
        self._tray: QSystemTrayIcon | None = None
        self._quitting = False
        self._tray_hint_shown = False
        self._hotkeys: dict[int, bool] = {}
        self._hotkey_errors: list[str] = []
        self._action_hotkeys: dict[str, tuple[str, bool]] = {}
        self._history: list[str] = []
        self._current_nav = ""
        self._reduced_motion = reduced_motion()

        self.setWindowTitle(
            "7vxOptimizer \u2014 GameLoop, Windows, Mouse & Overlay Optimizer \u00b7 by 7Vx MOEZ"
        )
        self.setWindowIcon(make_app_icon())
        self.resize(1330, 880)
        self.setMinimumSize(1120, 730)
        # The native title bar (minimize / maximize / close) is replaced by the
        # in-app controls in the sidebar, so the window is frameless.
        self.setWindowFlag(Qt.FramelessWindowHint, True)

        root = AuroraBackground()
        self._root_bg = root
        root_lay = QVBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        self.topbar = self._build_toolbar()
        root_lay.addWidget(self.topbar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = self._build_sidebar()
        body.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(4, 4, 4, 0)
        right.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        right.addWidget(self.stack, 1)
        body.addLayout(right, 1)
        root_lay.addLayout(body, 1)
        self.setCentralWidget(root)

        # Lazy page construction keeps startup fast and lowers idle RAM/CPU:
        # only the dashboard exists until the user opens another page.
        self._create_page("dashboard")
        self._setup_tray()
        self._register_hotkeys()
        QTimer.singleShot(400, self._register_action_hotkeys)

        self.apply_accent(str(state.get("accent", "amber") or "amber"))
        self._select("dashboard")
        self._install_window_chrome()
        self._sync_window_buttons()

    # ------------------------------------------------------------------ pages / tray
    def _create_page(self, nav_id: str) -> QWidget | None:
        page = self.pages.get(nav_id)
        if page is not None:
            return page
        page_cls = self._page_classes.get(nav_id)
        if page_cls is None:
            return None
        page = page_cls(self)
        self.pages[nav_id] = page
        self.stack.addWidget(page)
        try:
            page.on_connection_changed(self.session.connected, self.session.info)
        except Exception:
            pass
        return page

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(make_app_icon(), self)
        tray.setToolTip("7vxOptimizer - click to open")
        menu = QMenu()
        open_action = QAction("Open 7vxOptimizer", self)
        open_action.triggered.connect(self._show_from_tray)
        ram_action = QAction("Free Up RAM", self)
        ram_action.triggered.connect(self._open_ram_cleaner)
        quit_action = QAction("Quit 7vxOptimizer", self)
        quit_action.triggered.connect(self._quit_app)
        menu.addAction(open_action)
        menu.addAction(ram_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        tray.show()
        self._tray = tray
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._show_from_tray()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_ram_cleaner(self) -> None:
        self._show_from_tray()
        self._select("ram_cleaner")

    # --------------------------------------------------------- overlay hotkeys
    def _register_hotkeys(self) -> None:
        """Register system-wide overlay shortcuts without a keyboard hook."""
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            user32.RegisterHotKey.argtypes = [
                wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT,
            ]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL
            handle = wintypes.HWND(int(self.winId()))
            definitions = (
                (HOTKEY_SETTINGS, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT,
                 VK_TAB, "Ctrl+Shift+Tab settings"),
                (HOTKEY_MONITOR, MOD_CONTROL | MOD_NOREPEAT,
                 VK_F10, "Ctrl+F10 monitor"),
                (HOTKEY_FILTER, MOD_CONTROL | MOD_NOREPEAT,
                 VK_F5, "Ctrl+F5 visual filter"),
            )
            for hotkey_id, modifiers, virtual_key, label in definitions:
                ok = bool(
                    user32.RegisterHotKey(
                        handle, hotkey_id, modifiers, virtual_key
                    )
                )
                self._hotkeys[hotkey_id] = ok
                if not ok:
                    self._hotkey_errors.append(label)
        except Exception as exc:
            self._hotkey_errors.append(str(exc))

    def _unregister_hotkeys(self) -> None:
        if os.name != "nt" or not self._hotkeys:
            return
        try:
            user32 = ctypes.windll.user32
            handle = wintypes.HWND(int(self.winId()))
            for hotkey_id, registered in self._hotkeys.items():
                if registered:
                    user32.UnregisterHotKey(handle, hotkey_id)
        except Exception:
            pass
        self._hotkeys.clear()

    # ------------------------------------------------- user-chosen hotkeys
    def _register_action_hotkeys(self) -> None:
        """Register the recorder / crosshair / benchmark shortcuts and start
        anything the user asked to run when the app opens."""
        try:
            from ..engine import crosshair as ch_engine
            from ..engine import performance_monitor as pm_engine
            from ..engine import screen_recorder as sr_engine
            rec = sr_engine.load_config()
            cross = ch_engine.load_config()
            monitor = pm_engine.load_config()
            wanted = {
                "record": rec.hotkey_record,
                "replay_save": rec.hotkey_replay_save,
                "replay_toggle": rec.hotkey_replay_toggle,
                "screenshot": rec.hotkey_screenshot,
                "crosshair": cross.hotkey,
                "benchmark": monitor.benchmark_hotkey,
            }
        except Exception as exc:
            self._hotkey_errors.append(str(exc))
            return
        for action, text in wanted.items():
            self.set_action_hotkey(action, text)
        try:
            if cross.enabled:
                page = self._create_page("crosshair")
                if page is not None:
                    page.start_from_saved()
            if rec.replay_on_start:
                page = self._create_page("recorder")
                if page is not None:
                    page.autostart_replay()
        except Exception as exc:
            self._hotkey_errors.append(str(exc))

    def set_action_hotkey(self, action: str, text: str) -> tuple[bool, str]:
        """(Re)register one user shortcut. Returns (ok, message)."""
        if action not in ACTION_HOTKEYS:
            return False, "Unknown action"
        hotkey_id = ACTION_HOTKEY_BASE + ACTION_HOTKEYS.index(action)
        if os.name != "nt":
            return False, "Windows only"
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT,
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        handle = wintypes.HWND(int(self.winId()))
        if self._action_hotkeys.get(action, ("", False))[1]:
            user32.UnregisterHotKey(handle, hotkey_id)
        self._action_hotkeys[action] = ("", False)
        text = str(text or "").strip()
        if not text:
            return True, "Off"
        try:
            modifiers, virtual_key = hotkeys_engine.parse(text)
            label = hotkeys_engine.normalize(text)
        except hotkeys_engine.HotkeyError as exc:
            return False, str(exc)
        for other, (other_text, other_ok) in self._action_hotkeys.items():
            if other != action and other_ok and other_text == label:
                return False, "%s is already used for %s" % (
                    label, ACTION_LABELS.get(other, other))
        ok = bool(user32.RegisterHotKey(
            handle, hotkey_id, modifiers | hotkeys_engine.MOD_NOREPEAT, virtual_key,
        ))
        self._action_hotkeys[action] = (label, ok)
        if not ok:
            return False, "%s is taken by another app (or Windows)" % label
        return True, label

    def action_hotkey(self, action: str) -> tuple[str, bool]:
        return self._action_hotkeys.get(action, ("", False))

    def _run_action(self, action: str) -> None:
        if action in ("record", "replay_save", "replay_toggle", "screenshot"):
            page = self._create_page("recorder")
            if page is not None:
                page.run_hotkey(action)
        elif action == "crosshair":
            page = self._create_page("crosshair")
            if page is not None:
                page.toggle_overlay()
        elif action == "benchmark":
            page = self._create_page("display_studio")
            if page is not None:
                page.toggle_benchmark()

    def hotkey_status(self) -> dict[str, bool]:
        return {
            "settings": bool(self._hotkeys.get(HOTKEY_SETTINGS)),
            "monitor": bool(self._hotkeys.get(HOTKEY_MONITOR)),
            "filter": bool(self._hotkeys.get(HOTKEY_FILTER)),
        }

    def hotkey_errors(self) -> list[str]:
        return list(self._hotkey_errors)

    def _run_hotkey(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_SETTINGS:
            self._show_from_tray()
            self._select("display_studio")
            return
        page = self._create_page("display_studio")
        if page is None:
            return
        if hotkey_id == HOTKEY_MONITOR:
            page.toggle_monitor()
            self.toast(
                "Performance monitor %s"
                % ("shown" if page.monitor_config.enabled else "hidden"),
                "ok",
            )
        elif hotkey_id == HOTKEY_FILTER:
            page.toggle_filter()
            self.toast(
                "Visual enhancement %s"
                % ("on" if page.visual_config.filter_enabled else "off"),
                "ok" if page.visual_config.filter_enabled else "muted",
            )

    def nativeEvent(self, eventType, message):
        try:
            name = (
                bytes(eventType) if not isinstance(eventType, str)
                else eventType.encode("ascii", "ignore")
            )
            if b"windows_generic_MSG" in name or b"windows_dispatcher_MSG" in name:
                address = int(message)
                msg = wintypes.MSG.from_address(address)
                if msg.message == WM_HOTKEY:
                    hotkey_id = int(msg.wParam)
                    if hotkey_id in self._hotkeys:
                        self._run_hotkey(hotkey_id)
                        return True, 0
                    index = hotkey_id - ACTION_HOTKEY_BASE
                    if 0 <= index < len(ACTION_HOTKEYS):
                        # Defer so the native message returns at once.
                        action = ACTION_HOTKEYS[index]
                        QTimer.singleShot(0, lambda a=action: self._run_action(a))
                        return True, 0
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    def restart_as_admin(self) -> None:
        """Relaunch elevated (UAC prompt), then quit this copy."""
        from ..core import elevation
        if elevation.is_admin():
            self.toast("Already running as administrator", "ok")
            return
        for page in self.pages.values():
            stop = getattr(page, "stop_inputs", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    pass
        # Free the global shortcuts first so the new copy can take them.
        self._unregister_hotkeys()
        for action in list(self._action_hotkeys):
            self.set_action_hotkey(action, "")
        if not elevation.relaunch_as_admin():
            self.toast("Administrator restart was cancelled", "muted")
            self._register_hotkeys()
            self._register_action_hotkeys()
            return
        self._quit_app()

    def _quit_app(self) -> None:
        if self.is_busy:
            QMessageBox.information(
                self, "Operation in progress",
                "An operation is still running. Wait for it to finish before "
                "quitting 7vxOptimizer.",
            )
            return
        self._quitting = True
        self._unregister_hotkeys()
        if self._tray is not None:
            self._tray.hide()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    # ------------------------------------------------------------------ sidebar
    def _build_sidebar(self) -> QWidget:
        side = Panel()
        side.set_sidebar(True)
        side.setFixedWidth(256)
        side.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        v = side.body()
        v.setContentsMargins(14, 22, 15, 14)
        v.setSpacing(2)

        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 2, 0)
        head.setSpacing(8)
        title = QLabel("Workspace")
        title.setFont(font_for(16.0, 600, heading=True))
        head.addWidget(title, 0, Qt.AlignVCenter)
        head.addStretch(1)
        count = QLabel("%d tools" % len(NAV))
        count.setObjectName("safeChip")
        count.setFont(font_for(7.6, 700))
        count.setToolTip("Tools in this workspace")
        head.addWidget(count, 0, Qt.AlignVCenter)
        v.addLayout(head)

        sub = QLabel("Windows \u00b7 GameLoop \u00b7 Overlay")
        sub.setObjectName("faint")
        sub.setFont(font_for(8.6, 400))
        sub.setContentsMargins(4, 0, 0, 0)
        v.addWidget(sub)
        v.addSpacing(8)

        # Scrollable grouped navigation keeps all 17 pages reachable on
        # shorter windows without shrinking the tap targets.
        self.nav_list = NavList()
        for group, items in NAV_GROUPS:
            self.nav_list.add_group(group)
            for nav_id, label in items:
                self.nav_list.add_item(nav_id, label)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for button in self.nav_list.buttons():
            self.nav_group.addButton(button)
            button.clicked.connect(
                lambda _checked=False, n=button.nav_id: self._select(n)
            )

        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        nav_scroll.setWidget(self.nav_list)
        nav_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
        )
        self.nav_scroll = nav_scroll
        v.addWidget(nav_scroll, 1)

        v.addSpacing(8)
        note = QFrame()
        note.setObjectName("noteBox")
        nl = QHBoxLayout(note)
        nl.setContentsMargins(11, 10, 11, 10)
        nl.setSpacing(10)
        shield = QLabel()
        shield.setPixmap(icons.pixmap("shield", 18, theme.current()["accent"]))
        shield.setFixedSize(20, 20)
        nl.addWidget(shield, 0, Qt.AlignTop)
        ncol = QVBoxLayout()
        ncol.setSpacing(2)
        nl_title = QLabel("Local & reversible")
        nl_title.setFont(font_for(9.4, 600))
        ncol.addWidget(nl_title)
        tip = QLabel(
            "No root, no anti-cheat bypass. Close hides 7vxOptimizer to the "
            "tray; hotkeys keep working."
        )
        tip.setObjectName("sub")
        tip.setFont(font_for(8.4, 400))
        tip.setWordWrap(True)
        ncol.addWidget(tip)
        nl.addLayout(ncol, 1)
        self._shield_icon = shield
        v.addWidget(note)
        v.addSpacing(10)

        about = QHBoxLayout()
        about.setContentsMargins(4, 0, 0, 0)
        about.setSpacing(10)
        about.addWidget(BrandMark(32), 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        name = QLabel("7vx OPTIMIZER")
        name.setFont(font_for(10.4, 700, heading=True))
        ver = QLabel("v%s \u00b7 by 7Vx MOEZ" % VERSION)
        ver.setObjectName("faint")
        ver.setFont(font_for(8.2, 400))
        col.addWidget(name)
        col.addWidget(ver)
        about.addLayout(col, 1)
        v.addLayout(about)
        return side

    # ------------------------------------------------------------------ toolbar
    def _build_toolbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("toolbar")
        bar.setFixedHeight(54)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 8, 10, 8)
        h.setSpacing(6)

        h.addWidget(BrandMark(30), 0, Qt.AlignVCenter)
        h.addSpacing(4)
        brand = QHBoxLayout()
        brand.setSpacing(5)
        mark = QLabel("7vx")
        mark.setObjectName("accent")
        mark.setFont(font_for(13.0, 700, heading=True))
        word = QLabel("OPTIMIZER")
        word.setFont(font_for(13.0, 700, heading=True))
        brand.addWidget(mark)
        brand.addWidget(word)
        h.addLayout(brand)
        badge = QLabel("v%s" % VERSION)
        badge.setObjectName("verChip")
        badge.setFont(font_for(7.6, 600))
        h.addSpacing(4)
        h.addWidget(badge, 0, Qt.AlignVCenter)

        line = QFrame()
        line.setObjectName("toolDivider")
        line.setFixedSize(1, 22)
        h.addSpacing(10)
        h.addWidget(line, 0, Qt.AlignVCenter)
        h.addSpacing(6)

        self.back_btn = ToolButton("back", "Back to the previous page")
        self.back_btn.setEnabled(False)
        self.back_btn.clicked.connect(self._go_back)
        h.addWidget(self.back_btn, 0, Qt.AlignVCenter)

        self._tool_buttons: dict[str, ToolButton] = {}
        quick = (
            ("dashboard", "Overview"),
            ("editor", "Graphics Editor"),
            ("display_studio", "Overlay & Visuals"),
            ("ram_cleaner", "Free up RAM"),
            ("settings", "Settings"),
        )
        for nav_id, tip in quick:
            button = ToolButton(nav_id, tip)
            button.setCheckable(True)
            button.clicked.connect(
                lambda _checked=False, n=nav_id: self._select(n)
            )
            self._tool_buttons[nav_id] = button
            h.addWidget(button, 0, Qt.AlignVCenter)

        h.addStretch(1)

        self.conn_pill = Pill("Not connected")
        self.conn_pill.setFixedHeight(34)
        self.conn_pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.conn_pill.set_pulse(True)
        h.addWidget(self.conn_pill, 0, Qt.AlignVCenter)

        self.conn_label = ElidedLabel("No device")
        self.conn_label.setObjectName("faint")
        self.conn_label.setFont(font_for(8.6, 400))
        # Preferred policy keeps ElidedLabel from collapsing to zero width.
        self.conn_label.setFixedWidth(150)
        self.conn_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        h.addSpacing(4)
        h.addWidget(self.conn_label, 0, Qt.AlignVCenter)

        self.top_connect = QPushButton("Connect")
        self.top_connect.setObjectName("connectBtn")
        self.top_connect.setCursor(Qt.PointingHandCursor)
        self.top_connect.setFixedHeight(34)
        self.top_connect.setMinimumWidth(118)
        self.top_connect.setFont(font_for(9.4, 600))
        self.top_connect.clicked.connect(self.connect_device)
        h.addWidget(self.top_connect, 0, Qt.AlignVCenter)

        line2 = QFrame()
        line2.setObjectName("toolDivider")
        line2.setFixedSize(1, 22)
        h.addSpacing(8)
        h.addWidget(line2, 0, Qt.AlignVCenter)
        h.addSpacing(4)

        # Window controls live in the toolbar; the native title bar is removed.
        self.min_btn = WindowButton("min")
        self.min_btn.setToolTip("Minimize")
        self.min_btn.clicked.connect(self.showMinimized)
        self.max_btn = WindowButton("max")
        self.max_btn.setToolTip("Maximize")
        self.max_btn.clicked.connect(self._toggle_maximize)
        self.close_btn = WindowButton("close")
        self.close_btn.setToolTip("Hide to notification area (tray)")
        self.close_btn.clicked.connect(self.close)
        for button in (self.min_btn, self.max_btn, self.close_btn):
            h.addWidget(button, 0, Qt.AlignVCenter)
        return bar

    # --------------------------------------------------------- window chrome
    def _install_window_chrome(self) -> None:
        """Let the frameless window be dragged and resized with the mouse."""
        self._root_bg.setMouseTracking(True)
        for widget in (self.topbar, self.sidebar):
            for target in [widget] + widget.findChildren(QWidget):
                # Scroll areas and their viewports need normal mouse input
                # (wheel, scrollbar drag); do not turn those into window drags.
                if isinstance(target, (QScrollBar, QScrollArea)):
                    continue
                parent = target.parent()
                if isinstance(parent, QScrollArea):
                    continue
                if parent is not None and isinstance(parent.parent(), QScrollArea):
                    continue
                target.installEventFilter(self)
        self._root_bg.installEventFilter(self)

    def _resize_edges(self, pos):
        margin = 6
        edges = Qt.Edges()
        if pos.x() <= margin:
            edges |= Qt.LeftEdge
        elif pos.x() >= self.width() - margin:
            edges |= Qt.RightEdge
        if pos.y() <= margin:
            edges |= Qt.TopEdge
        elif pos.y() >= self.height() - margin:
            edges |= Qt.BottomEdge
        return edges

    def _hover_resize(self, pos) -> None:
        edges = self._resize_edges(pos)
        if edges in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeFDiagCursor)
        elif edges in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeBDiagCursor)
        elif edges & (Qt.LeftEdge | Qt.RightEdge):
            self.setCursor(Qt.SizeHorCursor)
        elif edges & (Qt.TopEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def eventFilter(self, obj, event):
        etype = event.type()
        if obj is self._root_bg:
            if etype == QEvent.MouseMove:
                self._hover_resize(event.position().toPoint())
            elif etype == QEvent.Leave:
                self.unsetCursor()
            elif (etype == QEvent.MouseButtonPress
                  and event.button() == Qt.LeftButton
                  and not self.isMaximized()):
                edges = self._resize_edges(event.position().toPoint())
                handle = self.windowHandle()
                if edges and handle is not None and handle.startSystemResize(edges):
                    return True
            return False

        if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if isinstance(obj, QAbstractButton):
                return False
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                return True
        return False

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._sync_window_buttons()

    def _sync_window_buttons(self):
        button = getattr(self, "max_btn", None)
        if button is None:
            return
        maximized = self.isMaximized()
        button.set_kind("restore" if maximized else "max")
        button.setToolTip("Restore" if maximized else "Maximize")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._sync_window_buttons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_toasts", None):
            self._reflow_toasts(animate=False)

    # ------------------------------------------------------------------ navigation
    def _go_back(self):
        while self._history:
            previous = self._history.pop()
            if previous != self._current_nav and previous in self._page_classes:
                self._select(previous, remember=False)
                break
        self._sync_back_button()

    def _sync_back_button(self):
        button = getattr(self, "back_btn", None)
        if button is not None:
            button.setEnabled(bool(self._history))

    def _select(self, nav_id: str, remember: bool = True):
        page = self._create_page(nav_id)
        if page is None:
            return
        changed = self.stack.currentWidget() is not page
        if changed and remember and self._current_nav:
            self._history.append(self._current_nav)
            del self._history[:-30]
        self._current_nav = nav_id
        self._sync_back_button()
        if changed:
            self.stack.setCurrentWidget(page)
            self._animate_page(page)
        for button in self.nav_group.buttons():
            button.setChecked(getattr(button, "nav_id", "") == nav_id)
        for tool_id, tool in getattr(self, "_tool_buttons", {}).items():
            tool.setChecked(tool_id == nav_id)
        self.nav_list.select(nav_id)
        # Keep the active page and its group heading visible when selection
        # comes from a hotkey or a programmatic jump rather than a nav click.
        header = self.nav_list.group_header(nav_id)
        if header is not None:
            # Align the group heading to the top so the nav never opens on a
            # half-clipped group label, then make sure the active row is seen.
            y = header.mapTo(self.nav_list, QPoint(0, 0)).y()
            self.nav_scroll.verticalScrollBar().setValue(max(0, y - 6))
        button = self.nav_list.button(nav_id)
        if button is not None:
            self.nav_scroll.ensureWidgetVisible(button, 0, 18)
        page.on_shown()

    def _animate_page(self, page: QWidget):
        """Fade the incoming page in while it rises 14 px into place.

        Skipped when Windows "Show animations" is turned off.
        """
        if self._reduced_motion:
            return
        try:
            self._page_anim_token += 1
            token = self._page_anim_token
            if self._page_anim is not None:
                self._page_anim.stop()
            page.setGraphicsEffect(None)
            effect = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(effect)

            fade = QPropertyAnimation(effect, b"opacity", page)
            fade.setDuration(260)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.OutCubic)

            home = page.pos()
            rise = QPropertyAnimation(page, b"pos", page)
            rise.setDuration(320)
            rise.setStartValue(home + QPoint(0, 14))
            rise.setEndValue(home)
            rise.setEasingCurve(QEasingCurve.OutCubic)

            group = QParallelAnimationGroup(page)
            group.addAnimation(fade)
            group.addAnimation(rise)

            def done():
                if token == self._page_anim_token:
                    page.setGraphicsEffect(None)
                    page.move(home)

            group.finished.connect(done)
            group.start()
            self._page_anim = group
            self._page_effect = effect
        except Exception:
            pass

    def connect_device(self):
        if self.is_busy:
            self.toast("Wait for the current operation to finish", "warn")
            return
        self._select("editor")
        editor_page = self.pages.get("editor")
        if editor_page is not None:
            QTimer.singleShot(120, editor_page.request_connect)

    # ------------------------------------------------------------------ task runner
    @property
    def is_busy(self) -> bool:
        return self.task is not None and self.task.isRunning()

    def start_task(self, fn, on_step, on_done):
        if self.is_busy:
            self.toast("Another operation is already running", "warn")
            return None
        worker = TaskWorker(fn, self)
        self.task = worker
        worker.step.connect(on_step)

        def finished(status, result):
            try:
                on_done(status, result)
            finally:
                if self.task is worker:
                    self.task = None

        worker.done.connect(finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()
        return worker

    # ------------------------------------------------------------------ state / accent
    def _sync_connect_button(self, connected: bool):
        pal = theme.current()
        self.top_connect.setText("Reconnect" if connected else "Connect")
        icons.set_button_icon(
            self.top_connect, "refresh" if connected else "plug",
            pal["accent"], 16, gap=7, disabled_color=pal["faint"],
        )

    def update_connection(self, connected: bool, info=None):
        self.conn_pill.set_pill("Connected" if connected else "Not connected")
        text = info.details if (connected and info is not None) else "No device"
        self.conn_label.setText(text)
        self.conn_label.setToolTip(text)
        self._sync_connect_button(connected)
        for page in self.pages.values():
            try:
                page.on_connection_changed(connected, info)
            except Exception:
                pass

    def apply_accent(self, accent: str):
        accent = accent if accent in theme.PALETTES else "amber"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_stylesheet(accent))
            for widget in app.allWidgets():
                try:
                    widget.update()
                except Exception:
                    pass
            try:
                self._root_bg.update()
                self.nav_list.update()
                self._sync_connect_button(bool(self.session.connected))
                self._shield_icon.setPixmap(
                    icons.pixmap("shield", 18, theme.current()["accent"]))
            except Exception:
                pass
            for page in self.pages.values():
                refresh = getattr(page, "refresh_theme", None)
                if callable(refresh):
                    try:
                        refresh()
                    except Exception:
                        pass

    # ------------------------------------------------------------------ toast
    def toast(self, message: str, kind: str = "ok"):
        toast = Toast(message, kind, self)
        self._toasts.append(toast)
        self._reflow_toasts(animate=False)
        toast.show()
        toast.raise_()

        effect = QGraphicsOpacityEffect(toast)
        toast.setGraphicsEffect(effect)
        target = toast.pos()
        toast.move(target.x() + 46, target.y())

        pos_anim = QPropertyAnimation(toast, b"pos", toast)
        pos_anim.setDuration(300)
        pos_anim.setStartValue(toast.pos())
        pos_anim.setEndValue(target)
        pos_anim.setEasingCurve(QEasingCurve.OutCubic)
        pos_anim.start()

        fade = QPropertyAnimation(effect, b"opacity", toast)
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        fade.start()

        toast._pos_anim = pos_anim
        toast._fade_anim = fade
        QTimer.singleShot(3400, lambda t=toast: self._dismiss_toast(t))
        self._toast_anim = fade

    def _reflow_toasts(self, animate: bool = True):
        x = self.width() - 380 - 28
        y = self.height() - 28
        for toast in reversed(self._toasts):
            y -= toast.height()
            target = QPoint(x, y)
            running = getattr(toast, "_pos_anim", None)
            if running is not None and running.state() == QPropertyAnimation.Running:
                # Still sliding in: retarget instead of letting the old slide
                # put it back on top of the newer toast.
                running.setEndValue(target)
            elif animate and toast.isVisible():
                anim = QPropertyAnimation(toast, b"pos", toast)
                anim.setDuration(220)
                anim.setStartValue(toast.pos())
                anim.setEndValue(target)
                anim.setEasingCurve(QEasingCurve.OutCubic)
                anim.start()
                toast._pos_anim = anim
            else:
                toast.move(target)
            y -= 10

    def _dismiss_toast(self, toast):
        if toast not in self._toasts:
            return
        effect = toast.graphicsEffect()
        if effect is None:
            self._toasts.remove(toast)
            toast.deleteLater()
            self._reflow_toasts()
            return
        fade = QPropertyAnimation(effect, b"opacity", toast)
        fade.setDuration(240)
        fade.setStartValue(effect.opacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.InOutQuad)

        def done():
            if toast in self._toasts:
                self._toasts.remove(toast)
            toast.deleteLater()
            self._reflow_toasts()

        fade.finished.connect(done)
        fade.start()
        toast._fade_anim = fade

    # ------------------------------------------------------------------ lifecycle
    def closeEvent(self, event):
        if self.is_busy:
            QMessageBox.information(
                self,
                "Operation in progress",
                "An operation is still running. Wait for it to finish before "
                "hiding or closing 7vxOptimizer.",
            )
            event.ignore()
            return
        # Never leave synthetic-input timers running while hidden or exiting.
        for page in self.pages.values():
            stop = getattr(page, "stop_inputs", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    pass
        if self._quitting or self._tray is None:
            for page in self.pages.values():
                stop = getattr(page, "stop_overlays", None)
                if callable(stop):
                    try:
                        stop()
                    except Exception:
                        pass
        if self._tray is not None and not self._quitting:
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self._tray.showMessage(
                    "7vxOptimizer is still running",
                    "It is in the notification area. Double-click the tray icon "
                    "to reopen, or use Quit 7vxOptimizer to exit.",
                    QSystemTrayIcon.Information,
                    5000,
                )
            event.ignore()
            return
        if self._tray is not None:
            self._tray.hide()
        self._unregister_hotkeys()
        for action in list(self._action_hotkeys):
            try:
                self.set_action_hotkey(action, "")
            except Exception:
                pass
        event.accept()
