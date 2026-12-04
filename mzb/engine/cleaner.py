"""Safe deep-clean helpers for Windows temp files, caches and the Recycle Bin.

Only the locations listed by :func:`standard_targets` are touched by CLEAN ALL.
A user-selected folder is cleaned only after an explicit destructive
confirmation, and important system roots are refused.  The code never claims a
file was removed unless it is gone when the folder is measured again.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..core.utils import CREATE_NO_WINDOW, data_dir


class CleanError(Exception):
    """A safe-to-show deep-clean error."""


FILE_ATTRIBUTE_REPARSE_POINT = 0x400


@dataclass(frozen=True)
class CleanTarget:
    key: str
    label: str
    path: Path | None
    kind: str = "directory"
    note: str = ""


@dataclass
class ScanResult:
    target: CleanTarget
    exists: bool
    files: int = 0
    folders: int = 0
    size: int = 0
    errors: int = 0
    error: str = ""

    @property
    def ready(self) -> bool:
        return self.exists and not self.error and self.errors == 0


@dataclass
class CleanResult:
    target: CleanTarget
    ok: bool
    removed_files: int = 0
    removed_folders: int = 0
    removed_size: int = 0
    remaining_files: int = 0
    remaining_size: int = 0
    errors: int = 0
    error: str = ""


def _env_path(name: str, fallback: str = "") -> Path | None:
    value = os.environ.get(name, fallback)
    return Path(value) if value else None


def _dedupe(targets: list[CleanTarget]) -> list[CleanTarget]:
    seen: set[str] = set()
    result: list[CleanTarget] = []
    for target in targets:
        if target.path is None:
            result.append(target)
            continue
        key = os.path.normcase(os.path.abspath(str(target.path)))
        if key in seen:
            continue
        seen.add(key)
        result.append(target)
    return result


def standard_targets() -> list[CleanTarget]:
    """The fixed, safe CLEAN ALL list. No personal folders are included."""
    local = _env_path("LOCALAPPDATA")
    windir = _env_path("WINDIR", r"C:\Windows")
    targets = [
        CleanTarget(
            "recycle", "Recycle Bin", None, kind="recycle",
            note="Empties the Recycle Bin on all drives",
        ),
        CleanTarget(
            "dns", "DNS resolver cache", None, kind="dns",
            note="Flushes the Windows DNS resolver cache",
        ),
        CleanTarget(
            "temp", "User temp files", Path(tempfile.gettempdir()),
            note="Temporary files used by apps and installers",
        ),
    ]
    if windir is not None:
        targets.extend([
            CleanTarget(
                "windows_temp", "Windows temp files", windir / "Temp",
                note="Shared Windows temp folder; some files may need administrator access",
            ),
            CleanTarget(
                "windows_update", "Windows Update download cache",
                windir / "SoftwareDistribution" / "Download",
                note="Downloaded update payloads; Windows may need administrator access",
            ),
        ])
    if local is not None:
        targets.extend([
            CleanTarget(
                "d3d", "DirectX shader cache", local / "D3DSCache",
                note="Rebuilt automatically by DirectX games",
            ),
            CleanTarget(
                "nvidia_dx", "NVIDIA DX shader cache", local / "NVIDIA" / "DXCache",
                note="Rebuilt automatically by NVIDIA drivers",
            ),
            CleanTarget(
                "nvidia_gl", "NVIDIA GL shader cache", local / "NVIDIA" / "GLCache",
                note="Rebuilt automatically by NVIDIA drivers",
            ),
            CleanTarget(
                "amd_dx", "AMD DX shader cache", local / "AMD" / "DxCache",
                note="Rebuilt automatically by AMD drivers",
            ),
            CleanTarget(
                "crash", "Application crash dumps", local / "CrashDumps",
                note="Crash reports from applications",
            ),
            CleanTarget(
                "wer_archive", "Windows Error Reporting archive",
                local / "Microsoft" / "Windows" / "WER" / "ReportArchive",
                note="Old Windows error reports",
            ),
            CleanTarget(
                "wer_queue", "Windows Error Reporting queue",
                local / "Microsoft" / "Windows" / "WER" / "ReportQueue",
                note="Pending Windows error reports",
            ),
            CleanTarget(
                "inet", "Windows internet cache",
                local / "Microsoft" / "Windows" / "INetCache",
                note="Temporary internet files used by Windows apps",
            ),
            CleanTarget(
                "edge_cache", "Microsoft Edge cache",
                local / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache",
                note="Default browser cache; passwords and history are not touched",
            ),
            CleanTarget(
                "chrome_cache", "Google Chrome cache",
                local / "Google" / "Chrome" / "User Data" / "Default" / "Cache",
                note="Default browser cache; passwords and history are not touched",
            ),
            CleanTarget(
                "brave_cache", "Brave browser cache",
                local / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default" / "Cache",
                note="Default browser cache; passwords and history are not touched",
            ),
        ])
    return _dedupe(targets)


def human_size(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return "%.1f %s" % (value, unit) if unit != "B" else "%d B" % int(value)
        value /= 1024.0
    return "%.1f TB" % value


def _is_linklike(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        checker = getattr(path, "is_junction", None)
        if checker is not None and checker():
            return True
        stat = path.stat(follow_symlinks=False)
        if getattr(stat, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            return True
    except OSError:
        return True
    return False


def _runtime_roots() -> list[Path]:
    """Folders used by the running app that must never be cleaned.

    The packaged EXE is one-file PyInstaller, so its Python runtime lives under
    ``%TEMP%\\_MEI...``.  Deleting that folder while the app is open would break
    the running process, therefore it is excluded from both measuring and
    deleting.
    """
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    return roots


def _is_runtime_protected(path: Path) -> bool:
    try:
        target = os.path.normcase(os.path.abspath(str(path)))
        for root in _runtime_roots():
            root_key = os.path.normcase(os.path.abspath(str(root)))
            if target == root_key or target.startswith(root_key + os.sep):
                return True
    except (OSError, ValueError):
        return True
    return False


def _measure(path: Path) -> tuple[int, int, int, int]:
    """Return (files, folders, bytes, errors) without following links."""
    files = folders = size = errors = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            errors += 1
            continue
        for entry in entries:
            try:
                if entry.is_symlink() or getattr(entry, "is_junction", lambda: False)():
                    continue
                entry_stat = entry.stat(follow_symlinks=False)
                if getattr(
                    entry_stat, "st_file_attributes", 0
                ) & FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                entry_path = Path(entry.path)
                if _is_runtime_protected(entry_path):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    folders += 1
                    stack.append(entry_path)
                elif entry.is_file(follow_symlinks=False):
                    files += 1
                    size += entry_stat.st_size
            except OSError:
                errors += 1
    return files, folders, size, errors


def _delete(path: Path) -> None:
    """Best-effort recursive delete. Locked children are left for the rescan."""
    if _is_runtime_protected(path):
        return
    try:
        if _is_linklike(path):
            path.unlink(missing_ok=True)
            return
        if path.is_dir():
            try:
                children = list(os.scandir(path))
            except OSError:
                return
            for child in children:
                _delete(Path(child.path))
            try:
                path.rmdir()
            except OSError:
                pass
        else:
            path.unlink(missing_ok=True)
    except OSError:
        return


def scan_target(target: CleanTarget) -> ScanResult:
    if target.kind in ("recycle", "dns"):
        return ScanResult(target=target, exists=True)
    if target.path is None:
        return ScanResult(target=target, exists=False, error="No folder configured.")
    path = target.path
    if not path.exists():
        return ScanResult(target=target, exists=False)
    if not path.is_dir():
        return ScanResult(target=target, exists=True, error="Not a folder.")
    try:
        files, folders, size, errors = _measure(path)
    except OSError as exc:
        return ScanResult(target=target, exists=True, error=str(exc))
    return ScanResult(
        target=target, exists=True, files=files, folders=folders,
        size=size, errors=errors,
    )


def scan_targets(targets: list[CleanTarget] | None = None,
                 progress=None) -> list[ScanResult]:
    results: list[ScanResult] = []
    for target in targets if targets is not None else standard_targets():
        if progress:
            progress("Scanning %s…" % target.label)
        result = scan_target(target)
        results.append(result)
        if progress:
            if target.kind == "recycle":
                progress("Recycle Bin is ready to empty.")
            elif target.kind == "dns":
                progress("DNS resolver cache is ready to flush.")
            elif not result.exists:
                progress("%s: folder not present." % target.label)
            elif result.error:
                progress("%s: %s" % (target.label, result.error))
            else:
                progress(
                    "%s: %s in %d files."
                    % (target.label, human_size(result.size), result.files)
                )
    return results


def _empty_recycle_bin() -> tuple[bool, str]:
    try:
        shell32 = ctypes.windll.shell32
        shell32.SHEmptyRecycleBinW.restype = ctypes.c_long
        shell32.SHEmptyRecycleBinW.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
        ]
        flags = 0x00000001 | 0x00000002 | 0x00000004
        result = int(shell32.SHEmptyRecycleBinW(None, None, flags))
    except Exception as exc:
        return False, "Could not call the Windows Recycle Bin API: %s" % exc
    if result == 0:
        return True, ""
    return False, "Windows could not empty the Recycle Bin (0x%08X)." % (
        result & 0xFFFFFFFF
    )


def _flush_dns() -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["ipconfig", "/flushdns"],
            capture_output=True, text=True, errors="replace", timeout=20,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return False, "Could not flush the DNS resolver cache: %s" % exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        return False, (
            "Windows could not flush the DNS resolver cache%s."
            % (": " + detail.splitlines()[-1] if detail else "")
        )
    return True, ""


def clean_target(target: CleanTarget, progress=None) -> CleanResult:
    if progress:
        progress("Cleaning %s…" % target.label)
    if target.kind == "recycle":
        ok, error = _empty_recycle_bin()
        if progress:
            progress("Recycle Bin emptied." if ok else error)
        return CleanResult(target=target, ok=ok, error=error)
    if target.kind == "dns":
        ok, error = _flush_dns()
        if progress:
            progress("DNS resolver cache flushed." if ok else error)
        return CleanResult(target=target, ok=ok, error=error)

    if target.path is None:
        return CleanResult(target=target, ok=False, error="No folder configured.")
    path = target.path
    if not path.exists():
        if progress:
            progress("%s: already empty (folder not present)." % target.label)
        return CleanResult(target=target, ok=True)
    if not path.is_dir():
        return CleanResult(target=target, ok=False, error="Target is not a folder.")

    before = scan_target(target)
    if before.error:
        return CleanResult(target=target, ok=False, error=before.error)

    try:
        children = list(path.iterdir())
    except OSError as exc:
        return CleanResult(
            target=target, ok=False,
            error="Could not read the folder: %s" % exc,
        )
    for child in children:
        _delete(child)

    after = scan_target(target)
    removed_files = max(0, before.files - after.files)
    removed_folders = max(0, before.folders - after.folders)
    removed_size = max(0, before.size - after.size)
    ok = after.files == 0 and after.errors == 0
    error = ""
    if not ok:
        if after.errors:
            error = (
                "%d item%s could not be checked or removed; close apps using "
                "them and try again." % (after.errors, "" if after.errors == 1 else "s")
            )
        else:
            error = (
                "%d file%s remain because Windows or another app is using them."
                % (after.files, "" if after.files == 1 else "s")
            )
    if progress:
        progress(
            "%s: removed %s in %d files."
            % (target.label, human_size(removed_size), removed_files)
        )
        if error:
            progress("%s: %s" % (target.label, error))
    return CleanResult(
        target=target, ok=ok, removed_files=removed_files,
        removed_folders=removed_folders, removed_size=removed_size,
        remaining_files=after.files, remaining_size=after.size,
        errors=after.errors, error=error,
    )


def clean_targets(targets: list[CleanTarget] | None = None,
                  progress=None) -> list[CleanResult]:
    results: list[CleanResult] = []
    for target in targets if targets is not None else standard_targets():
        results.append(clean_target(target, progress=progress))
    return results


def _norm(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _within(path: Path, parent: Path) -> bool:
    try:
        return os.path.commonpath([_norm(path), _norm(parent)]) == _norm(parent)
    except ValueError:
        return False


def validate_selected_folder(path: Path | str) -> Path:
    """Refuse drive roots, core system roots and the app's own backup area."""
    selected = Path(path).expanduser()
    if _is_linklike(selected):
        raise CleanError("Refusing to clean a shortcut, symlink or junction.")
    try:
        selected = selected.resolve()
    except OSError:
        selected = Path(os.path.abspath(str(selected)))

    if not selected.exists():
        raise CleanError("The selected folder does not exist.")
    if not selected.is_dir():
        raise CleanError("Select a folder, not a file.")
    if _is_linklike(selected):
        raise CleanError("Refusing to clean a shortcut, symlink or junction.")
    if selected.parent == selected:
        raise CleanError("Refusing to clean a drive root. Select a subfolder.")
    if _is_runtime_protected(selected):
        raise CleanError(
            "Refusing to clean the running app's temporary runtime folder."
        )

    home = Path.home().resolve()
    windir = Path(os.environ.get("WINDIR", r"C:\Windows")).resolve()
    program_files = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")).resolve()
    program_files_x86 = Path(os.environ.get(
        "PROGRAMFILES(X86)", r"C:\Program Files (x86)"
    )).resolve()
    program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")).resolve()

    protected_exact = {
        _norm(home),
        _norm(home / "AppData"),
        _norm(home / "AppData" / "Local"),
        _norm(home / "AppData" / "Roaming"),
        _norm(home / "AppData" / "LocalLow"),
        _norm(home / "OneDrive"),
        _norm(windir),
        _norm(windir / "System32"),
        _norm(program_files),
        _norm(program_files_x86),
        _norm(program_data),
    }
    if _norm(selected) in protected_exact:
        raise CleanError(
            "Refusing to clean that system or personal root. Select a subfolder "
            "such as a cache or temporary folder."
        )

    if _within(selected, windir) and _norm(selected) != _norm(windir / "Temp"):
        raise CleanError(
            "Refusing to clean inside Windows except the Windows Temp folder."
        )
    if _within(selected, program_files) or _within(selected, program_files_x86):
        raise CleanError("Refusing to clean inside Program Files.")
    if _within(selected, program_data):
        raise CleanError("Refusing to clean inside ProgramData.")

    app_root = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[2]
    )
    if _within(selected, app_root):
        raise CleanError(
            "Refusing to clean the 7vxOptimizer folder or its app-data snapshots."
        )
    try:
        if _within(selected, data_dir()):
            raise CleanError(
                "Refusing to clean 7vxOptimizer's app-data folder or snapshots."
            )
    except CleanError:
        raise
    except OSError:
        pass
    return selected


def selected_target(path: Path | str) -> CleanTarget:
    selected = validate_selected_folder(path)
    return CleanTarget(
        key="selected",
        label=selected.name or str(selected),
        path=selected,
        note="User-selected folder; its contents are deleted permanently",
    )
