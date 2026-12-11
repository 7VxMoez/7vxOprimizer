"""Real Windows monitor/display and GameLoop resolution helpers.

GameLoop stores its Android VM display size in the current user's registry:

    HKCU\\Software\\Tencent\\MobileGamePC
        VMResWidth  (DWORD)
        VMResHeight (DWORD)

This module reads those values, enumerates the real Windows monitors and their
reported display modes with the Win32 API, and writes a new size only after
reading back the exact value.  It never invents a monitor mode and never claims
that GameLoop is running at a resolution that has not been written.
"""
from __future__ import annotations

import ctypes
import os
import time
import winreg
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path

from .utils import data_dir, load_json, save_json

KEY_PATH = r"Software\Tencent\MobileGamePC"
VALUE_WIDTH = "VMResWidth"
VALUE_HEIGHT = "VMResHeight"
ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DISPLAY_DEVICE_ACTIVE = 0x1
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4
DISPLAY_DEVICE_MIRRORING_DRIVER = 0x8
HISTORY_FILE = "resolution_history.json"
DISPLAY_HISTORY_FILE = "display_mode_history.json"
MAX_HISTORY = 30

# ChangeDisplaySettingsEx flags / return values.
CDS_UPDATEREGISTRY = 0x00000001
CDS_TEST = 0x00000002
CDS_FULLSCREEN = 0x00000004
CDS_GLOBAL = 0x00000008
CDS_SET_PRIMARY = 0x00000010
CDS_NORESET = 0x10000000
CDS_RESET = 0x40000000
DISP_CHANGE_SUCCESSFUL = 0
DISP_CHANGE_RESTART = 1
DISP_CHANGE_FAILED = -1
DISP_CHANGE_BADMODE = -2
DISP_CHANGE_NOTUPDATED = -3
DISP_CHANGE_BADFLAGS = -4
DISP_CHANGE_BADPARAM = -5
DISP_CHANGE_BADDUALVIEW = -6

# DEVMODE.dmFields bits used by the display-mode editor.
DM_BITSPERPEL = 0x00040000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000


class DisplayError(Exception):
    """A friendly, safe-to-show display/resolution error."""


@dataclass(frozen=True)
class Resolution:
    width: int
    height: int

    @property
    def text(self) -> str:
        return "%d \u00d7 %d" % (self.width, self.height)

    def as_tuple(self) -> tuple[int, int]:
        return self.width, self.height


@dataclass(frozen=True)
class DisplayMode:
    width: int
    height: int
    refresh: int = 0
    bpp: int = 32

    @property
    def text(self) -> str:
        if self.refresh:
            return "%d \u00d7 %d @ %d Hz" % (
                self.width, self.height, self.refresh,
            )
        return "%d \u00d7 %d" % (self.width, self.height)


@dataclass
class MonitorInfo:
    device: str
    description: str
    width: int
    height: int
    refresh: int
    x: int = 0
    y: int = 0
    primary: bool = False
    modes: list[DisplayMode] = field(default_factory=list)

    @property
    def label(self) -> str:
        suffix = " \u00b7 Primary" if self.primary else ""
        hz = " @ %d Hz" % self.refresh if self.refresh else ""
        return "%s \u2014 %d \u00d7 %d%s%s" % (
            self.device, self.width, self.height, hz, suffix,
        )

    @property
    def current(self) -> Resolution:
        return Resolution(self.width, self.height)

    def supports(self, width: int, height: int) -> bool:
        if int(width) <= 0 or int(height) <= 0:
            return False
        if (int(width), int(height)) == (self.width, self.height):
            return True
        return any(m.width == int(width) and m.height == int(height)
                   for m in self.modes)

    def max_refresh(self, width: int, height: int) -> int:
        values = [m.refresh for m in self.modes
                  if m.width == int(width) and m.height == int(height)]
        if (int(width), int(height)) == (self.width, self.height):
            values.append(self.refresh)
        return max(values or [0])

    def has_modes(self) -> bool:
        return bool(self.modes)


