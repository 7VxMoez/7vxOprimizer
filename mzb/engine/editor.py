"""High-level Active.sav workflows: connect, load, apply, backup, restore.

Every operation is explicit and verifiable:

    apply:   stop game -> pull -> parse -> timestamped backup -> patch
             -> push -> pull again & compare -> restart game

Nothing is written unless the save parses successfully and the original has
been stored and read back from disk.  If a write or verification fails, the
original bytes are pushed back and verified.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

from ..core import adb
from ..core.adb import ACTIVE_SAV_REMOTE, PACKAGE, AdbError, DeviceSession
from . import backups, sav


class EditorError(Exception):
    """A safe-to-show operation error, optionally carrying a backup path."""

    def __init__(self, message: str, backup_path: str = "", rollback_failed: bool = False):
        super().__init__(message)
        self.message = message
        self.backup_path = backup_path
        self.rollback_failed = rollback_failed


@dataclass
class ApplyResult:
    backup: backups.BackupInfo
    values: dict[str, int]
    restarted: bool
    size: int
    sha256: str


@dataclass
class RestoreResult:
    pre_restore_backup: backups.BackupInfo | None
    values: dict[str, int]
    restarted: bool


class ActiveEditor:
    def __init__(self, session: DeviceSession, state=None):
        self.session = session
        self.state = state

    # ------------------------------------------------------------------ helpers
    def _note(self, progress, text: str):
        if progress:
            progress(text)

    def _remember(self, key, value):
        if self.state is not None:
            try:
                self.state.set(key, value)
                self.state.save_settings()
            except Exception:
                pass

    def connect(self, progress=None) -> adb.DeviceInfo:
        prefer = ""
        if self.state is not None:
            prefer = str(self.state.get("last_serial", "") or "")
        info = self.session.connect(progress=progress, prefer_serial=prefer)
        self._remember("last_serial", info.serial)
        return info

    def ensure_connected(self, progress=None) -> None:
        if not self.session.connected:
            self.connect(progress=progress)

    def load(self, progress=None) -> dict:
        """Read the live save and return its six graphics values."""
        self.ensure_connected(progress)
        self._note(progress, "Refreshing device status…")
        self.session.refresh(progress=progress)
        if not self.session.save_exists:
            if self.session.save_access_error:
                raise EditorError(self.session.save_access_error)
            raise EditorError(
                "Active.sav was not found on the device.\n\n"
                "Launch PUBG Mobile once, finish loading into the lobby, then "
                "press Reload from device."
            )
        data = self.session.pull_save(progress=progress)
        try:
            parsed = sav.parse(data)
            values = parsed.values()
        except sav.SavError as exc:
            raise EditorError(
                "Active.sav was pulled, but it is not a safe, recognised save:\n\n%s"
                % exc
            )
        self._note(progress, "Read %s." % _format_summary(values))
        return {
            "values": values,
            "size": len(data),
            "sha256": sav.sha256(data),
            "game_running": self.session.game_running,
            "save_exists": self.session.save_exists,
            "device": self.session.info,
            "branch": parsed.branch,
            "engine": parsed.engine,
        }

    # ------------------------------------------------------------------ apply
    def apply(self, lobby: dict, battle: dict, progress=None) -> ApplyResult:
        target = _merge_selection(lobby, battle)
        sav.validate_selection(target)

        self.ensure_connected(progress)
        self._note(progress, "Checking device and game install…")
        self.session.refresh(progress=progress)
        if not self.session.package_found:
            raise EditorError(
                "PUBG Mobile Global (%s) is not installed on this device." % PACKAGE
            )
        if not self.session.save_exists:
            if self.session.save_access_error:
                raise EditorError(self.session.save_access_error)
            raise EditorError(
                "Active.sav was not found on the device. Launch PUBG Mobile once, "
                "finish loading the lobby, then try again."
            )

        self.session.force_stop(progress=progress)

        self._note(progress, "Reading the latest Active.sav…")
        original = self.session.pull_save(progress=progress)
        try:
            sav.parse(original).values()
        except sav.SavError as exc:
            raise EditorError(
                "The live Active.sav is not safe to modify, so nothing was changed:\n\n%s"
                % exc
            )

        self._note(progress, "Creating a timestamped backup…")
        try:
            backup = backups.create_backup(
                original, reason="before apply",
                device=self.session.info.serial if self.session.info else "",
            )
        except (OSError, sav.SavError) as exc:
            raise EditorError(
                "Could not create a verified backup, so nothing was written:\n\n%s" % exc
            )

        self._note(progress, "Applying Lobby + Battle graphics values…")
        try:
            patched = sav.patch(original, target)
        except sav.SavError as exc:
            raise EditorError(
                "The new values could not be written safely, so nothing was changed:\n\n%s"
                % exc, backup_path=backup.path,
            )

        try:
            self.session.push_save(patched, progress=progress)
            try:
                self.session.shell("sync", timeout=20, check=False)
            except Exception:
                pass
            time.sleep(0.3)

            self._note(progress, "Verifying the file on the device…")
            written = self.session.pull_save(progress=progress)
            if written != patched:
                raise EditorError(
                    "Verification failed: the file read back from the device does "
                    "not match what was written. Restoring the original save…",
                    backup_path=backup.path,
                )
        except EditorError as exc:
            self._rollback(original, backup, progress, exc.message)
            raise
        except (AdbError, OSError) as exc:
            self._rollback(original, backup, progress, str(exc))
            raise

        self._note(progress, "Restarting PUBG Mobile…")
        try:
            restarted = self.session.restart_game(progress=progress)
        except Exception:
            restarted = False
        if restarted:
            message = "Applied and restarted PUBG Mobile."
        else:
            message = (
                "Applied successfully, but PUBG Mobile did not appear in the "
                "process list within 15 seconds. Open it manually to use the new settings."
            )
        self._remember("last_apply", {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "backup": backup.path,
            "values": target,
            "restarted": restarted,
            "message": message,
        })
        self._note(progress, message)
        return ApplyResult(
            backup=backup, values=target, restarted=restarted,
            size=len(patched), sha256=sav.sha256(patched),
        )

    def _rollback(self, original: bytes, backup: backups.BackupInfo,
                  progress, reason: str) -> None:
        self._note(progress, "Rolling back to the original save…")
        try:
            self.session.push_save(original, progress=progress)
            try:
                self.session.shell("sync", timeout=20, check=False)
            except Exception:
                pass
            time.sleep(0.3)
            restored = self.session.pull_save(progress=progress)
            if restored != original:
                raise AdbError("The rolled-back file did not verify.")
        except Exception as exc:
            raise EditorError(
                "The operation failed (%s) and the automatic rollback also failed.\n\n"
                "Your verified backup is here:\n%s\n\n"
                "Open BACKUP & RESTORE and restore it manually."
                % (reason, backup.path),
                backup_path=backup.path, rollback_failed=True,
            )
        raise EditorError(
            "The operation failed, so the original Active.sav was restored and "
            "verified. PUBG Mobile has been left closed.\n\n%s" % reason,
            backup_path=backup.path,
        )

    # ------------------------------------------------------------------ manual backup
    def create_backup_now(self, progress=None, stop_if_running: bool = False) -> backups.BackupInfo:
        self.ensure_connected(progress)
        self.session.refresh(progress=progress)
        if not self.session.save_exists:
            if self.session.save_access_error:
                raise EditorError(self.session.save_access_error)
            raise EditorError(
                "Active.sav was not found on the device. Launch PUBG Mobile once "
                "and finish loading the lobby."
            )
        if self.session.game_running:
            if not stop_if_running:
                raise EditorError(
                    "PUBG Mobile is running. Close it first so the backup is a "
                    "consistent snapshot."
                )
            self.session.force_stop(progress=progress)
        data = self.session.pull_save(progress=progress)
        try:
            sav.parse(data).values()
        except sav.SavError as exc:
            raise EditorError(
                "The pulled save is not a recognised Active.sav, so it was not "
                "stored as a backup:\n\n%s" % exc
            )
        self._note(progress, "Creating a timestamped backup…")
        try:
            info = backups.create_backup(
                data, reason="manual",
                device=self.session.info.serial if self.session.info else "",
            )
        except (OSError, sav.SavError) as exc:
            raise EditorError("Could not create the backup:\n\n%s" % exc)
        self._note(progress, "Backup saved: %s" % info.name)
        return info

    # ------------------------------------------------------------------ restore
    def restore(self, backup: backups.BackupInfo | str, progress=None) -> RestoreResult:
        path = backup.path if isinstance(backup, backups.BackupInfo) else str(backup)
        self._note(progress, "Reading backup %s…" % os.path.basename(path))
        try:
            data = backups.read_backup(path)
            values = sav.parse(data).values()
        except (OSError, sav.SavError) as exc:
            raise EditorError(
                "This backup cannot be restored because it is not a valid "
                "Active.sav:\n\n%s" % exc
            )

        self.ensure_connected(progress)
        self.session.refresh(progress=progress)
        self.session.force_stop(progress=progress)

        current = None
        pre_backup = None
        if self.session.save_exists:
            self._note(progress, "Backing up the current save before restoring…")
            try:
                current = self.session.pull_save(progress=progress)
                sav.parse(current)
                pre_backup = backups.create_backup(
                    current, reason="before restore",
                    device=self.session.info.serial if self.session.info else "",
                )
            except (AdbError, OSError, sav.SavError) as exc:
                raise EditorError(
                    "Could not back up the current Active.sav, so the restore was "
                    "cancelled:\n\n%s" % exc
                )
        else:
            self._note(progress, "No current Active.sav found; restoring the backup.")

        try:
            self.session.push_save(data, progress=progress)
            try:
                self.session.shell("sync", timeout=20, check=False)
            except Exception:
                pass
            time.sleep(0.3)
            self._note(progress, "Verifying the restored file…")
            written = self.session.pull_save(progress=progress)
            if written != data:
                raise EditorError(
                    "Verification failed: the restored file does not match the backup."
                )
        except EditorError as exc:
            if current is not None:
                self._rollback_restore(current, pre_backup, progress)
            if not getattr(exc, "backup_path", ""):
                exc.backup_path = pre_backup.path if pre_backup else ""
            raise
        except (AdbError, OSError) as exc:
            if current is not None:
                self._rollback_restore(current, pre_backup, progress)
                raise EditorError(
                    "The restore failed, so the previous save was restored and "
                    "verified. PUBG Mobile has been left closed.\n\n%s" % exc,
                    backup_path=pre_backup.path if pre_backup else "",
                )
            raise EditorError("The restore failed:\n\n%s" % exc)

        self._note(progress, "Restarting PUBG Mobile…")
        try:
            restarted = self.session.restart_game(progress=progress)
        except Exception:
            restarted = False
        if restarted:
            message = "Backup restored and PUBG Mobile restarted."
        else:
            message = (
                "Backup restored and verified, but PUBG Mobile did not appear in "
                "the process list within 15 seconds. Open it manually."
            )
        self._remember("last_restore", {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "backup": path,
            "restarted": restarted,
        })
        self._note(progress, message)
        return RestoreResult(pre_restore_backup=pre_backup, values=values,
                             restarted=restarted)

    def _rollback_restore(self, current: bytes,
                          pre_backup: backups.BackupInfo | None,
                          progress) -> None:
        self._note(progress, "Restoring the save that was live before this restore…")
        try:
            self.session.push_save(current, progress=progress)
            try:
                self.session.shell("sync", timeout=20, check=False)
            except Exception:
                pass
            time.sleep(0.3)
            restored = self.session.pull_save(progress=progress)
            if restored != current:
                raise AdbError("The rollback file did not verify.")
        except Exception as exc:
            where = pre_backup.path if pre_backup else "the backup selected above"
            raise EditorError(
                "Restore failed and the automatic rollback also failed.\n\n"
                "A verified copy of the previous save is here:\n%s\n\n%s"
                % (where, exc),
                backup_path=where, rollback_failed=True,
            )


def _merge_selection(lobby: dict, battle: dict) -> dict:
    return {
        "LobbyRenderQuality": int(lobby["quality"]),
        "LobbyRenderStyle": int(lobby["style"]),
        "LobbyFPS": int(lobby["fps"]),
        "BattleRenderQuality": int(battle["quality"]),
        "BattleRenderStyle": int(battle["style"]),
        "BattleFPS": int(battle["fps"]),
    }


def _format_summary(values: dict) -> str:
    return sav.describe(values)
