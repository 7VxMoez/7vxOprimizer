"""Persistent settings for the Active.sav graphics editor."""
from __future__ import annotations

from ..core.utils import load_json, save_json, settings_file, log_action

DEFAULT_SETTINGS = {
    "accent": "cyan",          # cyan | blue | violet | emerald
    "adb_path": "",            # optional explicit adb.exe path
    "gameloop_path": "",       # optional explicit AndroidEmulatorEn.exe path
    "last_serial": "",         # remembered device (never hardcoded)
    "auto_connect": True,      # try to connect when the editor opens
    "last_apply": {},
    "last_restore": {},
    # Resolution page
    "custom_resolutions": [],       # list of {name,width,height,description}
    "target_monitor": "",           # Win32 device name, e.g. \\.\DISPLAY1
    "match_desktop_resolution": False,
    # ADB Boost / Optimizer + Tools
    "adb_boost_selected": [],
    "optimizer_restore_point": True,
    # Mouse DPI page (local reference only; never written to Windows or a game)
    "mouse_hardware_dpi": 800,
    "mouse_game_sensitivity": 1.0,
    # Macro page: local exported .ini history (never uploaded or attached)
    "macro_exports": [],
}

VALID_ACCENTS = {"cyan", "blue", "violet", "emerald"}


class AppState:
    def __init__(self):
        saved = load_json(settings_file(), {})
        merged = dict(DEFAULT_SETTINGS)
        if isinstance(saved, dict):
            # Keep only the editor's settings. Old game-booster keys are
            # deliberately not carried into the rebuilt app.
            for key in DEFAULT_SETTINGS:
                if key in saved:
                    merged[key] = saved[key]
        if merged.get("accent") not in VALID_ACCENTS:
            merged["accent"] = "cyan"
        self.settings = merged
        if isinstance(saved, dict) and merged != saved:
            save_json(settings_file(), merged)

    def save_settings(self) -> None:
        save_json(settings_file(), self.settings)
        log_action("settings", "saved", "")

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value) -> None:
        self.settings[key] = value


_STATE: AppState | None = None


def singleton() -> AppState:
    global _STATE
    if _STATE is None:
        _STATE = AppState()
    return _STATE
