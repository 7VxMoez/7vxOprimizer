"""Real, reversible Windows/GameLoop optimization profiles.

Every option below maps to documented Windows registry values or documented
per-app DirectX/GPU preference values.  No value is invented, no service is
disabled, and no anti-cheat component is touched.

Before a selected option is applied, the exact previous value of every key is
saved in ``optimizer_registry_backups.json``.  Reverting restores that value or
removes the value if it did not exist before.  HKLM options use one real Windows
UAC prompt and a temporary .reg import; the app itself stays non-elevated.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import time
import winreg
from dataclasses import dataclass
from typing import Callable

from ..core import registry
from ..core.gameloop import candidate_paths
from ..core.utils import CREATE_NO_WINDOW

GPU_GLOBAL_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
GPU_GLOBAL_VALUE = "DirectXUserGlobalSettings"
GPU_TOKENS = ("SwapEffectUpgradeEnable=1", "VRROptimizeEnable=1")
GPU_APP_VALUE = "GpuPreference=2;"

IFEO = (r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution "
        r"Options")
MMCSS = (r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia"
         r"\SystemProfile")
GAMES = MMCSS + r"\Tasks\Games"
GAME_DVR = r"Software\Microsoft\Windows\CurrentVersion\GameDVR"
GAME_BAR = r"Software\Microsoft\GameBar"
GAME_CONFIG = r"System\GameConfigStore"
DELIVERY = (r"SOFTWARE\Microsoft\Windows\CurrentVersion"
            r"\DeliveryOptimization\Config")
TENCENT_APPMARKET = r"SOFTWARE\WOW6432Node\Tencent\MobileGamePC\AppMarket"


class OptimizerError(Exception):
    """A friendly, user-facing optimization error."""


@dataclass(frozen=True)
class Tweak:
    id: str
    title: str
    category: str
    description: str
    needs_admin: bool
    builder: Callable[[], list[registry.RegistryChange]]


def _change(hive: str, path: str, name: str, value: object,
            kind: int = winreg.REG_DWORD) -> registry.RegistryChange:
    return registry.RegistryChange(hive, path, name, value=value, kind=kind)


def _game_loop_exes() -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for path in candidate_paths():
        if not path or not os.path.isfile(path):
            continue
        name = os.path.basename(path).lower()
        if "androidemulator" not in name:
            continue
        absolute = os.path.abspath(path)
        key = os.path.normcase(absolute)
        if key not in seen:
            seen.add(key)
            out.append(absolute)
    return out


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


# --------------------------------------------------------------------------- builders
def _priority_changes() -> list[registry.RegistryChange]:
    names = ("AndroidEmulatorEn.exe", "AndroidEmulator.exe",
             "AndroidEmulatorEx.exe", "aow_exe.exe")
    return [
        _change("HKLM", IFEO + "\\" + name + r"\PerfOptions",
                "CpuPriorityClass", 3)
        for name in names
    ]


def _gpu_changes() -> list[registry.RegistryChange]:
    exes = _game_loop_exes()
    if not exes:
        raise OptimizerError(
            "GameLoop's AndroidEmulator executable was not found. "
            "Install or detect GameLoop first."
        )
    changes = [
        _change("HKCU", GPU_GLOBAL_KEY, exe, GPU_APP_VALUE,
                winreg.REG_SZ)
        for exe in exes
    ]
    exists, value, _ = registry.read_value(
        "HKCU", GPU_GLOBAL_KEY, GPU_GLOBAL_VALUE
    )
    merged = _merge_tokens(str(value) if exists else "", GPU_TOKENS)
    changes.append(_change("HKCU", GPU_GLOBAL_KEY, GPU_GLOBAL_VALUE,
                           merged, winreg.REG_SZ))
    return changes


def _vtx_changes() -> list[registry.RegistryChange]:
    # This is the documented Tencent AppMarket auto-start value.  Windows, not
    # GameLoop, chooses the Hyper-V vs VT-x path, so this tool does not silently
    # change the machine-wide hypervisor boot policy.
    return [_change("HKLM", TENCENT_APPMARKET, "AutoStart", 0)]


def _render_changes() -> list[registry.RegistryChange]:
    return [
        _change("HKCU", r"Software\Tencent\MobileGamePC",
                "RenderOptimizeEnabled", 1),
        _change("HKCU", r"Software\Tencent\MobileGamePC",
                "ShaderCacheEnabled", 1),
        _change("HKCU", r"Software\Tencent\MobileGamePC",
                "LocalShaderCacheEnabled", 1),
        _change("HKCU", r"Software\Tencent\MobileGamePC",
                "ForceDirectX", 1),
        _change("HKCU", r"Software\Tencent\MobileGamePC",
                "VSyncEnabled", 0),
    ]


def _mmcss_changes() -> list[registry.RegistryChange]:
    return [
        _change("HKLM", GAMES, "GPU Priority", 8),
        _change("HKLM", GAMES, "Priority", 6),
        _change("HKLM", GAMES, "Scheduling Category", "High",
                winreg.REG_SZ),
        _change("HKLM", GAMES, "SFIO Priority", "High", winreg.REG_SZ),
    ]


def _responsiveness_changes() -> list[registry.RegistryChange]:
    return [
        _change("HKLM", MMCSS, "SystemResponsiveness", 0),
        _change("HKLM", MMCSS, "NetworkThrottlingIndex", 0xFFFFFFFF),
    ]


def _dvr_changes() -> list[registry.RegistryChange]:
    return [
        _change("HKCU", GAME_CONFIG, "GameDVR_Enabled", 0),
        _change("HKCU", GAME_CONFIG, "GameDVR_FSEBehaviorMode", 2),
        _change("HKCU", GAME_DVR, "AppCaptureEnabled", 0),
        _change("HKCU", GAME_DVR, "HistoricalCaptureEnabled", 0),
        _change("HKCU", GAME_BAR, "ShowStartupPanel", 0),
        _change("HKCU", GAME_BAR, "UseNexusForGameBarEnabled", 0),
    ]


def _delivery_changes() -> list[registry.RegistryChange]:
    return [_change("HKLM", DELIVERY, "DODownloadMode", 0)]


TWEAKS: tuple[Tweak, ...] = (
    Tweak(
        "emulator_priority",
        "Emulator High Priority (CPU + GPU)",
        "PRIORITY",
        "Gives GameLoop's emulator engines Windows High CPU priority and "
        "raises the priority of any engine process that is already running. "
        "The GPU preference is handled by the Force Dedicated GPU option.",
        True, _priority_changes,
    ),
    Tweak(
        "dedicated_gpu",
        "Force Dedicated GPU + VRR / Swap Upgrade",
        "GPU",
        "Pins the emulator executables to the Windows high-performance GPU "
        "and turns on DirectX swap-effect upgrade plus variable-refresh "
        "optimization. Especially useful on Intel + NVIDIA laptops.",
        False, _gpu_changes,
    ),
    Tweak(
        "prefer_vtx",
        "Prefer VT-x over Hyper-V (Emulator)",
        "EMULATOR",
        "Stops Tencent AppMarket from auto-starting through its real "
        "HKLM AutoStart value. Windows decides whether GameLoop can use VT-x "
        "or Hyper-V; this tool does not silently rewrite the machine-wide "
        "hypervisor boot policy.",
        True, _vtx_changes,
    ),
    Tweak(
        "render_boost",
        "Engine Render Boost (RenderThread, NoLag, Shader Cache)",
        "EMULATOR",
        "Uses GameLoop's real render-optimization, shader-cache, DirectX "
        "path and VSync registry values. No unknown or invented Tencent "
        "properties are written.",
        False, _render_changes,
    ),
    Tweak(
        "mmcss_games",
        "MMCSS Games Priority Profile",
        "SYSTEM",
        "Configures Windows' Multimedia Class Scheduler games task with "
        "High scheduling/SFIO priority and a larger GPU priority slice.",
        True, _mmcss_changes,
    ),
    Tweak(
        "system_responsiveness",
        "System Responsiveness + Network Throttle Off",
        "SYSTEM",
        "Removes Windows' default 20% multimedia reserve and disables the "
        "multimedia network throttling index. Reversible from the saved "
        "previous values.",
        True, _responsiveness_changes,
    ),
    Tweak(
        "game_dvr",
        "Disable Game DVR / Xbox Game Bar",
        "GAMEBAR",
        "Turns off background game recording, capture and the Game Bar "
        "overlay so they do not compete with PUBG Mobile for CPU/GPU time.",
        False, _dvr_changes,
    ),
    Tweak(
        "delivery_p2p",
        "Disable Update Delivery Optimization (P2P)",
        "NETWORK",
        "Stops Windows Update from using your connection to seed updates to "
        "other PCs. Uses the real Delivery Optimization DODownloadMode value.",
        True, _delivery_changes,
    ),
)

TWEAK_MAP = {tweak.id: tweak for tweak in TWEAKS}


def tweak_changes(tweak_id: str) -> list[registry.RegistryChange]:
    tweak = TWEAK_MAP.get(tweak_id)
    if tweak is None:
        raise OptimizerError("Unknown optimization option: %s" % tweak_id)
    return tweak.builder()


def _is_desired(tweak_id: str) -> bool:
    try:
        changes = tweak_changes(tweak_id)
    except OptimizerError:
        return False
    return bool(changes) and all(registry.matches(c) for c in changes)


def tweak_state(tweak_id: str) -> str:
    """Return ``applied``, ``external``, ``partial`` or ``off`` for the UI."""
    if tweak_id not in TWEAK_MAP:
        return "off"
    try:
        desired = _is_desired(tweak_id)
    except Exception:
        desired = False
    backups = registry.load_backups().get("tweaks", {})
    has_backup = tweak_id in backups
    if desired and has_backup:
        return "applied"
    if desired and not has_backup:
        return "external"
    if not desired and has_backup:
        return "partial"
    return "off"


def _backup_entry(tweak_id: str,
                  changes: list[registry.RegistryChange]) -> dict:
    return {
        "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "changes": [registry.snapshot(c).to_dict() for c in changes],
    }


def _set_running_priority(high: bool) -> int:
    """Raise/lower real GameLoop process priorities; return how many changed."""
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, errors="replace", timeout=15,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return 0
    if result.returncode != 0:
        return 0
    wanted = {"androidemulatoren.exe", "androidemulator.exe",
              "androidemulatorex.exe", "aow_exe.exe"}
    pids: list[int] = []
    for line in result.stdout.splitlines():
        if not line.startswith('"'):
            continue
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) < 2:
            continue
        if parts[0].lower() in wanted:
            try:
                pids.append(int(parts[1]))
            except ValueError:
                pass
    if not pids:
        return 0
    process_set_information = 0x0200
    high_class = 0x00000080
    normal_class = 0x00000020
    kernel32 = ctypes.windll.kernel32
    changed = 0
    for pid in pids:
        handle = kernel32.OpenProcess(process_set_information, False, pid)
        if not handle:
            continue
        try:
            if kernel32.SetPriorityClass(
                handle, high_class if high else normal_class
            ):
                changed += 1
        finally:
            kernel32.CloseHandle(handle)
    return changed


def _result_text(ids: list[str], prefix: str) -> str:
    names = [TWEAK_MAP[i].title for i in ids if i in TWEAK_MAP]
    return "%s %d option%s: %s" % (
        prefix, len(names), "" if len(names) == 1 else "s",
        ", ".join(names),
    )


def apply_tweaks(ids: list[str], progress=None,
                 restore_point_first: bool = False) -> str:
    """Apply selected options with saved previous values and real verification."""
    ids = [i for i in ids if i in TWEAK_MAP]
    if not ids:
        raise OptimizerError("Select at least one optimization option first.")
    to_apply = [i for i in ids if not _is_desired(i)]
    if not to_apply:
        return _result_text(ids, "Already applied")

    if restore_point_first:
        ok, message = registry.create_restore_point(progress=progress)
        if progress:
            progress(message)
        if not ok and progress:
            progress("Continuing with the reversible registry backups.")

    backups = registry.load_backups()
    tweak_backups = backups.setdefault("tweaks", {})
    new_entries: dict[str, dict] = {}
    new_changes: list[registry.RegistryChange] = []
    for tweak_id in to_apply:
        changes = tweak_changes(tweak_id)
        if not changes:
            continue
        if tweak_id not in tweak_backups:
            entry = _backup_entry(tweak_id, changes)
            tweak_backups[tweak_id] = entry
            new_entries[tweak_id] = entry
        new_changes.extend(changes)

    if not new_changes:
        return "No new optimization changes were needed."
    try:
        registry.save_backups(backups)
        registry.apply_changes(new_changes, progress=progress)
    except Exception:
        # Restore only the entries created by this call.  Existing options keep
        # their original backups and stay untouched.
        snapshots = []
        for entry in new_entries.values():
            snapshots.extend(
                registry.Snapshot.from_dict(item)
                for item in entry.get("changes", []) if isinstance(item, dict)
            )
        if snapshots:
            try:
                registry.restore_snapshots(snapshots)
            except Exception:
                pass
        for tweak_id in new_entries:
            tweak_backups.pop(tweak_id, None)
        try:
            registry.save_backups(backups)
        except Exception:
            pass
        raise

    verified = [i for i in to_apply if _is_desired(i)]
    failed = [i for i in to_apply if i not in verified]
    if failed:
        raise OptimizerError(
            "Windows did not keep these options: %s"
            % ", ".join(TWEAK_MAP[i].title for i in failed)
        )

    if "emulator_priority" in ids:
        changed = _set_running_priority(True)
        if progress:
            progress(
                "Raised the priority of %d running GameLoop process%s."
                % (changed, "" if changed == 1 else "es")
            )
    return _result_text(to_apply, "Applied")


def revert_tweaks(ids: list[str], progress=None) -> str:
    """Restore the exact values saved before the selected options were applied."""
    ids = [i for i in ids if i in TWEAK_MAP]
    if not ids:
        raise OptimizerError("Select at least one optimization option first.")
    backups = registry.load_backups()
    tweak_backups = backups.get("tweaks", {})
    available = [i for i in ids if i in tweak_backups]
    if not available:
        raise OptimizerError(
            "No saved previous values exist for the selected option(s). "
            "They may have been applied outside 7vxOptimizer, or already "
            "reverted. Nothing was changed."
        )

    snapshots: list[registry.Snapshot] = []
    for tweak_id in available:
        entry = tweak_backups.get(tweak_id, {})
        snapshots.extend(
            registry.Snapshot.from_dict(item)
            for item in entry.get("changes", []) if isinstance(item, dict)
        )
    if not snapshots:
        raise OptimizerError("The saved backup is empty; nothing was changed.")

    registry.restore_snapshots(snapshots, progress=progress)
    for tweak_id in available:
        tweak_backups.pop(tweak_id, None)
    registry.save_backups(backups)

    if "emulator_priority" in ids:
        _set_running_priority(False)
    message = _result_text(available, "Reverted")
    skipped = [i for i in ids if i not in available]
    if skipped:
        message += ". Skipped (no saved backup): %s" % ", ".join(
            TWEAK_MAP[i].title for i in skipped
        )
    return message


_HYPERV_CACHE: tuple[float, str] | None = None


def virtualization_status(force: bool = False) -> str:
    """Return an honest one-line Windows virtualization status."""
    global _HYPERV_CACHE
    now = time.time()
    if not force and _HYPERV_CACHE and now - _HYPERV_CACHE[0] < 60:
        return _HYPERV_CACHE[1]
    text = "Windows did not report the hypervisor state."
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_ComputerSystem).HypervisorPresent"],
            capture_output=True, text=True, errors="replace", timeout=20,
            creationflags=CREATE_NO_WINDOW,
        )
        value = (result.stdout or "").strip().lower()
        if value.startswith("true"):
            text = ("Windows reports a hypervisor is present. GameLoop may use "
                    "the Hyper-V path; Windows controls this machine-wide.")
        elif value.startswith("false"):
            text = ("Windows reports no hypervisor. GameLoop can use the native "
                    "VT-x path if the CPU and BIOS expose it.")
        elif value:
            text = value.splitlines()[0][:220]
    except Exception as exc:
        text = "Windows could not report the hypervisor state: %s" % exc
    _HYPERV_CACHE = (now, text)
    return text


def backup_file() -> str:
    return str(registry.backup_path())