@dataclass
class ResolutionWriteResult:
    previous: Resolution | None
    current: Resolution
    verified: bool
    changed: bool
    source: str = ""


@dataclass
class DisplayModeResult:
    """A real Windows display-mode change with its verified before/after."""

    device: str
    previous: DisplayMode
    current: DisplayMode
    changed: bool
    verified: bool
    source: str = ""
    message: str = ""


# --------------------------------------------------------------------------- Win32 structures
class _POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


def _enum_display_devices() -> list[_DISPLAY_DEVICEW]:
    out: list[_DISPLAY_DEVICEW] = []
    try:
        user32 = ctypes.windll.user32
        index = 0
        while index < 32:
            device = _DISPLAY_DEVICEW()
            device.cb = ctypes.sizeof(_DISPLAY_DEVICEW)
            if not user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
                break
            out.append(device)
            index += 1
    except Exception:
        pass
    return out


def _current_mode(device_name: str) -> _DEVMODEW | None:
    try:
        user32 = ctypes.windll.user32
        mode = _DEVMODEW()
        mode.dmSize = ctypes.sizeof(_DEVMODEW)
        if user32.EnumDisplaySettingsW(
            device_name, ENUM_CURRENT_SETTINGS, ctypes.byref(mode)
        ):
            return mode
    except Exception:
        pass
    return None


def _all_modes(device_name: str) -> list[DisplayMode]:
    modes: dict[tuple[int, int, int], DisplayMode] = {}
    try:
        user32 = ctypes.windll.user32
        index = 0
        while index < 400:
            mode = _DEVMODEW()
            mode.dmSize = ctypes.sizeof(_DEVMODEW)
            if not user32.EnumDisplaySettingsW(
                device_name, index, ctypes.byref(mode)
            ):
                break
            width = int(mode.dmPelsWidth)
            height = int(mode.dmPelsHeight)
            refresh = int(mode.dmDisplayFrequency)
            bpp = int(mode.dmBitsPerPel)
            if width >= 640 and height >= 480 and bpp >= 32:
                modes[(width, height, refresh)] = DisplayMode(
                    width, height, refresh, bpp,
                )
            index += 1
    except Exception:
        pass
    return sorted(
        modes.values(), key=lambda m: (m.width * m.height, m.width,
                                      m.height, m.refresh)
    )


def list_monitors() -> list[MonitorInfo]:
    """Return every active Windows display with its real supported modes."""
    monitors: list[MonitorInfo] = []
    for device in _enum_display_devices():
        if not (int(device.StateFlags) & DISPLAY_DEVICE_ACTIVE):
            continue
        if int(device.StateFlags) & DISPLAY_DEVICE_MIRRORING_DRIVER:
            continue
        name = str(device.DeviceName or "").strip()
        if not name:
            continue
        current = _current_mode(name)
        if current is None:
            continue
        modes = _all_modes(name)
        monitors.append(MonitorInfo(
            device=name,
            description=str(device.DeviceString or "Display"),
            width=int(current.dmPelsWidth),
            height=int(current.dmPelsHeight),
            refresh=int(current.dmDisplayFrequency or 0),
            x=int(current.dmPosition.x),
            y=int(current.dmPosition.y),
            primary=bool(int(device.StateFlags) & DISPLAY_DEVICE_PRIMARY_DEVICE),
            modes=modes,
        ))
    monitors.sort(key=lambda m: (not m.primary, m.x, m.y, m.device))
    if not monitors:
        # A final honest fallback: the desktop size is still a real mode even
        # when EnumDisplaySettings is unavailable (for example in a remote
        # session).  It is labelled with the desktop metrics only.
        try:
            user32 = ctypes.windll.user32
            width = int(user32.GetSystemMetrics(0))
            height = int(user32.GetSystemMetrics(1))
            if width > 0 and height > 0:
                monitors.append(MonitorInfo(
                    device="\\\\.\\DISPLAY1",
                    description="Windows desktop",
                    width=width, height=height, refresh=0, primary=True,
                    modes=[DisplayMode(width, height, 0, 32)],
                ))
        except Exception:
            pass
    return monitors


