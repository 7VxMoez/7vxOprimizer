"""Warns when GameLoop runs as administrator and this app does not."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel

from ..core import elevation
from .widgets import GlowButton, Panel, font_for


class _Bridge(QObject):
    result = Signal(object)


class AdminBanner(Panel):
    """Hidden unless keys would be blocked by Windows (UIPI)."""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.blocked = False
        self._checking = False
        self._bridge = _Bridge(self)
        self._bridge.result.connect(self._show_result)
        body = self.body()
        body.setSpacing(6)
        title = QLabel("GAMELOOP RUNS AS ADMINISTRATOR - KEYS ARE BLOCKED")
        title.setObjectName("danger")
        title.setFont(font_for(8.4, 900, spacing=1.0))
        body.addWidget(title)
        text = QLabel(
            "Windows silently drops keys and clicks that a normal app sends to an "
            "administrator window, so combos and macros never reach GameLoop. "
            "Restart 7vxOptimizer as administrator so they get through. "
            "Overlays, crosshair and recording work either way."
        )
        text.setObjectName("sub")
        text.setFont(font_for(8.6, 500))
        text.setWordWrap(True)
        body.addWidget(text)
        row = QHBoxLayout()
        self.restart_btn = GlowButton("Restart as administrator", size=(250, 40))
        self.restart_btn.clicked.connect(self._restart)
        row.addWidget(self.restart_btn)
        self.always = QCheckBox("Always start 7vxOptimizer as administrator")
        self.always.setCursor(Qt.PointingHandCursor)
        self.always.setChecked(bool(win.state.get("run_as_admin", False)))
        self.always.toggled.connect(self._always_changed)
        row.addWidget(self.always)
        row.addStretch(1)
        body.addLayout(row)
        self.setVisible(False)

    def refresh(self) -> None:
        if self._checking or elevation.is_admin():
            if elevation.is_admin():
                self.blocked = False
                self.setVisible(False)
            return
        self._checking = True

        def work():
            try:
                blocked = elevation.input_blocked()
            except Exception:
                blocked = False
            self._bridge.result.emit(blocked)

        threading.Thread(target=work, daemon=True).start()

    def _show_result(self, blocked) -> None:
        self._checking = False
        self.blocked = bool(blocked)
        self.setVisible(self.blocked)

    def _always_changed(self, checked: bool) -> None:
        self.win.state.set("run_as_admin", bool(checked))
        try:
            self.win.state.save_settings()
        except Exception:
            pass

    def _restart(self) -> None:
        restart = getattr(self.win, "restart_as_admin", None)
        if callable(restart):
            restart()
