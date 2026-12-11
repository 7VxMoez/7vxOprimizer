"""Capture the rebuilt editor pages for visual review (offscreen)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QThread as QThreadWait, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QScrollArea
from pathlib import Path

from mzb.core.adb import DeviceInfo
from mzb.engine import cleaner, sav
from mzb.engine.state import AppState
from mzb.ui.fonts import load_fonts
from mzb.ui.main_window import MainWindow
from mzb.ui.theme import build_stylesheet

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
os.makedirs(OUT, exist_ok=True)

app = QApplication(sys.argv)
load_fonts()
app.setStyleSheet(build_stylesheet("amber"))
state = AppState()
state.set("auto_connect", False)
state.set("accent", "amber")
win = MainWindow(state)
win.resize(1330, 880)
win.show()
win._animate_page = lambda page: None
win.nav_list._anim.setDuration(0)  # settle the sliding nav highlight instantly

raw = Path("active files and folders/Active.sav").read_bytes()
values = sav.values(raw)
demo_device = DeviceInfo(
    serial="R58M70ABCDE", state="device", model="Galaxy S21",
    manufacturer="Samsung", android="13", sdk="33",
)

RESULTS = {}


HOME = os.path.expanduser("~")
PUBLIC_HOME = os.path.join(os.path.dirname(HOME), "you")


def mask_home(root):
    """Hide the Windows account name in shown paths (screenshots go public)."""
    from PySide6.QtWidgets import QLabel, QLineEdit
    variants = {HOME: PUBLIC_HOME, HOME.replace("\\", "/"): PUBLIC_HOME.replace("\\", "/")}
    for label in root.findChildren(QLabel) + root.findChildren(QLineEdit):
        text = label.fullText() if hasattr(label, "fullText") else label.text()
        new = text
        for real, public in variants.items():
            new = new.replace(real, public)
        if new != text:
            label.setText(new)


def capture(name, widget):
    mask_home(win)
    # Page widgets are transparent over the animated shell; fill the canvas so
    # the saved screenshot matches what the window shows instead of alpha.
    widget.setAutoFillBackground(True)
    pal = widget.palette()
    pal.setColor(QPalette.Window, QColor("#0D0D0F"))
    widget.setPalette(pal)
    app.processEvents()
    pm = widget.grab()
    ok = pm.save(os.path.join(OUT, name + ".png"))
    RESULTS[name] = ok
    print("captured", name, ok, flush=True)


def step(i):
    pages = [
        "dashboard", "editor", "joystick", "resolution",
        "display_resolution", "gameloop_settings", "mouse_dpi",
        "display_studio", "crosshair", "recorder", "jump_prone", "macro",
        "ram_cleaner", "optimize", "safe_tweaks", "adb_boost", "launcher", "clean", "backups", "settings",
    ]
    if i >= len(pages):
        QTimer.singleShot(400, app.quit)
        return
    name = pages[i]
    if name == "clean":
        win._create_page("clean")
        win.pages["clean"].auto_scan = False
    win._select(name)
    if name == "clean":
        page = win.pages["clean"]
        scans = cleaner.scan_targets(page._targets)
        page._on_scan_done("ok", (scans, None))
        page.scan_pill.set_pill("Scanned")
    if name == "editor":
        page = win.pages["editor"]
        page.session.connected = True
        page.session.info = demo_device
        page.session.save_exists = True
        page.session.package_found = True
        page.session.game_running = False
        page._loaded_values = dict(values)
        page._loaded_meta = {
            "values": values, "size": len(raw), "sha256": sav.sha256(raw),
            "game_running": False, "save_exists": True,
            "engine": (4, 18, 1, 0), "device": demo_device,
            "branch": "++UE4+Release-4.18",
        }
        win.update_connection(True, demo_device)
        page.lobby.set_values(values["LobbyRenderQuality"], values["LobbyFPS"], values["LobbyRenderStyle"])
        page.battle.set_values(values["BattleRenderQuality"], values["BattleFPS"], values["BattleRenderStyle"])
        page._set_busy(False)
        page._update_tiles(demo_device, page._loaded_meta)
        page._update_apply_state()
        page.status_note.setText(
            "Connected. Current Lobby and Battle values are loaded."
        )
        page.op.add("Connected to Samsung Galaxy S21", "ok")
        page.op.add("Loaded Active.sav · 190 properties", "ok")
    if name == "safe_tweaks":
        # The power-plan status arrives from a background read; wait for it.
        page = win.pages[name]
        for _ in range(200):
            if not page._plan_reading:
                break
            app.processEvents()
            QThreadWait.msleep(25)
    if name == "recorder":
        page = win.pages[name]
        for _ in range(400):
            if not page._detecting:
                break
            app.processEvents()
            QThreadWait.msleep(25)
    capture(name, win.pages[name])
    app.processEvents()
    win.grab().save(os.path.join(OUT, "window_" + name + ".png"))
    if name in ("safe_tweaks", "optimize", "display_studio", "crosshair",
                "recorder", "jump_prone"):
        # Full-length capture of the scrolling content for review.
        mask_home(win)
        area = win.pages[name].findChild(QScrollArea)
        if area is not None:
            area.widget().grab().save(os.path.join(OUT, name + "_full.png"))
    if name in (
        "editor", "joystick", "resolution", "display_resolution", "mouse_dpi",
        "display_studio", "macro", "ram_cleaner", "optimize", "clean",
        "settings",
    ):
        page = win.pages[name]
        if name == "editor":
            page.scroll.verticalScrollBar().setValue(10**6)
        else:
            area = page.findChild(QScrollArea)
            if area:
                area.verticalScrollBar().setValue(10**6)
        app.processEvents()
        page.grab().save(os.path.join(OUT, name + "_bottom.png"))
        win.grab().save(os.path.join(OUT, "window_" + name + "_bottom.png"))
    QTimer.singleShot(450, lambda: step(i + 1))


QTimer.singleShot(900, lambda: step(0))
code = app.exec()
print("done", RESULTS)
sys.exit(code)