def selected_monitor(device: str = "") -> MonitorInfo:
    monitors = list_monitors()
    if not monitors:
        raise DisplayError(
            "Windows did not report a display monitor.\n\n"
            "Use “Scan monitors” again after the display is awake."
        )
    if device:
        for monitor in monitors:
            if monitor.device.lower() == str(device).lower():
                return monitor
    primary = next((m for m in monitors if m.primary), monitors[0])
    return primary


def all_reported_resolutions(monitors: list[MonitorInfo] | None = None) -> list[DisplayMode]:
    monitors = monitors if monitors is not None else list_monitors()
    unique: dict[tuple[int, int], DisplayMode] = {}
    for monitor in monitors:
        for mode in monitor.modes:
            key = (mode.width, mode.height)
            old = unique.get(key)
            if old is None or mode.refresh > old.refresh:
                unique[key] = mode
    return sorted(unique.values(), key=lambda m: (m.width * m.height,
                                                 m.width, m.height))


# --------------------------------------------------------------------------- Windows display modes
def _mode_text(width: int, height: int, refresh: int = 0) -> str:
    if refresh:
        return "%d \u00d7 %d @ %d Hz" % (width, height, refresh)
    return "%d \u00d7 %d" % (width, height)


def display_change_error(code: int) -> str:
    """Translate a real ChangeDisplaySettingsExW return code."""
    messages = {
        DISP_CHANGE_SUCCESSFUL: "Windows accepted the display mode.",
        DISP_CHANGE_RESTART: (
            "Windows says the display mode was accepted but requires a restart "
            "before it takes effect."
        ),
        DISP_CHANGE_FAILED: (
            "Windows could not apply the display mode. The graphics driver may "
            "not support this exact resolution and refresh rate."
        ),
        DISP_CHANGE_BADMODE: (
            "Windows rejected this display mode as unsupported by the selected "
            "monitor or graphics driver."
        ),
        DISP_CHANGE_NOTUPDATED: (
            "Windows could not write the display mode to the registry."
        ),
        DISP_CHANGE_BADFLAGS: "Windows rejected the display flags.",
        DISP_CHANGE_BADPARAM: "Windows rejected one of the display parameters.",
        DISP_CHANGE_BADDUALVIEW: (
            "Windows rejected the mode while a dual-view display configuration "
            "is active."
        ),
    }
    return messages.get(int(code), "Windows returned display error code %d." % int(code))


def _validate_display_mode(width: int, height: int, refresh: int = 0) -> tuple[int, int, int]:
    try:
        width = int(width)
        height = int(height)
        refresh = int(refresh or 0)
    except (TypeError, ValueError):
        raise DisplayError("Display width, height and refresh rate must be whole numbers.")
    if not (320 <= width <= 7680 and 240 <= height <= 7680):
        raise DisplayError("Display resolution must be between 320 x 240 and 7680 x 7680.")
    if refresh and not (24 <= refresh <= 360):
        raise DisplayError("Refresh rate must be between 24 Hz and 360 Hz.")
    return width, height, refresh


def _desired_devmode(width: int, height: int, refresh: int) -> _DEVMODEW:
    mode = _DEVMODEW()
    mode.dmSize = ctypes.sizeof(_DEVMODEW)
    mode.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL
    mode.dmPelsWidth = int(width)
    mode.dmPelsHeight = int(height)
    mode.dmBitsPerPel = 32
    if int(refresh or 0) > 0:
        mode.dmFields |= DM_DISPLAYFREQUENCY
        mode.dmDisplayFrequency = int(refresh)
    return mode


def _change_display_mode(device: str, width: int, height: int,
                         refresh: int, flags: int) -> int:
    try:
        user32 = ctypes.windll.user32
        fn = user32.ChangeDisplaySettingsExW
        fn.argtypes = [
            wintypes.LPCWSTR, ctypes.POINTER(_DEVMODEW), wintypes.HWND,
            wintypes.DWORD, wintypes.LPVOID,
        ]
        fn.restype = ctypes.c_long
        mode = _desired_devmode(width, height, refresh)
        return int(fn(str(device), ctypes.byref(mode), None, int(flags), None))
    except Exception as exc:
        raise DisplayError("Windows could not call the display API:\n%s" % exc)


