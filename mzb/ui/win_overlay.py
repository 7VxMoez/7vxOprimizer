"""Small Win32 helpers shared by the click-through overlays."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication

from ..engine import input_sim

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
WDA_NONE = 0x0
WDA_EXCLUDEFROMCAPTURE = 0x11

_U32 = None
_K32 = None


def _user32():
    global _U32
    if _U32 is None:
        dll = ctypes.WinDLL("user32", use_last_error=True)
        dll.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        dll.SetWindowPos.restype = wintypes.BOOL
        dll.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        dll.SetWindowDisplayAffinity.restype = wintypes.BOOL
        dll.GetForegroundWindow.restype = wintypes.HWND
        dll.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        dll.GetClientRect.restype = wintypes.BOOL
        dll.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        dll.ClientToScreen.restype = wintypes.BOOL
        dll.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
        ]
        dll.GetWindowThreadProcessId.restype = wintypes.DWORD
        dll.IsWindowVisible.argtypes = [wintypes.HWND]
        dll.IsWindowVisible.restype = wintypes.BOOL
        dll.IsIconic.argtypes = [wintypes.HWND]
        dll.IsIconic.restype = wintypes.BOOL
        dll.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        dll.GetWindowRect.restype = wintypes.BOOL
        dll.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM_PROC, wintypes.LPARAM]
        dll.EnumChildWindows.restype = wintypes.BOOL
        dll.EnumWindows.argtypes = [_ENUM_PROC, wintypes.LPARAM]
        dll.EnumWindows.restype = wintypes.BOOL
        _U32 = dll
    return _U32


def _kernel32():
    global _K32
    if _K32 is None:
        dll = ctypes.WinDLL("kernel32", use_last_error=True)
        dll.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        dll.OpenProcess.restype = wintypes.HANDLE
        dll.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, ctypes.c_wchar_p,
            ctypes.POINTER(wintypes.DWORD),
        ]
        dll.QueryFullProcessImageNameW.restype = wintypes.BOOL
        dll.CloseHandle.argtypes = [wintypes.HANDLE]
        dll.CloseHandle.restype = wintypes.BOOL
        _K32 = dll
    return _K32


def set_topmost(widget) -> None:
    """Re-assert topmost without stealing focus (games can push it down)."""
    if os.name != "nt" or widget is None or not widget.isVisible():
        return
    try:
        _user32().SetWindowPos(
            wintypes.HWND(int(widget.winId())), wintypes.HWND(HWND_TOPMOST),
            0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


def exclude_from_capture(widget, exclude: bool) -> bool:
    """Hide a window from screenshots and recordings (Windows 10 2004+)."""
    if os.name != "nt" or widget is None:
        return False
    try:
        return bool(_user32().SetWindowDisplayAffinity(
            wintypes.HWND(int(widget.winId())),
            WDA_EXCLUDEFROMCAPTURE if exclude else WDA_NONE,
        ))
    except Exception:
        return False


def physical_to_logical(x: int, y: int) -> QPoint:
    """Convert a Win32 (physical pixel) point to Qt's logical coordinates."""
    for screen in QGuiApplication.screens():
        geo = screen.geometry()
        dpr = screen.devicePixelRatio() or 1.0
        native = QRect(geo.x(), geo.y(), int(geo.width() * dpr),
                       int(geo.height() * dpr))
        if native.contains(int(x), int(y)):
            return QPoint(
                int(round(geo.x() + (x - geo.x()) / dpr)),
                int(round(geo.y() + (y - geo.y()) / dpr)),
            )
    return QPoint(int(x), int(y))


def _exe_of(hwnd) -> str:
    user32 = _user32()
    pid = wintypes.DWORD(0)
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return ""
    kernel32 = _kernel32()
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(handle)


def _client_rect(hwnd) -> tuple[int, int, int, int] | None:
    user32 = _user32()
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    origin = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width < 200 or height < 150:
        return None
    return origin.x, origin.y, width, height


def foreground_client() -> tuple[str, tuple[int, int, int, int] | None]:
    """(exe name, physical client rect) of the foreground window."""
    if os.name != "nt":
        return "", None
    try:
        hwnd = _user32().GetForegroundWindow()
        if not hwnd:
            return "", None
        return _exe_of(hwnd), _client_rect(hwnd)
    except Exception:
        return "", None


_ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _largest_child(hwnd, parent_area: int) -> tuple[int, int, int, int] | None:
    """GameLoop draws the game in a child window next to its side toolbar;
    centre on that render surface rather than the whole frame."""
    user32 = _user32()
    best: list = [None, 0]

    def visit(child, _lparam):
        try:
            if not user32.IsWindowVisible(child):
                return True
            rect = wintypes.RECT()
            if not user32.GetWindowRect(child, ctypes.byref(rect)):
                return True
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            area = width * height
            if area > best[1] and width >= 320 and height >= 240:
                best[0] = (rect.left, rect.top, width, height)
                best[1] = area
        except Exception:
            pass
        return True

    callback = _ENUM_PROC(visit)
    try:
        user32.EnumChildWindows(hwnd, callback, 0)
    except Exception:
        return None
    if best[0] is not None and best[1] >= parent_area * 0.55:
        return best[0]
    return None


def _main_gameloop_window(foreground):
    """Largest visible top-level window of the foreground GameLoop process."""
    user32 = _user32()
    best: list = [None, 0]
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))
    owner = pid.value

    def visit(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            other = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(other))
            if other.value != owner:
                return True
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True
            area = (rect.right - rect.left) * (rect.bottom - rect.top)
            if area > best[1]:
                best[0], best[1] = hwnd, area
        except Exception:
            pass
        return True

    callback = _ENUM_PROC(visit)
    try:
        user32.EnumWindows(callback, 0)
    except Exception:
        return None
    return best[0]


def gameloop_client_rect() -> tuple[int, int, int, int] | None:
    """Physical rect of GameLoop's game surface when GameLoop is in front."""
    if os.name != "nt":
        return None
    try:
        user32 = _user32()
        hwnd = user32.GetForegroundWindow()
        if not hwnd or not is_gameloop_name(_exe_of(hwnd)):
            return None
        if user32.IsIconic(hwnd):
            return None
        # GameLoop also owns side windows (Auxiliary Screen / store); centre
        # on its biggest visible window, which is the game.
        hwnd = _main_gameloop_window(hwnd) or hwnd
        rect = _client_rect(hwnd)
        if rect is None:
            return None
        child = _largest_child(hwnd, rect[2] * rect[3])
        return child or rect
    except Exception:
        return None


def is_gameloop_name(name: str) -> bool:
    return any(token in (name or "") for token in input_sim.GAMELOOP_EXECUTABLES)
