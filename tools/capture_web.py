"""Capture every page for the website's live demo (offscreen, 2x).

For each page this saves the full-length page (no inner scrolling) as
``website/assets/pages/<id>.webp`` and records where every interactive
control sits, so the web demo can lay working toggles and buttons over the
picture.  Also exports the line-icon set the shell uses.

    py tools\\capture_web.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "2"

from pathlib import Path

from PySide6.QtCore import QPoint, QThread, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
    QLineEdit, QPushButton, QRadioButton, QScrollArea, QSlider, QWidget,
)

from mzb.core.adb import DeviceInfo
from mzb.engine import cleaner, sav
from mzb.engine.state import AppState
from mzb.ui import icons
from mzb.ui.fonts import load_fonts
from mzb.ui.main_window import NAV_GROUPS, MainWindow
from mzb.ui.theme import build_stylesheet

OUT = os.path.join(ROOT, "website", "assets", "pages")
os.makedirs(OUT, exist_ok=True)
TMP = os.path.join(ROOT, "tools", "shots", "web")
os.makedirs(TMP, exist_ok=True)

WIN_W, WIN_H = 1450, 880

app = QApplication(sys.argv)
load_fonts()
app.setStyleSheet(build_stylesheet("amber"))
state = AppState()
state.set("auto_connect", False)
state.set("accent", "amber")
win = MainWindow(state)
win.resize(WIN_W, WIN_H)
win.show()
win._animate_page = lambda page: None
win.nav_list._anim.setDuration(0)

HOME = os.path.expanduser("~")
PUBLIC_HOME = os.path.join(os.path.dirname(HOME), "you")

PAGES = [nav_id for _g, items in NAV_GROUPS for nav_id, _l in items]
DATA = {"pages": {}}


def settle(ms=60):
    for _ in range(max(1, ms // 15)):
        app.processEvents()
        QThread.msleep(15)


def mask_home(root):
    from PySide6.QtWidgets import QLabel
    variants = {HOME: PUBLIC_HOME,
                HOME.replace("\\", "/"): PUBLIC_HOME.replace("\\", "/")}
    for label in root.findChildren(QLabel) + root.findChildren(QLineEdit):
        text = label.fullText() if hasattr(label, "fullText") else label.text()
        new = text
        for real, public in variants.items():
            new = new.replace(real, public)
        # tool locations on this PC are private; show a neutral install path
        new = re.sub(r"[A-Za-z]:[\\/][^\s\u00b7]*?ffmpeg\.exe",
                     "C:/ffmpeg/bin/ffmpeg.exe", new, flags=re.I)
        new = re.sub(r"[A-Za-z]:[\\/]Users[\\/][^\\/\s]+[\\/]OneDrive[^\s\u00b7]*",
                     "C:/Users/you/Documents", new, flags=re.I)
        if new != text:
            label.setText(new)


def main_area(page):
    areas = [a for a in page.findChildren(QScrollArea) if a.isVisibleTo(page)]
    if not areas:
        return None
    return max(areas, key=lambda a: a.viewport().width() * a.viewport().height())


def fit_height(page):
    """Grow the window until the page's main scroll area needs no scrolling."""
    win.resize(WIN_W, WIN_H)
    settle()
    for _ in range(6):
        area = main_area(page)
        if area is None:
            return
        bar = area.verticalScrollBar()
        extra = bar.maximum()
        if extra <= 0:
            return
        win.resize(WIN_W, win.height() + extra + 2)
        settle()
    area = main_area(page)
    if area is not None:
        # the picture is full length, so the inner scrollbar is noise
        from PySide6.QtCore import Qt
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        settle()
    if area is not None and area.verticalScrollBar().maximum() > 0:
        print("  still scrolls", area.verticalScrollBar().maximum(),
              "win", win.height(), "max", win.maximumHeight(), flush=True)


def kind_of(w):
    name = type(w).__name__
    if isinstance(w, QCheckBox):
        return "check"
    if isinstance(w, QRadioButton):
        return "radio"
    if isinstance(w, QComboBox):
        return "combo"
    if isinstance(w, QAbstractSpinBox):
        return "spin"
    if isinstance(w, QSlider):
        return "slider"
    if isinstance(w, QLineEdit):
        return "input"
    if isinstance(w, QAbstractButton):
        return "button"
    if name == "SegmentedControl":
        return "segment"
    return None