def read_display_mode(device: str = "") -> DisplayMode:
    """Read the selected monitor's current real Windows display mode."""
    monitor = selected_monitor(device)
    return DisplayMode(monitor.width, monitor.height, monitor.refresh, 32)


def test_display_mode(device: str, width: int, height: int,
                      refresh: int = 0) -> str:
    """Ask Windows/driver whether a mode is supported without changing it."""
    monitor = selected_monitor(device)
    if device and monitor.device.lower() != str(device).lower():
        raise DisplayError(
            "The selected display is no longer connected:\n%s\n\n"
            "Use “Scan displays” to refresh the monitor list." % device
        )
    width, height, refresh = _validate_display_mode(width, height, refresh)
    code = _change_display_mode(monitor.device, width, height, refresh, CDS_TEST)
    if code != DISP_CHANGE_SUCCESSFUL:
        raise DisplayError(
            "%s\n\nRequested: %s."
            % (display_change_error(code), _mode_text(width, height, refresh))
        )
    return "Windows accepts %s on %s." % (
        _mode_text(width, height, refresh), monitor.device,
    )


def _last_display_history() -> dict | None:
    data = load_json(data_dir() / DISPLAY_HISTORY_FILE, [])
    if not isinstance(data, list) or not data:
        return None
    last = data[-1]
    return last if isinstance(last, dict) else None


def _mode_from_json(item) -> DisplayMode | None:
    if not isinstance(item, dict):
        return None
    try:
        width = int(item.get("width", 0))
        height = int(item.get("height", 0))
        refresh = int(item.get("refresh", 0) or 0)
    except (TypeError, ValueError):
        return None
    if width <= 0 or height <= 0:
        return None
    return DisplayMode(width, height, refresh, int(item.get("bpp", 32) or 32))


def _record_display_change(device: str, previous: DisplayMode,
                           current: DisplayMode, source: str) -> None:
    data = load_json(data_dir() / DISPLAY_HISTORY_FILE, [])
    if not isinstance(data, list):
        data = []
    data.append({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "device": str(device),
        "previous": {
            "width": previous.width, "height": previous.height,
            "refresh": previous.refresh, "bpp": previous.bpp,
        },
        "current": {
            "width": current.width, "height": current.height,
            "refresh": current.refresh, "bpp": current.bpp,
        },
        "source": str(source or "manual"),
    })
    save_json(data_dir() / DISPLAY_HISTORY_FILE, data[-MAX_HISTORY:])


def previous_display_mode() -> tuple[str, DisplayMode] | None:
    """Return the mode and device from before the most recent display change."""
    last = _last_display_history()
    if not last:
        return None
    previous = _mode_from_json(last.get("previous"))
    device = str(last.get("device") or "")
    if previous is None or not device:
        return None
    return device, previous


def display_mode_history() -> list[dict]:
    data = load_json(data_dir() / DISPLAY_HISTORY_FILE, [])
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


def _same_display_mode(a: DisplayMode, b: DisplayMode) -> bool:
    if (a.width, a.height) != (b.width, b.height):
        return False
    if a.refresh != b.refresh:
        if not (a.refresh and b.refresh):
            return False
        if abs(a.refresh - b.refresh) > 1:
            return False
    return True


