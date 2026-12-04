"""Main window: sidebar, top bar, page stack, task runner and toasts."""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPropertyAnimation, QThread, QTimer, Qt, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QGraphicsOpacityEffect,
    QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QPushButton,
    QSizePolicy, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from .. import VERSION
from ..core.adb import DeviceSession
from ..engine.editor import ActiveEditor
from ..engine.state import AppState
from . import theme
from .widgets import (
    AuroraBackground, BrandMark, NavButton, Panel, Pill, WindowButton,
    font_for, h_line,
)
from .pages import adb_boost as adb_boost_page
from .pages import backups as backups_page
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
from .pages import resolution as resolution_page
from .pages import settings as settings_page

NAV = [
    ("dashboard", "Dashboard"),
    ("editor", "Graphics Editor"),
    ("joystick", "Joystick Speed"),
    ("resolution", "GameLoop Resolution"),
    ("display_resolution", "Display Resolution"),
    ("gameloop_settings", "GameLoop Settings"),
    ("mouse_dpi", "Mouse Studio"),
    ("display_studio", "Overlay & Visuals"),
    ("jump_prone", "Jump + Prone"),
    ("macro", "Macro / Recoil"),
    ("ram_cleaner", "RAM Cleaner"),
    ("optimize", "Optimizer + Tools"),
    ("adb_boost", "ADB Boost"),
    ("launcher", "GameLoop Launcher"),
    ("clean", "Deep Clean"),
    ("backups", "Snapshots"),
    ("settings", "Settings"),
]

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

