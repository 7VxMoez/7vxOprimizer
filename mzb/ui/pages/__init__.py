"""Sidebar pages for the graphics editor and GameLoop tools."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget


class BasePage(QWidget):
    nav_id = ""
    title = ""
    subtitle = ""
    glyph = ""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.state = win.state
        self.session = win.session
        self.editor = win.editor

    def on_shown(self):
        pass

    def on_connection_changed(self, connected, info=None):
        pass


def scrollify(widget: QWidget, margin: int = 24) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    widget.setContentsMargins(margin, margin, margin, margin)
    area.setWidget(widget)
    return area


def page_root(scrollable: bool = True):
    widget = QWidget()
    lay = QVBoxLayout(widget)
    lay.setSpacing(14)
    if scrollable:
        return widget, lay, scrollify(widget)
    return widget, lay, widget