def apply_display_mode(device: str, width: int, height: int,
                       refresh: int = 0, progress=None,
                       source: str = "manual") -> DisplayModeResult:
    """Change a real Windows display mode and verify the result.

    The new mode is first checked with ``CDS_TEST``.  It is then applied with
    ``CDS_UPDATEREGISTRY`` and read back.  If Windows does not report the
    requested size, the previous mode is restored and a ``DisplayError`` is
    raised so the UI cannot claim a fake success.
    """
    monitor = selected_monitor(device)
    if device and monitor.device.lower() != str(device).lower():
        raise DisplayError(
            "The selected display is no longer connected:\n%s\n\n"
            "Use “Scan displays” to refresh the monitor list." % device
        )
    width, height, refresh = _validate_display_mode(width, height, refresh)
    refresh = refresh or monitor.refresh
    previous = DisplayMode(monitor.width, monitor.height, monitor.refresh, 32)
    desired = DisplayMode(width, height, refresh, 32)

    if _same_display_mode(previous, desired):
        return DisplayModeResult(
            monitor.device, previous, previous, False, True, source,
            "The selected display is already using %s." % desired.text,
        )

    if progress:
        progress("Checking %s with the Windows display driver..." % desired.text)
    code = _change_display_mode(monitor.device, width, height, refresh, CDS_TEST)
    if code != DISP_CHANGE_SUCCESSFUL:
        raise DisplayError(
            "%s\n\nRequested: %s."
            % (display_change_error(code), desired.text)
        )

    if progress:
        progress("Applying %s to %s..." % (desired.text, monitor.device))
    code = _change_display_mode(
        monitor.device, width, height, refresh, CDS_UPDATEREGISTRY,
    )
    if code not in (DISP_CHANGE_SUCCESSFUL, DISP_CHANGE_RESTART):
        raise DisplayError(
            "%s\n\nNo change was recorded. Requested: %s."
            % (display_change_error(code), desired.text)
        )

    # Windows applies the mode asynchronously on some drivers.  Read the real
    # current mode back and compare it before touching the history file.
    deadline = time.time() + 4.0
    actual = previous
    while time.time() < deadline:
        try:
            current_monitor = selected_monitor(monitor.device)
            actual = DisplayMode(
                current_monitor.width, current_monitor.height,
                current_monitor.refresh, 32,
            )
        except Exception:
            actual = previous
        if _same_display_mode(actual, desired):
            break
        time.sleep(0.35)

    if not _same_display_mode(actual, desired):
        if progress:
            progress("Windows did not keep the mode; restoring the previous mode...")
        try:
            _change_display_mode(
                monitor.device, previous.width, previous.height,
                previous.refresh, CDS_UPDATEREGISTRY,
            )
        except Exception:
            pass
        raise DisplayError(
            "Windows did not keep %s. The previous mode was restored.\n\n"
            "Read back: %s." % (desired.text, actual.text)
        )

    try:
        _record_display_change(monitor.device, previous, actual, source)
    except Exception as exc:
        # A history-file problem must not hide a display mode that Windows
        # really applied; keep the mode and report the warning in the log.
        if progress:
            progress("Display changed, but its history entry could not be saved: %s" % exc)
    if progress:
        progress("Verified Windows display mode %s." % actual.text)
    return DisplayModeResult(
        monitor.device, previous, actual, True, True, source,
        "Windows display mode changed to %s." % actual.text,
    )


def restore_previous_display_mode(progress=None) -> DisplayModeResult:
    previous = previous_display_mode()
    if previous is None:
        raise DisplayError(
            "No previous Windows display mode has been recorded yet.\n\n"
            "Apply a display mode first; each change keeps a small reversible "
            "history entry."
        )
    device, mode = previous
    result = apply_display_mode(
        device, mode.width, mode.height, mode.refresh,
        progress=progress, source="restore",
    )
    return result


def gpu_names() -> list[str]:
    names: list[str] = []
    for device in _enum_display_devices():
        text = str(device.DeviceString or "").strip()
        if not text:
            continue
        low = text.lower()
        if "microsoft" in low and "basic" in low:
            continue
        if text not in names:
            names.append(text)
    return names


# --------------------------------------------------------------------------- GameLoop resolution
def _open_game_loop_key(write: bool = False):
    access = winreg.KEY_READ | (winreg.KEY_SET_VALUE if write else 0)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY_PATH, 0, access)


