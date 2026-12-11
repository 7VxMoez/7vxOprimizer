"""Safe Tweaks page: optimized power plan, reversible Windows tweaks,
startup apps and built-in Windows tools."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)

from ...engine import power_plan, system_tools, system_tweaks
from .. import icons, theme
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class _Bridge(QObject):
    """Carries results from short background reads back to the UI thread."""

    plan_status = Signal(object)


def _eyebrow(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("eyebrow")
    label.setFont(font_for(7.8, 800, spacing=1.4))
    return label


def _ghost(text: str, icon: str = "", height: int = 34) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("ghost")
    button.setCursor(Qt.PointingHandCursor)
    button.setMinimumHeight(height)
    button.setFont(font_for(9.0, 600))
    if icon:
        icons.set_button_icon(button, icon, theme.current().get("text", "#F3F1EA"), 15)
    return button


class SystemTweakCard(Panel):
    """Compact checkbox card for a reversible Windows tweak."""

    def __init__(self, tweak: system_tweaks.SystemTweak, parent=None):
        super().__init__(parent)
        self.tweak = tweak
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body = self.body()
        body.setSpacing(4)
        head = QHBoxLayout()
        self.check = QCheckBox(tweak.title)
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.setFont(font_for(8.8, 700))
        head.addWidget(self.check, 1)
        self.status = Pill("Checking")
        head.addWidget(self.status)
        body.addLayout(head)
        desc = QLabel(tweak.description)
        desc.setObjectName("faint")
        desc.setFont(font_for(7.7, 500))
        desc.setWordWrap(True)
        body.addWidget(desc)
        foot = QHBoxLayout()
        parts = [tweak.category, "%s risk" % tweak.risk]
        if tweak.needs_admin:
            parts.append("UAC")
        if tweak.recommended:
            parts.append("Recommended")
        meta = QLabel("  ·  ".join(parts))
        meta.setObjectName("faint")
        meta.setFont(font_for(7.2, 600))
        foot.addWidget(meta)
        foot.addStretch(1)
        body.addLayout(foot)

    def set_state(self, state: str):
        self.status.set_pill(state)


class SafeTweaksPage(BasePage):
    nav_id = "safe_tweaks"
    title = "Safe Tweaks"
    subtitle = "Optimized power plan, reversible Windows tweaks, startup apps and tools"

    def __init__(self, win):
        super().__init__(win)
        self.cards: dict[str, SystemTweakCard] = {}
        self._category = "All"
        self._startup_loading = False
        self._busy = False
        self._plan_reading = False
        self._bridge = _Bridge(self)
        self._bridge.plan_status.connect(self._show_plan_status)
        self._build_ui()
        self._refresh_tweak_states()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "Safe Tweaks",
            "Every change here is reversible: the power plan can be switched "
            "back or deleted, and each tweak saves the exact previous value first.",
            icon="safe_tweaks",
        ))
        lay.addWidget(self._build_power_plan())
        lay.addWidget(self._build_tweaks())
        lay.addWidget(self._build_startup())
        lay.addWidget(self._build_tools())
        self.op = OperationPanel("SAFE TWEAKS LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

    def _build_power_plan(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(_eyebrow("OPTIMIZED POWER PLAN"))
        title = QLabel("%s power plan" % power_plan.PLAN_NAME)
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 800, heading=True))
        left.addWidget(title)
        copy = QLabel(
            "A copy of Windows' fastest built-in plan, tuned for gaming while "
            "plugged in: full CPU speed, aggressive boost, no core parking and "
            "no USB, PCIe or Wi-Fi power saving. Battery settings stay as they "
            "were, and no administrator prompt is needed."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.0, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(3)
        self.plan_rows: dict[str, QLabel] = {}
        for index, setting in enumerate(power_plan.SETTINGS):
            name = QLabel(setting.label)
            name.setObjectName("faint")
            name.setFont(font_for(8.0, 500))
            value = QLabel(setting.shown)
            value.setObjectName("sub")
            value.setFont(font_for(8.0, 700))
            r, c = divmod(index, 2)
            grid.addWidget(name, r, c * 2)
            grid.addWidget(value, r, c * 2 + 1)
            self.plan_rows[setting.key] = value
        left.addSpacing(4)
        left.addLayout(grid)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.addStretch(1)
        self.plan_pill = Pill("Checking")
        right.addWidget(self.plan_pill, 0, Qt.AlignHCenter)
        self.plan_btn = GlowButton("Create & activate", size=(250, 48))
        self.plan_btn.set_glyph("zap")
        self.plan_btn.clicked.connect(self._build_plan)
        right.addWidget(self.plan_btn)
        self.plan_back_btn = _ghost("Switch back", "back", 38)
        self.plan_back_btn.clicked.connect(self._restore_plan)
        right.addWidget(self.plan_back_btn)
        self.plan_delete_btn = _ghost("Delete 7vx plan", "", 38)
        self.plan_delete_btn.setObjectName("danger")
        self.plan_delete_btn.clicked.connect(self._delete_plan)
        right.addWidget(self.plan_delete_btn)
        self.plan_note = QLabel("Active plan: checking...")
        self.plan_note.setObjectName("faint")
        self.plan_note.setFont(font_for(8.0, 500))
        self.plan_note.setWordWrap(True)
        self.plan_note.setAlignment(Qt.AlignCenter)
        self.plan_note.setMaximumWidth(250)
        right.addWidget(self.plan_note)
        right.addStretch(1)
        row.addLayout(right)
        body.addLayout(row)

        body.addWidget(h_line())
        pick = QHBoxLayout()
        pick.addWidget(_eyebrow("ALL POWER PLANS"))
        self.power_combo = QComboBox()
        self.power_combo.setMinimumWidth(260)
        pick.addWidget(self.power_combo, 1)
        self.power_set_btn = _ghost("Set active")
        self.power_set_btn.clicked.connect(self._set_power_plan)
        pick.addWidget(self.power_set_btn)
        options_btn = _ghost("Power options", "external")
        options_btn.clicked.connect(lambda: self._open_tool("power"))
        pick.addWidget(options_btn)
        body.addLayout(pick)
        return panel

    def _build_tweaks(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        head.addWidget(_eyebrow("WINDOWS TWEAKS"))
        head.addStretch(1)
        self.tweak_count = QLabel("")
        self.tweak_count.setObjectName("faint")
        self.tweak_count.setFont(font_for(8.0, 500))
        head.addWidget(self.tweak_count)
        self.sys_state = Pill("Checking")
        head.addWidget(self.sys_state)
        body.addLayout(head)
        body.addWidget(h_line())

        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.filter_buttons: dict[str, QPushButton] = {}
        for name in ("All",) + system_tweaks.CATEGORIES:
            button = QPushButton(name)
            button.setObjectName("preset")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setChecked(name == "All")
            button.clicked.connect(lambda _c=False, n=name: self._set_category(n))
            filters.addWidget(button)
            self.filter_buttons[name] = button
        filters.addStretch(1)
        self.recommend_btn = _ghost("Select recommended for gaming", "zap")
        self.recommend_btn.clicked.connect(self._select_recommended)
        filters.addWidget(self.recommend_btn)
        body.addLayout(filters)

        self.tweak_host = QWidget()
        self.tweak_grid = QGridLayout(self.tweak_host)
        self.tweak_grid.setContentsMargins(0, 0, 0, 0)
        self.tweak_grid.setHorizontalSpacing(8)
        self.tweak_grid.setVerticalSpacing(7)
        for tweak in system_tweaks.TWEAKS:
            self.cards[tweak.id] = SystemTweakCard(tweak)
        self._layout_cards()
        body.addWidget(self.tweak_host)

        self.restore_check = QCheckBox("Create a System Restore point first (one UAC prompt)")
        self.restore_check.setChecked(bool(self.state.get("safe_tweaks_restore_point", False)))
        self.restore_check.toggled.connect(self._restore_toggled)
        body.addWidget(self.restore_check)

        row = QHBoxLayout()
        self.apply_btn = GlowButton("Apply selected tweaks", size=(230, 42))
        self.apply_btn.clicked.connect(self._apply_selected)
        row.addWidget(self.apply_btn)
        self.revert_btn = _ghost("Revert selected", "backups", 40)
        self.revert_btn.clicked.connect(self._revert_selected)
        row.addWidget(self.revert_btn)
        self.select_btn = _ghost("Select shown", "", 40)
        self.select_btn.clicked.connect(self._select_shown)
        row.addWidget(self.select_btn)
        self.clear_btn = _ghost("Clear", "", 40)
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    def _build_startup(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        head.addWidget(_eyebrow("STARTUP APPS"))
        head.addStretch(1)
        self.startup_count = QLabel("")
        self.startup_count.setObjectName("faint")
        self.startup_count.setFont(font_for(8.0, 500))
        head.addWidget(self.startup_count)
        body.addLayout(head)
        body.addWidget(h_line())
        note = QLabel(
            "Tick an app to start it with Windows, untick it to stop that. "
            "Registry entries are kept in a local list so they can be turned "
            "back on, and startup shortcuts get a .disabled suffix. Entries "
            "for all users need one UAC prompt."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        self.startup_list = QListWidget()
        self.startup_list.setMinimumHeight(190)
        self.startup_list.itemChanged.connect(self._startup_toggled)
        body.addWidget(self.startup_list)
        row = QHBoxLayout()
        self.startup_refresh_btn = _ghost("Refresh list", "refresh")
        self.startup_refresh_btn.clicked.connect(self._refresh_startup)
        row.addWidget(self.startup_refresh_btn)
        task_btn = _ghost("Open Task Manager", "external")
        task_btn.clicked.connect(lambda: self._open_tool("startup"))
        row.addWidget(task_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    def _build_tools(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        head.addWidget(_eyebrow("SYSTEM & WINDOWS TOOLS"))
        head.addStretch(1)
        body.addLayout(head)
        body.addWidget(h_line())

        info = QGridLayout()
        info.setHorizontalSpacing(18)
        info.setVerticalSpacing(3)
        self.sys_labels: dict[str, QLabel] = {}
        specs = (
            ("os", "Windows"), ("cpu", "CPU"), ("ram_total", "RAM"),
            ("ram_available", "Available"), ("uptime", "Uptime"),
            ("power", "Power plan"), ("admin", "Elevation"),
        )
        for index, (key, caption) in enumerate(specs):
            label = QLabel(caption)
            label.setObjectName("sub")
            label.setFont(font_for(8.0, 700))
            value = QLabel("Checking...")
            value.setObjectName("faint")
            value.setFont(font_for(8.0, 500))
            value.setWordWrap(True)
            r, c = divmod(index, 4)
            info.addWidget(label, r, c * 2)
            info.addWidget(value, r, c * 2 + 1)
            self.sys_labels[key] = value
        body.addLayout(info)
        body.addSpacing(6)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)
        tools = (
            ("scheduled", "Task Scheduler"), ("apps", "Installed apps"),
            ("graphics", "Graphics settings"), ("gaming", "Game Mode settings"),
            ("restore", "System Restore"), ("cleanup", "Disk Cleanup"),
            ("device", "Device Manager"), ("update", "Windows Update"),
            ("storage", "Storage settings"), ("startup_folder", "Startup folder"),
            ("services", "Services"), ("resmon", "Resource Monitor"),
        )
        for index, (key, label) in enumerate(tools):
            button = _ghost(label, "external")
            button.clicked.connect(lambda _c=False, k=key: self._open_tool(k))
            grid.addWidget(button, index // 3, index % 3)
        body.addLayout(grid)

        row = QHBoxLayout()
        self.restore_point_btn = _ghost("Create restore point now", "shield", 38)
        self.restore_point_btn.clicked.connect(self._create_restore_point)
        row.addWidget(self.restore_point_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ show
    def on_shown(self):
        self._refresh_tweak_states()
        self._refresh_system_info()
        self._refresh_startup()
        self._refresh_plan_async()

    # ------------------------------------------------------------------ power plan
    def _refresh_plan_async(self):
        if self._plan_reading:
            return
        self._plan_reading = True

        def work():
            try:
                data = power_plan.status()
                data["checks"] = power_plan.verify(data["guid"]) if data["exists"] else {}
            except Exception as exc:  # pragma: no cover - Windows specific
                data = {"error": str(exc)}
            self._bridge.plan_status.emit(data)

        threading.Thread(target=work, daemon=True).start()

    def _show_plan_status(self, data):
        self._plan_reading = False
        if not isinstance(data, dict) or data.get("error"):
            self.plan_pill.set_pill("Unavailable")
            self.plan_note.setText("powercfg did not respond: %s" % (
                (data or {}).get("error", "unknown error")))
            return
        exists, active = data.get("exists"), data.get("active")
        self.plan_pill.set_pill("Active" if active else "Not active" if exists else "Not created")
        self.plan_btn.setText("Update & re-apply" if exists else "Create & activate")
        self.plan_back_btn.setEnabled(bool(active) and not self._busy)
        self.plan_delete_btn.setEnabled(bool(exists) and not self._busy)
        note = "Active plan: %s" % data.get("active_name", "Unavailable")
        if exists and data.get("base"):
            note += "\nBased on %s" % data["base"]
        self.plan_note.setText(note)

        pal = theme.current()
        checks = data.get("checks") or {}
        for setting in power_plan.SETTINGS:
            label = self.plan_rows[setting.key]
            ok = checks.get(setting.key)
            if ok is True:
                label.setText("✓  " + setting.shown)
                label.setStyleSheet("color: %s;" % pal.get("good", "#3FD68A"))
            elif ok is False:
                label.setText(setting.shown + "  (changed)")
                label.setStyleSheet("color: %s;" % pal.get("warn", "#FFB020"))
            elif exists:
                label.setText(setting.shown + "  (not on this PC)")
                label.setStyleSheet("")
            else:
                label.setText(setting.shown)
                label.setStyleSheet("")

        self.power_combo.clear()
        plans = list(data.get("plans") or [])
        known = {plan["guid"] for plan in plans}
        if exists and data.get("guid") not in known:
            plans.append({"guid": data["guid"], "name": power_plan.PLAN_NAME})
        if data.get("active_guid") and data["active_guid"] not in {p["guid"] for p in plans}:
            plans.append({"guid": data["active_guid"], "name": data.get("active_name", "")})
        for plan in plans:
            self.power_combo.addItem(plan["name"], plan["guid"])
        index = self.power_combo.findData(data.get("active_guid", ""))
        if index >= 0:
            self.power_combo.setCurrentIndex(index)
        if not plans:
            self.power_combo.addItem("Power plans unavailable", "")

    def _run_plan_task(self, fn, start_text: str, ok_title: str):
        if self._busy:
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status(start_text, "accent")
        worker = self.win.start_task(fn, self._on_step,
                                     lambda s, r: self._on_plan_done(s, r, ok_title))
        if worker is None:
            self._set_busy(False)

    def _build_plan(self):
        self._run_plan_task(power_plan.build_and_activate,
                            "Building the %s plan..." % power_plan.PLAN_NAME,
                            "Power plan active")

    def _restore_plan(self):
        self._run_plan_task(power_plan.restore_previous,
                            "Switching back to the previous plan...",
                            "Previous plan restored")

    def _delete_plan(self):
        answer = QMessageBox.question(
            self, "Delete power plan?",
            "Delete the %s power plan? If it is active, Windows switches back "
            "to your previous plan first. You can create it again any time."
            % power_plan.PLAN_NAME,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._run_plan_task(power_plan.remove_plan, "Deleting the plan...",
                            "Power plan deleted")

    def _on_plan_done(self, status, result, ok_title: str):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Power plan change failed", "error")
            self._log(str(result), "error")
            self.win.toast(str(result), "error")
        else:
            self.op.set_status(ok_title, "ok")
            self._log(str(result), "ok")
            self.win.toast(str(result))
        self._refresh_plan_async()
        self._refresh_system_info()

    def _set_power_plan(self):
        guid = str(self.power_combo.currentData() or "")
        if not guid:
            self.win.toast("Choose an available power plan", "warn")
            return
        try:
            result = system_tools.set_power_plan(guid)
        except Exception as exc:
            QMessageBox.warning(self, "Power plan", str(exc))
            return
        self._log(result, "ok")
        self.win.toast(result)
        self._refresh_plan_async()
        self._refresh_system_info()

    # ------------------------------------------------------------------ tweaks
    def _layout_cards(self):
        while self.tweak_grid.count():
            self.tweak_grid.takeAt(0)
        shown = [
            tweak for tweak in system_tweaks.TWEAKS
            if self._category == "All" or tweak.category == self._category
        ]
        for card in self.cards.values():
            card.setVisible(False)
        for index, tweak in enumerate(shown):
            card = self.cards[tweak.id]
            card.setVisible(True)
            self.tweak_grid.addWidget(card, index // 2, index % 2)

    def _set_category(self, name: str):
        self._category = name
        for key, button in self.filter_buttons.items():
            button.setChecked(key == name)
        self._layout_cards()

    def _shown_cards(self) -> list[SystemTweakCard]:
        return [card for card in self.cards.values() if card.isVisibleTo(self.tweak_host)]

    def _select_shown(self):
        for card in self._shown_cards():
            card.check.setChecked(True)

    def _clear(self):
        for card in self.cards.values():
            card.check.setChecked(False)

    def _select_recommended(self):
        self._set_category("All")
        for tweak_id, card in self.cards.items():
            card.check.setChecked(tweak_id in system_tweaks.RECOMMENDED)
        self.win.toast("Selected %d recommended gaming tweaks" % len(system_tweaks.RECOMMENDED), "info")

    def _selected_ids(self) -> list[str]:
        return [tweak.id for tweak in system_tweaks.TWEAKS if self.cards[tweak.id].check.isChecked()]

    def _restore_toggled(self, checked: bool):
        self.state.set("safe_tweaks_restore_point", bool(checked))
        self.state.save_settings()

    def _refresh_tweak_states(self):
        if self._busy:
            return
        on = 0
        for tweak in system_tweaks.TWEAKS:
            state = system_tweaks.state(tweak)
            on += state == "On"
            self.cards[tweak.id].set_state(state)
        self.tweak_count.setText("%d of %d on" % (on, len(system_tweaks.TWEAKS)))
        count = system_tweaks.backup_count()
        self.sys_state.set_pill(
            "%d snapshot%s" % (count, "" if count == 1 else "s") if count else "Ready"
        )

    def _apply_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one tweak", "warn")
            return
        restore = self.restore_check.isChecked()
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying Windows tweaks...", "accent")
        self._log("Selected: %s" % ", ".join(
            system_tweaks.TWEAKS_BY_ID[i].title for i in ids), "step")

        def work(step):
            if restore:
                from ...core import registry
                ok, message = registry.create_restore_point(progress=step)
                step(message if ok else "Restore point skipped: " + message.splitlines()[0])
            return system_tweaks.apply_tweaks(ids, step)

        worker = self.win.start_task(work, self._on_step, self._on_tweaks_done)
        if worker is None:
            self._set_busy(False)

    def _revert_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one tweak", "warn")
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Reverting Windows tweaks...", "accent")
        worker = self.win.start_task(
            lambda step: system_tweaks.revert_tweaks(ids, step),
            self._on_step, self._on_tweaks_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_tweaks_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Windows tweak failed", "error")
            self._log(str(result), "error")
            self.win.toast("Windows tweaks were not changed", "error")
        else:
            self.op.set_status("Done", "ok")
            self._log(str(result), "ok")
            self.win.toast(str(result))
        self._refresh_tweak_states()
        self._refresh_system_info()

    # ------------------------------------------------------------------ startup
    def _refresh_startup(self):
        self._startup_loading = True
        try:
            self.startup_list.clear()
            items = system_tools.startup_items()
            for data in items:
                label = "%s   ·   %s" % (data.get("name", "Startup item"), data.get("source", ""))
                item = QListWidgetItem(label)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if data.get("enabled", True) else Qt.Unchecked)
                item.setData(Qt.UserRole, data)
                item.setToolTip(str(data.get("command", "")))
                self.startup_list.addItem(item)
            enabled = sum(1 for data in items if data.get("enabled", True))
            self.startup_count.setText("%d of %d start with Windows" % (enabled, len(items)))
            if not items:
                self.startup_list.addItem("No startup apps found.")
        except Exception as exc:
            self.startup_list.clear()
            self.startup_list.addItem("Could not read startup apps: %s" % exc)
        finally:
            self._startup_loading = False

    def _startup_toggled(self, item: QListWidgetItem):
        if self._startup_loading or item is None:
            return
        data = item.data(Qt.UserRole)
        if not isinstance(data, dict):
            return
        desired = item.checkState() == Qt.Checked
        if desired == bool(data.get("enabled", True)):
            return
        if self._busy:
            self._startup_loading = True
            try:
                item.setCheckState(Qt.Checked if data.get("enabled", True) else Qt.Unchecked)
            finally:
                self._startup_loading = False
            self.win.toast("Wait for the current operation to finish", "warn")
            return
        self._set_busy(True)
        self.op.set_status("Updating startup app...", "accent")
        self._log("Changing startup app %s..." % data.get("name", ""), "step")
        worker = self.win.start_task(
            lambda step: system_tools.set_startup_enabled(data, desired, step),
            self._on_step, self._on_startup_done,
        )
        if worker is None:
            self._set_busy(False)
            self._refresh_startup()

    def _on_startup_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Startup change failed", "error")
            self._log(str(result), "error")
            self.win.toast("Startup app was not changed", "error")
        else:
            self.op.set_status("Startup app updated", "ok")
            self._log(str(result), "ok")
            self.win.toast(str(result))
        self._refresh_startup()

    # ------------------------------------------------------------------ tools
    def _refresh_system_info(self):
        try:
            info = system_tools.system_info()
        except Exception as exc:
            self.sys_labels["os"].setText(str(exc))
            return
        for key in ("os", "cpu", "ram_total", "ram_available", "uptime", "power"):
            self.sys_labels[key].setText(str(info.get(key, "Unavailable")))
        self.sys_labels["admin"].setText("Administrator" if info.get("admin") else "Standard user")

    def _open_tool(self, key: str):
        try:
            target = system_tools.open_tool(key)
        except Exception as exc:
            QMessageBox.warning(self, "Windows tool", str(exc))
            return
        self._log("Opened Windows tool: %s" % target, "step")

    def _create_restore_point(self):
        if self._busy:
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Creating a restore point...", "accent")

        def work(step):
            from ...core import registry
            ok, message = registry.create_restore_point(progress=step)
            if not ok:
                raise RuntimeError(message)
            return message

        worker = self.win.start_task(work, self._on_step, self._on_restore_point_done)
        if worker is None:
            self._set_busy(False)

    def _on_restore_point_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Restore point not created", "error")
            self._log(str(result), "error")
            self.win.toast("Windows did not create a restore point", "error")
            return
        self.op.set_status("Restore point created", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))

    # ------------------------------------------------------------------ shared
    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        for name in (
            "plan_btn", "power_set_btn", "power_combo", "apply_btn", "revert_btn",
            "select_btn", "clear_btn", "recommend_btn", "startup_refresh_btn",
            "startup_list", "restore_point_btn",
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(not busy)
        if busy:
            self.plan_back_btn.setEnabled(False)
            self.plan_delete_btn.setEnabled(False)
        for card in self.cards.values():
            card.check.setEnabled(not busy)

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)
