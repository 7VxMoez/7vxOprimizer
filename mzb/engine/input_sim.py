"""Thin, honest Win32 synthetic-input helpers.

These helpers use ``SendInput`` only.  They do not inject into a process, read
or write game memory, hook anti-cheat, or hide themselves from the game.  The
OS accepts or rejects each event; the caller reports that count and never
claims the game actually acted on it.

Requires Windows.  On any other platform the functions raise ``InputError``.
"""
from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from functools import lru_cache
from typing import Iterable

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC_EX = 4
# Send hardware scan codes as well as VK codes; emulators read scan codes.
USE_SCANCODES = True

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_XBUTTON1 = 0x05
VK_XBUTTON2 = 0x06
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_PRIOR = 0x21
VK_NEXT = 0x22
VK_END = 0x23
VK_HOME = 0x24
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_INSERT = 0x2D
VK_DELETE = 0x2E
VK_LWIN = 0x5B
VK_F1 = 0x70
VK_F12 = 0x7B

VK_NAMES: dict[str, int] = {
    "left": VK_LBUTTON, "lmb": VK_LBUTTON, "mouse left": VK_LBUTTON,
    "right": VK_RBUTTON, "rmb": VK_RBUTTON, "mouse right": VK_RBUTTON,
    "middle": VK_MBUTTON, "mmb": VK_MBUTTON, "mouse middle": VK_MBUTTON,
    "g4": VK_XBUTTON1, "xbutton1": VK_XBUTTON1, "side 1": VK_XBUTTON1,
    "g5": VK_XBUTTON2, "xbutton2": VK_XBUTTON2, "side 2": VK_XBUTTON2,
    "backspace": VK_BACK, "tab": VK_TAB, "enter": VK_RETURN,
    "shift": VK_SHIFT, "ctrl": VK_CONTROL, "control": VK_CONTROL,
    "alt": VK_MENU, "esc": VK_ESCAPE, "escape": VK_ESCAPE,
    "space": VK_SPACE, "sp": VK_SPACE,
    "page up": VK_PRIOR, "page down": VK_NEXT, "end": VK_END, "home": VK_HOME,
    "left arrow": VK_LEFT, "up arrow": VK_UP, "right arrow": VK_RIGHT,
    "down arrow": VK_DOWN, "←": VK_LEFT, "↑": VK_UP, "→": VK_RIGHT, "↓": VK_DOWN,
    "insert": VK_INSERT, "delete": VK_DELETE, "win": VK_LWIN,
}
for _index in range(26):
    VK_NAMES[chr(ord("A") + _index)] = 0x41 + _index
for _digit in range(10):
    VK_NAMES[str(_digit)] = 0x30 + _digit
for _index in range(1, 13):
    VK_NAMES["f%d" % _index] = VK_F1 + _index - 1

EXTENDED_VKS = frozenset((
    VK_PRIOR, VK_NEXT, VK_END, VK_HOME, VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN,
    VK_INSERT, VK_DELETE, VK_LWIN,
))

_MOUSE_VKS = frozenset((VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2))
# Short aliases that read better as plain letters inside a combo ("sp" = S+P).
_LETTER_RUNS = frozenset(("sp", "lmb", "rmb", "mmb"))

MOUSE_BUTTONS = {
    "left": VK_LBUTTON, "right": VK_RBUTTON, "middle": VK_MBUTTON,
    "g4": VK_XBUTTON1, "xbutton1": VK_XBUTTON1,
    "g5": VK_XBUTTON2, "xbutton2": VK_XBUTTON2,
}

MOUSE_DOWN_FLAGS = {
    "left": MOUSEEVENTF_LEFTDOWN, "right": MOUSEEVENTF_RIGHTDOWN,
    "middle": MOUSEEVENTF_MIDDLEDOWN, "g4": MOUSEEVENTF_XDOWN,
    "g5": MOUSEEVENTF_XDOWN,
}
MOUSE_UP_FLAGS = {
    "left": MOUSEEVENTF_LEFTUP, "right": MOUSEEVENTF_RIGHTUP,
    "middle": MOUSEEVENTF_MIDDLEUP, "g4": MOUSEEVENTF_XUP,
    "g5": MOUSEEVENTF_XUP,
}
MOUSE_X_DATA = {"g4": XBUTTON1, "g5": XBUTTON2}

GAMELOOP_EXECUTABLES = (
    "androidemulator", "gameloop", "txgameassistant", "mobilegamepc",
)


class InputError(Exception):
    """Windows refused a synthetic input event."""


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _user32():
    if not hasattr(ctypes, "windll"):
        raise InputError("Synthetic input is only available on Windows.")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    return user32


