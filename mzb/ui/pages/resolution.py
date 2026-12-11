"""GameLoop Resolution page: real monitor enumeration and VMRes editing."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from ...core import display, gameloop
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root

BUILTIN_RESOLUTIONS = (
    {
        "name": "Low End", "width": 1280, "height": 1080,
        "description": "Square-ish low resolution for weaker GPUs. "
                       "Lighter fill rate and a larger HUD.",
    },
    {
        "name": "Classic", "width": 1440, "height": 1080,
        "description": "4:3 classic framing. More vertical view than 16:9 "
                       "with moderate load.",
    },
    {
        "name": "Sharp", "width": 1920, "height": 1440,
        "description": "4:3 with sharper detail. Balanced load and classic "
                       "PUBG proportions.",
    },
    {
        "name": "Native", "width": 2880, "height": 2160,
        "description": "High-resolution 4:3. Crisp UI and distant detail; "
                       "heavy GPU load.",
    },
    {
        "name": "Wide", "width": 1720, "height": 1080,
        "description": "16:10 wide view. More horizontal visibility with "
                       "moderate load.",
    },
    {
        "name": "iPad Square", "width": 2300, "height": 1920,
        "description": "Near-square iPad-style canvas. Taller view; heavier "
                       "fill rate.",
    },
    {
        "name": "iPad Pro View", "width": 2200, "height": 2180,
        "description": "Tall iPad Pro-style canvas. Maximum vertical field; "
                       "heavy load.",
    },
    {
        "name": "Ultra Wide Tall", "width": 1920, "height": 1800,
        "description": "16:15 tall view. Extra vertical visibility with "
                       "moderate load.",
    },
    {
        "name": "UltraWide Max", "width": 1920, "height": 1900,
        "description": "Nearly square ultra-tall view. Maximum vertical "
                       "field; heavy load.",
    },
)


class ResolutionPage(BasePage):
    nav_id = "resolution"
    title = "GameLoop Resolution"
    subtitle = "Real GameLoop VM resolution, monitor modes and scaling controls"

    def __init__(self, win):
        super().__init__(win)
        self._monitors: list[display.MonitorInfo] = []
        self._updating = False
        self._busy = False
        self._current = None
        self._custom: list[dict] = []
        self._build_ui()
        self._load_custom()
        self._refresh_monitors()
        self._refresh_current()
        self._refresh_scaling()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "GAMELOOP RESOLUTION",
            "Choose the real Windows monitor, apply a GameLoop VM resolution, "
            "and see exactly what GameLoop is currently set to. Unsupported "
            "modes are warned about, never silently claimed. Use the separate "
            "Display Resolution page to change Windows itself.",
        ))
        lay.addWidget(self._build_monitor_panel())
        lay.addWidget(self._build_current_panel())
        lay.addWidget(self._build_grid_panel())
        lay.addWidget(self._build_custom_panel())
        lay.addWidget(self._build_scaling_panel())
        self.op = OperationPanel("RESOLUTION LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

    def _build_monitor_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("TARGET MONITOR")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.monitor_pill = Pill("Scanning")
        head.addWidget(self.monitor_pill)
        body.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.monitor_combo = QComboBox()
        self.monitor_combo.setMinimumHeight(38)
        self.monitor_combo.currentIndexChanged.connect(self._monitor_changed)
        row.addWidget(self.monitor_combo, 1)

        self.scan_btn = QPushButton("Scan monitors")
        self.scan_btn.setObjectName("ghost")
        self.scan_btn.setCursor(Qt.PointingHandCursor)
        self.scan_btn.setMinimumHeight(38)
        self.scan_btn.clicked.connect(self._scan_monitors)
        row.addWidget(self.scan_btn)
        body.addLayout(row)

        self.monitor_note = QLabel("Scanning Windows display modes...")
        self.monitor_note.setObjectName("sub")
        self.monitor_note.setWordWrap(True)
        body.addWidget(self.monitor_note)
        body.addWidget(h_line())

        self.match_btn = QPushButton("Match my desktop resolution   Off")
        self.match_btn.setObjectName("ghost")
        self.match_btn.setCheckable(True)
        self.match_btn.setCursor(Qt.PointingHandCursor)
        self.match_btn.setMinimumHeight(44)
        self.match_btn.setFont(font_for(9.0, 700, spacing=0.2))
        self.match_btn.toggled.connect(self._match_toggled)
        body.addWidget(self.match_btn)

        self.match_note = QLabel(
            "When ON, this page applies the selected monitor's current desktop "
            "mode now, and the launcher re-applies it before starting GameLoop. "
            "The button is refused if the monitor does not report that mode."
        )
        self.match_note.setObjectName("faint")
        self.match_note.setFont(font_for(8.3, 500))
        self.match_note.setWordWrap(True)
        body.addWidget(self.match_note)
        return panel

    def _build_current_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("CURRENT GAMELOOP RESOLUTION")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.current_pill = Pill("Checking")
        head.addWidget(self.current_pill)
        body.addLayout(head)

        self.current_label = QLabel("Reading GameLoop's VMResWidth/VMResHeight...")
        self.current_label.setObjectName("sectionTitle")
        self.current_label.setFont(font_for(18.0, 800))
        self.current_label.setWordWrap(True)
        body.addWidget(self.current_label)

        self.current_sub = QLabel("")
        self.current_sub.setObjectName("sub")
        self.current_sub.setWordWrap(True)
        body.addWidget(self.current_sub)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.add_current_btn = QPushButton("Add this resolution")
        self.add_current_btn.setObjectName("ghost")
        self.add_current_btn.setCursor(Qt.PointingHandCursor)
        self.add_current_btn.setMinimumHeight(38)
        self.add_current_btn.clicked.connect(self._add_current)
        row.addWidget(self.add_current_btn)

        self.restore_btn = QPushButton("Restore previous")
        self.restore_btn.setObjectName("ghost")
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.setMinimumHeight(38)
        self.restore_btn.clicked.connect(self._restore_previous)
        row.addWidget(self.restore_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    def _build_grid_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("RESOLUTION PRESETS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.grid_pill = Pill("Monitor support")
        head.addWidget(self.grid_pill)
        body.addLayout(head)

        hint = QLabel(
            "Monitor support is read from the selected display's real Win32 "
            "mode list. A mode that is not listed can still be written to "
            "GameLoop, but Windows may scale it, so the app asks first."
        )
        hint.setObjectName("faint")
        hint.setFont(font_for(8.4, 500))
        hint.setWordWrap(True)
        body.addWidget(hint)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(9)
        self.grid.setVerticalSpacing(9)
        body.addWidget(self.grid_host)
        return panel

    def _build_custom_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("CUSTOM RESOLUTION")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(320, 7680)
        self.width_spin.setSingleStep(10)
        self.width_spin.setValue(1920)
        self.width_spin.setMinimumHeight(38)
        self.width_spin.setPrefix("W  ")
        row.addWidget(self.width_spin)

        times = QLabel("\u00d7")
        times.setObjectName("faint")
        times.setFont(font_for(14, 600))
        row.addWidget(times)

        self.height_spin = QSpinBox()
        self.height_spin.setRange(240, 7680)
        self.height_spin.setSingleStep(10)
        self.height_spin.setValue(1080)
        self.height_spin.setMinimumHeight(38)
        self.height_spin.setPrefix("H  ")
        row.addWidget(self.height_spin)

        add = QPushButton("Add to list")
        add.setObjectName("ghost")
        add.setCursor(Qt.PointingHandCursor)
        add.setMinimumHeight(38)
        add.clicked.connect(self._add_custom)
        row.addWidget(add)

        apply = QPushButton("Apply custom")
        apply.setObjectName("primary")
        apply.setCursor(Qt.PointingHandCursor)
        apply.setMinimumHeight(38)
        apply.clicked.connect(self._apply_custom)
        row.addWidget(apply)
        body.addLayout(row)

        note = QLabel(
            "Custom sizes are stored locally in settings.json. They do not "
            "change your monitor and can be removed from the preset grid."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.3, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    def _build_scaling_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("WINDOWS SCALING / COMPATIBILITY")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)

        self.stretch_btn = QPushButton("Stretch to fill / remove black bars   Off")
        self.stretch_btn.setObjectName("ghost")
        self.stretch_btn.setCheckable(True)
        self.stretch_btn.setCursor(Qt.PointingHandCursor)
        self.stretch_btn.setMinimumHeight(42)
        self.stretch_btn.setFont(font_for(8.7, 700))
        self.stretch_btn.toggled.connect(self._stretch_toggled)
        body.addWidget(self.stretch_btn)
        stretch_note = QLabel(
            "Applies Windows per-app compatibility flags to GameLoop: disable "
            "fullscreen optimizations and enable high-DPI handling. Restart "
            "GameLoop after changing it. Driver-level Stretch/Full panel is "
            "still controlled by your GPU control panel."
        )
        stretch_note.setObjectName("faint")
        stretch_note.setFont(font_for(8.3, 500))
        stretch_note.setWordWrap(True)
        body.addWidget(stretch_note)

        self.gpu_btn = QPushButton("GPU scaling / high-performance + VRR   Off")
        self.gpu_btn.setObjectName("ghost")
        self.gpu_btn.setCheckable(True)
        self.gpu_btn.setCursor(Qt.PointingHandCursor)
        self.gpu_btn.setMinimumHeight(42)
        self.gpu_btn.setFont(font_for(8.7, 700))
        self.gpu_btn.toggled.connect(self._gpu_toggled)
        body.addWidget(self.gpu_btn)
        gpu_note = QLabel(
            "Sets Windows' high-performance GPU choice, DirectX swap-effect "
            "upgrade and VRR optimization for GameLoop. This is the same real "
            "GPU preference used by the Optimizer + Tools page."
        )
        gpu_note.setObjectName("faint")
        gpu_note.setFont(font_for(8.3, 500))
        gpu_note.setWordWrap(True)
        body.addWidget(gpu_note)

        help_btn = QPushButton("GPU scaling help")
        help_btn.setObjectName("ghost")
        help_btn.setCursor(Qt.PointingHandCursor)
        help_btn.setMinimumHeight(36)
        help_btn.clicked.connect(self._gpu_help)
        body.addWidget(help_btn)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_monitors()
        self._refresh_current()
        self._refresh_scaling()

    def _load_custom(self):
        raw = self.state.get("custom_resolutions", [])
        self._custom = []
        if not isinstance(raw, list):
            return
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                width = int(item.get("width", 0))
                height = int(item.get("height", 0))
            except (TypeError, ValueError):
                continue
            if not (320 <= width <= 7680 and 240 <= height <= 7680):
                continue
            self._custom.append({
                "name": str(item.get("name") or "Custom %d\u00d7%d" % (width, height)),
                "width": width,
                "height": height,
                "description": str(item.get("description") or
                                   "Custom GameLoop VM resolution."),
                "custom": True,
            })

    def _save_custom(self):
        self.state.set("custom_resolutions", [
            {"name": item["name"], "width": item["width"],
             "height": item["height"], "description": item["description"]}
            for item in self._custom
        ])
        self.state.save_settings()

    def _selected_monitor(self) -> display.MonitorInfo | None:
        index = self.monitor_combo.currentIndex()
        if 0 <= index < len(self._monitors):
            return self._monitors[index]
        return self._monitors[0] if self._monitors else None

    def _scan_monitors(self):
        self._refresh_monitors(force=True)
        self._log("Monitor scan completed: %d active display%s."
                  % (len(self._monitors), "" if len(self._monitors) == 1 else "s"),
                  "step")

    def _refresh_monitors(self, force: bool = False):
        try:
            monitors = display.list_monitors()
        except Exception as exc:
            monitors = []
            self._log("Monitor scan failed: %s" % exc, "error")
        self._monitors = monitors
        self._updating = True
        try:
            self.monitor_combo.clear()
            for monitor in monitors:
                self.monitor_combo.addItem(monitor.label)
            wanted = str(self.state.get("target_monitor", "") or "")
            index = 0
            if wanted:
                for i, monitor in enumerate(monitors):
                    if monitor.device.lower() == wanted.lower():
                        index = i
                        break
            if monitors:
                self.monitor_combo.setCurrentIndex(index)
        finally:
            self._updating = False
        if monitors:
            self.monitor_pill.set_pill("Detected")
            self.grid_pill.set_pill("Monitor support")
            self.monitor_note.setText(
                "Selected monitor: %s\nGPU: %s\nReported modes: %d"
                % (
                    monitors[0].label if len(monitors) == 1 else
                    self._selected_monitor().label,
                    ", ".join(display.gpu_names()) or "not reported",
                    len(self._selected_monitor().modes),
                )
            )
        else:
            self.monitor_pill.set_pill("Not found")
            self.grid_pill.set_pill("No monitor")
            self.monitor_note.setText(
                "Windows did not report a display monitor. Resolution writes "
                "are disabled until “Scan monitors” finds one."
            )
        self._rebuild_grid()
        self._update_buttons()
        self._refresh_match_button()

    def _monitor_changed(self, index: int):
        if self._updating:
            return
        monitor = self._selected_monitor()
        if monitor is None:
            return
        self.state.set("target_monitor", monitor.device)
        self.state.save_settings()
        self.monitor_note.setText(
            "Selected monitor: %s\nGPU: %s\nReported modes: %d"
            % (monitor.label, ", ".join(display.gpu_names()) or "not reported",
               len(monitor.modes))
        )
        self._rebuild_grid()
        self._refresh_match_button()

    def _refresh_current(self):
        try:
            current = display.read_gameloop_resolution()
            self._current = current
        except Exception as exc:
            current = None
            self._current = None
            self.current_pill.set_pill("Unreadable")
            self.current_label.setText("GameLoop resolution could not be read.")
            self.current_sub.setText(str(exc))
            self.add_current_btn.setEnabled(False)
            self.restore_btn.setEnabled(False)
            return

        if current is None:
            self.current_pill.set_pill("Not set")
            self.current_label.setText("GameLoop has no VM resolution set.")
            self.current_sub.setText(
                "Start GameLoop once so it creates VMResWidth and VMResHeight "
                "in the Tencent MobileGamePC key."
            )
            self.add_current_btn.setEnabled(False)
        else:
            name = self._name_for(current)
            if name:
                self.current_pill.set_pill("In list")
                self.current_label.setText(
                    "GameLoop is currently at %s (%s)."
                    % (name, current.text)
                )
                self.current_sub.setText(
                    "Read from GameLoop's real VMResWidth/VMResHeight registry "
                    "values. Restart GameLoop after applying a new size."
                )
            else:
                self.current_pill.set_pill("Not in list")
                self.current_label.setText(
                    "GameLoop is currently at %s \u2014 this resolution is not "
                    "in the tool list." % current.text
                )
                self.current_sub.setText(
                    "You can add this exact size to the tool list, or choose one "
                    "of the presets above."
                )
            missing = not bool(name)
            self.add_current_btn.setEnabled(missing)
            self.add_current_btn.setText(
                "Add this resolution" if missing else "Already in list"
            )
        self.restore_btn.setEnabled(display.previous_resolution() is not None)
        self._refresh_match_button()

    def _name_for(self, resolution: display.Resolution) -> str:
        for item in self._all_resolutions():
            if (item["width"], item["height"]) == resolution.as_tuple():
                return item["name"]
        return ""

    def _all_resolutions(self) -> list[dict]:
        items = [dict(item, custom=False) for item in BUILTIN_RESOLUTIONS]
        items.extend(dict(item, custom=True) for item in self._custom)
        return items

    def _refresh_match_button(self):
        monitor = self._selected_monitor()
        possible = bool(monitor and monitor.supports(monitor.width, monitor.height)
                        and not self._busy)
        enabled = bool(self.state.get("match_desktop_resolution", False))
        self._updating = True
        try:
            self.match_btn.setChecked(enabled)
            self.match_btn.setText(
                "Match my desktop resolution   %s" % ("On" if enabled else "Off")
            )
            self.match_btn.setEnabled(possible or enabled)
        finally:
            self._updating = False
        if monitor and not possible:
            self.match_note.setText(
                "The selected monitor does not report its own current desktop "
                "mode, so matching is disabled. Scan again or choose another "
                "monitor."
            )
        elif monitor:
            self.match_note.setText(
                "When ON, this page applies %s now, and the launcher re-applies "
                "it before starting GameLoop. The mode is checked against the "
                "monitor's reported Win32 mode list." % monitor.current.text
            )

    # ------------------------------------------------------------------ grid
    def _rebuild_grid(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        monitor = self._selected_monitor()
        items = self._all_resolutions()
        # Two columns keeps every card readable at the app's minimum width.
        columns = 2
        for index, item in enumerate(items):
            self.grid.addWidget(
                self._resolution_card(item, monitor), index // columns,
                index % columns,
            )
        if not items:
            hint = QLabel("No resolutions are available.")
            hint.setObjectName("faint")
            self.grid.addWidget(hint, 0, 0)
        # Cards are rebuilt after the page is shown by the monitor scan. Pin the
        # host to the grid's real minimum height, otherwise the scroll area can
        # squeeze all rows into one clipped strip.
        self.grid.activate()
        grid_height = self.grid.minimumSize().height()
        if grid_height <= 0:
            rows = max(1, (len(items) + columns - 1) // columns)
            grid_height = rows * 162 + (rows - 1) * 9
        self.grid_host.setMinimumHeight(grid_height)
        self.grid_host.updateGeometry()
        widget = self.scroll.widget() if hasattr(self, "scroll") else None
        if widget is not None:
            widget.updateGeometry()

    def _resolution_card(self, item: dict, monitor: display.MonitorInfo | None) -> QWidget:
        card = Panel()
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body = card.body()
        body.setSpacing(6)

        head = QHBoxLayout()
        title = QLabel(item["name"])
        title.setFont(font_for(10.0, 800, spacing=0.2))
        head.addWidget(title)
        head.addStretch(1)
        supported = bool(monitor and monitor.supports(item["width"], item["height"]))
        if monitor and not monitor.modes:
            pill = Pill("Modes N/A")
        else:
            pill = Pill("Supported" if supported else "Not listed")
        head.addWidget(pill)
        body.addLayout(head)

        dims = QLabel("%d \u00d7 %d" % (item["width"], item["height"]))
        dims.setObjectName("mono")
        dims.setFont(font_for(11.0, 700, mono=True))
        body.addWidget(dims)

        desc = QLabel(item.get("description", ""))
        desc.setObjectName("sub")
        desc.setFont(font_for(8.2, 500))
        desc.setWordWrap(True)
        desc.setMinimumHeight(40)
        body.addWidget(desc)

        row = QHBoxLayout()
        row.setSpacing(6)
        apply_btn = QPushButton("Apply")
        apply_btn.setObjectName("ghost")
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.setMinimumHeight(32)
        apply_btn.setFont(font_for(8.0, 700))
        apply_btn.clicked.connect(
            lambda _checked=False, data=dict(item): self._apply_resolution(data)
        )
        row.addWidget(apply_btn)
        if item.get("custom"):
            remove = QPushButton("Remove")
            remove.setObjectName("danger")
            remove.setCursor(Qt.PointingHandCursor)
            remove.setMinimumHeight(32)
            remove.setFont(font_for(7.8, 700))
            remove.clicked.connect(
                lambda _checked=False, data=dict(item): self._remove_custom(data)
            )
            row.addWidget(remove)
        body.addLayout(row)
        return card

    # ------------------------------------------------------------------ actions
    def _apply_resolution(self, item: dict, source: str = ""):
        if self._busy:
            self.win.toast("Wait for the current resolution operation to finish", "warn")
            return
        monitor = self._selected_monitor()
        if monitor is None:
            self.win.toast("Scan for a monitor first", "warn")
            return
        if gameloop.is_running():
            QMessageBox.warning(
                self, "Close GameLoop first",
                "GameLoop is running. Close it (or use the “Kill GameLoop” button "
                "on the Dashboard) before applying a VM resolution.\n\n"
                "GameLoop may overwrite the registry value when it exits, so "
                "the app will not pretend the change was persisted while it is "
                "running.",
            )
            return
        width, height = int(item["width"]), int(item["height"])
        if not monitor.supports(width, height):
            answer = QMessageBox.question(
                self, "Monitor does not list this mode",
                "The selected monitor does not report %d \u00d7 %d as a "
                "supported mode.\n\nGameLoop can still be set to that VM size, "
                "but Windows may scale or letterbox it. Continue?"
                % (width, height),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self._start_write(width, height, source or item["name"])

    def _apply_custom(self):
        self._apply_resolution({
            "name": "Custom %d\u00d7%d" % (self.width_spin.value(),
                                           self.height_spin.value()),
            "width": self.width_spin.value(),
            "height": self.height_spin.value(),
            "description": "Custom resolution.",
        })

    def _start_write(self, width: int, height: int, source: str):
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Writing GameLoop resolution...", "accent")
        self._log("Requested %d \u00d7 %d (%s)." % (width, height, source), "step")
        worker = self.win.start_task(
            lambda step: display.write_gameloop_resolution(width, height, step),
            self._on_step, self._on_write_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _on_write_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Resolution write failed", "error")
            self._log(str(result), "error")
            self.win.toast("GameLoop resolution was not changed", "error")
            QMessageBox.warning(self, "Resolution not applied", str(result))
            self._refresh_current()
            return
        self.op.set_status("Resolution verified", "ok")
        self._log(
            "Verified GameLoop resolution %s. Start GameLoop to use it."
            % result.current.text, "ok",
        )
        self.win.toast("GameLoop resolution saved \u00b7 %s" % result.current.text)
        self._refresh_current()
        self._rebuild_grid()

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self.scan_btn.setEnabled(not busy)
        self.monitor_combo.setEnabled(not busy)
        self.match_btn.setEnabled(not busy and bool(self._selected_monitor()))
        self.add_current_btn.setEnabled(not busy and self._current is not None
                                        and not self._name_for(self._current))
        self.restore_btn.setEnabled(not busy and display.previous_resolution() is not None)
        self.stretch_btn.setEnabled(not busy)
        self.gpu_btn.setEnabled(not busy)
        self.width_spin.setEnabled(not busy)
        self.height_spin.setEnabled(not busy)

    def _update_buttons(self):
        ready = bool(self._monitors) and not self._busy
        self.scan_btn.setEnabled(not self._busy)
        self.monitor_combo.setEnabled(not self._busy)
        self.match_btn.setEnabled(ready)
        self.width_spin.setEnabled(not self._busy)
        self.height_spin.setEnabled(not self._busy)

    # ------------------------------------------------------------------ current actions
    def _add_current(self):
        current = self._current
        if current is None:
            return
        if self._name_for(current):
            return
        self._custom.append({
            "name": "GameLoop current %d\u00d7%d" % (
                current.width, current.height),
            "width": current.width,
            "height": current.height,
            "description": "Detected from GameLoop's current VMResWidth/"
                           "VMResHeight values.",
            "custom": True,
        })
        self._save_custom()
        self._rebuild_grid()
        self._refresh_current()
        self.win.toast("Added %s to the resolution list" % current.text)

    def _add_custom(self):
        width = self.width_spin.value()
        height = self.height_spin.value()
        if any(item["width"] == width and item["height"] == height
               for item in self._all_resolutions()):
            self.win.toast("That resolution is already in the list", "warn")
            return
        self._custom.append({
            "name": "Custom %d\u00d7%d" % (width, height),
            "width": width, "height": height,
            "description": "Custom resolution added from the GameLoop Resolution page.",
            "custom": True,
        })
        self._save_custom()
        self._rebuild_grid()
        self.win.toast("Custom resolution added")

    def _remove_custom(self, item: dict):
        self._custom = [
            existing for existing in self._custom
            if not (existing["width"] == item["width"]
                    and existing["height"] == item["height"]
                    and existing["name"] == item["name"])
        ]
        self._save_custom()
        self._rebuild_grid()
        self._refresh_current()
        self.win.toast("Custom resolution removed")

    def _restore_previous(self):
        previous = display.previous_resolution()
        if previous is None:
            self.win.toast("No previous resolution was recorded", "warn")
            return
        if gameloop.is_running():
            QMessageBox.warning(
                self, "Close GameLoop first",
                "GameLoop is running. Close it (or use the “Kill GameLoop” "
                "button on the Dashboard) before restoring the previous VM "
                "resolution.",
            )
            return
        answer = QMessageBox.question(
            self, "Restore previous resolution",
            "Restore GameLoop to %s?\n\nThis writes the previous VMRes values "
            "and verifies them again." % previous.text,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._start_write(previous.width, previous.height, "restore previous")

    # ------------------------------------------------------------------ match desktop
    def _match_toggled(self, checked: bool):
        if self._updating:
            return
        if self._busy:
            return
        self.state.set("match_desktop_resolution", bool(checked))
        self.state.save_settings()
        self.match_btn.setText(
            "Match my desktop resolution   %s" % ("On" if checked else "Off")
        )
        if checked:
            monitor = self._selected_monitor()
            if monitor is None:
                self._revert_match("No monitor is selected.")
                return
            if gameloop.is_running():
                self._revert_match(
                    "Close GameLoop before matching the desktop resolution.")
                QMessageBox.warning(
                    self, "Close GameLoop first",
                    "GameLoop is running. Close it (or use the “Kill GameLoop” "
                    "button on the Dashboard) before changing the VM "
                    "resolution.",
                )
                return
            self._set_busy(True)
            self.op.clear()
            self.op.set_status("Matching desktop resolution...", "accent")
            self._log("Desktop mode: %s" % monitor.current.text, "step")
            worker = self.win.start_task(
                lambda step: display.match_desktop_resolution(
                    monitor.device, step),
                self._on_step, self._on_match_done,
            )
            if worker is None:
                self._set_busy(False)
                self._revert_match("Another operation is already running.")
        else:
            self._log("Match desktop resolution is OFF.", "muted")

    def _on_match_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self._revert_match(str(result))
            self.op.set_status("Desktop match failed", "error")
            self._log(str(result), "error")
            QMessageBox.warning(self, "Desktop match failed", str(result))
            return
        self.op.set_status("Desktop match verified", "ok")
        self._log("GameLoop set to desktop %s." % result.current.text, "ok")
        self.win.toast("Matched desktop \u00b7 %s" % result.current.text)
        self._refresh_current()

    def _revert_match(self, reason: str):
        self._updating = True
        try:
            self.match_btn.setChecked(False)
            self.match_btn.setText("Match my desktop resolution   Off")
        finally:
            self._updating = False
        self.state.set("match_desktop_resolution", False)
        self.state.save_settings()
        if reason:
            self.win.toast(reason, "warn")

    # ------------------------------------------------------------------ scaling toggles
    def _refresh_scaling(self):
        self._updating = True
        try:
            stretch = display.stretch_to_fill_enabled()
            gpu = display.gpu_scaling_enabled()
            self.stretch_btn.setChecked(stretch)
            self.gpu_btn.setChecked(gpu)
            self._set_toggle_text(self.stretch_btn, "Stretch to fill / remove black bars",
                                  stretch)
            self._set_toggle_text(self.gpu_btn, "GPU scaling / high-performance + VRR",
                                  gpu)
        except Exception:
            pass
        finally:
            self._updating = False

    @staticmethod
    def _set_toggle_text(button: QPushButton, base: str, checked: bool):
        button.setText("%s   %s" % (base, "On" if checked else "Off"))

    def _stretch_toggled(self, checked: bool):
        if self._updating:
            return
        self._set_toggle_text(self.stretch_btn, "Stretch to fill / remove black bars",
                              checked)
        try:
            display.set_stretch_to_fill(checked)
        except Exception as exc:
            self._updating = True
            self.stretch_btn.setChecked(not checked)
            self._set_toggle_text(self.stretch_btn,
                                  "Stretch to fill / remove black bars",
                                  not checked)
            self._updating = False
            self.win.toast(str(exc), "error")
            return
        self.win.toast("Stretch compatibility flags %s" %
                       ("ON \u00b7 restart GameLoop" if checked else "OFF"))

    def _gpu_toggled(self, checked: bool):
        if self._updating:
            return
        self._set_toggle_text(self.gpu_btn, "GPU scaling / high-performance + VRR",
                              checked)
        try:
            display.set_gpu_scaling(checked)
        except Exception as exc:
            self._updating = True
            self.gpu_btn.setChecked(not checked)
            self._set_toggle_text(self.gpu_btn,
                                  "GPU scaling / high-performance + VRR",
                                  not checked)
            self._updating = False
            self.win.toast(str(exc), "error")
            return
        self._refresh_current()
        self.win.toast("GPU preference / VRR %s" %
                       ("ON \u00b7 restart GameLoop" if checked else "OFF"))

    def _gpu_help(self):
        QMessageBox.information(self, "GPU scaling help",
                                display.gpu_scaling_help_text())
        QDesktopServices.openUrl(QUrl("ms-settings:display"))

    # ------------------------------------------------------------------ log
    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

