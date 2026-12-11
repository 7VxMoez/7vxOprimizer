"""Display Resolution page: change the real Windows desktop mode safely."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from ...core import display
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for,
)
from . import BasePage, page_root


class KeepDisplayDialog(QDialog):
    """Windows-style keep/revert confirmation with an automatic countdown."""

    def __init__(self, parent, mode: display.DisplayMode, seconds: int = 15):
        super().__init__(parent)
        self.setWindowTitle("Keep this display mode?")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(470)
        self.keep = False
        self.remaining = max(5, int(seconds))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)

        eyebrow = QLabel("WINDOWS DISPLAY")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        lay.addWidget(eyebrow)

        title = QLabel("Keep this display mode?")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(17.0, 800))
        title.setWordWrap(True)
        lay.addWidget(title)

        mode_label = QLabel(mode.text)
        mode_label.setObjectName("mono")
        mode_label.setFont(font_for(14.0, 700, mono=True))
        lay.addWidget(mode_label)

        note = QLabel(
            "If the screen looks wrong, do nothing. 7vxOptimizer will "
            "restore the previous display mode automatically."
        )
        note.setObjectName("sub")
        note.setFont(font_for(9.0, 500))
        note.setWordWrap(True)
        lay.addWidget(note)

        self.count_label = QLabel()
        self.count_label.setAlignment(Qt.AlignCenter)
        self.count_label.setFont(font_for(9.2, 700))
        self.count_label.setStyleSheet("color:#FBBF24;")
        lay.addWidget(self.count_label)

        row = QHBoxLayout()
        row.setSpacing(9)
        keep_btn = QPushButton("Keep changes")
        keep_btn.setObjectName("primary")
        keep_btn.setCursor(Qt.PointingHandCursor)
        keep_btn.setMinimumHeight(42)
        keep_btn.setFont(font_for(9.2, 800))
        keep_btn.clicked.connect(self.accept)
        row.addWidget(keep_btn, 1)

        revert_btn = QPushButton("Revert")
        revert_btn.setObjectName("danger")
        revert_btn.setCursor(Qt.PointingHandCursor)
        revert_btn.setMinimumHeight(42)
        revert_btn.setFont(font_for(9.2, 800))
        revert_btn.clicked.connect(self.reject)
        row.addWidget(revert_btn, 1)
        lay.addLayout(row)

        self._tick(first=True)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self, first: bool = False):
        if not first:
            self.remaining -= 1
        if self.remaining <= 0:
            self._timer.stop()
            self.reject()
            return
        self.count_label.setText(
            "Reverting automatically in %d second%s"
            % (self.remaining, "" if self.remaining == 1 else "s")
        )

    def accept(self):
        self.keep = True
        self._timer.stop()
        super().accept()

    def reject(self):
        self.keep = False
        self._timer.stop()
        super().reject()


class DisplayResolutionPage(BasePage):
    nav_id = "display_resolution"
    title = "Display Resolution"
    subtitle = "Change the real Windows desktop mode with keep/revert protection"

    def __init__(self, win):
        super().__init__(win)
        self._monitors: list[display.MonitorInfo] = []
        self._game_res = None
        self._updating = False
        self._busy = False
        self._build_ui()
        self._refresh_monitors()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "DISPLAY RESOLUTION",
            "Change the real Windows desktop resolution and refresh rate. "
            "Every change is checked by the graphics driver first, then you get "
            "KEEP CHANGES or REVERT. The GameLoop VM size also appears in the "
            "resolution list as a reference.",
        ))
        lay.addWidget(self._build_monitor_panel())
        lay.addWidget(self._build_current_panel())
        lay.addWidget(self._build_gameloop_panel())
        lay.addWidget(self._build_mode_panel())
        lay.addWidget(self._build_custom_panel())
        self.op = OperationPanel("DISPLAY LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

    def _build_monitor_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("TARGET DISPLAY")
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

        self.scan_btn = QPushButton("Scan displays")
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
        return panel

    def _build_current_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("CURRENT WINDOWS DISPLAY")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.current_pill = Pill("Checking")
        head.addWidget(self.current_pill)
        body.addLayout(head)

        self.current_label = QLabel("Reading the Windows display mode...")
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
        self.restore_btn = QPushButton("Restore previous display mode")
        self.restore_btn.setObjectName("ghost")
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.setMinimumHeight(38)
        self.restore_btn.clicked.connect(self._restore_previous)
        row.addWidget(self.restore_btn)

        settings_btn = QPushButton("Open Windows display settings")
        settings_btn.setObjectName("ghost")
        settings_btn.setCursor(Qt.PointingHandCursor)
        settings_btn.setMinimumHeight(38)
        settings_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("ms-settings:display"))
        )
        row.addWidget(settings_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    def _build_gameloop_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("GAMELOOP VM RESOLUTION")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.gl_pill = Pill("Checking")
        head.addWidget(self.gl_pill)
        body.addLayout(head)

        self.gl_label = QLabel("Reading GameLoop's VMResWidth/VMResHeight...")
        self.gl_label.setObjectName("sectionTitle")
        self.gl_label.setFont(font_for(16.0, 800))
        self.gl_label.setWordWrap(True)
        body.addWidget(self.gl_label)

        self.gl_sub = QLabel("")
        self.gl_sub.setObjectName("sub")
        self.gl_sub.setWordWrap(True)
        body.addWidget(self.gl_sub)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.gl_select_btn = QPushButton("Select GameLoop size in list")
        self.gl_select_btn.setObjectName("ghost")
        self.gl_select_btn.setCursor(Qt.PointingHandCursor)
        self.gl_select_btn.setMinimumHeight(38)
        self.gl_select_btn.clicked.connect(self._select_gameloop_size)
        row.addWidget(self.gl_select_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    def _build_mode_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("REPORTED DISPLAY MODES")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        body.addWidget(eyebrow)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.res_combo = QComboBox()
        self.res_combo.setMinimumHeight(38)
        self.res_combo.currentIndexChanged.connect(self._resolution_changed)
        row.addWidget(self.res_combo, 2)

        self.refresh_combo = QComboBox()
        self.refresh_combo.setMinimumHeight(38)
        self.refresh_combo.currentIndexChanged.connect(self._mode_details_changed)
        row.addWidget(self.refresh_combo, 1)
        body.addLayout(row)

        self.mode_note = QLabel(
            "The list comes from the selected monitor's real Win32 mode table."
        )
        self.mode_note.setObjectName("faint")
        self.mode_note.setFont(font_for(8.3, 500))
        self.mode_note.setWordWrap(True)
        body.addWidget(self.mode_note)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.test_btn = QPushButton("Test mode")
        self.test_btn.setObjectName("ghost")
        self.test_btn.setCursor(Qt.PointingHandCursor)
        self.test_btn.setMinimumHeight(40)
        self.test_btn.clicked.connect(self._test_selected)
        buttons.addWidget(self.test_btn)

        self.apply_btn = GlowButton("Apply display mode", size=(248, 44))
        self.apply_btn.clicked.connect(self._apply_selected)
        buttons.addWidget(self.apply_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)
        return panel

    def _build_custom_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        eyebrow = QLabel("CUSTOM RESOLUTION + REFRESH RATE")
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
        times.setFixedWidth(16)
        times.setAlignment(Qt.AlignCenter)
        row.addWidget(times)

        self.height_spin = QSpinBox()
        self.height_spin.setRange(240, 7680)
        self.height_spin.setSingleStep(10)
        self.height_spin.setValue(1080)
        self.height_spin.setMinimumHeight(38)
        self.height_spin.setPrefix("H  ")
        row.addWidget(self.height_spin)

        self.hz_spin = QSpinBox()
        self.hz_spin.setRange(24, 360)
        self.hz_spin.setSingleStep(1)
        self.hz_spin.setValue(60)
        self.hz_spin.setMinimumHeight(38)
        self.hz_spin.setSuffix(" Hz")
        row.addWidget(self.hz_spin)
        body.addLayout(row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.custom_test_btn = QPushButton("Test custom")
        self.custom_test_btn.setObjectName("ghost")
        self.custom_test_btn.setCursor(Qt.PointingHandCursor)
        self.custom_test_btn.setMinimumHeight(40)
        self.custom_test_btn.clicked.connect(self._test_custom)
        buttons.addWidget(self.custom_test_btn)

        self.custom_apply_btn = QPushButton("Apply custom")
        self.custom_apply_btn.setObjectName("primary")
        self.custom_apply_btn.setCursor(Qt.PointingHandCursor)
        self.custom_apply_btn.setMinimumHeight(40)
        self.custom_apply_btn.clicked.connect(self._apply_custom)
        buttons.addWidget(self.custom_apply_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)

        note = QLabel(
            "Custom values are checked by Windows before anything changes. If "
            "the driver rejects the combination, no change is made. Some drivers "
            "only allow custom modes added in the GPU control panel."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.3, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_monitors()

    def _selected_monitor(self) -> display.MonitorInfo | None:
        index = self.monitor_combo.currentIndex()
        if 0 <= index < len(self._monitors):
            return self._monitors[index]
        return self._monitors[0] if self._monitors else None

    def _scan_monitors(self):
        self._refresh_monitors()
        self._log(
            "Display scan completed: %d active display%s."
            % (len(self._monitors), "" if len(self._monitors) == 1 else "s"),
            "step",
        )

    def _refresh_monitors(self):
        try:
            monitors = display.list_monitors()
        except Exception as exc:
            monitors = []
            self._log("Display scan failed: %s" % exc, "error")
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
            monitor = self._selected_monitor()
            self.monitor_note.setText(
                "Selected: %s\nGPU: %s\nReported modes: %d"
                % (
                    monitor.label if monitor else "unknown",
                    ", ".join(display.gpu_names()) or "not reported",
                    len(monitor.modes) if monitor else 0,
                )
            )
        else:
            self.monitor_pill.set_pill("Not found")
            self.monitor_note.setText(
                "Windows did not report a display monitor. Display changes are "
                "disabled until “Scan displays” finds one."
            )
        self._refresh_current()
        self._refresh_game_loop()
        self._rebuild_mode_list()
        self._update_buttons()

    def _monitor_changed(self, index: int):
        if self._updating:
            return
        monitor = self._selected_monitor()
        if monitor is None:
            return
        self.state.set("target_monitor", monitor.device)
        self.state.save_settings()
        self.monitor_note.setText(
            "Selected: %s\nGPU: %s\nReported modes: %d"
            % (monitor.label, ", ".join(display.gpu_names()) or "not reported",
               len(monitor.modes))
        )
        self._refresh_current()
        self._rebuild_mode_list()

    def _refresh_current(self):
        monitor = self._selected_monitor()
        if monitor is None:
            self.current_pill.set_pill("No display")
            self.current_label.setText("No active Windows display was found.")
            self.current_sub.setText("Use “Scan displays” to refresh.")
            self.restore_btn.setEnabled(False)
            return
        current = display.DisplayMode(
            monitor.width, monitor.height, monitor.refresh, 32,
        )
        self.current_pill.set_pill("Current")
        self.current_label.setText(current.text)
        self.current_sub.setText(
            "%s\nGPU: %s" % (
                monitor.device, ", ".join(display.gpu_names()) or "not reported",
            )
        )
        self.width_spin.setValue(monitor.width)
        self.height_spin.setValue(monitor.height)
        self.hz_spin.setValue(monitor.refresh or 60)
        self._refresh_restore_button()

    def _refresh_game_loop(self):
        try:
            current = display.read_gameloop_resolution()
        except Exception as exc:
            self._game_res = None
            self.gl_pill.set_pill("Unreadable")
            self.gl_label.setText("GameLoop's VM resolution could not be read.")
            self.gl_sub.setText(str(exc))
            self.gl_select_btn.setEnabled(False)
            return
        self._game_res = current
        if current is None:
            self.gl_pill.set_pill("Not set")
            self.gl_label.setText("GameLoop has no VM resolution set.")
            self.gl_sub.setText(
                "Start GameLoop once so it creates VMResWidth and VMResHeight."
            )
            self.gl_select_btn.setEnabled(False)
            return
        self.gl_pill.set_pill("Read")
        self.gl_label.setText("GameLoop VM: %s" % current.text)
        self.gl_sub.setText(
            "This GameLoop size is included in the display list below. If the "
            "monitor does not report it, Windows will reject it unless the "
            "driver exposes that custom mode."
        )
        self.gl_select_btn.setEnabled(True)

    def _refresh_restore_button(self):
        previous = display.previous_display_mode()
        if previous is None:
            self.restore_btn.setEnabled(False)
            self.restore_btn.setText("Restore previous display mode")
        else:
            _device, mode = previous
            self.restore_btn.setEnabled(not self._busy)
            self.restore_btn.setText("Restore previous  \u00b7  %s" % mode.text)

    # ------------------------------------------------------------------ mode list
    def _rebuild_mode_list(self):
        monitor = self._selected_monitor()
        self._updating = True
        try:
            self.res_combo.clear()
            self.refresh_combo.clear()
            if monitor is None:
                return
            modes = {
                (mode.width, mode.height): mode for mode in monitor.modes
            }
            game_key = (
                (self._game_res.width, self._game_res.height)
                if self._game_res is not None else None
            )
            keys = sorted(
                modes, key=lambda key: (key[0] * key[1], key[0], key[1]),
            )
            if game_key and game_key not in modes:
                keys.insert(0, game_key)
            if not keys:
                keys = [(monitor.width, monitor.height)]
            for key in keys:
                width, height = key
                label = "%d \u00d7 %d" % (width, height)
                if key == game_key:
                    label = "GameLoop VM  \u00b7  " + label
                if key not in modes:
                    label += "  (not in monitor list)"
                self.res_combo.addItem(label, key)
            # Prefer the current mode, then the GameLoop size, then the first.
            target = 0
            for index, key in enumerate(keys):
                if key == (monitor.width, monitor.height):
                    target = index
                    break
            self.res_combo.setCurrentIndex(target)
        finally:
            self._updating = False
        self._refresh_rates()

    def _resolution_changed(self, index: int):
        if self._updating:
            return
        self._refresh_rates()

    def _refresh_rates(self):
        monitor = self._selected_monitor()
        key = self.res_combo.currentData()
        self._updating = True
        try:
            self.refresh_combo.clear()
            if monitor is None or not key:
                return
            width, height = int(key[0]), int(key[1])
            rates = sorted({
                mode.refresh for mode in monitor.modes
                if mode.width == width and mode.height == height
                and mode.refresh > 0
            })
            if not rates:
                rates = [monitor.refresh or 60]
                self.mode_note.setText(
                    "This size is not in the monitor's reported mode table. "
                    "Windows/driver testing is required; some drivers reject it."
                )
            else:
                self.mode_note.setText(
                    "Windows reports %d refresh rate%s for %d \u00d7 %d."
                    % (len(rates), "" if len(rates) == 1 else "s",
                       width, height)
                )
            for rate in rates:
                self.refresh_combo.addItem("%d Hz" % rate, rate)
            preferred = monitor.refresh if monitor.refresh in rates else rates[-1]
            self.refresh_combo.setCurrentIndex(rates.index(preferred))
        finally:
            self._updating = False
        self._mode_details_changed()

    def _mode_details_changed(self, index: int = 0):
        if self._updating:
            return
        self._update_buttons()

    def _select_gameloop_size(self):
        if self._game_res is None:
            return
        key = (self._game_res.width, self._game_res.height)
        for index in range(self.res_combo.count()):
            if self.res_combo.itemData(index) == key:
                self.res_combo.setCurrentIndex(index)
                self.win.toast("Selected GameLoop size %s" % self._game_res.text)
                return
        self._rebuild_mode_list()
        self.win.toast("GameLoop size is not in the display list", "warn")

    # ------------------------------------------------------------------ actions
    def _selected_mode(self) -> tuple[int, int, int] | None:
        key = self.res_combo.currentData()
        rate = self.refresh_combo.currentData()
        if not key:
            return None
        return int(key[0]), int(key[1]), int(rate or 0)

    def _test_selected(self):
        monitor = self._selected_monitor()
        mode = self._selected_mode()
        if monitor is None or mode is None:
            self.win.toast("Select a display and mode first", "warn")
            return
        try:
            message = display.test_display_mode(
                monitor.device, mode[0], mode[1], mode[2],
            )
        except Exception as exc:
            self._log(str(exc), "error")
            QMessageBox.warning(self, "Display mode rejected", str(exc))
            return
        self._log(message, "ok")
        QMessageBox.information(self, "Display mode accepted", message)

    def _apply_selected(self):
        monitor = self._selected_monitor()
        mode = self._selected_mode()
        if monitor is None or mode is None:
            self.win.toast("Select a display and mode first", "warn")
            return
        self._apply_mode(
            monitor.device, mode[0], mode[1], mode[2],
            "%d \u00d7 %d @ %d Hz" % mode,
        )

    def _test_custom(self):
        monitor = self._selected_monitor()
        if monitor is None:
            self.win.toast("Scan for a display first", "warn")
            return
        try:
            message = display.test_display_mode(
                monitor.device, self.width_spin.value(),
                self.height_spin.value(), self.hz_spin.value(),
            )
        except Exception as exc:
            self._log(str(exc), "error")
            QMessageBox.warning(self, "Custom mode rejected", str(exc))
            return
        self._log(message, "ok")
        QMessageBox.information(self, "Custom mode accepted", message)

    def _apply_custom(self):
        monitor = self._selected_monitor()
        if monitor is None:
            self.win.toast("Scan for a display first", "warn")
            return
        self._apply_mode(
            monitor.device, self.width_spin.value(),
            self.height_spin.value(), self.hz_spin.value(),
            "custom %d \u00d7 %d @ %d Hz" % (
                self.width_spin.value(), self.height_spin.value(),
                self.hz_spin.value(),
            ),
        )

    def _apply_mode(self, device: str, width: int, height: int,
                    refresh: int, label: str):
        if self._busy:
            self.win.toast("Wait for the current display operation to finish", "warn")
            return
        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Changing Windows display mode...", "accent")
        self._log("Requested %s." % label, "step")
        worker = self.win.start_task(
            lambda step: display.apply_display_mode(
                device, width, height, refresh, progress=step,
            ),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Display change failed", "error")
            self._log(str(result), "error")
            self.win.toast("Windows display was not changed", "error")
            QMessageBox.warning(self, "Display mode not applied", str(result))
            self._refresh_current()
            self._refresh_restore_button()
            return
        self._refresh_current()
        if not result.changed:
            self.op.set_status("Already current", "ok")
            self._log(result.message, "ok")
            self.win.toast(result.message)
            return
        self.op.set_status("Waiting for keep/revert", "accent")
        self._log("Applied %s. Waiting for confirmation." % result.current.text,
                  "ok")
        dialog = KeepDisplayDialog(self, result.current, 15)
        if dialog.exec() == QDialog.Accepted and dialog.keep:
            self.op.set_status("Display mode kept", "ok")
            self._log("Kept %s." % result.current.text, "ok")
            self.win.toast("Display mode kept \u00b7 %s" % result.current.text)
            self._refresh_current()
            self._refresh_restore_button()
            return
        # The task runner still owns its worker while this callback runs.  Start
        # the revert on the next event-loop turn so start_task() is not blocked.
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._revert_mode(result))
        timer.start(0)

    def _revert_mode(self, result: display.DisplayModeResult):
        self.op.set_status("Reverting display mode...", "accent")
        self._log("Reverting to %s." % result.previous.text, "step")
        self._set_busy(True)
        worker = self.win.start_task(
            lambda step: display.apply_display_mode(
                result.device, result.previous.width, result.previous.height,
                result.previous.refresh, progress=step, source="revert",
            ),
            self._on_step, self._on_revert_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_revert_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Revert failed", "error")
            self._log(str(result), "error")
            QMessageBox.critical(
                self, "Display revert failed",
                "Windows did not keep the previous mode.\n\n%s\n\n"
                "Use Windows Settings > Display to restore the screen."
                % result,
            )
            self._refresh_current()
            return
        self.op.set_status("Display mode reverted", "ok")
        self._log("Reverted to %s." % result.current.text, "ok")
        self.win.toast("Display mode reverted \u00b7 %s" % result.current.text)
        self._refresh_current()
        self._refresh_restore_button()

    def _restore_previous(self):
        if self._busy:
            return
        previous = display.previous_display_mode()
        if previous is None:
            self.win.toast("No previous display mode was recorded", "warn")
            return
        device, mode = previous
        self._apply_mode(
            device, mode.width, mode.height, mode.refresh,
            "previous %s" % mode.text,
        )

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    # ------------------------------------------------------------------ controls
    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        for widget in (
            self.scan_btn, self.monitor_combo, self.res_combo,
            self.refresh_combo, self.test_btn, self.apply_btn,
            self.width_spin, self.height_spin, self.hz_spin,
            self.custom_test_btn, self.custom_apply_btn,
            self.gl_select_btn, self.restore_btn,
        ):
            widget.setEnabled(not busy)
        if not busy:
            self._update_buttons()

    def _update_buttons(self):
        ready = bool(self._monitors) and not self._busy
        self.scan_btn.setEnabled(not self._busy)
        self.monitor_combo.setEnabled(not self._busy)
        self.res_combo.setEnabled(ready)
        self.refresh_combo.setEnabled(ready and self.refresh_combo.count() > 0)
        self.test_btn.setEnabled(ready and self.res_combo.count() > 0)
        self.apply_btn.setEnabled(ready and self.res_combo.count() > 0)
        self.custom_test_btn.setEnabled(ready)
        self.custom_apply_btn.setEnabled(ready)
        self.gl_select_btn.setEnabled(not self._busy and self._game_res is not None)
        self._refresh_restore_button()

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