def _send(items: Iterable[INPUT]) -> int:
    inputs = list(items)
    if not inputs:
        return 0
    array = (INPUT * len(inputs))(*inputs)
    sent = _user32().SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise InputError(
            "Windows accepted %d of %d input events (error %d). "
            "The target may be elevated or input may be blocked."
            % (sent, len(inputs), ctypes.get_last_error())
        )
    return int(sent)


def parse_key(text: object) -> int:
    """Convert UI text such as ``C``, ``G5`` or ``Middle`` into a VK code."""
    raw = str(text or "").strip().lower().replace("_", " ")
    if raw in VK_NAMES:
        return VK_NAMES[raw]
    if len(raw) == 1 and raw.isalnum():
        return ord(raw.upper())
    if raw.startswith("mouse "):
        raw = raw[6:].strip()
        if raw in VK_NAMES:
            return VK_NAMES[raw]
    raise InputError("Unknown key or mouse button: %s" % (text or "(empty)"))


def key_label(vk: object) -> str:
    try:
        code = int(vk)
    except (TypeError, ValueError):
        return str(vk or "")
    # Prefer stable UI labels over the last alias that happened to be added.
    canonical = {
        VK_LBUTTON: "LEFT", VK_RBUTTON: "RIGHT", VK_MBUTTON: "MIDDLE",
        VK_XBUTTON1: "G4", VK_XBUTTON2: "G5", VK_BACK: "BACKSPACE",
        VK_TAB: "TAB", VK_RETURN: "ENTER", VK_SHIFT: "SHIFT",
        VK_CONTROL: "CTRL", VK_MENU: "ALT", VK_ESCAPE: "ESC",
        VK_SPACE: "SPACE", VK_PRIOR: "PAGE UP", VK_NEXT: "PAGE DOWN",
        VK_END: "END", VK_HOME: "HOME", VK_LEFT: "LEFT ARROW",
        VK_UP: "UP ARROW", VK_RIGHT: "RIGHT ARROW", VK_DOWN: "DOWN ARROW",
        VK_INSERT: "INSERT", VK_DELETE: "DELETE", VK_LWIN: "WIN",
    }
    if code in canonical:
        return canonical[code]
    if 0x30 <= code <= 0x39:
        return chr(code)
    if 0x41 <= code <= 0x5A:
        return chr(code)
    if VK_F1 <= code <= VK_F12:
        return "F%d" % (code - VK_F1 + 1)
    return "VK-%d" % code


def is_mouse(vk: object) -> bool:
    try:
        code = parse_key(vk) if isinstance(vk, str) else int(vk)
        return code in (
            VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2
        )
    except (TypeError, ValueError, InputError):
        return False


def parse_keys(text: object) -> list[int]:
    """Turn ``kz``, ``K Z``, ``ctrl+z``, ``SPACE`` or ``C,V`` into VK codes.

    A word that is a known key name (SPACE, F5, CTRL, ...) is one key; any
    other run of letters/digits such as ``kz`` is split into single keys,
    so "kz" means the K key and the Z key.
    """
    raw = str(text or "").strip()
    if not raw:
        raise InputError("No keys entered.")
    lowered = raw.lower().replace("_", " ")
    if (lowered in VK_NAMES and lowered not in _LETTER_RUNS
            and VK_NAMES[lowered] not in _MOUSE_VKS):
        return [VK_NAMES[lowered]]
    parts = [part for part in re.split(r"[\s+,;]+", raw) if part]
    codes: list[int] = []
    for part in parts:
        name = part.lower().strip("{}")
        if name in VK_NAMES and name not in _LETTER_RUNS:
            code = VK_NAMES[name]
            if code in _MOUSE_VKS:
                raise InputError(
                    "%s is a mouse button. For arrow keys type LEFT ARROW, "
                    "UP ARROW, ..." % part
                )
            codes.append(code)
        elif part.isalnum():
            codes.extend(ord(char.upper()) for char in part)
        else:
            raise InputError("Unknown key: %s" % part)
    if not codes:
        raise InputError("No keys entered.")
    if len(codes) > 12:
        raise InputError("Use at most 12 keys in one combo.")
    return codes


@lru_cache(maxsize=256)
def scan_code(vk: int) -> tuple[int, bool]:
    """Hardware scan code for a VK, plus whether it is an extended key.

    Emulators such as GameLoop read the scan code of a key event, so a pure
    virtual-key event (scan code 0) is often ignored by their key mapping.
    """
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
        user32.MapVirtualKeyW.restype = wintypes.UINT
        value = int(user32.MapVirtualKeyW(int(vk), MAPVK_VK_TO_VSC_EX))
    except Exception:
        return 0, False
    extended = (value & 0xFF00) in (0xE000, 0xE100) or int(vk) in EXTENDED_VKS
    return value & 0xFF, extended