def read_gameloop_resolution() -> Resolution | None:
    """Read GameLoop's real VMResWidth/VMResHeight values, if present."""
    try:
        with _open_game_loop_key(False) as key:
            width, _ = winreg.QueryValueEx(key, VALUE_WIDTH)
            height, _ = winreg.QueryValueEx(key, VALUE_HEIGHT)
        width, height = int(width), int(height)
        if width <= 0 or height <= 0:
            return None
        return Resolution(width, height)
    except FileNotFoundError:
        return None
    except OSError as exc:
        if getattr(exc, "winerror", None) == 2:
            return None
        raise DisplayError(
            "Windows could not read GameLoop's resolution:\n%s" % exc
        )
    except (TypeError, ValueError) as exc:
        raise DisplayError(
            "GameLoop's VMResWidth/VMResHeight values are not valid numbers.\n%s"
            % exc
        )


def _write_dword(handle, name: str, value: int) -> None:
    winreg.SetValueEx(handle, name, 0, winreg.REG_DWORD, int(value))


def _previous_latest() -> Resolution | None:
    data = load_json(data_dir() / HISTORY_FILE, [])
    if not isinstance(data, list) or not data:
        return None
    last = data[-1]
    if not isinstance(last, dict):
        return None
    try:
        previous = last.get("previous") or {}
        width = int(previous.get("width", 0))
        height = int(previous.get("height", 0))
        if width > 0 and height > 0:
            return Resolution(width, height)
    except (TypeError, ValueError):
        pass
    return None


def _record(previous: Resolution | None, current: Resolution, source: str) -> None:
    data = load_json(data_dir() / HISTORY_FILE, [])
    if not isinstance(data, list):
        data = []
    data.append({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "previous": ({"width": previous.width, "height": previous.height}
                     if previous else None),
        "current": {"width": current.width, "height": current.height},
        "source": source,
    })
    save_json(data_dir() / HISTORY_FILE, data[-MAX_HISTORY:])


def previous_resolution() -> Resolution | None:
    """The resolution that was in place before the last write, if recorded."""
    return _previous_latest()


def write_gameloop_resolution(width: int, height: int,
                              progress=None) -> ResolutionWriteResult:
    """Write, read back and verify GameLoop's VM display size.

    The previous value is recorded in a small history file.  If Windows does
    not read back the exact DWORDs, the previous values are restored and a
    DisplayError is raised so the page cannot report a fake success.
    """
    try:
        width = int(width)
        height = int(height)
    except (TypeError, ValueError):
        raise DisplayError("Resolution width and height must be whole numbers.")
    if not (320 <= width <= 7680 and 240 <= height <= 7680):
        raise DisplayError(
            "Resolution must be between 320 x 240 and 7680 x 7680."
        )

    previous = read_gameloop_resolution()
    desired = Resolution(width, height)
    if previous == desired:
        return ResolutionWriteResult(previous, desired, True, False, "")

    if progress:
        progress("Saving GameLoop resolution %d x %d..." % (width, height))
    try:
        with _open_game_loop_key(True) as key:
            previous_width, _ = winreg.QueryValueEx(key, VALUE_WIDTH)
            previous_height, _ = winreg.QueryValueEx(key, VALUE_HEIGHT)
            previous = Resolution(int(previous_width), int(previous_height))
            _write_dword(key, VALUE_WIDTH, width)
            _write_dword(key, VALUE_HEIGHT, height)
            try:
                winreg.FlushKey(key)
            except OSError:
                pass
    except FileNotFoundError:
        raise DisplayError(
            "GameLoop's MobileGamePC registry key was not found. "
            "Start GameLoop once, then try again."
        )
    except OSError as exc:
        raise DisplayError(
            "Windows could not write GameLoop's resolution:\n%s" % exc
        )

    actual = read_gameloop_resolution()
    if actual != desired:
        try:
            with _open_game_loop_key(True) as key:
                _write_dword(key, VALUE_WIDTH, previous.width)
                _write_dword(key, VALUE_HEIGHT, previous.height)
                try:
                    winreg.FlushKey(key)
                except OSError:
                    pass
        except OSError:
            pass
        raise DisplayError(
            "Windows did not keep the GameLoop resolution. The previous "
            "values were restored.\n\nExpected %d x %d, read back %s."
            % (width, height, actual.text if actual else "nothing")
        )

    _record(previous, desired, "manual")
    if progress:
        progress("Verified GameLoop resolution %d x %d." % (width, height))
    return ResolutionWriteResult(previous, desired, True, True, "manual")