def controls(page):
    out = []
    for w in page.findChildren(QWidget):
        kind = kind_of(w)
        if not kind or not w.isVisibleTo(page) or QWidget.width(w) < 6 or QWidget.height(w) < 6:
            continue
        parent = w.parent()
        if kind == "input" and isinstance(parent, (QAbstractSpinBox, QComboBox)):
            continue
        if kind == "button" and type(parent).__name__ == "SegmentedControl":
            continue
        pos = w.mapTo(page, QPoint(0, 0))
        item = {
            "k": kind, "x": pos.x(), "y": pos.y(), "w": QWidget.width(w),
            "h": QWidget.height(w), "on": bool(w.isEnabled()),
        }
        text = ""
        if hasattr(w, "text") and callable(w.text):
            try:
                text = str(w.text())
            except Exception:
                text = ""
        if kind == "combo":
            text = w.currentText()
            item["items"] = [w.itemText(i) for i in range(min(w.count(), 30))]
        if kind == "spin":
            text = w.text()
        if kind == "slider":
            item["min"], item["max"], item["val"] = w.minimum(), w.maximum(), w.value()
            item["horiz"] = w.width() >= w.height()
        if text:
            item["t"] = text.replace("&&", "&").replace(HOME, PUBLIC_HOME)
        tip = w.toolTip()
        if tip:
            item["tip"] = tip.replace(HOME, PUBLIC_HOME)[:240]
        if isinstance(w, QAbstractButton) and w.isCheckable():
            item["chk"] = bool(w.isChecked())
        if isinstance(w, QPushButton) and w.objectName():
            item["cls"] = w.objectName()
        item["type"] = type(w).__name__
        out.append(item)
    out.sort(key=lambda c: (c["y"], c["x"]))
    return out


def prepare(name):
    if name == "clean":
        win._create_page("clean")
        win.pages["clean"].auto_scan = False
    win._select(name)
    page = win.pages[name]
    if name == "clean":
        scans = cleaner.scan_targets(page._targets)
        page._on_scan_done("ok", (scans, None))
        page.scan_pill.set_pill("Scanned")
    if name == "editor":
        raw = Path("active files and folders/Active.sav").read_bytes()
        values = sav.values(raw)
        dev = DeviceInfo(serial="R58M70ABCDE", state="device", model="Galaxy S21",
                         manufacturer="Samsung", android="13", sdk="33")
        page.session.connected = True
        page.session.info = dev
        page.session.save_exists = True
        page.session.package_found = True
        page.session.game_running = False
        page._loaded_values = dict(values)
        page._loaded_meta = {
            "values": values, "size": len(raw), "sha256": sav.sha256(raw),
            "game_running": False, "save_exists": True,
            "engine": (4, 18, 1, 0), "device": dev,
            "branch": "++UE4+Release-4.18",
        }
        page.lobby.set_values(values["LobbyRenderQuality"], values["LobbyFPS"],
                              values["LobbyRenderStyle"])
        page.battle.set_values(values["BattleRenderQuality"], values["BattleFPS"],
                               values["BattleRenderStyle"])
        page._set_busy(False)
        page._update_tiles(dev, page._loaded_meta)
        page._update_apply_state()
        page.status_note.setText("Connected. Current Lobby and Battle values are loaded.")
        page.op.add("Connected to Samsung Galaxy S21", "ok")
        page.op.add("Loaded Active.sav · 190 properties", "ok")
    for flag in ("_plan_reading", "_detecting"):
        for _ in range(400):
            if not getattr(page, flag, False):
                break
            settle(30)
    return page


def capture(name):
    from PIL import Image
    page = prepare(name)
    settle(200)
    fit_height(page)
    mask_home(win)
    page.setAutoFillBackground(True)
    pal = page.palette()
    pal.setColor(QPalette.Window, QColor("#0D0D0F"))
    page.setPalette(pal)
    settle(120)
    png = os.path.join(TMP, name + ".png")
    page.grab().save(png)
    img = Image.open(png).convert("RGB")
    img.save(os.path.join(OUT, name + ".webp"), "WEBP", quality=90, method=6)
    items = controls(page)
    scale = img.width / max(1, QWidget.width(page))
    for item in items:
        if item["k"] == "slider":
            # colour just inside the slider's corner = the surface behind it,
            # so the web demo can repaint a moved slider seamlessly
            px = img.getpixel((min(img.width - 1, int((item["x"] + 1) * scale)),
                               min(img.height - 1, int((item["y"] + 1) * scale))))
            item["bg"] = "#%02X%02X%02X" % px[:3]
    DATA["pages"][name] = {
        "w": QWidget.width(page), "h": QWidget.height(page), "c": items,
    }
    print("captured", name, QWidget.width(page), QWidget.height(page),
          len(DATA["pages"][name]["c"]), flush=True)
    win.resize(WIN_W, WIN_H)
    settle()


def run():
    try:
        for name in PAGES:
            capture(name)
        # link-preview picture: the whole window on Overview, 1200 x 630
        from PIL import Image
        win._select("dashboard")
        win.resize(WIN_W, WIN_H)
        settle(300)
        mask_home(win)
        shot = os.path.join(TMP, "window.png")
        win.grab().save(shot)
        img = Image.open(shot).convert("RGB")
        img = img.resize((1200, round(img.height * 1200 / img.width)), Image.LANCZOS)
        img.crop((0, 0, 1200, 630)).save(
            os.path.join(ROOT, "website", "assets", "og.png"), optimize=True)
        DATA["icons"] = {n: icons._P[n] for n in icons.names()}
        DATA["nav"] = [[g, [list(i) for i in items]] for g, items in NAV_GROUPS]
        path = os.path.join(ROOT, "website", "assets", "demo.js")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("window.DEMO = ")
            json.dump(DATA, fh, separators=(",", ":"))
            fh.write(";\n")
        print("CAPTURE_WEB_OK", flush=True)
    finally:
        QTimer.singleShot(100, app.quit)


QTimer.singleShot(900, run)
sys.exit(app.exec())
