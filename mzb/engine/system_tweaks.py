"""Real, reversible Windows tweaks for gaming and everyday responsiveness.

Every option is a documented per-user or machine registry value.  Applying a
tweak snapshots the exact previous value first; reverting restores it or removes
the value when it did not exist.  No service, driver, anti-cheat component or
personal file is touched.
"""
from __future__ import annotations

import winreg
from dataclasses import dataclass, field
from typing import Callable, Iterable

from ..core import registry
from ..core.registry import RegistryChange, Snapshot

EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
GAME_BAR = r"Software\Microsoft\GameBar"
GAME_DVR = r"Software\Microsoft\Windows\CurrentVersion\GameDVR"
GAME_CONFIG = r"System\GameConfigStore"
MOUSE = r"Control Panel\Mouse"
KEYBOARD = r"Control Panel\Keyboard"
THEMES = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
BACKGROUND = r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications"
CLIPBOARD = r"Software\Microsoft\Clipboard"
FILE_SYSTEM = r"SYSTEM\CurrentControlSet\Control\FileSystem"
GRAPHICS = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
APP_MODEL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
POLICIES_SYSTEM = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
ACCESSIBILITY = r"Control Panel\Accessibility"
DESKTOP = r"Control Panel\Desktop"
SERIALIZE = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize"
POWER_THROTTLING = r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling"
PRIORITY_CONTROL = r"SYSTEM\CurrentControlSet\Control\PriorityControl"
ADVERTISING = r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo"
CONTENT_DELIVERY = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
EXPLORER_POLICIES = r"Software\Policies\Microsoft\Windows\Explorer"

CATEGORIES = ("Gaming", "Performance", "Privacy", "Customize", "System")

BACKUP_PREFIX = "system:"


def _dword(hive: str, path: str, name: str, value: int) -> RegistryChange:
    return RegistryChange(hive=hive, path=path, name=name, value=int(value))


def _string(hive: str, path: str, name: str, value: str) -> RegistryChange:
    return RegistryChange(
        hive=hive, path=path, name=name, value=value, kind=winreg.REG_SZ
    )


@dataclass(frozen=True)
class SystemTweak:
    id: str
    title: str
    category: str
    description: str
    risk: str
    changes: tuple[RegistryChange, ...] = field(default_factory=tuple)
    recommended: bool = False  # part of the one-click "Recommended for gaming" set

    @property
    def needs_admin(self) -> bool:
        return any(change.hive.upper() == "HKLM" for change in self.changes)