def restore_previous_resolution(progress=None) -> ResolutionWriteResult:
    previous = previous_resolution()
    if previous is None:
        raise DisplayError(
            "No previous resolution has been recorded yet.\n\n"
            "Apply a resolution first; each write keeps a small reversible "
            "history entry."
        )
    result = write_gameloop_resolution(previous.width, previous.height,
                                       progress=progress)
    result.source = "restore"
    return result


def match_desktop_resolution(monitor_device: str = "",
                             progress=None) -> ResolutionWriteResult:
    """Apply the selected monitor's current desktop mode, but only if real."""
    monitor = selected_monitor(monitor_device)
    if not monitor.supports(monitor.width, monitor.height):
        raise DisplayError(
            "The selected monitor's current desktop mode (%d x %d) is not in "
            "its own reported mode list. No change was made."
            % (monitor.width, monitor.height)
        )
    result = write_gameloop_resolution(monitor.width, monitor.height,
                                       progress=progress)
    result.source = "match-desktop"
    return result


# --------------------------------------------------------------------------- Windows compatibility / GPU flags
STRETCH_VALUE = "~ DISABLEDXMAXIMIZEDWINDOWEDMODE HIGHDPIAWARE"
GPU_VALUE = "GpuPreference=2;"
GPU_GLOBAL_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
GPU_GLOBAL_VALUE = "DirectXUserGlobalSettings"
COMPAT_KEY = r"Software\Microsoft\NT\CurrentVersion\AppCompatFlags\Layers"
GPU_TOKENS = ("SwapEffectUpgradeEnable=1", "VRROptimizeEnable=1")
DISPLAY_FLAGS_FILE = "display_flags.json"


def _game_loop_exes() -> list[str]:
    try:
        from . import gameloop
        paths = gameloop.candidate_paths()
    except Exception:
        paths = []
    out: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if not path or not os.path.isfile(path):
            continue
        name = os.path.basename(path).lower()
        if "androidemulator" not in name:
            continue
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            out.append(os.path.abspath(path))
    return out


def _read_hkcu(path: str, name: str) -> tuple[bool, object | None, int]:
    from . import registry
    return registry.read_value("HKCU", path, name)