PAGES = {
    "dashboard": dashboard_page.DashboardPage,
    "editor": editor_page.GraphicsEditorPage,
    "joystick": joystick_page.JoystickSpeedPage,
    "resolution": resolution_page.ResolutionPage,
    "display_resolution": display_resolution_page.DisplayResolutionPage,
    "gameloop_settings": gameloop_settings_page.GameLoopSettingsPage,
    "mouse_dpi": mouse_dpi_page.MouseDpiPage,
    "display_studio": display_studio_page.DisplayStudioPage,
    "jump_prone": jump_prone_page.JumpPronePage,
    "macro": macro_page.MacroPage,
    "ram_cleaner": ram_cleaner_page.RamCleanerPage,
    "optimize": optimize_page.OptimizePage,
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
    grad.setColorAt(0.0, QColor("#22D3EE"))
    grad.setColorAt(1.0, QColor("#3B82F6"))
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
        self._tray: QSystemTrayIcon | None = None
        self._quitting = False
        self._tray_hint_shown = False
        self._hotkeys: dict[int, bool] = {}
        self._hotkey_errors: list[str] = []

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
        root_lay = QHBoxLayout(root)
        root_lay.setContentsMargins(14, 14, 14, 14)
        root_lay.setSpacing(14)
        self.sidebar = self._build_sidebar()
        root_lay.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(12)
        self.topbar = self._build_topbar()
        right.addWidget(self.topbar)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        right.addWidget(self.stack, 1)
        root_lay.addLayout(right, 1)
        self.setCentralWidget(root)

        # Lazy page construction keeps startup fast and lowers idle RAM/CPU:
        # only the dashboard exists until the user opens another page.
        self._create_page("dashboard")
        self._setup_tray()
        self._register_hotkeys()

        self.apply_accent(str(state.get("accent", "cyan") or "cyan"))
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
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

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
        side.setFixedWidth(244)
        side.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        v = side.body()
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(2)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(11)
        logo_row.addWidget(BrandMark(44))
        col = QVBoxLayout()
        col.setSpacing(0)
        app = QLabel("7vx")
        app.setObjectName("brand")
        app.setFont(font_for(14.2, 800, spacing=0.4))
        app2 = QLabel("OPTIMIZER")
        app2.setObjectName("brandSub")
        app2.setFont(font_for(7.3, 800, spacing=1.7))
        by = QLabel("GameLoop \u00b7 Windows \u00b7 Mouse")
        by.setObjectName("faint")
        by.setFont(font_for(7.2, 500))
        col.addWidget(app)
        col.addWidget(app2)
        col.addWidget(by)
        logo_row.addLayout(col, 1)
        v.addLayout(logo_row)

        v.addSpacing(7)
        v.addWidget(h_line())
        v.addSpacing(6)

        work_row = QHBoxLayout()
        work_row.setContentsMargins(0, 0, 0, 0)
        work_row.setSpacing(6)
        work = QLabel("WORKSPACE")
        work.setObjectName("eyebrow")
        work.setFont(font_for(7.5, 800, spacing=1.6))
        work_row.addWidget(work, 0, Qt.AlignVCenter)
        work_row.addStretch(1)

        # Window controls live in the sidebar; the native title bar is removed.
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
            work_row.addWidget(button, 0, Qt.AlignVCenter)
        v.addLayout(work_row)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for nav_id, label in NAV:
            btn = NavButton(nav_id, label)
            self.nav_group.addButton(btn)
            btn.clicked.connect(lambda _checked=False, n=nav_id: self._select(n))
            v.addWidget(btn)

        v.addStretch(1)

        info = QLabel(
            "Real Windows tools · verified changes\n"
            "Snapshots in app data (not next to EXE)\n"
            "Close hides to tray · Quit from tray"
        )
        info.setObjectName("faint")
        info.setFont(font_for(7.8, 500))
        info.setWordWrap(True)
        v.addWidget(info)
        v.addSpacing(8)
        v.addWidget(h_line())
        v.addSpacing(7)

        chip = QLabel("NO ROOT \u00b7 REVERSIBLE \u00b7 TRAY")
        chip.setObjectName("safeChip")
        chip.setAlignment(Qt.AlignCenter)
        chip.setFont(font_for(7.0, 800, spacing=0.8))
        v.addWidget(chip)
        ver = QLabel("v%s \u00b7 by 7Vx MOEZ" % VERSION)
        ver.setObjectName("faint")
        ver.setAlignment(Qt.AlignCenter)
        ver.setFont(font_for(7.4, 500))
        v.addWidget(ver)
        return side

    # ------------------------------------------------------------------ topbar
    def _build_topbar(self) -> QWidget:
        bar = Panel(row=True)
        bar.setFixedHeight(68)
        h = QHBoxLayout()
        h.setContentsMargins(2, 0, 2, 0)
        h.setSpacing(10)

        col = QVBoxLayout()
        col.setSpacing(0)
        self.page_title = QLabel("Dashboard")
        self.page_title.setFont(font_for(12.6, 800, spacing=0.2))
        self.page_title.setMaximumWidth(520)
        self.page_sub = QLabel(
            "GameLoop, Windows and mouse tools with measured results"
        )
        self.page_sub.setObjectName("sub")
        self.page_sub.setFont(font_for(8.6, 500))
        self.page_sub.setMaximumWidth(520)
        col.addWidget(self.page_title)
        col.addWidget(self.page_sub)
        h.addLayout(col)
        h.addStretch(1)

        self.conn_pill = Pill("Not Connected")
        h.addWidget(self.conn_pill)

        self.conn_label = QLabel("No device")
        self.conn_label.setObjectName("faint")
        self.conn_label.setFont(font_for(8.3, 500))
        self.conn_label.setMaximumWidth(270)
        h.addWidget(self.conn_label)

        self.top_connect = QPushButton("CONNECT")
        self.top_connect.setObjectName("ghost")
        self.top_connect.setCursor(Qt.PointingHandCursor)
        self.top_connect.setFixedHeight(30)
        self.top_connect.setFont(font_for(8.2, 700))
        self.top_connect.clicked.connect(self.connect_device)
        h.addWidget(self.top_connect)

        # Window controls live in the sidebar; the native title bar is removed.

        bar.body().addLayout(h)
        return bar

    # --------------------------------------------------------- window chrome
    def _install_window_chrome(self) -> None:
        """Let the frameless window be dragged and resized with the mouse."""
        self._root_bg.setMouseTracking(True)
        for widget in (self.topbar, self.sidebar):
            for target in [widget] + widget.findChildren(QWidget):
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

    # ------------------------------------------------------------------ navigation
    def _select(self, nav_id: str):
        page = self._create_page(nav_id)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        title = str(getattr(page, "title", ""))
        subtitle = str(getattr(page, "subtitle", ""))
        self.page_title.setText(title)
        self.page_title.setToolTip(title)
        self.page_sub.setText(subtitle)
        self.page_sub.setToolTip(subtitle)
        for button in self.nav_group.buttons():
            button.setChecked(getattr(button, "nav_id", "") == nav_id)
        page.on_shown()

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
    def update_connection(self, connected: bool, info=None):
        self.conn_pill.set_pill("Connected" if connected else "Not Connected")
        text = info.details if (connected and info is not None) else "No device"
        metrics = self.conn_label.fontMetrics()
        self.conn_label.setText(metrics.elidedText(text, Qt.ElideRight, 265))
        self.conn_label.setToolTip(text)
        self.top_connect.setText("RECONNECT" if connected else "CONNECT")
        for page in self.pages.values():
            try:
                page.on_connection_changed(connected, info)
            except Exception:
                pass

    def apply_accent(self, accent: str):
        accent = accent if accent in theme.PALETTES else "cyan"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_stylesheet(accent))
            for widget in app.allWidgets():
                try:
                    widget.update()
                except Exception:
                    pass

    # ------------------------------------------------------------------ toast
    def toast(self, message: str, kind: str = "ok"):
        color = {
            "ok": "#34D399", "warn": "#FBBF24", "error": "#F87171",
        }.get(kind, "#34D399")
        icon = {"ok": "\u2713", "warn": "!", "error": "\u2715"}.get(kind, "\u2713")
        box = QLabel("%s   %s" % (icon, message))
        box.setStyleSheet(
            "background-color: rgba(14,12,26,0.97);"
            " border:1px solid %s; border-left:3px solid %s; border-radius:14px;"
            " padding:12px 18px; font-weight:600; font-size:12px; color:#F4F2FF;"
            % (theme.rgba(color, 0.30), color)
        )
        box.setWordWrap(True)
        box.setMaximumWidth(470)
        box.adjustSize()
        box.setParent(self)
        box.move(
            self.width() - box.width() - 26,
            self.height() - box.height() - 26,
        )
        box.show()
        box.raise_()
        effect = QGraphicsOpacityEffect(box)
        box.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", box)
        anim.setDuration(3000)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InOutQuad)
        anim.finished.connect(box.deleteLater)
        anim.start()
        self._toast_anim = anim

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
        event.accept()