TWEAKS: tuple[SystemTweak, ...] = (
    SystemTweak(
        "game_mode", "Enable Windows Game Mode", "Gaming",
        "Lets Windows prioritize the foreground game. Reversible per-user value.",
        "Safe",
        (_dword("HKCU", GAME_BAR, "AllowAutoGameMode", 1),
         _dword("HKCU", GAME_BAR, "AutoGameModeEnabled", 1)),
        True,
    ),
    SystemTweak(
        "game_bar_off", "Disable Game Bar overlay", "Gaming",
        "Turns off the Xbox Game Bar startup panel and overlay. It can be re-enabled.",
        "Safe",
        (_dword("HKCU", GAME_BAR, "ShowStartupPanel", 0),
         _dword("HKCU", GAME_BAR, "UseNexusForGameBarEnabled", 0),
         _dword("HKCU", GAME_CONFIG, "GameBarEnabled", 0)),
        True,
    ),
    SystemTweak(
        "game_dvr_off", "Disable background recording", "Gaming",
        "Stops Game DVR background capture. This does not delete existing clips.",
        "Safe",
        (_dword("HKCU", GAME_DVR, "AppCaptureEnabled", 0),
         _dword("HKCU", GAME_DVR, "HistoricalCaptureEnabled", 0),
         _dword("HKCU", GAME_CONFIG, "GameDVR_Enabled", 0)),
        True,
    ),
    SystemTweak(
        "mouse_accel_off", "Disable mouse acceleration", "Gaming",
        "Sets the classic Windows mouse curve to 1:1. The Mouse Studio page can restore it.",
        "Safe",
        (_string("HKCU", MOUSE, "MouseSpeed", "0"),
         _string("HKCU", MOUSE, "MouseThreshold1", "0"),
         _string("HKCU", MOUSE, "MouseThreshold2", "0")),
        True,
    ),
    SystemTweak(
        "sticky_keys_off", "Block Sticky Keys pop-ups", "Gaming",
        "Stops pressing Shift five times (or holding it) from opening the Sticky, "
        "Filter or Toggle Keys prompt mid-game. The features stay available in Settings.",
        "Safe",
        (_string("HKCU", ACCESSIBILITY + r"\StickyKeys", "Flags", "506"),
         _string("HKCU", ACCESSIBILITY + r"\Keyboard Response", "Flags", "122"),
         _string("HKCU", ACCESSIBILITY + r"\ToggleKeys", "Flags", "58")),
        True,
    ),
    SystemTweak(
        "background_apps_off", "Disable background apps", "Performance",
        "Prevents packaged background apps from running for the current user.",
        "Safe",
        (_dword("HKCU", BACKGROUND, "GlobalUserDisabled", 1),),
        True,
    ),
    SystemTweak(
        "transparency_off", "Disable transparency effects", "Performance",
        "Turns off the acrylic blur on the taskbar, Start and windows, which "
        "saves a little GPU work.",
        "Safe",
        (_dword("HKCU", THEMES, "EnableTransparency", 0),),
        True,
    ),
    SystemTweak(
        "menu_delay", "Instant menus", "Performance",
        "Removes the 400 ms delay before Windows menus open.",
        "Safe",
        (_string("HKCU", DESKTOP, "MenuShowDelay", "0"),),
    ),
    SystemTweak(
        "startup_delay_off", "Remove startup app delay", "Performance",
        "Starts your startup apps right after sign-in instead of waiting.",
        "Safe",
        (_dword("HKCU", SERIALIZE, "StartupDelayInMSec", 0),),
    ),
    SystemTweak(
        "power_throttling_off", "Disable power throttling", "Performance",
        "Stops Windows from putting background processes such as the emulator "
        "service into low-power EcoQoS mode. Requires UAC.",
        "Moderate",
        (_dword("HKLM", POWER_THROTTLING, "PowerThrottlingOff", 1),),
        True,
    ),
    SystemTweak(
        "foreground_boost", "Foreground priority boost", "Performance",
        "Gives the window you are using (the game) the largest CPU time "
        "slices (Win32PrioritySeparation 0x26). Requires UAC.",
        "Moderate",
        (_dword("HKLM", PRIORITY_CONTROL, "Win32PrioritySeparation", 0x26),),
        True,
    ),
    SystemTweak(
        "advertising_id_off", "Turn off advertising ID", "Privacy",
        "Stops apps from using your advertising ID for personalised ads.",
        "Safe",
        (_dword("HKCU", ADVERTISING, "Enabled", 0),),
    ),
    SystemTweak(
        "tips_off", "Turn off tips and suggestions", "Privacy",
        "Hides Windows tips, suggested apps and Start menu suggestions.",
        "Safe",
        (_dword("HKCU", CONTENT_DELIVERY, "SubscribedContent-338389Enabled", 0),
         _dword("HKCU", CONTENT_DELIVERY, "SystemPaneSuggestionsEnabled", 0),
         _dword("HKCU", CONTENT_DELIVERY, "SoftLandingEnabled", 0)),
    ),
    SystemTweak(
        "web_search_off", "Turn off web results in Start", "Privacy",
        "Start menu search shows only your apps, files and settings, not Bing "
        "results. Takes effect after Explorer restarts.",
        "Safe",
        (_dword("HKCU", EXPLORER_POLICIES, "DisableSearchBoxSuggestions", 1),),
    ),
    SystemTweak(
        "dark_mode", "Use dark mode", "Customize",
        "Sets the Windows app and system theme to dark.",
        "Safe",
        (_dword("HKCU", THEMES, "AppsUseLightTheme", 0),
         _dword("HKCU", THEMES, "SystemUsesLightTheme", 0)),
    ),
    SystemTweak(
        "file_extensions", "Show file extensions", "Customize",
        "Shows known file extensions in File Explorer.",
        "Safe",
        (_dword("HKCU", EXPLORER, "HideFileExt", 0),),
    ),
    SystemTweak(
        "hidden_files", "Show hidden files", "Customize",
        "Shows hidden files in File Explorer. Protected OS files stay hidden.",
        "Safe",
        (_dword("HKCU", EXPLORER, "Hidden", 1),),
    ),
    SystemTweak(
        "taskbar_left", "Left-align the taskbar", "Customize",
        "Moves the Windows 11 taskbar icons to the left.",
        "Safe",
        (_dword("HKCU", EXPLORER, "TaskbarAl", 0),),
    ),
    SystemTweak(
        "widgets_off", "Hide taskbar widgets", "Customize",
        "Removes the Widgets button from the Windows 11 taskbar.",
        "Safe",
        (_dword("HKCU", EXPLORER, "TaskbarDa", 0),),
    ),
    SystemTweak(
        "search_icon", "Compact taskbar search", "Customize",
        "Shows a search icon instead of the full search box.",
        "Safe",
        (_dword("HKCU", EXPLORER, "SearchboxTaskbarMode", 1),),
    ),
    SystemTweak(
        "seconds_clock", "Show seconds in the clock", "Customize",
        "Adds seconds to the taskbar clock.",
        "Safe",
        (_dword("HKCU", EXPLORER, "ShowSecondsInSystemClock", 1),),
    ),
    SystemTweak(
        "end_task", "Enable taskbar End Task", "Customize",
        "Adds End Task to the taskbar right-click menu on Windows 11.",
        "Safe",
        (_dword("HKCU", EXPLORER, "TaskbarEndTask", 1),),
    ),
    SystemTweak(
        "snap_assist_off", "Disable Snap Assist flyout", "Customize",
        "Stops the Snap Assist suggestion flyout while keeping snap layouts.",
        "Safe",
        (_dword("HKCU", EXPLORER, "EnableSnapAssistFlyout", 0),),
    ),
    SystemTweak(
        "clipboard_history", "Enable clipboard history", "Customize",
        "Turns on Windows clipboard history for the current user.",
        "Safe",
        (_dword("HKCU", CLIPBOARD, "EnableClipboardHistory", 1),),
    ),
    SystemTweak(
        "numlock_boot", "Enable Num Lock at sign-in", "Customize",
        "Sets the per-user Num Lock indicator for the next sign-in.",
        "Safe",
        (_string("HKCU", KEYBOARD, "InitialKeyboardIndicators", "2"),),
    ),
    SystemTweak(
        "long_paths", "Enable long file paths", "System",
        "Allows Win32 apps to use paths longer than 260 characters. Requires UAC.",
        "Moderate",
        (_dword("HKLM", FILE_SYSTEM, "LongPathsEnabled", 1),),
    ),
    SystemTweak(
        "hags", "Enable hardware GPU scheduling", "System",
        "Enables Windows hardware-accelerated GPU scheduling. Requires a reboot "
        "and a supported GPU/driver. Requires UAC.",
        "Moderate",
        (_dword("HKLM", GRAPHICS, "HwSchMode", 2),),
    ),
    SystemTweak(
        "developer_mode", "Enable Developer Mode", "System",
        "Allows sideloading and developer features. Requires UAC.",
        "Moderate",
        (_dword("HKLM", APP_MODEL, "AllowDevelopmentWithoutDevLicense", 1),),
    ),
    SystemTweak(
        "verbose_status", "Verbose startup messages", "System",
        "Shows detailed startup/shutdown messages instead of the spinner. "
        "Requires UAC.",
        "Moderate",
        (_dword("HKLM", POLICIES_SYSTEM, "VerboseStatus", 1),),
    ),
)

