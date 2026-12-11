"""Read-only system information plus reversible startup and power-plan tools."""
from __future__ import annotations

import os
import platform
import re
import subprocess
import winreg
from pathlib import Path

from ..core import registry
from ..core.registry import RegistryChange
from ..core.utils import CREATE_NO_WINDOW, data_dir, load_json, save_json
from . import ram_cleaner

STARTUP_DISABLED_FILE = "startup_disabled.json"
RUN_PATHS = (
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU Run"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "HKLM Run"),
)
POWER_GUID = re.compile(r"^[0-9a-fA-F-]{36}$")


class SystemToolError(Exception):
    """A friendly system-tool error."""


def _run(args: list[str], timeout: int = 12) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def uptime_text() -> str:
    try:
        import ctypes
        get_ticks = ctypes.windll.kernel32.GetTickCount64
        get_ticks.restype = ctypes.c_ulonglong
        seconds = int(get_ticks()) // 1000
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes = seconds // 60
        if days:
            return "%d d %d h %d min" % (days, hours, minutes)
        return "%d h %d min" % (hours, minutes)
    except Exception:
        return "Unavailable"


def cpu_name() -> str:
    try:
        exists, value, _kind = registry.read_value(
            "HKLM", r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            "ProcessorNameString",
        )
        if exists and value:
            return str(value).strip()
    except Exception:
        pass
    return platform.processor() or "Unknown CPU"


def active_power_plan() -> dict:
    try:
        result = _run(["powercfg", "/getactivescheme"])
        text = (result.stdout or "").strip()
        match = re.search(
            r"GUID:\s*([0-9a-fA-F-]{36})\s*\(([^)]*)\)", text
        )
        if match:
            return {"guid": match.group(1).lower(), "name": match.group(2)}
        if text:
            return {"guid": "", "name": text.splitlines()[0][:120]}
    except Exception:
        pass
    return {"guid": "", "name": "Unavailable"}


def power_plans() -> list[dict]:
    plans: list[dict] = []
    try:
        result = _run(["powercfg", "/list"])
        for line in (result.stdout or "").splitlines():
            match = re.search(
                r"GUID:\s*([0-9a-fA-F-]{36})\s*\(([^)]*)\)", line
            )
            if match:
                plans.append({
                    "guid": match.group(1).lower(),
                    "name": match.group(2),
                })
    except Exception:
        pass
    return plans


def set_power_plan(guid: str) -> str:
    guid = guid.strip().lower()
    if not POWER_GUID.fullmatch(guid):
        raise SystemToolError("That is not a valid Windows power-plan GUID.")
    try:
        result = _run(["powercfg", "/setactive", guid])
    except Exception as exc:
        raise SystemToolError("powercfg failed: %s" % exc) from exc
    if result.returncode != 0:
        raise SystemToolError(
            "Windows rejected the power plan: %s"
            % ((result.stderr or result.stdout or "").strip()[:300] or "unknown error")
        )
    active = active_power_plan()
    if active.get("guid") and active["guid"] != guid:
        raise SystemToolError(
            "Windows did not switch to the requested power plan (active: %s)."
            % active.get("name", "unknown")
        )
    return "Active power plan: %s" % active.get("name", guid)


def system_info() -> dict:
    try:
        memory = ram_cleaner.memory_status()
        total = ram_cleaner.human_size(memory.total)
        available = ram_cleaner.human_size(memory.available)
        load = "%d%%" % memory.percent
    except Exception:
        total = available = load = "Unavailable"
    return {
        "os": platform.platform(),
        "cpu": cpu_name(),
        "ram_total": total,
        "ram_available": available,
        "ram_load": load,
        "uptime": uptime_text(),
        "admin": ram_cleaner.is_admin(),
        "power": active_power_plan().get("name", "Unavailable"),
    }


def _disabled_path() -> Path:
    return data_dir() / STARTUP_DISABLED_FILE


def _load_disabled() -> list[dict]:
    data = load_json(_disabled_path(), [])
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


def _save_disabled(items: list[dict]) -> None:
    if not save_json(_disabled_path(), items):
        raise SystemToolError("Could not save the startup-item state.")


def _startup_folders() -> list[tuple[str, Path]]:
    appdata = os.environ.get("APPDATA")
    programdata = os.environ.get("PROGRAMDATA")
    folders = []
    if appdata:
        folders.append((
            "Startup folder (user)",
            Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup",
        ))
    if programdata:
        folders.append((
            "Startup folder (all users)",
            Path(programdata) / "Microsoft/Windows/Start Menu/Programs/StartUp",
        ))
    return folders


