"""Optimizer + Tools page: real, reversible Windows/GameLoop tweaks."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSizePolicy, QTabWidget,
    QVBoxLayout, QWidget,
)

from ...engine import optimizer, system_tools, system_tweaks
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class TweakCard(Panel):
    def __init__(self, tweak: optimizer.Tweak, page, parent=None):
        super().__init__(parent)
        self.tweak = tweak
        self.page = page
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body = self.body()
        body.setSpacing(6)

        head = QHBoxLayout()
        category = QLabel(tweak.category)
        category.setObjectName("eyebrow")
        category.setFont(font_for(7.4, 800, spacing=1.2))
        head.addWidget(category)
        head.addStretch(1)
        self.status = Pill("Checking")
        head.addWidget(self.status)
        body.addLayout(head)

        title = QLabel(tweak.title)
        title.setFont(font_for(10.4, 800, spacing=0.1))
        title.setWordWrap(True)
        body.addWidget(title)

        desc = QLabel(tweak.description)
        desc.setObjectName("sub")
        desc.setFont(font_for(8.4, 500))
        desc.setWordWrap(True)
        desc.setMinimumHeight(58)
        body.addWidget(desc)

        foot = QHBoxLayout()
        self.check = QCheckBox("SELECT")
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.setFont(font_for(8.2, 700))
        foot.addWidget(self.check)
        foot.addStretch(1)
        if tweak.needs_admin:
            admin = QLabel("UAC")
            admin.setObjectName("faint")
            admin.setFont(font_for(7.6, 700))
            admin.setToolTip("This option needs one Windows administrator prompt.")
            foot.addWidget(admin)
        body.addLayout(foot)

    def set_state(self, state: str):
        text = {
            "applied": "Applied",
            "external": "Applied externally",
            "partial": "Partial",
            "off": "Off",
        }.get(state, "Off")
        self.status.set_pill(text)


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
        risk = QLabel("%s risk%s" % (
            tweak.risk, " | UAC" if tweak.needs_admin else ""
        ))
        risk.setObjectName("faint")
        risk.setFont(font_for(7.2, 600))
        foot.addWidget(risk)
        foot.addStretch(1)
        body.addLayout(foot)

    def set_state(self, state: str):
        self.status.set_pill(state)


class OptimizePage(BasePage):
    nav_id = "optimize"
    title = "Optimizer + Tools"
    subtitle = "Reversible GameLoop tweaks, Windows optimizations and system tools"

    def __init__(self, win):
        super().__init__(win)
        self.cards: dict[str, TweakCard] = {}
        self.system_cards: dict[str, SystemTweakCard] = {}
        self._startup_loading = False
        self._busy = False
        self._build_ui()
        self._refresh_states()

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "WINDOWS OPTIMIZER",
            "Safe, reversible GameLoop and Windows tweaks for priority, GPU "
            "preferences, latency and background overhead.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_options())
        lay.addWidget(self._build_windows())
        lay.addWidget(self._build_actions())
        self.op = OperationPanel("OPTIMIZE LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.scroll = scroll

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(6)
        eyebrow = QLabel("SYSTEM PROFILE")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        left.addWidget(eyebrow)
        title = QLabel("Make Windows give the game a fair turn.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(19.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)
        copy = QLabel(
            "These are documented Windows and GameLoop registry values: CPU/GPU "
            "priority, DirectX preferences, the multimedia scheduler, Game DVR "
            "and Delivery Optimization. No anti-cheat, root, injection or "
            "unknown property is used.\n\n"
            "Each option saves its exact previous value first. Revert restores "
            "it or removes the value if it did not exist before."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.0, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)

        self.virt_label = QLabel("Virtualization: checking Windows...")
        self.virt_label.setObjectName("faint")
        self.virt_label.setFont(font_for(8.4, 500))
        self.virt_label.setWordWrap(True)
        left.addWidget(self.virt_label)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(7)
        right.addStretch(1)
        self.state_pill = Pill("Real registry")
        right.addWidget(self.state_pill, 0, Qt.AlignHCenter)
        self.backup_note = QLabel("No saved optimization backups yet.")
        self.backup_note.setObjectName("faint")
        self.backup_note.setFont(font_for(8.2, 500))
        self.backup_note.setWordWrap(True)
        self.backup_note.setAlignment(Qt.AlignCenter)
        right.addWidget(self.backup_note)
        right.addStretch(1)
        row.addLayout(right)
        body = panel.body()
        body.addLayout(row)

        self.restore_check = QCheckBox(
            "Create a System Restore point first (recommended)"
        )
        self.restore_check.setChecked(
            bool(self.state.get("optimizer_restore_point", True))
        )
        self.restore_check.toggled.connect(self._restore_toggled)
        body.addWidget(self.restore_check)
        return panel

    def _build_options(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("OPTIONS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        hint = QLabel("Select the rows you want, then choose APPLY SELECTED or REVERT SELECTED")
        hint.setObjectName("faint")
        hint.setFont(font_for(8.0, 500))
        head.addWidget(hint)
        body.addLayout(head)
        body.addWidget(h_line())

        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(9)
        for index, tweak in enumerate(optimizer.TWEAKS):
            card = TweakCard(tweak, self)
            self.cards[tweak.id] = card
            grid.addWidget(card, index // 2, index % 2)
        body.addWidget(host)
        return panel

    def _build_windows(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        eyebrow = QLabel("WINDOWS OPTIMIZER & TOOLS")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(eyebrow)
        head.addStretch(1)
        self.sys_state = Pill("Checking")
        head.addWidget(self.sys_state)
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
            row, column = divmod(index, 4)
            info.addWidget(label, row, column * 2)
            info.addWidget(value, row, column * 2 + 1)
            self.sys_labels[key] = value
        body.addLayout(info)
        body.addSpacing(4)

        self.win_tabs = QTabWidget()
        self.win_tabs.addTab(self._build_system_tweaks_tab(), "Safe tweaks")
        self.win_tabs.addTab(self._build_startup_tab(), "Startup apps")
        self.win_tabs.addTab(self._build_tools_tab(), "Windows tools")
        body.addWidget(self.win_tabs)
        return panel

    def _build_system_tweaks_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)
        note = QLabel(
            "These are documented Windows values. Applying snapshots the exact "
            "previous value; reverting restores it or removes it. HKLM options "
            "use one UAC prompt."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        layout.addWidget(note)

        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)
        for index, tweak in enumerate(system_tweaks.TWEAKS):
            card = SystemTweakCard(tweak)
            self.system_cards[tweak.id] = card
            grid.addWidget(card, index // 2, index % 2)
        layout.addWidget(host)

        row = QHBoxLayout()
        self.sys_apply_btn = GlowButton("APPLY WINDOWS TWEAKS", size=(230, 42))
        self.sys_apply_btn.clicked.connect(self._apply_system_selected)
        row.addWidget(self.sys_apply_btn)
        self.sys_revert_btn = self._tool_button("REVERT WINDOWS TWEAKS")
        self.sys_revert_btn.clicked.connect(self._revert_system_selected)
        row.addWidget(self.sys_revert_btn)
        self.sys_select_btn = self._tool_button("SELECT ALL")
        self.sys_select_btn.clicked.connect(self._select_all_system)
        row.addWidget(self.sys_select_btn)
        self.sys_clear_btn = self._tool_button("CLEAR")
        self.sys_clear_btn.clicked.connect(self._clear_system)
        row.addWidget(self.sys_clear_btn)
        row.addStretch(1)
        layout.addLayout(row)
        return tab

    def _build_startup_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)
        note = QLabel(
            "Check an item to enable it, uncheck to disable it. Registry items "
            "are moved to a local disabled list so they can be restored; "
            "startup shortcuts are renamed with a .disabled suffix. HKLM items "
            "use one UAC prompt."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.startup_list = QListWidget()
        self.startup_list.setMinimumHeight(180)
        self.startup_list.itemChanged.connect(self._startup_toggled)
        layout.addWidget(self.startup_list)
        row = QHBoxLayout()
        self.startup_refresh_btn = self._tool_button("REFRESH STARTUP LIST")
        self.startup_refresh_btn.clicked.connect(self._refresh_startup)
        row.addWidget(self.startup_refresh_btn)
        task_btn = self._tool_button("OPEN TASK MANAGER")
        task_btn.clicked.connect(lambda: self._open_tool("startup"))
        row.addWidget(task_btn)
        row.addStretch(1)
        layout.addLayout(row)
        return tab

    def _build_tools_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(8)
        note = QLabel(
            "These buttons open built-in Windows tools. They do not disable "
            "services or delete files automatically."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.0, 500))
        note.setWordWrap(True)
        layout.addWidget(note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)
        tools = (
            ("scheduled", "Task Scheduler"), ("apps", "Installed apps"),
            ("power", "Power options"), ("restore", "System Restore"),
            ("cleanup", "Disk Cleanup"), ("device", "Device Manager"),
            ("update", "Windows Update"), ("storage", "Storage settings"),
            ("startup_folder", "Startup folder"), ("services", "Services"),
        )
        for index, (key, label) in enumerate(tools):
            button = self._tool_button(label.upper())
            button.clicked.connect(lambda _checked=False, k=key: self._open_tool(k))
            grid.addWidget(button, index // 2, index % 2)
        layout.addLayout(grid)

        power_row = QHBoxLayout()
        power_label = QLabel("POWER PLAN")
        power_label.setObjectName("eyebrow")
        power_label.setFont(font_for(7.6, 800, spacing=1.2))
        power_row.addWidget(power_label)
        self.power_combo = QComboBox()
        self.power_combo.setMinimumWidth(260)
        power_row.addWidget(self.power_combo, 1)
        power_btn = self._tool_button("SET ACTIVE")
        power_btn.clicked.connect(self._set_power_plan)
        power_row.addWidget(power_btn)
        layout.addLayout(power_row)
        return tab

    @staticmethod
    def _tool_button(text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.setMinimumHeight(34)
        button.setFont(font_for(8.0, 700))
        return button

    def _build_actions(self) -> QWidget:
        panel = Panel(row=True)
        body = panel.body()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.apply_btn = GlowButton("APPLY SELECTED", size=(210, 46))
        self.apply_btn.clicked.connect(self._apply_selected)
        row.addWidget(self.apply_btn)
        self.revert_btn = QPushButton("REVERT SELECTED")
        self.revert_btn.setObjectName("ghost")
        self.revert_btn.setCursor(Qt.PointingHandCursor)
        self.revert_btn.setMinimumHeight(42)
        self.revert_btn.clicked.connect(self._revert_selected)
        row.addWidget(self.revert_btn)
        self.refresh_btn = QPushButton("REFRESH STATUS")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(42)
        self.refresh_btn.clicked.connect(self._refresh_states)
        row.addWidget(self.refresh_btn)
        self.select_btn = QPushButton("SELECT ALL")
        self.select_btn.setObjectName("ghost")
        self.select_btn.setCursor(Qt.PointingHandCursor)
        self.select_btn.setMinimumHeight(42)
        self.select_btn.clicked.connect(self._select_all)
        row.addWidget(self.select_btn)
        self.clear_btn = QPushButton("CLEAR")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setMinimumHeight(42)
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        body.addLayout(row)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        self._refresh_states()
        self._refresh_virtualization()
        self._refresh_system_info()
        self._refresh_startup()
        self._refresh_power_plans()

    def _restore_toggled(self, checked: bool):
        self.state.set("optimizer_restore_point", bool(checked))
        self.state.save_settings()

    def _refresh_states(self):
        if self._busy:
            return
        for tweak in optimizer.TWEAKS:
            self.cards[tweak.id].set_state(optimizer.tweak_state(tweak.id))
        backups = optimizer.registry.load_backups().get("tweaks", {})
        count = len(backups) if isinstance(backups, dict) else 0
        if count:
            self.backup_note.setText(
                "%d option%s has saved previous values. Revert restores them."
                % (count, "" if count == 1 else "s")
            )
        else:
            self.backup_note.setText("No saved optimization backups yet.")
        self.state_pill.set_pill("Reversible")
        self._refresh_system_states()

    def _refresh_virtualization(self):
        self.virt_label.setText(
            "Virtualization: " + optimizer.virtualization_status()
        )

    # ------------------------------------------------------------------ Windows toolkit
    def _refresh_system_states(self):
        if not getattr(self, "system_cards", None):
            return
        for tweak in system_tweaks.TWEAKS:
            self.system_cards[tweak.id].set_state(system_tweaks.state(tweak))
        count = system_tweaks.backup_count()
        if count:
            self.sys_state.set_pill("%d snapshot%s" % (
                count, "" if count == 1 else "s"
            ))
        else:
            self.sys_state.set_pill("Ready")

    def _refresh_system_info(self):
        if not getattr(self, "sys_labels", None):
            return
        try:
            info = system_tools.system_info()
        except Exception as exc:
            self.sys_labels["os"].setText(str(exc))
            return
        for key in ("os", "cpu", "ram_total", "ram_available", "uptime", "power"):
            self.sys_labels[key].setText(str(info.get(key, "Unavailable")))
        self.sys_labels["admin"].setText(
            "Administrator" if info.get("admin") else "Standard user"
        )

    def _refresh_startup(self):
        if not hasattr(self, "startup_list"):
            return
        self._startup_loading = True
        try:
            self.startup_list.clear()
            items = system_tools.startup_items()
            for data in items:
                label = "%s  [%s]" % (
                    data.get("name", "Startup item"), data.get("source", "")
                )
                item = QListWidgetItem(label)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.Checked if data.get("enabled", True) else Qt.Unchecked
                )
                item.setData(Qt.UserRole, data)
                item.setToolTip(str(data.get("command", "")))
                self.startup_list.addItem(item)
            if not items:
                self.startup_list.addItem("No startup items found.")
        except Exception as exc:
            self.startup_list.clear()
            self.startup_list.addItem("Could not read startup items: %s" % exc)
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
                item.setCheckState(
                    Qt.Checked if data.get("enabled", True) else Qt.Unchecked
                )
            finally:
                self._startup_loading = False
            self.win.toast("Wait for the current operation to finish", "warn")
            return
        self._set_busy(True)
        self.op.set_status("Updating startup item...", "accent")
        self._log("Changing startup item %s..." % data.get("name", ""), "step")
        self._set_busy(True)
        worker = self.win.start_task(
            lambda step: system_tools.set_startup_enabled(data, desired, step),
            self._on_step, self._on_startup_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_startup_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Startup change failed", "error")
            self._log(str(result), "error")
            self.win.toast("Startup item was not changed", "error")
            self._refresh_startup()
            return
        self.op.set_status("Startup item updated", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_startup()

    def _refresh_power_plans(self):
        if not hasattr(self, "power_combo"):
            return
        try:
            plans = system_tools.power_plans()
            active = system_tools.active_power_plan()
        except Exception:
            plans, active = [], {}
        self.power_combo.clear()
        for plan in plans:
            self.power_combo.addItem(plan["name"], plan["guid"])
        if not plans:
            self.power_combo.addItem("Power plans unavailable", "")
        active_guid = active.get("guid", "")
        index = self.power_combo.findData(active_guid)
        if index >= 0:
            self.power_combo.setCurrentIndex(index)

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
        self._refresh_power_plans()

    def _open_tool(self, key: str):
        try:
            target = system_tools.open_tool(key)
        except Exception as exc:
            QMessageBox.warning(self, "Windows tool", str(exc))
            return
        self._log("Opened Windows tool: %s" % target, "step")

    def _selected_system_ids(self) -> list[str]:
        return [
            tweak.id for tweak in system_tweaks.TWEAKS
            if self.system_cards[tweak.id].check.isChecked()
        ]

    def _select_all_system(self):
        for card in self.system_cards.values():
            card.check.setChecked(True)

    def _clear_system(self):
        for card in self.system_cards.values():
            card.check.setChecked(False)

    def _apply_system_selected(self):
        if self._busy:
            return
        ids = self._selected_system_ids()
        if not ids:
            self.win.toast("Select at least one Windows tweak", "warn")
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying Windows tweaks...", "accent")
        self._log("Selected Windows tweaks: %s" % ", ".join(
            system_tweaks.TWEAKS_BY_ID[i].title for i in ids), "step")
        worker = self.win.start_task(
            lambda step: system_tweaks.apply_tweaks(ids, step),
            self._on_step, self._on_system_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _revert_system_selected(self):
        if self._busy:
            return
        ids = self._selected_system_ids()
        if not ids:
            self.win.toast("Select at least one Windows tweak", "warn")
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Reverting Windows tweaks...", "accent")
        worker = self.win.start_task(
            lambda step: system_tweaks.revert_tweaks(ids, step),
            self._on_step, self._on_system_revert_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_system_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Windows tweak failed", "error")
            self._log(str(result), "error")
            self.win.toast("Windows tweaks were not applied", "error")
            self._refresh_system_states()
            return
        self.op.set_status("Windows tweaks applied", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_system_states()
        self._refresh_system_info()

    def _on_system_revert_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Windows revert failed", "error")
            self._log(str(result), "error")
            self.win.toast("Windows tweaks were not reverted", "error")
            self._refresh_system_states()
            return
        self.op.set_status("Windows tweaks reverted", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_system_states()
        self._refresh_system_info()

    def _selected_ids(self) -> list[str]:
        return [
            tweak.id for tweak in optimizer.TWEAKS
            if self.cards[tweak.id].check.isChecked()
        ]

    def _select_all(self):
        for card in self.cards.values():
            card.check.setChecked(True)

    def _clear(self):
        for card in self.cards.values():
            card.check.setChecked(False)

    # ------------------------------------------------------------------ actions
    def _apply_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one optimization option", "warn")
            return
        restore = self.restore_check.isChecked()
        if restore:
            answer = QMessageBox.question(
                self, "Create a restore point?",
                "Windows will ask for administrator permission to create a "
                "System Restore point, then the selected tweaks may ask again "
                "if they touch HKLM.\n\nContinue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Applying selected options...", "accent")
        self._log("Selected: %s" % ", ".join(
            optimizer.TWEAK_MAP[i].title for i in ids), "step")
        worker = self.win.start_task(
            lambda step: optimizer.apply_tweaks(
                ids, step, restore_point_first=restore),
            self._on_step, self._on_apply_done,
        )
        if worker is None:
            self._set_busy(False)

    def _revert_selected(self):
        if self._busy:
            return
        ids = self._selected_ids()
        if not ids:
            self.win.toast("Select at least one optimization option", "warn")
            return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Reverting selected options...", "accent")
        worker = self.win.start_task(
            lambda step: optimizer.revert_tweaks(ids, step),
            self._on_step, self._on_revert_done,
        )
        if worker is None:
            self._set_busy(False)

    def _on_step(self, text: str):
        self.op.add(text, "step")
        self.op.set_status(text, "accent")

    def _on_apply_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Apply failed", "error")
            self._log(str(result), "error")
            self.win.toast("Optimization was not applied", "error")
            QMessageBox.warning(self, "Optimization not applied", str(result))
            self._refresh_states()
            return
        self.op.set_status("Applied and verified", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_states()

    def _on_revert_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.op.set_status("Revert failed", "error")
            self._log(str(result), "error")
            self.win.toast("The previous values were not restored", "error")
            QMessageBox.warning(self, "Revert failed", str(result))
            self._refresh_states()
            return
        self.op.set_status("Previous values restored", "ok")
        self._log(str(result), "ok")
        self.win.toast(str(result))
        self._refresh_states()

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self.apply_btn.setEnabled(not busy)
        self.revert_btn.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.select_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)
        for card in self.cards.values():
            card.check.setEnabled(not busy)
        for name in (
            "sys_apply_btn", "sys_revert_btn", "sys_select_btn", "sys_clear_btn",
            "startup_refresh_btn", "startup_list", "power_combo",
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(not busy)
        for card in self.system_cards.values():
            card.check.setEnabled(not busy)
            card.setEnabled(not busy)

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)
