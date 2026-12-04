"""Timestamped Active.sav snapshots that are never overwritten or auto-deleted.

Snapshots are kept under the per-user app-data folder, not in a visible
``backup active`` folder next to the executable.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime

from ..core.utils import snapshots_dir
from . import sav


@dataclass
class BackupInfo:
    path: str
    name: str
    size: int
    mtime: float
    sha256: str = ""
    values: dict | None = None
    error: str = ""
    reason: str = ""

    @property
    def when(self) -> str:
        try:
            return datetime.fromtimestamp(self.mtime).strftime("%b %d, %Y · %H:%M:%S")
        except Exception:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.mtime))

    @property
    def valid(self) -> bool:
        return self.values is not None and not self.error

    @property
    def summary(self) -> str:
        if self.values:
            return sav.describe(self.values)
        return self.error or "Unreadable backup"


def root_dir() -> str:
    """Portable root: the folder next to the EXE, else the project root (dev)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def backup_dir() -> str:
    """The hidden app-data snapshot folder used for rollback files."""
    d = snapshots_dir() / "saves"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


def _unique_path(stem: str) -> str:
    directory = backup_dir()
    path = os.path.join(directory, "%s.sav" % stem)
    n = 2
    while os.path.exists(path):
        path = os.path.join(directory, "%s_%d.sav" % (stem, n))
        n += 1
    return path


def create_backup(content: bytes, reason: str = "manual",
                  device: str = "") -> BackupInfo:
    """Validate *content*, then store a timestamped, never-overwritten copy."""
    parsed = sav.parse(content)
    values = parsed.values()
    digest = sav.sha256(content)

    stem = "Active_%s" % time.strftime("%Y-%m-%d_%H-%M-%S")
    path = _unique_path(stem)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(content)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)

    # Read it back before telling the caller the backup exists.
    with open(path, "rb") as fh:
        stored = fh.read()
    if stored != content:
        raise OSError("Backup verification failed: %s" % path)

    meta = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "reason": reason,
        "device": device,
        "sha256": digest,
        "size": len(content),
        "values": values,
    }
    try:
        with open(path + ".json", "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
    except OSError:
        pass

    stat = os.stat(path)
    return BackupInfo(
        path=path, name=os.path.basename(path), size=stat.st_size,
        mtime=stat.st_mtime, sha256=digest, values=values, reason=reason,
    )


def read_backup(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _read_meta(path: str) -> dict:
    try:
        with open(path + ".json", "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def inspect_backup(path: str) -> BackupInfo:
    name = os.path.basename(path)
    try:
        stat = os.stat(path)
        data = read_backup(path)
        meta = _read_meta(path)
        values = None
        error = ""
        try:
            values = sav.values(data)
        except sav.SavError as exc:
            error = str(exc)
        return BackupInfo(
            path=path, name=name, size=stat.st_size, mtime=stat.st_mtime,
            sha256=sav.sha256(data), values=values, error=error,
            reason=str(meta.get("reason") or ""),
        )
    except OSError as exc:
        return BackupInfo(
            path=path, name=name, size=0, mtime=0,
            error="Could not read backup: %s" % exc,
        )


def list_backups() -> list[BackupInfo]:
    directory = backup_dir()
    paths = []
    try:
        for name in os.listdir(directory):
            # Accept backups from older builds too (for example the old
            # lower-case ``active_YYYY-...sav`` names). The folder is
            # dedicated to saves, so every .sav file is a restore candidate.
            if name.lower().endswith(".sav"):
                paths.append(os.path.join(directory, name))
    except OSError:
        pass
    items = [inspect_backup(path) for path in paths]
    items.sort(key=lambda item: item.mtime, reverse=True)
    return items


def latest_backup() -> BackupInfo | None:
    items = list_backups()
    return items[0] if items else None


def count() -> int:
    try:
        return sum(1 for name in os.listdir(backup_dir())
                   if name.lower().endswith(".sav"))
    except OSError:
        return 0
