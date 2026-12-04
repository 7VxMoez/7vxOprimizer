"""Small, auditable Windows registry helper used by the optimization pages.

The editor deliberately keeps its save-file work separate from these helpers.
Everything here is real Windows registry data: values are read first, the
previous state is saved in a JSON file, writes are verified by reading back,
and reverting restores the exact previous value or removes a value that did
not exist before.

Only HKCU values are written directly.  HKLM values and restore points use one
Windows UAC prompt and a temporary ``reg.exe import`` / PowerShell script.
No value is invented, and no service, driver or anti-cheat component is
touched.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import tempfile
import time
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .utils import CREATE_NO_WINDOW, data_dir, load_json, save_json

HIVES = {
    "HKCU": winreg.HKEY_CURRENT_USER,
    "HKLM": winreg.HKEY_LOCAL_MACHINE,
}
HIVE_NAMES = {
    "HKCU": "HKEY_CURRENT_USER",
    "HKLM": "HKEY_LOCAL_MACHINE",
}
KIND_NAMES = {
    winreg.REG_DWORD: "REG_DWORD",
    winreg.REG_SZ: "REG_SZ",
    winreg.REG_EXPAND_SZ: "REG_EXPAND_SZ",
    winreg.REG_BINARY: "REG_BINARY",
    winreg.REG_MULTI_SZ: "REG_MULTI_SZ",
}

BACKUP_FILE = "optimizer_registry_backups.json"


class RegistryError(Exception):
    """A friendly Windows registry error."""


@dataclass
class RegistryChange:
    """One desired registry value (or one deletion when ``delete`` is true)."""

    hive: str
    path: str
    name: str
    value: object | None = None
    kind: int = winreg.REG_DWORD
    delete: bool = False

    def key(self) -> tuple[str, str, str]:
        return (self.hive.upper(), self.path.lower(), self.name.lower())

    def describe(self) -> str:
        return "%s\\%s\\%s" % (
            HIVE_NAMES.get(self.hive.upper(), self.hive),
            self.path,
            self.name,
        )


@dataclass
class Snapshot:
    """The exact state of one registry value before a change."""

    hive: str
    path: str
    name: str
    existed: bool
    value: object | None = None
    kind: int = winreg.REG_DWORD

    def to_dict(self) -> dict:
        value = self.value
        if isinstance(value, bytes):
            value = {"__bytes_hex__": value.hex()}
        return {
            "hive": self.hive,
            "path": self.path,
            "name": self.name,
            "existed": bool(self.existed),
            "value": value,
            "kind": int(self.kind),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Snapshot":
        value = data.get("value")
        if isinstance(value, dict) and "__bytes_hex__" in value:
            try:
                value = bytes.fromhex(str(value["__bytes_hex__"]))
            except ValueError:
                value = b""
        return cls(
            hive=str(data.get("hive", "HKCU")).upper(),
            path=str(data.get("path", "")),
            name=str(data.get("name", "")),
            existed=bool(data.get("existed", False)),
            value=value,
            kind=int(data.get("kind", winreg.REG_DWORD)),
        )


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def read_value(hive: str, path: str, name: str) -> tuple[bool, object | None, int]:
    """Return ``(exists, value, kind)`` without raising for a missing value."""
    key = HIVES.get(hive.upper())
    if key is None:
        raise RegistryError("Unsupported registry hive: %s" % hive)
    try:
        with winreg.OpenKey(key, path, 0, winreg.KEY_READ) as handle:
            value, kind = winreg.QueryValueEx(handle, name)
            return True, value, int(kind)
    except FileNotFoundError:
        return False, None, winreg.REG_DWORD
    except OSError as exc:
        if getattr(exc, "winerror", None) == 2:
            return False, None, winreg.REG_DWORD
        raise RegistryError(
            "Windows could not read %s\\%s\\%s:\n%s"
            % (HIVE_NAMES.get(hive.upper(), hive), path, name, exc)
        )


def snapshot(change: RegistryChange) -> Snapshot:
    exists, value, kind = read_value(change.hive, change.path, change.name)
    return Snapshot(
        hive=change.hive.upper(), path=change.path, name=change.name,
        existed=exists, value=value, kind=kind or change.kind,
    )


def matches(change: RegistryChange) -> bool:
    """True when the desired value is already present exactly."""
    exists, value, kind = read_value(change.hive, change.path, change.name)
    if change.delete:
        return not exists
    if not exists:
        return False
    try:
        return value == change.value
    except Exception:
        return False


def _set_direct(change: RegistryChange) -> None:
    key = HIVES.get(change.hive.upper())
    if key is None:
        raise RegistryError("Unsupported registry hive: %s" % change.hive)
    if change.delete:
        try:
            with winreg.OpenKey(key, change.path, 0, winreg.KEY_SET_VALUE) as handle:
                winreg.DeleteValue(handle, change.name)
        except FileNotFoundError:
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) in (2, 3):
                return
            raise RegistryError(
                "Windows could not remove %s:\n%s" % (change.describe(), exc)
            )
        return

    try:
        handle = winreg.CreateKeyEx(key, change.path, 0, winreg.KEY_SET_VALUE)
        with handle:
            value = change.value
            kind = change.kind
            if kind == winreg.REG_DWORD:
                value = int(value or 0)
            winreg.SetValueEx(handle, change.name, 0, kind, value)
    except OSError as exc:
        raise RegistryError(
            "Windows could not write %s:\n%s" % (change.describe(), exc)
        )


def _reg_string(value: object) -> str:
    text = str(value if value is not None else "")
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")


def _reg_value_line(change: RegistryChange) -> str:
    if change.delete:
        return '"%s"=-' % change.name
    if change.kind == winreg.REG_DWORD:
        return '"%s"=dword:%08x' % (change.name, int(change.value or 0))
    if change.kind == winreg.REG_SZ:
        return '"%s"="%s"' % (change.name, _reg_string(change.value))
    if change.kind == winreg.REG_EXPAND_SZ:
        raw = (str(change.value or "") + "\x00").encode("utf-16-le")
        return '"%s"=hex(2):%s' % (
            change.name, ",".join("%02x" % b for b in raw)
        )
    if change.kind == winreg.REG_BINARY:
        raw = bytes(change.value or b"")
        return '"%s"=hex:%s' % (
            change.name, ",".join("%02x" % b for b in raw)
        )
    if change.kind == winreg.REG_MULTI_SZ:
        raw = ("\x00".join(str(x) for x in (change.value or [])) + "\x00\x00").encode(
            "utf-16-le"
        )
        return '"%s"=hex(7):%s' % (
            change.name, ",".join("%02x" % b for b in raw)
        )
    raise RegistryError("Unsupported registry value type for %s" % change.describe())


def write_reg_file(changes: Iterable[RegistryChange], path: Path | None = None) -> Path:
    """Create a UTF-16 .reg file for a group of changes."""
    grouped: dict[tuple[str, str], list[RegistryChange]] = {}
    for change in changes:
        grouped.setdefault((change.hive.upper(), change.path), []).append(change)

    lines = ["Windows Registry Editor Version 5.00", ""]
    for (hive, key_path), items in grouped.items():
        lines.append("[%s\\%s]" % (HIVE_NAMES.get(hive, hive), key_path))
        for change in items:
            lines.append(_reg_value_line(change))
        lines.append("")

    if path is None:
        fd, name = tempfile.mkstemp(prefix="moez-reg-", suffix=".reg")
        os.close(fd)
        path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\r\n".join(lines), encoding="utf-16")
    return path


def _ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def _read_text_any(path: Path) -> str:
    """Read a small command log written by PowerShell or reg.exe."""
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    for encoding in ("utf-8-sig", "utf-8", "mbcs"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1", errors="replace")


def run_elevated(exe: str, args: list[str], timeout: int = 120) -> tuple[int, str, str]:
    """Run one command through Windows UAC and wait for it.

    A small temporary wrapper script redirects the elevated command's output to
    a log file.  The wrapper is launched with ``Start-Process -Verb RunAs`` and
    no ``-RedirectStandardOutput``; this avoids the parameter-set conflict that
    some PowerShell versions have with ``-Verb`` and kept the admin path from
    working reliably.

    Returns ``(returncode, stdout, stderr)``.  A cancelled UAC prompt comes
    back as a non-zero code and a friendly error.
    """
    if not os.path.isfile(exe):
        raise RegistryError("The Windows tool was not found:\n%s" % exe)
    fd, wrapper_name = tempfile.mkstemp(prefix="moez-elev-", suffix=".ps1")
    os.close(fd)
    wrapper = Path(wrapper_name)
    log_fd, log_name = tempfile.mkstemp(prefix="moez-elev-", suffix=".log")
    os.close(log_fd)
    log_path = Path(log_name)
    try:
        arg_list = ",".join(_ps_quote(a) for a in args)
        wrapper.write_text(
            "$ErrorActionPreference='Continue'\n"
            "& %s @(%s) *> %s\n"
            "$code=$LASTEXITCODE\n"
            "if ($null -eq $code) { $code = 0 }\n"
            "exit $code\n"
            % (_ps_quote(exe), arg_list, _ps_quote(str(log_path))),
            encoding="utf-8-sig",
        )
        pwsh = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "System32", "WindowsPowerShell", "v1.0",
                            "powershell.exe")
        # Pass the child arguments as one explicitly quoted string.  An
        # argument array is joined by Start-Process without adding quotes, so
        # a user profile containing spaces would otherwise break -File.
        child_args = (
            '-NoProfile -ExecutionPolicy Bypass -File "%s"' % str(wrapper)
        )
        script = (
            "$ErrorActionPreference='Stop'; "
            "try { "
            "$p = Start-Process -FilePath %s -ArgumentList %s "
            "-Verb RunAs -Wait -PassThru; "
            "exit $p.ExitCode "
            "} catch { Write-Error $_.Exception.Message; exit 1 }"
            % (_ps_quote(pwsh), _ps_quote(child_args))
        )
        command = [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-Command", script,
        ]
        try:
            proc = subprocess.run(
                command, capture_output=True, text=True, errors="replace",
                timeout=timeout, creationflags=CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            raise RegistryError(
                "Windows did not finish the administrator action in time."
            )
        out = _read_text_any(log_path)
        combined = "\n".join(x for x in (out, proc.stdout or "",
                                         proc.stderr or "") if x).strip()
        if proc.returncode != 0:
            low = combined.lower()
            if "canceled" in low or "cancelled" in low or "1223" in low:
                raise RegistryError(
                    "Windows administrator permission was cancelled. "
                    "No registry change was made."
                )
            raise RegistryError(
                "Windows could not complete the administrator action.\n\n%s"
                % (combined or "The UAC prompt may have been cancelled.")
            )
        return proc.returncode, out, ""
    finally:
        for path in (wrapper, log_path):
            try:
                path.unlink()
            except OSError:
                pass


def apply_changes(changes: list[RegistryChange], progress=None) -> None:
    """Apply and verify a group of registry changes atomically enough to trust.

    HKCU-only changes are written directly.  If any HKLM change is present, all
    changes are imported through one elevated ``reg.exe`` call so the user sees
    one UAC prompt rather than one per value.
    """
    if not changes:
        return
    needs_admin = any(c.hive.upper() == "HKLM" for c in changes)
    if needs_admin:
        if progress:
            progress("Windows is asking for administrator permission for the system tweaks...")
        reg = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                           "System32", "reg.exe")
        fd, name = tempfile.mkstemp(prefix="moez-reg-", suffix=".reg")
        os.close(fd)
        reg_file = Path(name)
        try:
            write_reg_file(changes, reg_file)
            run_elevated(reg, ["import", str(reg_file)], timeout=120)
        finally:
            try:
                reg_file.unlink()
            except OSError:
                pass
    else:
        for change in changes:
            _set_direct(change)

    failures = [c.describe() for c in changes if not matches(c)]
    if failures:
        raise RegistryError(
            "Windows did not keep the requested registry values:\n\n%s"
            % "\n".join(failures[:8])
        )


def restore_snapshots(snapshots: list[Snapshot], progress=None) -> None:
    """Restore exact previous values (or remove values that did not exist)."""
    changes: list[RegistryChange] = []
    for snap in snapshots:
        if snap.existed:
            changes.append(RegistryChange(
                hive=snap.hive, path=snap.path, name=snap.name,
                value=snap.value, kind=snap.kind,
            ))
        else:
            changes.append(RegistryChange(
                hive=snap.hive, path=snap.path, name=snap.name,
                delete=True,
            ))
    apply_changes(changes, progress=progress)


def load_backups() -> dict:
    data = load_json(data_dir() / BACKUP_FILE, {})
    return data if isinstance(data, dict) else {}


def save_backups(data: dict) -> None:
    if not save_json(data_dir() / BACKUP_FILE, data):
        raise RegistryError("Could not save the registry backup file.")


def create_restore_point(progress=None, description: str = "7vxOptimizer") -> tuple[bool, str]:
    """Ask Windows to create a System Restore point.

    System Restore may be disabled or a non-system drive may refuse the
    checkpoint.  The caller receives the real result and can continue with the
    reversible registry backups even if Windows declines.
    """
    if progress:
        progress("Creating a Windows System Restore point...")
    fd, name = tempfile.mkstemp(prefix="moez-restore-", suffix=".ps1")
    os.close(fd)
    script_path = Path(name)
    script = (
        "$ErrorActionPreference='Stop'\n"
        "try {\n"
        "  Checkpoint-Computer -Description %s -RestorePointType 'MODIFY_SETTINGS'\n"
        "  exit 0\n"
        "} catch {\n"
        "  Write-Error $_.Exception.Message\n"
        "  exit 1\n"
        "}\n"
        % _ps_quote(description)
    )
    try:
        script_path.write_text(script, encoding="utf-8-sig")
        pwsh = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "System32", "WindowsPowerShell", "v1.0",
                            "powershell.exe")
        rc, out, err = run_elevated(
            pwsh, ["-NoProfile", "-ExecutionPolicy", "Bypass",
                   "-File", str(script_path)],
            timeout=180,
        )
        if rc == 0:
            return True, "Windows created a System Restore point."
        text = (out + "\n" + err).strip()
        return False, (
            "Windows did not create a restore point. System Restore may be "
            "disabled, or administrator permission was declined.\n\n%s"
            % (text or "The restore point command returned an error.")
        )
    except RegistryError as exc:
        return False, str(exc)
    finally:
        try:
            script_path.unlink()
        except OSError:
            pass


def backup_path() -> Path:
    return data_dir() / BACKUP_FILE