TWEAKS_BY_ID = {tweak.id: tweak for tweak in TWEAKS}
RECOMMENDED = tuple(tweak.id for tweak in TWEAKS if tweak.recommended)


class SystemTweakError(Exception):
    """A friendly system-tweak error."""


def state(tweak: SystemTweak | str) -> str:
    tweak = TWEAKS_BY_ID.get(tweak) if isinstance(tweak, str) else tweak
    if tweak is None:
        return "Unknown"
    try:
        results = [registry.matches(change) for change in tweak.changes]
    except Exception:
        return "Unknown"
    if all(results):
        return "On"
    if any(results):
        return "Partial"
    return "Off"


def has_backup(tweak: SystemTweak | str) -> bool:
    key = BACKUP_PREFIX + (tweak if isinstance(tweak, str) else tweak.id)
    return bool(registry.load_backups().get(key))


def apply_tweaks(ids: Iterable[str], progress: Callable[[str], None] | None = None) -> str:
    selected = [TWEAKS_BY_ID[item] for item in ids if item in TWEAKS_BY_ID]
    if not selected:
        raise SystemTweakError("Select at least one Windows tweak.")
    backups = registry.load_backups()
    applied = 0
    for tweak in selected:
        pending = [change for change in tweak.changes if not registry.matches(change)]
        if not pending:
            if progress:
                progress("%s is already active." % tweak.title)
            continue
        # Keep the oldest snapshot of each value: re-applying after a partial
        # outside change must not overwrite the user's real original value.
        existing = [item for item in backups.get(BACKUP_PREFIX + tweak.id) or []
                    if isinstance(item, dict)]
        known = {(str(item.get("hive", "")).upper(), str(item.get("path", "")).lower(),
                  str(item.get("name", "")).lower()) for item in existing}
        fresh = [registry.snapshot(change).to_dict() for change in pending
                 if change.key() not in known]
        backups[BACKUP_PREFIX + tweak.id] = existing + fresh
        registry.save_backups(backups)
        if progress:
            progress("Applying %s..." % tweak.title)
        registry.apply_changes(pending, progress=progress)
        applied += 1
    return "Applied %d Windows tweak%s." % (
        applied, "" if applied == 1 else "s"
    )


def revert_tweaks(ids: Iterable[str], progress: Callable[[str], None] | None = None) -> str:
    selected = [TWEAKS_BY_ID[item] for item in ids if item in TWEAKS_BY_ID]
    if not selected:
        raise SystemTweakError("Select at least one Windows tweak.")
    backups = registry.load_backups()
    reverted = 0
    for tweak in selected:
        raw = backups.get(BACKUP_PREFIX + tweak.id)
        if not raw:
            if progress:
                progress("%s has no saved snapshot." % tweak.title)
            continue
        snapshots = [Snapshot.from_dict(item) for item in raw if isinstance(item, dict)]
        if not snapshots:
            continue
        if progress:
            progress("Reverting %s..." % tweak.title)
        registry.restore_snapshots(snapshots, progress=progress)
        backups.pop(BACKUP_PREFIX + tweak.id, None)
        registry.save_backups(backups)
        reverted += 1
    return "Reverted %d Windows tweak%s." % (
        reverted, "" if reverted == 1 else "s"
    )


def backup_count() -> int:
    return sum(1 for key in registry.load_backups() if key.startswith(BACKUP_PREFIX))