def _load_display_backups() -> dict:
    data = load_json(data_dir() / DISPLAY_FLAGS_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_display_backups(data: dict) -> None:
    if not save_json(data_dir() / DISPLAY_FLAGS_FILE, data):
        raise DisplayError("Could not save the display flag backup file.")


def stretch_to_fill_enabled() -> bool:
    exes = _game_loop_exes()
    if not exes:
        return False
    for exe in exes:
        exists, value, _ = _read_hkcu(COMPAT_KEY, exe)
        if not exists or str(value) != STRETCH_VALUE:
            return False
    return True


def set_stretch_to_fill(enabled: bool, progress=None) -> None:
    """Apply per-app Windows compatibility flags used by fullscreen GameLoop.

    The previous layer value for every executable is saved before the first
    change, so switching this back off restores any custom compatibility flags
    that were already present instead of deleting them blindly.
    """
    from . import registry
    exes = _game_loop_exes()
    if not exes:
        raise DisplayError(
            "GameLoop's AndroidEmulator executable was not found, so Windows "
            "compatibility flags cannot be applied."
        )
    backups = _load_display_backups()
    if enabled:
        if "stretch" not in backups:
            snapshots = [
                registry.snapshot(registry.RegistryChange(
                    "HKCU", COMPAT_KEY, exe, value=STRETCH_VALUE,
                    kind=winreg.REG_SZ,
                )).to_dict()
                for exe in exes
            ]
            backups["stretch"] = {"changes": snapshots}
            _save_display_backups(backups)
        if progress:
            progress("Applying Windows fullscreen/DPI compatibility flags...")
        registry.apply_changes([
            registry.RegistryChange("HKCU", COMPAT_KEY, exe,
                                    value=STRETCH_VALUE, kind=winreg.REG_SZ)
            for exe in exes
        ])
    else:
        saved = backups.get("stretch")
        if isinstance(saved, dict) and saved.get("changes"):
            snapshots = [
                registry.Snapshot.from_dict(item)
                for item in saved["changes"] if isinstance(item, dict)
            ]
            if progress:
                progress("Restoring the previous Windows compatibility flags...")
            registry.restore_snapshots(snapshots)
            backups.pop("stretch", None)
            _save_display_backups(backups)
        else:
            if progress:
                progress("Removing the Windows compatibility flags...")
            registry.apply_changes([
                registry.RegistryChange("HKCU", COMPAT_KEY, exe, delete=True)
                for exe in exes
            ])
    if stretch_to_fill_enabled() != bool(enabled):
        raise DisplayError(
            "Windows did not keep the per-app compatibility flags. "
            "No success was recorded."
        )


def _merge_tokens(existing: str, tokens: tuple[str, ...]) -> str:
    parts = [p.strip() for p in str(existing or "").split(";") if p.strip()]
    by_key: dict[str, str] = {}
    order: list[str] = []
    for part in parts:
        key = part.split("=", 1)[0].strip().lower()
        if not key:
            continue
        if key not in by_key:
            order.append(key)
        by_key[key] = part
    for token in tokens:
        key = token.split("=", 1)[0].strip().lower()
        if key not in by_key:
            order.append(key)
        by_key[key] = token
    return ";".join(by_key[k] for k in order) + ";"


def gpu_scaling_enabled() -> bool:
    """True when the shared optimizer GPU preference is currently applied."""
    try:
        from ..engine import optimizer
        state = optimizer.tweak_state("dedicated_gpu")
        return state in ("applied", "external")
    except Exception:
        return False


def set_gpu_scaling(enabled: bool, progress=None) -> None:
    """Set Windows' high-performance GPU, swap upgrade and VRR preferences.

    This delegates to the Optimizer + Tools engine so the Resolution page and the
    Optimize page share one backup/restore record.  The actual driver scaling
    mode (Full panel / Stretch) is still controlled by the GPU vendor's control
    panel; this function only changes the documented Windows per-app/global
    DirectX preferences and says so in the UI.
    """
    try:
        from ..engine import optimizer
    except Exception as exc:
        raise DisplayError("The GPU preference engine could not be loaded:\n%s" % exc)
    if enabled:
        optimizer.apply_tweaks(["dedicated_gpu"], progress=progress)
    else:
        optimizer.revert_tweaks(["dedicated_gpu"], progress=progress)
    if gpu_scaling_enabled() != bool(enabled):
        raise DisplayError(
            "Windows did not keep the per-app GPU preference / VRR values. "
            "No success was recorded."
        )


def gpu_scaling_help_text() -> str:
    names = gpu_names()
    gpu = ", ".join(names) if names else "your GPU"
    return (
        "WINDOWS / GAMELOOP DISPLAY HELP\n\n"
        "Detected GPU: %s\n\n"
        "1. In GameLoop, set the same resolution or aspect ratio as the "
        "monitor you want to fill.\n"
        "2. NVIDIA: NVIDIA Control Panel \u2192 Display \u2192 Adjust desktop "
        "size and position \u2192 Scaling Mode: Full-screen, Perform scaling "
        "on: GPU.\n"
        "3. Intel: Intel Graphics Software \u2192 Display \u2192 Scaling Mode: "
        "GPU Scaling \u2192 Scaling Method: Stretch.\n"
        "4. AMD: AMD Software \u2192 Display \u2192 Scaling Mode: Full Panel, "
        "GPU Scaling: On.\n"
        "5. Restart GameLoop after changing the driver scaling mode.\n\n"
        "The GPU SCALING switch in this app only sets Windows' documented "
        "high-performance GPU, swap-effect upgrade and VRR preferences. "
        "Driver-level 'Stretch / Full panel' is a GPU control-panel setting "
        "and is not changed silently here."
        % gpu
    )