def _key_input(vk: int, up: bool) -> INPUT:
    item = INPUT()
    item.type = INPUT_KEYBOARD
    flags = KEYEVENTF_KEYUP if up else 0
    scan, extended = (0, False)
    if USE_SCANCODES:
        scan, extended = scan_code(int(vk))
    if scan:
        flags |= KEYEVENTF_SCANCODE
        if extended:
            flags |= KEYEVENTF_EXTENDEDKEY
    item.ki = KEYBDINPUT(0, scan, flags, 0, None)
    item.ki.wVk = vk
    return item


def press_combo(codes: Iterable[int], hold_ms: float = 40.0,
                mode: str = "together", gap_ms: float = 0.0,
                sleep=time.sleep) -> int:
    """Press keys together (all down, hold, all up) or as a fast sequence."""
    keys = [int(code) for code in codes]
    if not keys:
        return 0
    hold = max(0.0, float(hold_ms)) / 1000.0
    gap = max(0.0, float(gap_ms)) / 1000.0
    count = 0
    if mode == "sequence":
        for index, code in enumerate(keys):
            count += _send([_key_input(code, False)])
            if hold:
                sleep(hold)
            count += _send([_key_input(code, True)])
            if gap and index < len(keys) - 1:
                sleep(gap)
        return count
    if mode == "rolling":
        # Each key goes down a moment after the previous one and all are
        # released together - like a very fast finger roll.
        for index, code in enumerate(keys):
            count += _send([_key_input(code, False)])
            if gap and index < len(keys) - 1:
                sleep(gap)
        if hold:
            sleep(hold)
        return count + _send([_key_input(code, True) for code in reversed(keys)])
    count += _send([_key_input(code, False) for code in keys])
    if hold:
        sleep(hold)
    return count + _send([_key_input(code, True) for code in reversed(keys)])


def keys_down(*keys: object) -> int:
    """Press several keys in one SendInput call so they start together."""
    codes = [parse_key(key) if isinstance(key, str) else int(key) for key in keys]
    return _send([_key_input(code, False) for code in codes])


def keys_up(*keys: object) -> int:
    """Release several keys in one SendInput call."""
    codes = [parse_key(key) if isinstance(key, str) else int(key) for key in keys]
    return _send([_key_input(code, True) for code in codes])


def key_down(vk: object) -> int:
    return keys_down(vk)


def key_up(vk: object) -> int:
    return keys_up(vk)


def tap_key(vk: object, hold_ms: float = 25.0) -> int:
    code = parse_key(vk) if isinstance(vk, str) else int(vk)
    count = key_down(code)
    if hold_ms > 0:
        time.sleep(max(0.0, float(hold_ms)) / 1000.0)
    return count + key_up(code)


def _mouse_input(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    item = INPUT()
    item.type = INPUT_MOUSE
    item.mi = MOUSEINPUT(dx, dy, data, flags, 0, None)
    return item


def mouse_button(button: object, down: bool) -> int:
    name = str(button or "").strip().lower()
    if name not in MOUSE_DOWN_FLAGS:
        raise InputError("Unknown mouse button: %s" % button)
    flags = (MOUSE_DOWN_FLAGS if down else MOUSE_UP_FLAGS)[name]
    return _send([_mouse_input(flags, data=MOUSE_X_DATA.get(name, 0))])


def click(button: object = "left", hold_ms: float = 25.0) -> int:
    count = mouse_button(button, True)
    if hold_ms > 0:
        time.sleep(max(0.0, float(hold_ms)) / 1000.0)
    return count + mouse_button(button, False)


def move_relative(dx: int, dy: int) -> int:
    return _send([_mouse_input(MOUSEEVENTF_MOVE, int(dx), int(dy))])


def scroll(amount: int) -> int:
    # WHEEL_DELTA is 120 per notch; negative scrolls down.
    return _send([_mouse_input(MOUSEEVENTF_WHEEL, data=int(amount) * 120)])


def type_text(text: str, delay_ms: float = 0.0) -> int:
    """Send Unicode characters. Some games ignore Unicode input."""
    total = 0
    for char in str(text or ""):
        code = ord(char)
        down = INPUT()
        down.type = INPUT_KEYBOARD
        down.ki = KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, None)
        up = INPUT()
        up.type = INPUT_KEYBOARD
        up.ki = KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)
        total += _send([down, up])
        if delay_ms > 0:
            time.sleep(float(delay_ms) / 1000.0)
    return total


def is_down(vk: object) -> bool:
    code = parse_key(vk) if isinstance(vk, str) else int(vk)
    return bool(_user32().GetAsyncKeyState(code) & 0x8000)


def foreground_executable() -> str:
    """Lower-case file name of the foreground window's executable, or ''."""
    user32 = _user32()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return ""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    buffer = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(1024)
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    if not ok:
        return ""
    return buffer.value.rsplit("\\", 1)[-1].lower()


def is_gameloop_foreground() -> bool:
    name = foreground_executable()
    return any(token in name for token in GAMELOOP_EXECUTABLES)
