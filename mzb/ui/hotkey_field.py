"""A shortcut picker that registers a system-wide hotkey through MainWindow."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout, QKeySequenceEdit, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..engine import hotkeys
from .widgets import font_for


class HotkeyField(QWidget):
    """Click, press a key combo, done.  Shows whether Windows accepted it."""

    changed = Signal(str)

    def __init__(self, win, action: str, label: str, value: str = "", parent=None):
        super().__init__(parent)
        self.win = win
        self.action = action
        self._value = value
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        title = QLabel(label)
        title.setObjectName("sub")
        title.setFont(font_for(8.6, 700))
        lay.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.edit = QKeySequenceEdit()
        try:
            self.edit.setMaximumSequenceLength(1)
        except Exception:
            pass
        try:
            self.edit.setClearButtonEnabled(True)
        except Exception:
            pass
        self.edit.setMinimumHeight(32)
        self.edit.setToolTip("Click, then press the shortcut (e.g. Alt+F10).")
        self.edit.editingFinished.connect(self._commit)
        row.addWidget(self.edit, 1)
        self.clear_btn = QPushButton("Off")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setFixedHeight(32)
        self.clear_btn.setToolTip("Turn this shortcut off")
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        lay.addLayout(row)
        self.state = QLabel("")
        self.state.setObjectName("faint")
        self.state.setFont(font_for(7.8, 600))
        lay.addWidget(self.state)
        self.set_value(value, register=False)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str, register: bool = True) -> None:
        self._value = str(value or "")
        self.edit.blockSignals(True)
        self.edit.setKeySequence(QKeySequence(self._value) if self._value else QKeySequence())
        self.edit.blockSignals(False)
        if register:
            self._register()
        else:
            self.refresh_state()

    def refresh_state(self) -> None:
        getter = getattr(self.win, "action_hotkey", None)
        if not self._value:
            self._show(True, "Off")
            return
        if callable(getter):
            label, ok = getter(self.action)
            if ok and label:
                self._show(True, "%s is ready - works inside games" % label)
                return
        self._show(None, "Not registered yet")

    def _show(self, ok, text: str) -> None:
        self.state.setText(("✓ " if ok else "✕ " if ok is False else "") + text)
        self.state.setObjectName("faint" if ok is not False else "error")
        self.state.style().unpolish(self.state)
        self.state.style().polish(self.state)

    def _commit(self) -> None:
        sequence = self.edit.keySequence()
        text = sequence.toString(QKeySequence.PortableText).split(",")[0].strip()
        text = text.replace("Meta+", "Win+")
        if text:
            try:
                text = hotkeys.normalize(text)
            except hotkeys.HotkeyError as exc:
                self._show(False, str(exc))
                return
        if text == self._value:
            self.refresh_state()
            return
        self._value = text
        self._register()
        self.changed.emit(text)

    def _clear(self) -> None:
        self.edit.clear()
        self._value = ""
        self._register()
        self.changed.emit("")

    def _register(self) -> None:
        setter = getattr(self.win, "set_action_hotkey", None)
        if not callable(setter):
            self._show(None, self._value or "Off")
            return
        ok, message = setter(self.action, self._value)
        if not self._value:
            self._show(True, "Off")
        elif ok:
            self._show(True, "%s is ready - works inside games" % message)
        else:
            self._show(False, message)
