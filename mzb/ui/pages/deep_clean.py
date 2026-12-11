"""Deep Clean — safe temp/cache cleanup plus an optional user-selected folder.

The page never invents a result: every row is measured before and after the
cleanup, and locked or permission-protected files are reported as skipped.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ...engine import cleaner
from ..widgets import (
    OperationPanel, Panel, Pill, SectionTitle, font_for, h_line,
)
from . import BasePage, page_root


class CleanRow(Panel):
    """One safe cleanup location with its real measured size."""

    def __init__(self, target: cleaner.CleanTarget, parent=None):
        super().__init__(parent=parent, row=True)
        self.target = target
        self.body().setSpacing(3)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel(target.label)
        title.setFont(font_for(9.5, 700))
        title.setWordWrap(True)
        head.addWidget(title, 1)
        self.pill = Pill("—")
        head.addWidget(self.pill)
        self.body().addLayout(head)

        if target.path is not None:
            path_text = str(target.path)
        elif target.kind == "recycle":
            path_text = "All drives · deleted files"
        else:
            path_text = "Windows DNS client · system cache"
        self.path_label = QLabel(path_text)
        self.path_label.setObjectName("faint")
        self.path_label.setFont(font_for(7.7, 500, mono=True))
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body().addWidget(self.path_label)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.detail_label = QLabel(target.note)
        self.detail_label.setObjectName("faint")
        self.detail_label.setFont(font_for(7.8, 500))
        self.detail_label.setWordWrap(True)
        self.detail_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        foot.addWidget(self.detail_label, 1)
        self.size_label = QLabel("—")
        self.size_label.setFont(font_for(10.2, 800, mono=True))
        self.size_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        foot.addWidget(self.size_label)
        self.body().addLayout(foot)

    def set_scanning(self):
        self.pill.set_pill("Working")
        self.size_label.setText("…")
        self.detail_label.setText("Calculating size…")

    def set_scan(self, scan: cleaner.ScanResult):
        if scan.target.kind == "recycle":
            self.pill.set_pill("Ready")
            self.size_label.setText("All drives")
            self.detail_label.setText(scan.target.note)
            return
        if scan.target.kind == "dns":
            self.pill.set_pill("Ready")
            self.size_label.setText("System")
            self.detail_label.setText(scan.target.note)
            return
        if not scan.exists:
            self.pill.set_pill("Not found")
            self.size_label.setText("—")
            self.detail_label.setText("Not present on this PC.")
            return
        if scan.error:
            self.pill.set_pill("Check")
            self.size_label.setText("—")
            self.detail_label.setText(scan.error)
            return
        self.size_label.setText(cleaner.human_size(scan.size))
        if scan.errors:
            self.pill.set_pill("Limited")
        elif scan.files == 0 and scan.size == 0:
            self.pill.set_pill("Clean")
        else:
            self.pill.set_pill("Ready")
        detail = "%d file%s · %d folder%s" % (
            scan.files, "" if scan.files == 1 else "s",
            scan.folders, "" if scan.folders == 1 else "s",
        )
        if scan.errors:
            detail += " · access limited"
        self.detail_label.setText(detail)

    def set_result(self, result: cleaner.CleanResult):
        if result.target.kind in ("recycle", "dns"):
            if result.ok:
                self.pill.set_pill(
                    "Emptied" if result.target.kind == "recycle" else "Flushed"
                )
                self.size_label.setText("—")
                self.detail_label.setText(
                    "Recycle Bin emptied." if result.target.kind == "recycle"
                    else "DNS resolver cache flushed."
                )
            else:
                self.pill.set_pill("Error")
                self.size_label.setText("—")
                self.detail_label.setText(result.error or "The action failed.")
            return
        self.size_label.setText(cleaner.human_size(result.remaining_size))
        if result.ok:
            self.pill.set_pill("Clean")
            self.detail_label.setText(
                "Removed %s in %d files." % (
                    cleaner.human_size(result.removed_size),
                    result.removed_files,
                )
            )
        else:
            self.pill.set_pill("Skipped")
            self.detail_label.setText(
                result.error or "Some files are in use and were skipped."
            )


class DeepCleanPage(BasePage):
    nav_id = "clean"
    title = "Deep Clean"
    subtitle = "Safe temp, cache and Recycle Bin cleanup · optional folder cleanup"

    def __init__(self, win):
        super().__init__(win)
        self._targets = cleaner.standard_targets()
        self._rows: dict[str, CleanRow] = {}
        self._scans: dict[str, cleaner.ScanResult] = {}
        self._busy = False
        self._scan_ready = False
        self._scan_started = False
        self._total_bytes = 0
        self._total_files = 0
        self._selected_path = ""
        self._selected_target: cleaner.CleanTarget | None = None
        self._selected_scan: cleaner.ScanResult | None = None
        self.auto_scan = True
        self._build_ui()
        self._set_busy(False)

    # ------------------------------------------------------------------ build
    def _build_ui(self):
        content, lay, scroll = page_root()
        lay.addWidget(SectionTitle(
            "DEEP CLEAN",
            "Empty the Recycle Bin, flush the DNS cache and remove temporary "
            "files and safe caches. Personal files, game saves and backups are "
            "never included.",
        ))
        lay.addWidget(self._build_hero())
        lay.addWidget(self._build_locations())
        lay.addWidget(self._build_folder_panel())

        self.op = OperationPanel("DEEP CLEAN LOG")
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
        eyebrow = QLabel("SYSTEM CLEANUP")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setFont(font_for(7.8, 800, spacing=1.5))
        left.addWidget(eyebrow)

        title = QLabel("Reclaim space without touching your files.")
        title.setObjectName("sectionTitle")
        title.setFont(font_for(20.0, 800))
        title.setWordWrap(True)
        left.addWidget(title)

        copy = QLabel(
            "“Clean all” scans the fixed safe list below, reports how much is "
            "reclaimable, and then deletes only those temporary files and "
            "caches. It also empties the Recycle Bin and flushes the DNS "
            "resolver cache.\n\n"
            "The selected-folder tool is separate and always asks before "
            "permanently deleting a folder's contents."
        )
        copy.setObjectName("sub")
        copy.setFont(font_for(9.2, 500))
        copy.setWordWrap(True)
        left.addWidget(copy)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        right.addStretch(1)
        total_eyebrow = QLabel("RECLAIMABLE")
        total_eyebrow.setObjectName("eyebrow")
        total_eyebrow.setFont(font_for(7.6, 800, spacing=1.4))
        total_eyebrow.setAlignment(Qt.AlignCenter)
        right.addWidget(total_eyebrow)

        self.total_label = QLabel("—")
        self.total_label.setFont(font_for(30.0, 800, spacing=1.0))
        self.total_label.setAlignment(Qt.AlignCenter)
        right.addWidget(self.total_label)

        self.total_sub = QLabel("Run a scan to calculate")
        self.total_sub.setObjectName("faint")
        self.total_sub.setFont(font_for(8.2, 500))
        self.total_sub.setAlignment(Qt.AlignCenter)
        right.addWidget(self.total_sub)

        self.clean_btn = QPushButton("Clean all")
        self.clean_btn.setObjectName("danger")
        self.clean_btn.setCursor(Qt.PointingHandCursor)
        self.clean_btn.setMinimumSize(286, 58)
        self.clean_btn.setFont(font_for(10.4, 800, spacing=0.4))
        self.clean_btn.clicked.connect(self._clean_all_clicked)
        right.addWidget(self.clean_btn)

        self.refresh_btn = QPushButton("Refresh sizes")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumHeight(36)
        self.refresh_btn.setFont(font_for(8.4, 700))
        self.refresh_btn.clicked.connect(self._refresh_clicked)
        right.addWidget(self.refresh_btn)
        right.addStretch(1)
        row.addLayout(right)

        panel.body().addLayout(row)
        return panel

    def _build_locations(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        head = QHBoxLayout()
        label = QLabel("SAFE CLEANUP LOCATIONS")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.scan_pill = Pill("Not scanned")
        head.addWidget(self.scan_pill)
        body.addLayout(head)

        note = QLabel(
            "These are the only locations “Clean all” can write to. Files that "
            "are not part of these caches are left alone."
        )
        note.setObjectName("faint")
        note.setFont(font_for(8.2, 500))
        note.setWordWrap(True)
        body.addWidget(note)
        body.addWidget(h_line())

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for index, target in enumerate(self._targets):
            row = CleanRow(target)
            self._rows[target.key] = row
            grid.addWidget(row, index // 2, index % 2)
        body.addLayout(grid)
        return panel

    def _build_folder_panel(self) -> QWidget:
        panel = Panel()
        body = panel.body()

        head = QHBoxLayout()
        label = QLabel("CLEAN A SELECTED FOLDER")
        label.setObjectName("eyebrow")
        label.setFont(font_for(7.8, 800, spacing=1.4))
        head.addWidget(label)
        head.addStretch(1)
        self.folder_pill = Pill("No folder")
        head.addWidget(self.folder_pill)
        body.addLayout(head)

        note = QLabel(
            "Choose a folder and the tool will delete every file and subfolder "
            "inside it. The folder itself stays. This is permanent and is not "
            "sent to the Recycle Bin, so select carefully."
        )
        note.setObjectName("sub")
        note.setFont(font_for(8.6, 500))
        note.setWordWrap(True)
        body.addWidget(note)

        self.folder_path = QLabel("No folder selected")
        self.folder_path.setObjectName("faint")
        self.folder_path.setFont(font_for(8.2, 500, mono=True))
        self.folder_path.setWordWrap(True)
        self.folder_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.folder_path)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.folder_detail = QLabel("Nothing selected.")
        self.folder_detail.setObjectName("faint")
        self.folder_detail.setFont(font_for(8.0, 500))
        self.folder_detail.setWordWrap(True)
        self.folder_detail.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        foot.addWidget(self.folder_detail, 1)
        self.folder_size = QLabel("—")
        self.folder_size.setFont(font_for(10.0, 800, mono=True))
        self.folder_size.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        foot.addWidget(self.folder_size)
        body.addLayout(foot)
        body.addWidget(h_line())

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.choose_btn = QPushButton("Select folder")
        self.choose_btn.setObjectName("ghost")
        self.choose_btn.setCursor(Qt.PointingHandCursor)
        self.choose_btn.setMinimumHeight(38)
        self.choose_btn.clicked.connect(self._choose_folder)
        buttons.addWidget(self.choose_btn)

        self.clean_folder_btn = QPushButton("Clean selected folder")
        self.clean_folder_btn.setObjectName("danger")
        self.clean_folder_btn.setCursor(Qt.PointingHandCursor)
        self.clean_folder_btn.setMinimumHeight(38)
        self.clean_folder_btn.clicked.connect(self._clean_folder_clicked)
        buttons.addWidget(self.clean_folder_btn)
        buttons.addStretch(1)
        body.addLayout(buttons)
        return panel

    # ------------------------------------------------------------------ state
    def on_shown(self):
        if not self._scan_ready and not self._scan_started and not self._busy:
            if self.auto_scan:
                self._start_scan()

    def _set_busy(self, busy: bool):
        self._busy = bool(busy)
        self.op.set_busy(busy)
        self._update_buttons()

    def _update_buttons(self):
        if not hasattr(self, "clean_btn"):
            return
        self.clean_btn.setEnabled(not self._busy and self._scan_ready)
        self.refresh_btn.setEnabled(not self._busy)
        self.choose_btn.setEnabled(not self._busy)
        self.clean_folder_btn.setEnabled(
            not self._busy and self._selected_target is not None
            and self._selected_scan is not None
        )

    def _start_scan(self, clear_log: bool = True):
        if self._busy or self.win.is_busy:
            if self.win.is_busy:
                self.win.toast("Wait for the current operation to finish", "warn")
            return
        targets = list(self._targets)
        selected = self._selected_target
        if clear_log:
            self.op.clear()
        self._set_busy(True)
        self._scan_started = True
        self._scan_ready = False
        self.scan_pill.set_pill("Scanning")
        self.op.set_status("Scanning safe locations…", "accent")
        for row in self._rows.values():
            row.set_scanning()

        def work(step):
            scans = cleaner.scan_targets(targets, progress=step)
            selected_scan = None
            if selected is not None:
                step("Scanning selected folder…")
                selected_scan = cleaner.scan_target(selected)
            return scans, selected_scan

        worker = self.win.start_task(work, self._on_step, self._on_scan_done)
        if worker is None:
            self._scan_started = False
            self._scan_ready = False
            self._set_busy(False)
            self.scan_pill.set_pill("Not scanned")
            self.op.set_status("Busy", "warn")
            self._log(
                "Another operation is already running. Wait for it to finish.",
                "warn",
            )

    def _on_scan_done(self, status, result):
        self._set_busy(False)
        self._scan_started = False
        if status != "ok":
            self._scan_ready = False
            self.scan_pill.set_pill("Scan failed")
            self.op.set_status("Scan failed", "error")
            message = self._error_text(result)
            self._log(message, "error")
            self.win.toast("Deep Clean scan failed — see the log", "error")
            return

        scans, selected_scan = result
        self._scans = {}
        for scan in scans:
            self._scans[scan.target.key] = scan
            row = self._rows.get(scan.target.key)
            if row is not None:
                row.set_scan(scan)
        self._total_bytes = sum(
            scan.size for scan in scans if scan.target.path is not None
        )
        self._total_files = sum(
            scan.files for scan in scans if scan.target.path is not None
        )
        self.total_label.setText(cleaner.human_size(self._total_bytes))
        self.total_sub.setText(
            "%d files · %d locations" % (self._total_files, len(scans))
        )
        self.scan_pill.set_pill("Scanned")
        self._scan_ready = True
        self._selected_scan = selected_scan
        if selected_scan is not None:
            self._show_selected_scan(selected_scan)
        self.op.set_status("Scan complete", "ok")
        self._log(
            "Scanned %d locations: %s in %d files."
            % (
                len(scans), cleaner.human_size(self._total_bytes),
                self._total_files,
            ),
            "ok",
        )
        self._update_buttons()

    def _refresh_clicked(self):
        if self._busy:
            return
        self._start_scan()

    # ------------------------------------------------------------------ clean all
    def _clean_all_clicked(self):
        if self._busy:
            return
        if not self._scan_ready:
            self.win.toast("Sizes are still being scanned", "warn")
            if not self._scan_started:
                self._start_scan()
            return
        answer = QMessageBox.warning(
            self,
            "Clean all safe locations?",
            "This will empty the Recycle Bin, flush the DNS resolver cache and "
            "permanently delete files from the safe cleanup list.\n\n"
            "Estimated recoverable space: %s\n\n"
            "Close browsers and other apps first. Locked files are skipped and "
            "reported. Personal files, game saves and backups are not touched.\n\n"
            "Continue?" % cleaner.human_size(self._total_bytes),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Cleaning safe locations…", "accent")
        self._log(
            "Cleaning %d safe locations…" % len(self._targets), "step"
        )
        worker = self.win.start_task(
            lambda step: cleaner.clean_targets(self._targets, progress=step),
            self._on_step, self._on_clean_done,
        )
        if worker is None:
            self._set_busy(False)
            self.op.set_status("Busy", "warn")
            self._log(
                "Another operation is already running. Wait for it to finish.",
                "warn",
            )

    def _on_clean_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self._scan_ready = False
            self.scan_pill.set_pill("Scan again")
            self.op.set_status("Cleanup failed", "error")
            message = self._error_text(result)
            self._log(message, "error")
            self.win.toast("Deep Clean failed — see the log", "error")
            return

        results = result
        total_removed = 0
        remaining_bytes = 0
        remaining_files = 0
        failures = 0
        for item in results:
            row = self._rows.get(item.target.key)
            if row is not None:
                row.set_result(item)
            total_removed += item.removed_size
            if item.target.path is not None:
                remaining_bytes += item.remaining_size
                remaining_files += item.remaining_files
            if not item.ok:
                failures += 1
                self._log("%s: %s" % (item.target.label, item.error), "warn")
            else:
                if item.target.kind in ("recycle", "dns"):
                    self._log("%s: done." % item.target.label, "ok")
                else:
                    self._log(
                        "%s: removed %s in %d files."
                        % (
                            item.target.label,
                            cleaner.human_size(item.removed_size),
                            item.removed_files,
                        ),
                        "ok",
                    )

        self._total_bytes = remaining_bytes
        self._total_files = remaining_files
        self.total_label.setText(cleaner.human_size(remaining_bytes))
        self.total_sub.setText(
            "%d files remain · %d locations" % (remaining_files, len(results))
        )
        self._scan_ready = True
        self.scan_pill.set_pill("Partial" if failures else "Cleaned")
        self.op.set_status(
            "Cleanup finished with %d skipped" % failures if failures
            else "Cleanup complete",
            "warn" if failures else "ok",
        )
        self._log(
            "Cleanup finished: %s removed." % cleaner.human_size(total_removed),
            "ok",
        )
        if failures:
            self.win.toast(
                "Cleanup finished · some files were in use", "warn"
            )
        else:
            self.win.toast(
                "Deep clean complete · %s reclaimed" % cleaner.human_size(total_removed)
            )
        self._update_buttons()

    # ------------------------------------------------------------------ selected folder
    def _choose_folder(self):
        if self._busy:
            return
        start = self._selected_path or str(Path.home())
        path = QFileDialog.getExistingDirectory(
            self, "Select a folder to clean", start,
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if not path:
            return
        try:
            target = cleaner.selected_target(path)
        except cleaner.CleanError as exc:
            QMessageBox.warning(self, "Folder not allowed", str(exc))
            return
        self._selected_path = str(target.path)
        self._selected_target = target
        self._selected_scan = None
        self.folder_path.setText(self._selected_path)
        self.folder_path.setToolTip(self._selected_path)
        self.folder_pill.set_pill("Selected")
        self.folder_size.setText("Scanning…")
        self.folder_detail.setText("Reading the selected folder…")
        self._log("Selected folder: %s" % self._selected_path, "step")
        self._start_scan(clear_log=False)

    def _show_selected_scan(self, scan: cleaner.ScanResult | None):
        if scan is None or self._selected_target is None:
            return
        if not scan.exists:
            self.folder_pill.set_pill("Not found")
            self.folder_size.setText("—")
            self.folder_detail.setText("The selected folder no longer exists.")
            return
        if scan.error:
            self.folder_pill.set_pill("Check")
            self.folder_size.setText("—")
            self.folder_detail.setText(scan.error)
            return
        self.folder_size.setText(cleaner.human_size(scan.size))
        if scan.errors:
            self.folder_pill.set_pill("Limited")
        elif scan.files == 0 and scan.size == 0:
            self.folder_pill.set_pill("Empty")
        else:
            self.folder_pill.set_pill("Selected")
        self.folder_detail.setText(
            "%d file%s · %d folder%s inside"
            % (
                scan.files, "" if scan.files == 1 else "s",
                scan.folders, "" if scan.folders == 1 else "s",
            )
        )
        self._update_buttons()

    def _clean_folder_clicked(self):
        if self._busy:
            return
        target = self._selected_target
        if target is None:
            self.win.toast("Select a folder first", "warn")
            return
        if self._selected_scan is None:
            self.win.toast("The selected folder is still being scanned", "warn")
            self._start_scan(clear_log=False)
            return
        size = self._selected_scan.size
        answer = QMessageBox.warning(
            self,
            "Permanently delete the folder contents?",
            "This will permanently delete every file and subfolder inside:\n\n"
            "%s\n\n"
            "Measured contents: %s\n\n"
            "The selected folder itself will remain. This action is permanent "
            "and is not sent to the Recycle Bin.\n\n"
            "Continue?" % (target.path, cleaner.human_size(size)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.op.clear()
        self._set_busy(True)
        self.op.set_status("Cleaning selected folder…", "accent")
        self._log("Cleaning %s…" % target.path, "step")
        worker = self.win.start_task(
            lambda step: cleaner.clean_target(target, progress=step),
            self._on_step, self._on_folder_clean_done,
        )
        if worker is None:
            self._set_busy(False)
            self.op.set_status("Busy", "warn")
            self._log(
                "Another operation is already running. Wait for it to finish.",
                "warn",
            )

    def _on_folder_clean_done(self, status, result):
        self._set_busy(False)
        if status != "ok":
            self.folder_pill.set_pill("Error")
            self.op.set_status("Folder cleanup failed", "error")
            message = self._error_text(result)
            self._log(message, "error")
            self.win.toast("Folder cleanup failed — see the log", "error")
            return

        self._selected_scan = cleaner.ScanResult(
            target=result.target, exists=True,
            files=result.remaining_files, size=result.remaining_size,
            errors=result.errors,
        )
        self.folder_size.setText(cleaner.human_size(result.remaining_size))
        if result.ok:
            self.folder_pill.set_pill("Clean")
            self.folder_detail.setText(
                "Removed %s in %d files."
                % (cleaner.human_size(result.removed_size), result.removed_files)
            )
            self.op.set_status("Folder cleaned", "ok")
            self.win.toast(
                "Folder cleaned · %s removed"
                % cleaner.human_size(result.removed_size)
            )
        else:
            self.folder_pill.set_pill("Skipped")
            self.folder_detail.setText(
                result.error or "Some files are in use and were skipped."
            )
            self.op.set_status("Folder cleanup skipped some files", "warn")
            self.win.toast("Folder cleanup skipped files that were in use", "warn")
        self._log(
            "Folder cleanup: %s removed in %d files."
            % (cleaner.human_size(result.removed_size), result.removed_files),
            "ok" if result.ok else "warn",
        )
        self._update_buttons()

    # ------------------------------------------------------------------ helpers
    def _on_step(self, text: str):
        self._log(text, "step")

    def _log(self, text: str, kind: str = "info"):
        self.op.add(text, kind)

    def _error_text(self, error) -> str:
        if isinstance(error, cleaner.CleanError):
            return str(error)
        return "%s: %s" % (type(error).__name__, error)
