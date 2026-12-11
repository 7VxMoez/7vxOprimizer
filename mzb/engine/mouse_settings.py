"""Real, reversible mouse settings backed by documented Windows APIs.

Windows exposes *pointer speed* (1-20) and acceleration, but it has no generic
API for a gaming mouse's hardware sensor DPI.  That value belongs to the mouse
driver (Logitech G HUB, Razer Synapse, ...).  This module never invents a
hardware DPI or claims to change it: it changes the real Windows mouse
parameters through ``SystemParametersInfoW``, saves exact registry snapshots,
and can restore them.

Every write is verified twice: the registry value is read back, and the live
value is read from Windows.  Nothing touches anti-cheat, game memory or a
vendor driver.
"""
from __future__ import annotations

import ctypes
import datetime as _dt
import time
import uuid
import winreg
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..core import registry
from ..core.registry import RegistryChange, RegistryError, Snapshot
from ..core.utils import data_dir, load_json, save_json

# Documented SystemParametersInfo actions and flags (winuser.h).
SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPI_SETDOUBLECLICKTIME = 0x0020
SPI_SETMOUSEBUTTONSWAP = 0x0021
SPI_GETSNAPTODEFBUTTON = 0x005F
SPI_SETSNAPTODEFBUTTON = 0x0060
SPI_GETMOUSESPEED = 0x0070
SPI_SETMOUSESPEED = 0x0071
SPI_GETWHEELSCROLLLINES = 0x0068
SPI_SETWHEELSCROLLLINES = 0x0069
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02
SM_SWAPBUTTON = 23
SM_MOUSEPRESENT = 19

MOUSE_KEY = r"Control Panel\Mouse"
DESKTOP_KEY = r"Control Panel\Desktop"

BACKUP_FILE = "mouse_settings_backups.json"
MAX_BACKUPS = 8

POINTER_SPEED_PRESETS = (
    (6, "Low - precise (6 / 20)"),
    (10, "Windows default (10 / 20)"),
    (14, "Fast (14 / 20)"),
    (18, "Very fast (18 / 20)"),
)
DOUBLE_CLICK_PRESETS = (
    (250, "Fast (250 ms)"),
    (500, "Windows default (500 ms)"),
    (750, "Slow (750 ms)"),
)
WHEEL_PRESETS = (
    (1, "Fine (1 line)"),
    (3, "Windows default (3 lines)"),
    (6, "Fast (6 lines)"),
)

# One logical control -> one exact registry value.  ``desktop`` marks the
# values Windows keeps under Control Panel\Desktop instead of ...\Mouse.
VALUE_SPECS: dict[str, tuple[str, str, int]] = {
    "pointer_speed": ("MouseSensitivity", "mouse", winreg.REG_SZ),
    "acceleration": ("MouseSpeed", "mouse", winreg.REG_SZ),
    "accel_threshold1": ("MouseThreshold1", "mouse", winreg.REG_SZ),
    "accel_threshold2": ("MouseThreshold2", "mouse", winreg.REG_SZ),
    "double_click_ms": ("DoubleClickSpeed", "mouse", winreg.REG_SZ),
    "swap_buttons": ("SwapMouseButtons", "mouse", winreg.REG_SZ),
    "snap_to_default": ("SnapToDefaultButton", "mouse", winreg.REG_SZ),
    "wheel_lines": ("WheelScrollLines", "desktop", winreg.REG_SZ),
}


class SettingsError(Exception):
    """A friendly mouse-settings error."""


@dataclass
class MouseState:
    pointer_speed: int = 10
    acceleration: bool = False
    accel_threshold1: int = 6
    accel_threshold2: int = 10
    double_click_ms: int = 500
    swap_buttons: bool = False
    snap_to_default: bool = False
    wheel_lines: int = 3
    mouse_present: bool = False
    live_pointer_speed: int | None = None
    raw: dict = field(default_factory=dict)

    def as_desired(self) -> dict:
        return {
            "pointer_speed": self.pointer_speed,
            "acceleration": self.acceleration,
            "accel_threshold1": self.accel_threshold1,
            "accel_threshold2": self.accel_threshold2,
            "double_click_ms": self.double_click_ms,
            "swap_buttons": self.swap_buttons,
            "snap_to_default": self.snap_to_default,
            "wheel_lines": self.wheel_lines,
        }


