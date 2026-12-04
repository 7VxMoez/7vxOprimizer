"""Safe editor for GameLoop's TVM_100.xml joystick speeds.

The file is a GameLoop key-mapping document.  Exactly four ``WASD``
``CrossKey`` elements carry a lower-case ``speed`` attribute (one for each
key-map mode).  This module changes those four integer values in place and
leaves every other byte untouched.

Nothing is written unless the live file parses, exactly four targets are
found, and a timestamped backup has been written back and verified.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..core.utils import snapshots_dir

EXPECTED_TARGETS = 4
RECOMMENDED_SPEED = 150
DEFAULT_SPEED = 0
MIN_SPEED = 0
MAX_SPEED = 9999

_ATTR_RE = re.compile(rb'([A-Za-z_][\w.-]*)="([^"]*)"')
_MODE_RE = re.compile(rb'<KeyMapMode\b[^>]*>')
_ENTRY_RE = re.compile(rb'<KeyMappingEx\b[^>]*>')


class TvmError(Exception):
    """A safe-to-show TVM_100.xml error, optionally carrying a backup path."""

    def __init__(self, message: str, backup_path: str = "",
                 rollback_failed: bool = False):
        super().__init__(message)
        self.message = message
        self.backup_path = backup_path
        self.rollback_failed = rollback_failed


@dataclass
class SpeedEntry:
    """One editable WASD speed record inside the XML."""

    mode_id: str
    mode_name: str
    item_name: str
    speed: int
    start: int
    end: int

    @property
    def label(self) -> str:
        if self.mode_name:
            return self.mode_name
        if self.mode_id:
            return "Mode %s" % self.mode_id
        return "Mode"


@dataclass
class BackupInfo:
    """A timestamped TVM_100.xml snapshot in the app-data joystick folder."""

    path: str
    name: str
    size: int
    mtime: float
    sha256: str = ""
    speeds: list[int] | None = None
    error: str = ""
    reason: str = ""

    @property
    def when(self) -> str:
        try:
            return datetime.fromtimestamp(self.mtime).strftime(
                "%b %d, %Y · %H:%M:%S"
            )
        except Exception:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.mtime))

    @property
    def valid(self) -> bool:
        return self.speeds is not None and not self.error

    @property
    def summary(self) -> str:
        if self.speeds:
            return " · ".join(str(value) for value in self.speeds)
        return self.error or "Unreadable backup"


@dataclass
class ApplyResult:
    backup: BackupInfo
    entries: list[SpeedEntry]
    path: str


@dataclass
class RestoreResult:
    pre_restore_backup: BackupInfo | None
    entries: list[SpeedEntry]
    path: str


def default_path() -> Path:
    """Return the exact GameLoop profile requested for this editor."""
    roaming = os.environ.get("APPDATA") or str(
        Path.home() / "AppData" / "Roaming"
    )
    return Path(roaming) / "AndroidTbox" / "TVM_100.xml"


def _root_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def backup_dir() -> Path:
    directory = snapshots_dir() / "joystick"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _attrs(tag: bytes) -> dict[str, str]:
    return {
        key.decode("ascii", "replace"): value.decode("utf-8", "replace")
        for key, value in _ATTR_RE.findall(tag)
    }


def _speed_span(tag: bytes) -> tuple[int, int, str] | None:
    """Return the exact lower-case speed value span and its text."""
    for match in _ATTR_RE.finditer(tag):
        if match.group(1) != b"speed":
            continue
        return match.start(2), match.end(2), match.group(2).decode(
            "ascii", "replace"
        )
    return None


def parse(data: bytes) -> list[SpeedEntry]:
    """Parse and validate the four editable WASD speed records."""
    if not data:
        raise TvmError("TVM_100.xml is empty.")
    if not data.lstrip().startswith(b"<Item"):
        raise TvmError(
            "TVM_100.xml does not look like a GameLoop key-mapping file."
        )

    modes: list[tuple[int, dict[str, str]]] = []
    for match in _MODE_RE.finditer(data):
        modes.append((match.start(), _attrs(match.group(0))))
    if not modes:
        raise TvmError("TVM_100.xml contains no KeyMapMode sections.")

    entries: list[SpeedEntry] = []
    for match in _ENTRY_RE.finditer(data):
        tag = match.group(0)
        attrs = _attrs(tag)
        if attrs.get("ItemName") != "WASD":
            continue
        if attrs.get("Type") != "CrossKey":
            continue
        span = _speed_span(tag)
        if span is None:
            continue
        rel_start, rel_end, raw = span
        try:
            speed = int(raw)
        except ValueError:
            raise TvmError(
                "TVM_100.xml has a WASD speed that is not a whole number: %r"
                % raw
            )
        if not MIN_SPEED <= speed <= MAX_SPEED:
            raise TvmError(
                "TVM_100.xml has a WASD speed outside the supported range "
                "(%d–%d): %d" % (MIN_SPEED, MAX_SPEED, speed)
            )

        mode = None
        for position, attrs_mode in modes:
            if position < match.start():
                mode = attrs_mode
            else:
                break
        if mode is None:
            raise TvmError(
                "A WASD speed is outside every KeyMapMode section; refusing "
                "to edit an unknown section."
            )

        entries.append(SpeedEntry(
            mode_id=mode.get("ModeID", ""),
            mode_name=mode.get("Name", ""),
            item_name=attrs.get("ItemName", "WASD"),
            speed=speed,
            start=match.start() + rel_start,
            end=match.start() + rel_end,
        ))

    if len(entries) != EXPECTED_TARGETS:
        raise TvmError(
            "Expected exactly %d WASD joystick speeds in TVM_100.xml, but "
            "found %d. The file may belong to a different GameLoop version; "
            "nothing was changed." % (EXPECTED_TARGETS, len(entries))
        )

    # Catch overlapping or malformed spans before they can corrupt a write.
    last_end = -1
    for entry in entries:
        if entry.start < 0 or entry.end <= entry.start:
            raise TvmError("TVM_100.xml has an invalid speed location.")
        if entry.start < last_end:
            raise TvmError("TVM_100.xml has overlapping speed records.")
        last_end = entry.end

    return entries


def values(data: bytes) -> list[int]:
    return [entry.speed for entry in parse(data)]


def validate_speeds(speeds: list[int]) -> None:
    if len(speeds) != EXPECTED_TARGETS:
        raise TvmError(
            "Expected %d joystick speeds, got %d."
            % (EXPECTED_TARGETS, len(speeds))
        )
    for value in speeds:
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise TvmError("Joystick speed must be a whole number: %r" % value)
        if not MIN_SPEED <= number <= MAX_SPEED:
            raise TvmError(
                "Joystick speed must be between %d and %d."
                % (MIN_SPEED, MAX_SPEED)
            )


def patch(data: bytes, entries: list[SpeedEntry],
          speeds: list[int]) -> bytes:
    """Return a copy with only the four speed value spans replaced."""
    validate_speeds(speeds)
    if len(entries) != EXPECTED_TARGETS:
        raise TvmError("Refusing to patch an unexpected number of entries.")

    out = bytearray(data)
    replacements = sorted(
        zip(entries, speeds), key=lambda item: item[0].start, reverse=True
    )
    for entry, value in replacements:
        if out[entry.start:entry.end] != str(entry.speed).encode("ascii"):
            # The caller's parsed view is stale; never write against it.
            raise TvmError(
                "TVM_100.xml changed while it was being edited. Reload the "
                "file and try again."
            )
        out[entry.start:entry.end] = str(int(value)).encode("ascii")
    return bytes(out)


def read(path: Path | str | None = None) -> bytes:
    target = Path(path) if path is not None else default_path()
    try:
        return target.read_bytes()
    except FileNotFoundError:
        raise TvmError(
            "TVM_100.xml was not found at:\n%s\n\nStart GameLoop once so it "
            "creates the key-mapping file, then reload this page." % target
        )
    except OSError as exc:
        raise TvmError("Could not read TVM_100.xml:\n%s" % exc)


def _unique_path(stem: str) -> Path:
    directory = backup_dir()
    path = directory / ("%s.xml" % stem)
    index = 2
    while path.exists():
        path = directory / ("%s_%d.xml" % (stem, index))
        index += 1
    return path


def _write_atomic(path: Path, data: bytes) -> None:
    fd, temp_name = tempfile.mkstemp(
        prefix=".TVM_100_", suffix=".tmp", dir=str(path.parent)
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temp_path), str(path))
    except Exception:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise


def create_backup(data: bytes, reason: str = "manual",
                  source: str = "") -> BackupInfo:
    """Validate *data* and store a timestamped, read-back-verified copy."""
    entries = parse(data)
    digest = sha256(data)
    stem = "TVM_100_%s" % time.strftime("%Y-%m-%d_%H-%M-%S")
    path = _unique_path(stem)
    temp = path.with_name(path.name + ".tmp")
    try:
        with open(temp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temp), str(path))
        stored = path.read_bytes()
        if stored != data:
            raise OSError("TVM_100.xml backup verification failed: %s" % path)
    except Exception:
        try:
            temp.unlink()
        except OSError:
            pass
        raise

    meta = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "reason": reason,
        "source": source,
        "sha256": digest,
        "size": len(data),
        "speeds": [entry.speed for entry in entries],
    }
    try:
        with open(str(path) + ".json", "w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=2)
    except OSError:
        pass

    stat = path.stat()
    return BackupInfo(
        path=str(path), name=path.name, size=stat.st_size,
        mtime=stat.st_mtime, sha256=digest,
        speeds=[entry.speed for entry in entries], reason=reason,
    )


def _read_meta(path: Path) -> dict:
    try:
        with open(str(path) + ".json", "r", encoding="utf-8") as handle:
            data = json.load(handle)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def inspect_backup(path: str | Path) -> BackupInfo:
    target = Path(path)
    try:
        stat = target.stat()
        data = target.read_bytes()
        meta = _read_meta(target)
        try:
            speeds = values(data)
            error = ""
        except TvmError as exc:
            speeds = None
            error = str(exc)
        return BackupInfo(
            path=str(target), name=target.name, size=stat.st_size,
            mtime=stat.st_mtime, sha256=sha256(data), speeds=speeds,
            error=error, reason=str(meta.get("reason") or ""),
        )
    except OSError as exc:
        return BackupInfo(
            path=str(target), name=target.name, size=0, mtime=0,
            error="Could not read backup: %s" % exc,
        )


def list_backups() -> list[BackupInfo]:
    directory = backup_dir()
    try:
        paths = [
            directory / name for name in os.listdir(directory)
            if name.lower().endswith(".xml")
        ]
    except OSError:
        return []
    items = [inspect_backup(path) for path in paths]
    items.sort(key=lambda item: item.mtime, reverse=True)
    return items


def latest_backup() -> BackupInfo | None:
    for item in list_backups():
        if item.valid:
            return item
    return None


class JoystickEditor:
    """High-level safe workflow for one TVM_100.xml file."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path is not None else default_path()

    @staticmethod
    def _note(progress, text: str) -> None:
        if progress:
            progress(text)

    def load(self, progress=None) -> list[SpeedEntry]:
        self._note(progress, "Reading TVM_100.xml…")
        data = read(self.path)
        entries = parse(data)
        self._note(
            progress,
            "Found %d WASD joystick speeds: %s."
            % (len(entries), ", ".join(str(entry.speed) for entry in entries)),
        )
        return entries

    def _restore_original(self, original: bytes) -> bool:
        try:
            _write_atomic(self.path, original)
            return self.path.read_bytes() == original
        except Exception:
            return False

    def apply(self, speeds: list[int], progress=None) -> ApplyResult:
        validate_speeds(speeds)
        self._note(progress, "Re-reading the live TVM_100.xml…")
        original = read(self.path)
        entries = parse(original)
        if len(entries) != EXPECTED_TARGETS:
            raise TvmError("Refusing to edit an unexpected file layout.")

        expected = patch(original, entries, speeds)

        self._note(progress, "Creating a verified timestamped backup…")
        try:
            backup = create_backup(
                original,
                reason="Before joystick speed apply",
                source=str(self.path),
            )
        except TvmError:
            raise
        except OSError as exc:
            raise TvmError(
                "Could not create a verified backup; nothing was changed:\n%s"
                % exc
            )

        self._note(progress, "Writing only the four speed values…")
        try:
            _write_atomic(self.path, expected)
            stored = self.path.read_bytes()
            if stored != expected:
                raise OSError("TVM_100.xml read-back did not match the write.")
            verified_entries = parse(stored)
            if [entry.speed for entry in verified_entries] != [
                int(value) for value in speeds
            ]:
                raise OSError("TVM_100.xml speeds did not verify after writing.")
        except Exception as exc:
            try:
                current = self.path.read_bytes()
            except Exception:
                current = None
            if current == original:
                raise TvmError(
                    "The TVM_100.xml write failed, but the original file is "
                    "unchanged and was not modified.\n\n%s\n\nBackup: %s"
                    % (exc, backup.path),
                    backup_path=backup.path,
                )
            restored = self._restore_original(original)
            if restored:
                raise TvmError(
                    "The TVM_100.xml write failed, so the original file was "
                    "restored and verified.\n\n%s\n\nBackup: %s"
                    % (exc, backup.path),
                    backup_path=backup.path,
                )
            raise TvmError(
                "The TVM_100.xml write failed and the automatic rollback also "
                "failed. Restore the verified backup before starting "
                "GameLoop.\n\n%s\n\nBackup: %s" % (exc, backup.path),
                backup_path=backup.path, rollback_failed=True,
            )

        self._note(progress, "TVM_100.xml written and verified.")
        return ApplyResult(
            backup=backup, entries=verified_entries, path=str(self.path)
        )

    def restore(self, backup_path: str | Path, progress=None) -> RestoreResult:
        source = Path(backup_path)
        self._note(progress, "Verifying the selected TVM backup…")
        data = read(source)
        parse(data)

        current = None
        if self.path.exists():
            current = read(self.path)
            parse(current)

        pre_backup = None
        if current is not None:
            self._note(progress, "Backing up the current TVM_100.xml…")
            pre_backup = create_backup(
                current,
                reason="Before joystick backup restore",
                source=str(self.path),
            )

        self._note(progress, "Restoring the selected TVM_100.xml…")
        try:
            _write_atomic(self.path, data)
            stored = self.path.read_bytes()
            if stored != data:
                raise OSError("Restored TVM_100.xml did not verify.")
            entries = parse(stored)
        except Exception as exc:
            try:
                current_now = self.path.read_bytes()
            except Exception:
                current_now = None
            if current is not None and current_now == current:
                raise TvmError(
                    "The TVM restore failed, but the current TVM_100.xml is "
                    "unchanged and was not modified.\n\n%s\n\nBackup: %s"
                    % (exc, pre_backup.path if pre_backup else ""),
                    backup_path=pre_backup.path if pre_backup else "",
                )
            restored = self._restore_original(current) if current is not None else False
            if current is not None and restored:
                raise TvmError(
                    "The TVM restore failed, so the current TVM_100.xml was "
                    "restored and verified.\n\n%s\n\nBackup: %s"
                    % (exc, pre_backup.path if pre_backup else ""),
                    backup_path=pre_backup.path if pre_backup else "",
                )
            if current is None:
                raise TvmError(
                    "The TVM restore failed and there was no previous "
                    "TVM_100.xml to roll back to. Check the file location "
                    "before starting GameLoop.\n\n%s" % exc,
                )
            raise TvmError(
                "The TVM restore failed and the automatic rollback also failed. "
                "Restore a verified backup before starting GameLoop.\n\n%s"
                % exc,
                backup_path=pre_backup.path if pre_backup else "",
                rollback_failed=True,
            )

        self._note(progress, "TVM_100.xml restored and verified.")
        return RestoreResult(
            pre_restore_backup=pre_backup,
            entries=entries,
            path=str(self.path),
        )
