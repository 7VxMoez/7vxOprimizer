"""Administrator (elevation) checks.

GameLoop starts its emulator as administrator.  Windows' User Interface
Privilege Isolation (UIPI) silently drops synthetic keys and clicks that a
normal-level app sends to an elevated window - SendInput still reports
success.  Key combos and macros therefore only reach GameLoop when
7vxOptimizer runs as administrator too.  Overlays and global hotkeys are not
affected.
"""
from __future__ import annotations

import csv
import ctypes
import io
import os
import subprocess
import sys
import time
from ctypes import wintypes

TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
GAMELOOP_EXES = ("androidemulatoren.exe", "androidemulator.exe", "aow_exe.exe")
CREATE_NO_WINDOW = 0x08000000

_cache: dict[str, tuple[float, object]] = {}


def is_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def process_elevated(pid: int) -> bool | None:
    """True/False for a process' elevation, None when it cannot be read.

    A normal-level app may be refused even the token of an elevated process;
    that refusal itself means "elevated" in practice, so callers treat None
    as "probably elevated" only when the process is known to exist.
    """
    if os.name != "nt":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return None
    token = wintypes.HANDLE()
    try:
        if not advapi32.OpenProcessToken(handle, TOKEN_QUERY, ctypes.byref(token)):
            return None
        value = wintypes.DWORD()
        size = wintypes.DWORD()
        if not advapi32.GetTokenInformation(
            token, TOKEN_ELEVATION, ctypes.byref(value), 4, ctypes.byref(size)
        ):
            return None
        return bool(value.value)
    finally:
        if token:
            kernel32.CloseHandle(token)
        kernel32.CloseHandle(handle)


def gameloop_pids() -> list[int]:
    try:
        out = subprocess.run(
            ["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
            timeout=8, creationflags=CREATE_NO_WINDOW,
        ).stdout
    except Exception:
        return []
    pids = []
    for row in csv.reader(io.StringIO(out)):
        if len(row) >= 2 and row[0].lower() in GAMELOOP_EXES:
            try:
                pids.append(int(row[1]))
            except ValueError:
                pass
    return pids


def gameloop_elevated(max_age: float = 5.0) -> bool | None:
    """True when GameLoop runs as admin, False when it runs normally,
    None when GameLoop is not running.  Cached for ``max_age`` seconds."""
    cached = _cache.get("gameloop")
    now = time.monotonic()
    if cached and now - cached[0] < max_age:
        return cached[1]  # type: ignore[return-value]
    pids = gameloop_pids()
    result: bool | None
    if not pids:
        result = None
    else:
        states = [process_elevated(pid) for pid in pids[:4]]
        result = any(state is not False for state in states)
    _cache["gameloop"] = (now, result)
    return result


def input_blocked() -> bool:
    """True when keys sent from this app would be dropped by GameLoop."""
    return not is_admin() and gameloop_elevated() is True


def relaunch_as_admin(extra_args: list[str] | None = None) -> bool:
    """Start this app again as administrator (UAC prompt). True if started."""
    if os.name != "nt":
        return False
    if getattr(sys, "frozen", False):
        program = sys.executable
        args = list(sys.argv[1:])
    else:
        program = sys.executable
        script = os.path.abspath(sys.argv[0])
        args = [script] + list(sys.argv[1:])
    args = [arg for arg in args if arg != "--elevated"] + ["--elevated"]
    args += list(extra_args or [])
    params = subprocess.list2cmdline(args)
    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", program, params, os.getcwd(), 1
        )
    except Exception:
        return False
    return int(result) > 32
