"""7vxOptimizer — GameLoop, Windows and mouse optimizer entry point.

Usage:
    python main.py            normal GUI
    python main.py --smoke    open, quit after 3 s (packaging smoke test)
"""
from __future__ import annotations

import ctypes
import os
import sys


def _write_stderr(text: str) -> None:
    """Write to stderr when a console exists; windowed EXEs have no stderr."""
    try:
        if sys.stderr is not None:
            sys.stderr.write(text)
            sys.stderr.flush()
    except (OSError, ValueError, AttributeError):
        pass


def _prepare_windows() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "7VxMOEZ.7vxOptimizer.3")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    if hasattr(sys, "_MEIPASS"):
        os.environ.setdefault(
            "QT_PLUGIN_PATH", os.path.join(sys._MEIPASS, "PySide6", "plugins")
        )


def main() -> int:
    _prepare_windows()

    from PySide6.QtWidgets import QApplication
    from mzb.engine.state import AppState
    from mzb.ui.fonts import load_fonts
    from mzb.ui.main_window import MainWindow
    from mzb.ui.theme import build_stylesheet

    app = QApplication(sys.argv)
    app.setApplicationName("7vxOptimizer")
    app.setApplicationDisplayName("7vxOptimizer")
    app.setOrganizationName("7Vx MOEZ")

    load_fonts()
    state = AppState()
    smoke = "--smoke" in sys.argv
    if (
        not smoke and "--elevated" not in sys.argv
        and bool(state.get("run_as_admin", False))
    ):
        from mzb.core import elevation
        # GameLoop runs as admin; keys from a normal app would be dropped.
        if not elevation.is_admin() and elevation.relaunch_as_admin():
            return 0
    if smoke:
        state.set("auto_connect", False)
    accent = str(state.get("accent", "amber") or "amber")
    app.setStyleSheet(build_stylesheet(accent))

    win = MainWindow(state)
    win.show()

    if smoke:
        from PySide6.QtCore import QTimer
        _write_stderr("SMOKE_OK\n")
        # Exercise the same explicit shutdown path as the tray's Quit command.
        # This matters in the packaged build where the tray keeps the app alive
        # after the last window is hidden.
        QTimer.singleShot(3000, win._quit_app)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