@dataclass
class ApplyResult:
    changed: int
    snapshots: list[Snapshot]
    backup_id: str
    message: str

    def __str__(self) -> str:
        return self.message


@dataclass
class RestoreResult:
    restored: int
    created: str
    message: str

    def __str__(self) -> str:
        return self.message


# --------------------------------------------------------------------------- win32
def _user32():
    if not hasattr(ctypes, "windll"):
        raise SettingsError("Windows mouse settings are only available on Windows.")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT,
    ]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.GetDoubleClickTime.argtypes = []
    user32.GetDoubleClickTime.restype = wintypes.UINT
    return user32


def _spi_set(action: int, ui_param: int = 0, pv=None, flags: int = 0) -> None:
    """Call SystemParametersInfoW with the documented pvParam convention.

    Some actions take the number itself as pvParam (SPI_SETMOUSESPEED), some
    take it in uiParam, and some take a pointer to an array.  Keeping that
    conversion in one place makes each call site readable and testable.
    """
    if pv is None:
        pointer = None
    elif isinstance(pv, ctypes.c_void_p):
        pointer = pv
    elif isinstance(pv, int):
        pointer = ctypes.c_void_p(pv)
    else:
        pointer = ctypes.cast(pv, ctypes.c_void_p)
    if not _user32().SystemParametersInfoW(
        action, ui_param, pointer,
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE | flags,
    ):
        raise SettingsError(
            "Windows rejected mouse setting 0x%04X (error %d)."
            % (action, ctypes.get_last_error())
        )


def _spi_get_int(action: int) -> int:
    value = ctypes.c_int(0)
    if not _user32().SystemParametersInfoW(
        action, 0, ctypes.cast(ctypes.byref(value), ctypes.c_void_p), 0
    ):
        raise SettingsError(
            "Windows could not read mouse setting 0x%04X." % action
        )
    return int(value.value)


def _spi_get_mouse() -> tuple[int, int, int]:
    values = (ctypes.c_int * 3)()
    if not _user32().SystemParametersInfoW(
        SPI_GETMOUSE, 0, ctypes.cast(values, ctypes.c_void_p), 0
    ):
        raise SettingsError("Windows could not read mouse acceleration values.")
    return int(values[0]), int(values[1]), int(values[2])


def _system_metric(index: int) -> int:
    return int(_user32().GetSystemMetrics(index))


def _double_click_time() -> int:
    return int(_user32().GetDoubleClickTime())


