"""RAM Cleaner page: measured working-set trim and optional standby purge."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from ...engine import ram_cleaner
from ..widgets import (
    GlowButton, OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class RamCleanerPage(BasePage):
    nav_id = "ram_cleaner"
    title = "RAM Cleaner"
    subtitle = "Measured working-set trim and optional standby purge"

    def __init__(self, win):
        super().__init__(win)
        self._busy = False
        self._status: ram_cleaner.MemoryStatus | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(7000)
        self._timer.timeout.connect(lambda: self._refresh_status(False))
        self._build_ui()
        self._set_busy(False)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "RAM CLEANER",
            "Real Windows memory measurements. The normal action trims "
            "working sets and never touches game or anti-cheat processes; the "
            "deep action purges the standby list and requires Administrator.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_stats())
        lay.addWidget(self._build_options())

        self.op = OperationPanel("RAM CLEANER LOG")
        lay.addWidget(self.op)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _build_hero(self) -> QWidget:
        panel = Panel()
        row = QHBoxLayout()
        row.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        eyebrow = QLabel("MEASURED MEMORY CLEANUP")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        left.addWidget(eyebrow)

        title = QLabel("Make room without closing your game.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(20.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)

        copy = QLabel(
            "Free Up RAM calls EmptyWorkingSet on accessible background "
            "processes and then reads Windows memory counters again. The app "
            "reports the actual delta, including a negative result if Windows "
            "reclaims pages immediately.\n\n"
            "GameLoop, AndroidEmulator, the foreground game and known "
            "anti-cheat processes are protected by default. Deep Clean uses "
            "the Windows standby-list API and is only available elevated."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.2, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        right.addStretch(1)
        label = QLabel("AVAILABLE NOW")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.6, 800, spacing=1.4))
        label.setAlignment(Qt.AlignCenter)
        right.addWidget(label)

        self.available_big = QLabel("-")
        self.available_big.setFont(font_for(28.0, 800, spacing=0.6))
        self.available_big.setAlignment(Qt.AlignCenter)
        right.addWidget(self.available_big)

        self.available_sub = QLabel("Press Refresh to measure")
        self.available_sub.setObjectName("faint")
        self.available_sub.setFont(font_for(8.2, 500))
        self.available_sub.setAlignment(Qt.AlignCenter)
        right.addWidget(self.available_sub)

        self.clean_btn = GlowButton("FREE UP RAM", size=(286, 54))
        self.clean_btn.clicked.connect(lambda: self._clean(False))
        right.addWidget(self.clean_btn)

        self.deep_btn = QPushButton("DEEP CLEAN (ADMIN)")
        self.deep_btn.setObjectName("ghost")
        self.deep_btn.setCursor(Qt.PointingHandCursor)
        self.deep_btn.setMinimumHeight(36)
        self.deep_btn.setFont(font_for(8.4, 700))
        self.deep_btn.clicked.connect(lambda: self._clean(True))
        right.addWidget(self.deep_btn)

        self.refresh_btn = QPushButton("REFRESH")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(34)
        self.refresh_btn.setFont(font_for(8.2, 700))
        self.refresh_btn.clicked.connect(lambda: self._refresh_status(True))
        right.addWidget(self.refresh_btn)
        right.addStretch(1)
        row.addLayout(right)

        panel.body().addLayout(row)
        return panel

    def _build_stats(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("LIVE MEMORY")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.state_pill = Pill("Measuring")
        head.addWidget(self.state_pill)
        body.addLayout(head)
        body.addWidget(h_line())

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.stat_values: dict[str, QLabel] = {}
        specs = (
            ("total", "TOTAL PHYSICAL"),
            ("available", "AVAILABLE"),
            ("used", "IN USE"),
            ("load", "MEMORY LOAD"),
        )
        for index, (key, caption) in enumerate(specs):
            box = Panel()
            box.setMinimumHeight(84)
            caption_label = QLabel(caption)
            caption_label.setObjectName("eyebrow")
            caption_label.setFont(font_for(7.2, 800, spacing=1.2))
            box.body().addWidget(caption_label)
            value = QLabel("-")
            value.setFont(font_for(17.0, 800))
            box.body().addWidget(value)
            self.stat_values[key] = value
            grid.addWidget(box, 0, index)
        body.addLayout(grid)
        return panel

    def _build_options(self) -> QWidget:
        panel = Panel()
        body = panel.body()
        head = QHBoxLayout()
        label = QLabel("PROTECTIONS & TOP PROCESSES")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        body.addLayout(head)

        self.protect_game = QCheckBox(
            "Protect GameLoop, emulator, foreground game and anti-cheat"
        )
        self.protect_game.setChecked(True)
        self.protect_game.setFont(font_for(8.8, 500))
        body.addWidget(self.protect_game)

        note = QLabel(
            "Windows does not expose a public API that guarantees a specific "
            "amount of freed RAM. This page shows the measured change only; "
            "it never claims a game FPS gain or an account-safety guarantee."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.2, 500))
        note.setWordWrap(True)
        body.addWidget(note)

        self.proc_log = QPlainTextEdit()
        self.proc_log.setReadOnly(True)
        self.proc_log.setMaximumBlockCount(16)
        self.proc_log.setMinimumHeight(130)
        self.proc_log.setMaximumHeight(180)
        self.proc_log.setFont(font_for(8.8, 500, mono=True))
        self.proc_log.setPlaceholderText("Refresh to list the largest working sets.")
        body.addWidget(self.proc_log)
        return panel

    # ------------------------------------------------------------------ lifecycle
    def on_shown(self):
        self._refresh_status(True)
        if not self._timer.isActive():
            self._timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    # ------------------------------------------------------------------ data
    def _refresh_status(self, with_processes: bool = False):
        if self._busy:
            return
        try:
            status = ram_cleaner.memory_status()
        except Exception as exc:
            self.state_pill.set_pill("Unreadable")
            self.available_big.setText("-")
            self.available_sub.setText(str(exc))
            self.op.set_status("Could not read memory", "error")
            return
        self._status = status
        self.state_pill.set_pill("Live")
        self.available_big.setText(ram_cleaner.human_size(status.available))
        self.available_sub.setText(
            "%d%% available of %s"
            % (status.available_percent, ram_cleaner.human_size(status.total))
        )
        self.stat_values["total"].setText(ram_cleaner.human_size(status.total))
        self.stat_values["available"].setText(
            ram_cleaner.human_size(status.available)
        )
        self.stat_values["used"].setText(ram_cleaner.human_size(status.used))
        self.stat_values["load"].setText("%d%%" % status.percent)
        if with_processes:
            try:
                rows = ram_cleaner.top_processes(8)
            except Exception:
                rows = []
            lines = []
            for row in rows:
                lines.append(
                    "%-28s %8.1f MB  PID %d"
                    % (row.name[:28], row.working_set_mb, row.pid)
                )
            self.proc_log.setPlainText(
                "\n".join(lines) or "No accessible processes."
            )
        self.op.set_status("Ready", "muted")

    def _clean(self, deep: bool):
        if self._busy:
            return
        if deep:
            if not ram_cleaner.is_admin():
                QMessageBox.information(
                    self,
                    "Administrator required",
                    "Deep Clean purges the Windows standby list and needs "
                    "Administrator rights. 7vxOptimizer stays non-elevated by "
                    "default. Use Free Up RAM for the normal measured cleanup.",
                )
                return
            answer = QMessageBox.question(
                self,
                "Deep clean memory?",
                "This purges the Windows standby page list. It does not delete "
                "personal files, but it can cause a short disk-read pause while "
                "Windows rebuilds caches.\n\nContinue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self._set_busy(True)
        self.op.clear()
        self.op.set_status("Cleaning", "accent")
        self.op.add(
            "Starting %s cleanup..." % ("deep" if deep else "working-set")
        )
        protect = self.protect_game.isChecked()
        worker = self.win.start_task(
            lambda step: ram_cleaner.clean_memory(
                deep=deep, protect_game=protect, progress=step
            ),
            lambda message: self.op.add(message, "step"),
            self._clean_done,
        )
        if worker is None:
            self._set_busy(False)
            self.op.set_status("Another task is running", "warn")

    def _clean_done(self, status: str, result):
        self._set_busy(False)
        if status != "ok" or not isinstance(result, ram_cleaner.CleanResult):
            self.op.set_status("Cleanup failed", "error")
            self.op.add(str(result), "error")
            self.win.toast("RAM cleanup failed", "error")
            return
        self.op.set_status("Done", "ok")
        self.op.add(result.summary, "ok")
        if result.protected:
            self.op.add(
                "Protected examples: %s" % ", ".join(result.protected),
                "muted",
            )
        for error in result.errors:
            self.op.add(error, "warn")
        self._refresh_status(True)
        self.win.toast(
            "RAM cleanup: %s available (%s)" % (
                ram_cleaner.human_size(result.after.available),
                result.freed_text,
            ),
            "ok" if not result.errors else "warn",
        )

    def _set_busy(self, busy: bool):
        self._busy = busy
        for button in (self.clean_btn, self.deep_btn, self.refresh_btn):
            button.setEnabled(not busy)
        self.op.set_busy(busy)