def startup_items() -> list[dict]:
    items: list[dict] = []
    present: set[tuple[str, str, str]] = set()
    for hive, path, source in RUN_PATHS:
        try:
            key = (
                winreg.HKEY_CURRENT_USER if hive == "HKCU"
                else winreg.HKEY_LOCAL_MACHINE
            )
            with winreg.OpenKey(key, path, 0, winreg.KEY_READ) as handle:
                index = 0
                while True:
                    try:
                        name, command, value_kind = winreg.EnumValue(handle, index)
                    except OSError:
                        break
                    index += 1
                    if not name:
                        continue
                    item = {
                        "name": str(name), "command": str(command),
                        "source": source, "hive": hive, "path": path,
                        "kind": "registry", "enabled": True, "location": "",
                        "value_kind": int(value_kind),
                    }
                    items.append(item)
                    present.add((hive, path.lower(), str(name).lower()))
        except Exception:
            continue
    for item in _load_disabled():
        key = (
            str(item.get("hive", "")).upper(),
            str(item.get("path", "")).lower(),
            str(item.get("name", "")).lower(),
        )
        if item.get("kind") == "registry" and key in present:
            continue
        items.append(dict(item, enabled=False))
    for source, folder in _startup_folders():
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() not in (".lnk", ".url", ".exe", ".bat", ".cmd"):
                continue
            items.append({
                "name": path.name, "command": str(path), "source": source,
                "hive": "", "path": str(folder), "kind": "file",
                "enabled": True, "location": str(path),
            })
        for path in sorted(folder.glob("*.disabled")):
            original = path.with_name(path.name[:-9])
            if original.suffix.lower() not in (".lnk", ".url", ".exe", ".bat", ".cmd"):
                continue
            items.append({
                "name": original.name, "command": str(original), "source": source,
                "hive": "", "path": str(folder), "kind": "file",
                "enabled": False, "location": str(path),
            })
    items.sort(key=lambda item: (not item.get("enabled", True), item.get("name", "").lower()))
    return items


def set_startup_enabled(item: dict, enabled: bool,
                        progress=None) -> str:
    kind = str(item.get("kind", "registry"))
    if kind == "file":
        location = Path(str(item.get("location", "")))
        if not location.exists():
            raise SystemToolError("The startup shortcut no longer exists.")
        if enabled:
            if not location.name.endswith(".disabled"):
                return "Startup shortcut is already enabled."
            target = location.with_name(location.name[:-9])
            if target.exists():
                raise SystemToolError(
                    "A startup shortcut named %s already exists." % target.name
                )
            try:
                location.rename(target)
            except OSError as exc:
                raise SystemToolError(
                    "Windows could not enable the startup shortcut: %s" % exc
                ) from exc
            return "Enabled startup shortcut %s" % target.name
        if location.name.endswith(".disabled"):
            return "Startup shortcut is already disabled."
        target = location.with_name(location.name + ".disabled")
        if target.exists():
            raise SystemToolError(
                "A disabled copy named %s already exists." % target.name
            )
        try:
            location.rename(target)
        except OSError as exc:
            raise SystemToolError(
                "Windows could not disable the startup shortcut: %s" % exc
            ) from exc
        return "Disabled startup shortcut %s" % location.name

    name = str(item.get("name", "")).strip()
    hive = str(item.get("hive", "HKCU")).upper()
    path = str(item.get("path", ""))
    command = str(item.get("command", ""))
    if not name or not path:
        raise SystemToolError("This startup item cannot be changed.")
    disabled = _load_disabled()
    if enabled:
        match = next((
            entry for entry in disabled
            if entry.get("kind") == "registry"
            and entry.get("hive", "").upper() == hive
            and entry.get("path", "").lower() == path.lower()
            and entry.get("name", "").lower() == name.lower()
        ), None)
        if match is None:
            return "Startup item is already enabled."
        command = str(match.get("command", command))
        registry.apply_changes([RegistryChange(
            hive=hive, path=path, name=name, value=command,
            kind=int(match.get("value_kind", winreg.REG_SZ)),
        )], progress=progress)
        disabled = [entry for entry in disabled if entry is not match]
        _save_disabled(disabled)
        return "Enabled startup item %s" % name
    entry = {
        "name": name, "command": command, "source": item.get("source", ""),
        "hive": hive, "path": path, "kind": "registry", "location": "",
        "value_kind": int(item.get("value_kind", winreg.REG_SZ)),
    }
    # Record the exact command before deleting it.  If the deletion fails,
    # remove the record again so the list never claims a value is disabled
    # when Windows still starts it.
    _save_disabled(disabled + [entry])
    try:
        registry.apply_changes([RegistryChange(
            hive=hive, path=path, name=name, delete=True,
        )], progress=progress)
    except Exception:
        try:
            _save_disabled(disabled)
        except Exception:
            pass
        raise
    return "Disabled startup item %s" % name


TOOL_TARGETS = {
    "startup": "taskmgr.exe",
    "scheduled": "taskschd.msc",
    "apps": "ms-settings:appsfeatures",
    "power": "control.exe powercfg.cpl",
    "restore": "rstrui.exe",
    "cleanup": "cleanmgr.exe",
    "device": "devmgmt.msc",
    "update": "ms-settings:windowsupdate",
    "storage": "ms-settings:storagesense",
    "startup_folder": "shell:startup",
    "services": "services.msc",
    "graphics": "ms-settings:display-advancedgraphics",
    "gaming": "ms-settings:gaming-gamemode",
    "resmon": "resmon.exe",
}


def open_tool(key: str) -> str:
    target = TOOL_TARGETS.get(key)
    if not target:
        raise SystemToolError("Unknown Windows tool.")
    try:
        lowered = target.lower()
        if " " in target:
            subprocess.Popen(target.split(" "), creationflags=CREATE_NO_WINDOW)
        elif lowered.endswith((".exe", ".msc")):
            subprocess.Popen([target], creationflags=CREATE_NO_WINDOW)
        else:
            os.startfile(target)  # noqa: S606 - explicit user action
    except Exception as exc:
        raise SystemToolError("Windows could not open %s: %s" % (target, exc)) from exc
    return target
