"""Measured Windows RAM cleanup using documented and native memory APIs.

The default action trims working sets with ``EmptyWorkingSet`` and reports the
real before/after available-memory values.  The optional deep action purges the
Windows standby list through ``NtSetSystemInformation``; that call needs an
elevated process and is never run silently.

This module does not inject into games, read game memory, or touch anti-cheat
processes.  GameLoop, emulator and foreground-game processes are protected by
default because trimming them can cause stutter.
"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from dataclasses import dataclass, field
from typing import Callable, Iterable

CREATE_NO_WINDOW = 0x08000000

# Documented process rights.
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100
PROCESS_VM_READ = 0x0010

# Undocumented SystemMemoryListInformation class used by Windows memory tools.
SYSTEM_MEMORY_LIST_INFORMATION = 0x50
MEMORY_PURGE_STANDBY_LIST = 4

TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x00000002

PROTECTED_NAMES = {
    "system", "idle", "registry", "memory compression", "secure system",
    "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
    "winlogon.exe", "fontdrvhost.exe", "dwm.exe", "svchost.exe",
    "sihost.exe", "ctfmon.exe", "explorer.exe",
}

GAME_HINTS = (
    "gameloop", "androidemulator", "aow_exe", "tencent", "pubg", "ace",
    "anticheat", "easyanticheat", "battleye", "vanguard", "vgc",
)


class MemoryError(Exception):
    """A friendly, safe-to-display memory-cleanup error."""


@dataclass(frozen=True)
class MemoryStatus:
    total: int
    available: int
    percent: int

    @property
    def used(self) -> int:
        return max(0, self.total - self.available)

    @property
    def available_percent(self) -> int:
        if self.total <= 0:
            return 0
        return int(round(self.available * 100.0 / self.total))


@dataclass(frozen=True)
class ProcessMemory:
    pid: int
    name: str
    working_set: int

    @property
    def working_set_mb(self) -> float:
        return self.working_set / (1024.0 * 1024.0)


@dataclass
class CleanResult:
    before: MemoryStatus
    after: MemoryStatus
    trimmed: int = 0
    skipped: int = 0
    standby_purged: bool = False
    errors: list[str] = field(default_factory=list)
    protected: list[str] = field(default_factory=list)

    @property
    def freed(self) -> int:
        """Actual available-memory delta; negative means Windows reclaimed it."""
        return self.after.available - self.before.available

    @property
    def freed_text(self) -> str:
        sign = "+" if self.freed >= 0 else "-"
        return "%s%s" % (sign, human_size(abs(self.freed)))

    @property
    def summary(self) -> str:
        text = (
            "Trimmed %d process working set(s); %s available now (%s change)."
            % (self.trimmed, human_size(self.after.available), self.freed_text)
        )
        if self.standby_purged:
            text += " Standby list purged."
        if self.errors:
            text += " " + " ".join(self.errors)
        return text


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", _LUID), ("Attributes", wintypes.DWORD)]


class _TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [
        ("PrivilegeCount", wintypes.DWORD),
        ("Privileges", _LUID_AND_ATTRIBUTES * 1),
    ]


_WIN32_READY = False


def _configure_win32() -> None:
    """Declare 64-bit-safe Win32 prototypes once before any native call."""
    global _WIN32_READY
    if _WIN32_READY or os.name != "nt":
        return
    k = ctypes.windll.kernel32
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
    k.GlobalMemoryStatusEx.restype = wintypes.BOOL
    k.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    k.QueryFullProcessImageNameW.restype = wintypes.BOOL

    psapi = ctypes.windll.psapi
    psapi.EnumProcesses.argtypes = [
        ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    psapi.EnumProcesses.restype = wintypes.BOOL
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL

    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    advapi32 = ctypes.windll.advapi32
    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.LookupPrivilegeValueW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(_LUID),
    ]
    advapi32.LookupPrivilegeValueW.restype = wintypes.BOOL
    advapi32.AdjustTokenPrivileges.argtypes = [
        wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(_TOKEN_PRIVILEGES),
        wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
    ]
    advapi32.AdjustTokenPrivileges.restype = wintypes.BOOL

    ntdll = ctypes.windll.ntdll
    ntdll.NtSetSystemInformation.argtypes = [
        ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
    ]
    ntdll.NtSetSystemInformation.restype = ctypes.c_long

    shell32 = ctypes.windll.shell32
    shell32.IsUserAnAdmin.restype = wintypes.BOOL
    _WIN32_READY = True


if os.name == "nt":
    _configure_win32()


def human_size(value: int | float) -> str:
    """Format a byte count without pretending to be more precise than it is."""
    try:
        size = float(value)
    except (TypeError, ValueError):
        return "0 B"
    sign = "-" if size < 0 else ""
    size = abs(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return "%s%d B" % (sign, int(round(size)))
            return "%s%.1f %s" % (sign, size, unit)
        size /= 1024.0
    return "%s%.1f TB" % (sign, size)


def is_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def memory_status() -> MemoryStatus:
    """Read the real Windows physical-memory counters."""
    if os.name != "nt":
        raise MemoryError("RAM cleanup is only available on Windows.")
    status = _MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise MemoryError("Windows did not return a memory status.")
    return MemoryStatus(
        total=int(status.ullTotalPhys),
        available=int(status.ullAvailPhys),
        percent=int(status.dwMemoryLoad),
    )


def _process_name(handle) -> str:
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not ctypes.windll.kernel32.QueryFullProcessImageNameW(
            handle, 0, buffer, ctypes.byref(size)
        ):
            return ""
        return os.path.basename(buffer.value)
    except Exception:
        return ""


def _open_process(pid: int):
    if pid <= 0:
        return None
    kernel32 = ctypes.windll.kernel32
    for access in (
        PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA,
        PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA | PROCESS_VM_READ,
    ):
        handle = kernel32.OpenProcess(access, False, pid)
        if handle:
            return handle
    return None


def _process_memory(handle) -> int:
    counters = _PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
    try:
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(counters), counters.cb
        ):
            return int(counters.WorkingSetSize)
    except Exception:
        pass
    return 0


def _foreground_pid() -> int:
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def _is_protected(name: str, pid: int, protect_game: bool,
                  foreground_pid: int) -> bool:
    lowered = name.lower()
    if not lowered:
        return True
    if lowered in PROTECTED_NAMES:
        return True
    if pid == os.getpid() or (foreground_pid and pid == foreground_pid):
        return True
    if protect_game and any(hint in lowered for hint in GAME_HINTS):
        return True
    return False


def _iter_processes() -> Iterable[tuple[int, str, int]]:
    """Yield (pid, image name, working-set bytes) for accessible processes."""
    psapi = ctypes.windll.psapi
    kernel32 = ctypes.windll.kernel32
    count = 8192
    pids = (wintypes.DWORD * count)()
    needed = wintypes.DWORD()
    if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(needed)):
        return
    total = int(needed.value) // ctypes.sizeof(wintypes.DWORD)
    for pid in list(pids)[:total]:
        if not pid:
            continue
        handle = _open_process(int(pid))
        if not handle:
            continue
        try:
            name = _process_name(handle)
            if not name:
                continue
            working_set = _process_memory(handle)
            if working_set:
                yield int(pid), name, working_set
        finally:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass


def top_processes(limit: int = 8) -> list[ProcessMemory]:
    """Return the largest accessible working sets, largest first."""
    rows = [
        ProcessMemory(pid=pid, name=name, working_set=ws)
        for pid, name, ws in _iter_processes()
    ]
    rows.sort(key=lambda row: row.working_set, reverse=True)
    return rows[:max(1, int(limit))]


def _trim_working_sets(progress: Callable[[str], None] | None = None,
                       protect_game: bool = True,
                       min_working_set_mb: int = 20) -> tuple[int, int, list[str]]:
    trimmed = 0
    skipped = 0
    protected: list[str] = []
    foreground = _foreground_pid()
    minimum = max(0, int(min_working_set_mb)) * 1024 * 1024
    psapi = ctypes.windll.psapi
    kernel32 = ctypes.windll.kernel32
    for pid, name, working_set in _iter_processes():
        if working_set < minimum:
            skipped += 1
            continue
        if _is_protected(name, pid, protect_game, foreground):
            skipped += 1
            if len(protected) < 8:
                protected.append(name)
            continue
        handle = _open_process(pid)
        if not handle:
            skipped += 1
            continue
        try:
            if psapi.EmptyWorkingSet(handle):
                trimmed += 1
                if progress and trimmed % 8 == 0:
                    progress("Trimmed %d processes..." % trimmed)
            else:
                skipped += 1
        finally:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass
    return trimmed, skipped, protected


def _enable_privilege(name: str) -> bool:
    try:
        advapi32 = ctypes.windll.advapi32
        kernel32 = ctypes.windll.kernel32
        token = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(),
            TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
            ctypes.byref(token),
        ):
            return False
        try:
            luid = _LUID()
            if not advapi32.LookupPrivilegeValueW(
                None, name, ctypes.byref(luid)
            ):
                return False
            privileges = _TOKEN_PRIVILEGES()
            privileges.PrivilegeCount = 1
            privileges.Privileges[0].Luid = luid
            privileges.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
            return bool(advapi32.AdjustTokenPrivileges(
                token, False, ctypes.byref(privileges), 0, None, None
            ))
        finally:
            kernel32.CloseHandle(token)
    except Exception:
        return False


def purge_standby_list() -> None:
    """Ask Windows to purge the standby page list. Requires elevation."""
    if os.name != "nt":
        raise MemoryError("Standby-list purge is only available on Windows.")
    if not is_admin():
        raise MemoryError(
            "Deep clean needs Administrator because Windows protects the "
            "standby-list API. Run 7vxOptimizer as Administrator, or use the "
            "normal Free Up RAM action."
        )
    if not _enable_privilege("SeProfileSingleProcessPrivilege"):
        raise MemoryError(
            "Windows did not grant SeProfileSingleProcessPrivilege. "
            "Run as Administrator and try again."
        )
    command = ctypes.c_int(MEMORY_PURGE_STANDBY_LIST)
    status = ctypes.windll.ntdll.NtSetSystemInformation(
        SYSTEM_MEMORY_LIST_INFORMATION,
        ctypes.byref(command),
        ctypes.sizeof(command),
    )
    if status != 0:
        raise MemoryError(
            "Windows rejected the standby-list purge (NTSTATUS 0x%08X). "
            "Nothing was changed." % (int(status) & 0xFFFFFFFF)
        )


def clean_memory(deep: bool = False, protect_game: bool = True,
                 progress: Callable[[str], None] | None = None) -> CleanResult:
    """Trim working sets, optionally purge standby memory, and measure both."""
    before = memory_status()
    if progress:
        progress("Before: %s available" % human_size(before.available))
    trimmed, skipped, protected = _trim_working_sets(
        progress=progress, protect_game=protect_game
    )
    standby = False
    errors: list[str] = []
    if deep:
        if progress:
            progress("Purging the standby list...")
        try:
            purge_standby_list()
            standby = True
        except Exception as exc:
            errors.append(str(exc))
    after = memory_status()
    if progress:
        progress("After: %s available" % human_size(after.available))
    return CleanResult(
        before=before, after=after, trimmed=trimmed, skipped=skipped,
        standby_purged=standby, errors=errors, protected=protected,
    )