# --------------------------------------------------------------------------- normalize
def _as_int(value: object | None, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _as_bool(value: object | None, default: bool = False) -> bool:
    return bool(_as_int(value, 1 if default else 0))


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def normalize(desired: dict, base: MouseState | None = None) -> MouseState:
    """Clamp user input to values Windows actually accepts."""
    base = base or MouseState()
    return MouseState(
        pointer_speed=_clamp(
            _as_int(desired.get("pointer_speed", base.pointer_speed), 10), 1, 20
        ),
        acceleration=_as_bool(
            desired.get("acceleration", base.acceleration), base.acceleration
        ),
        accel_threshold1=_clamp(
            _as_int(desired.get("accel_threshold1", base.accel_threshold1), 6),
            0, 20,
        ),
        accel_threshold2=_clamp(
            _as_int(desired.get("accel_threshold2", base.accel_threshold2), 10),
            0, 20,
        ),
        double_click_ms=_clamp(
            _as_int(desired.get("double_click_ms", base.double_click_ms), 500),
            100, 1000,
        ),
        swap_buttons=_as_bool(
            desired.get("swap_buttons", base.swap_buttons), base.swap_buttons
        ),
        snap_to_default=_as_bool(
            desired.get("snap_to_default", base.snap_to_default),
            base.snap_to_default,
        ),
        wheel_lines=_clamp(
            _as_int(desired.get("wheel_lines", base.wheel_lines), 3), 0, 20
        ),
    )


def effective_dpi(hardware_dpi: object, sensitivity: object) -> float:
    """Informational eDPI = hardware DPI x in-game sensitivity."""
    try:
        dpi = float(hardware_dpi)
        sens = float(sensitivity)
    except (TypeError, ValueError):
        return 0.0
    if dpi <= 0 or sens <= 0:
        return 0.0
    return round(dpi * sens, 2)


# --------------------------------------------------------------------------- reading
def read_state(
    mouse_path: str = MOUSE_KEY,
    desktop_path: str = DESKTOP_KEY,
) -> MouseState:
    """Read exact current values from the registry and live Windows state."""
    paths = {"mouse": mouse_path, "desktop": desktop_path}
    values: dict[str, object | None] = {}
    for key, (name, location, _kind) in VALUE_SPECS.items():
        _exists, value, _kind_found = registry.read_value(
            "HKCU", paths[location], name
        )
        values[key] = value

    present = False
    live_speed: int | None = None
    try:
        present = bool(_system_metric(SM_MOUSEPRESENT))
    except Exception:
        pass
    try:
        live_speed = _spi_get_int(SPI_GETMOUSESPEED)
    except Exception:
        pass

    return MouseState(
        pointer_speed=_as_int(values.get("pointer_speed"), 10),
        acceleration=_as_bool(values.get("acceleration"), False),
        accel_threshold1=_as_int(values.get("accel_threshold1"), 6),
        accel_threshold2=_as_int(values.get("accel_threshold2"), 10),
        double_click_ms=_as_int(values.get("double_click_ms"), 500),
        swap_buttons=_as_bool(values.get("swap_buttons"), False),
        snap_to_default=_as_bool(values.get("snap_to_default"), False),
        wheel_lines=_as_int(values.get("wheel_lines"), 3),
        mouse_present=present,
        live_pointer_speed=live_speed,
        raw={key: value for key, value in values.items()},
    )


# --------------------------------------------------------------------------- changes
def build_changes(
    desired: dict,
    current: MouseState | None = None,
    mouse_path: str = MOUSE_KEY,
    desktop_path: str = DESKTOP_KEY,
) -> list[RegistryChange]:
    """Only return registry values whose exact stored value must change."""
    current = current or read_state(mouse_path, desktop_path)
    target = normalize(desired, current)
    paths = {"mouse": mouse_path, "desktop": desktop_path}
    changes: list[RegistryChange] = []
    for key, (name, location, kind) in VALUE_SPECS.items():
        value: object = getattr(target, key)
        if kind == winreg.REG_SZ:
            value = "1" if value is True else "0" if value is False else str(value)
        if getattr(current, key) == getattr(target, key) and registry.matches(
            RegistryChange("HKCU", paths[location], name, value, kind)
        ):
            continue
        changes.append(RegistryChange("HKCU", paths[location], name, value, kind))
    return changes


def state_from_snapshots(
    snapshots: Iterable[Snapshot], base: MouseState | None = None
) -> MouseState:
    """Reconstruct the full state from a pre-apply snapshot for rollback."""
    values: dict[str, object | None] = {}
    for snap in snapshots:
        for key, (name, _location, _kind) in VALUE_SPECS.items():
            if snap.name.lower() == name.lower():
                values[key] = snap.value if snap.existed else None
                break
    state = base or MouseState()
    return MouseState(
        pointer_speed=_as_int(values.get("pointer_speed", state.pointer_speed), 10),
        acceleration=_as_bool(values.get("acceleration", state.acceleration), state.acceleration),
        accel_threshold1=_as_int(values.get("accel_threshold1", state.accel_threshold1), 6),
        accel_threshold2=_as_int(values.get("accel_threshold2", state.accel_threshold2), 10),
        double_click_ms=_as_int(values.get("double_click_ms", state.double_click_ms), 500),
        swap_buttons=_as_bool(values.get("swap_buttons", state.swap_buttons), state.swap_buttons),
        snap_to_default=_as_bool(values.get("snap_to_default", state.snap_to_default), state.snap_to_default),
        wheel_lines=_as_int(values.get("wheel_lines", state.wheel_lines), 3),
    )


# --------------------------------------------------------------------------- live apply
def apply_live(state: MouseState, progress=None) -> None:
    """Apply the real Windows settings through documented SPI calls."""
    steps = (
        ("Pointer speed", SPI_SETMOUSESPEED, 0, state.pointer_speed),
        ("Button order", SPI_SETMOUSEBUTTONSWAP, 1 if state.swap_buttons else 0, None),
        ("Double-click speed", SPI_SETDOUBLECLICKTIME, state.double_click_ms, None),
        ("Snap to default button", SPI_SETSNAPTODEFBUTTON, 1 if state.snap_to_default else 0, None),
        ("Wheel scroll lines", SPI_SETWHEELSCROLLLINES, state.wheel_lines, None),
    )
    for label, action, ui_param, pv in steps:
        if progress:
            progress("Applying %s..." % label.lower())
        # SPI_SETMOUSESPEED takes the number as the pvParam pointer value.
        _spi_set(action, ui_param, pv if pv is not None else None)
    accel = (ctypes.c_int * 3)(
        state.accel_threshold1, state.accel_threshold2,
        1 if state.acceleration else 0,
    )
    if progress:
        progress("Applying mouse acceleration...")
    _spi_set(SPI_SETMOUSE, 0, ctypes.cast(accel, ctypes.c_void_p))


def verify_live(state: MouseState) -> list[str]:
    """Return a list of values Windows did not keep (empty means verified)."""
    failures: list[str] = []
    checks: list[tuple[str, int, int]] = [
        ("Pointer speed", SPI_GETMOUSESPEED, state.pointer_speed),
        ("Wheel scroll lines", SPI_GETWHEELSCROLLLINES, state.wheel_lines),
        ("Snap to default button", SPI_GETSNAPTODEFBUTTON,
         1 if state.snap_to_default else 0),
    ]
    for label, action, expected in checks:
        try:
            actual = _spi_get_int(action)
        except Exception as exc:
            failures.append("%s: could not read back (%s)" % (label, exc))
            continue
        if actual != expected:
            failures.append("%s: expected %s, Windows reports %s"
                            % (label, expected, actual))

    try:
        t1, t2, acc = _spi_get_mouse()
        if (t1, t2) != (state.accel_threshold1, state.accel_threshold2):
            failures.append(
                "Acceleration thresholds: expected %d/%d, Windows reports %d/%d"
                % (state.accel_threshold1, state.accel_threshold2, t1, t2)
            )
        if bool(acc) != state.acceleration:
            failures.append("Acceleration: Windows reports %s" % ("on" if acc else "off"))
    except Exception as exc:
        failures.append("Acceleration: could not read back (%s)" % exc)

    for label, actual, expected in (
        ("Double-click speed", _double_click_time(), state.double_click_ms),
        ("Button order", _system_metric(SM_SWAPBUTTON),
         1 if state.swap_buttons else 0),
    ):
        if int(actual) != int(expected):
            failures.append("%s: expected %s, Windows reports %s"
                            % (label, expected, actual))
    return failures


# --------------------------------------------------------------------------- backup stack
def _backup_path(path: Path | str | None = None) -> Path:
    return Path(path) if path is not None else data_dir() / BACKUP_FILE


def load_backup_stack(path: Path | str | None = None) -> list[dict]:
    data = load_json(_backup_path(path), {})
    if not isinstance(data, dict):
        return []
    stack = data.get("stack", [])
    return [item for item in stack if isinstance(item, dict)] if isinstance(stack, list) else []


def _save_backup_stack(stack: list[dict], path: Path | str | None = None) -> None:
    if not save_json(_backup_path(path), {"stack": stack[-MAX_BACKUPS:]}):
        raise SettingsError("Could not save the mouse settings backup file.")


def last_backup(path: Path | str | None = None) -> dict | None:
    stack = load_backup_stack(path)
    return stack[-1] if stack else None


def _push_backup(snapshots: Iterable[Snapshot], changes: Iterable[RegistryChange],
                 path: Path | str | None = None) -> dict:
    snap_list = list(snapshots)
    entry = {
        "id": time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
        "created": _dt.datetime.now().isoformat(timespec="seconds"),
        "label": "Mouse Settings",
        "count": len(snap_list),
        "changes": [change.describe() for change in changes],
        "snapshots": [snap.to_dict() for snap in snap_list],
    }
    stack = load_backup_stack(path)
    stack.append(entry)
    _save_backup_stack(stack, path)
    return entry


def _discard_backup(entry_id: str, path: Path | str | None = None) -> None:
    try:
        stack = load_backup_stack(path)
        kept = [item for item in stack if item.get("id") != entry_id]
        if len(kept) != len(stack):
            _save_backup_stack(kept, path)
    except Exception:
        pass


def _format_failures(failures: Iterable[str]) -> str:
    return "\n".join("  - " + text for text in failures)


# --------------------------------------------------------------------------- apply / restore
def apply_settings(
    desired: dict,
    current: MouseState | None = None,
    progress=None,
    backup_file: Path | str | None = None,
    mouse_path: str = MOUSE_KEY,
    desktop_path: str = DESKTOP_KEY,
) -> ApplyResult:
    """Apply, verify, and snapshot the real Windows mouse values."""
    if current is None:
        current = read_state(mouse_path, desktop_path)
    target = normalize(desired, current)
    changes = build_changes(desired, current, mouse_path, desktop_path)
    if not changes:
        return ApplyResult(0, [], "", "No changes. Mouse settings are already at these values.")

    snapshots = [registry.snapshot(change) for change in changes]
    try:
        entry = _push_backup(snapshots, changes, backup_file)
    except Exception as exc:
        raise SettingsError(
            "Could not save the mouse settings snapshot before applying. "
            "No values were written.\n\n%s" % exc
        ) from exc
    if progress:
        progress("Snapshot saved for %d registry value%s."
                 % (len(changes), "" if len(changes) == 1 else "s"))

    try:
        apply_live(target, progress=progress)
        registry.apply_changes(changes, progress=progress)
        failures = verify_live(target)
        if failures:
            raise SettingsError(
                "Windows did not keep these mouse values:\n%s" % _format_failures(failures)
            )
    except Exception as exc:
        if progress:
            progress("Mouse apply failed; restoring the exact previous values...")
        try:
            registry.restore_snapshots(snapshots, progress=progress)
            apply_live(state_from_snapshots(snapshots, current), progress=progress)
            _discard_backup(entry["id"], backup_file)
        except Exception as rollback_exc:
            raise SettingsError(
                "%s\n\nAutomatic rollback also failed. The pre-apply snapshot "
                "was kept; use “Restore last applied” to try again.\n%s"
                % (exc, rollback_exc)
            ) from exc
        raise SettingsError(
            "%s\n\nThe exact previous mouse values were restored." % exc
        ) from exc

    message = (
        "Applied and verified %d mouse registry value%s. Changes are active "
        "immediately and were saved to your Windows profile."
        % (len(changes), "" if len(changes) == 1 else "s")
    )
    return ApplyResult(len(changes), snapshots, entry["id"], message)


def restore_last(
    progress=None,
    backup_file: Path | str | None = None,
    mouse_path: str = MOUSE_KEY,
    desktop_path: str = DESKTOP_KEY,
) -> RestoreResult:
    """Restore the exact values from the most recent apply."""
    stack = load_backup_stack(backup_file)
    if not stack:
        raise SettingsError("No mouse settings backup is available yet.")
    entry = stack[-1]
    raw_snaps = entry.get("snapshots", [])
    if not isinstance(raw_snaps, list) or not raw_snaps:
        raise SettingsError("The last mouse settings backup is empty.")
    snapshots = [Snapshot.from_dict(item) for item in raw_snaps if isinstance(item, dict)]
    if not snapshots:
        raise SettingsError("The last mouse settings backup is not readable.")
    if progress:
        progress("Restoring %d previous mouse value%s..."
                 % (len(snapshots), "" if len(snapshots) == 1 else "s"))
    base = read_state(mouse_path, desktop_path)
    previous = state_from_snapshots(snapshots, base)
    registry.restore_snapshots(snapshots, progress=progress)
    apply_live(previous, progress=progress)
    stack.pop()
    _save_backup_stack(stack, backup_file)
    message = (
        "Restored %d previous mouse value%s. The change is active immediately."
        % (len(snapshots), "" if len(snapshots) == 1 else "s")
    )
    return RestoreResult(len(snapshots), str(entry.get("created", "")), message)
