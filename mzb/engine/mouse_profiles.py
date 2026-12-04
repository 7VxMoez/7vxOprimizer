"""G HUB-style local mouse profiles with honest hardware limitations.

Windows has no generic API for a gaming mouse's hardware DPI, polling rate,
on-board memory, HERO sensor settings, HITS or LIGHTSYNC lighting.  This module
stores those values as a local profile and can apply the real Windows pointer
speed that belongs to each stage.  It never pretends to write Logitech
hardware; actual hardware changes require Logitech G HUB and a supported mouse.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..core.utils import data_dir, load_json, save_json

CONFIG_FILE = "mouse_profiles.json"
STAGE_COUNT = 5
MIN_DPI = 100
MAX_DPI = 25600
POLLING_RATES = (125, 250, 500, 1000, 2000, 4000, 8000)
BUTTONS = ("left", "right", "middle", "g4", "g5")
BUTTON_LABELS = {
    "left": "Left click", "right": "Right click", "middle": "Middle click",
    "g4": "Side button 4 (G4)", "g5": "Side button 5 (G5)",
}
ACTION_LABELS = (
    "Default", "Left click", "Right click", "Middle click", "G4", "G5",
    "Back", "Forward", "Copy", "Paste", "Undo", "Custom key",
)
LIFT_OFF = ("Low", "Medium", "High")
LIGHTING_EFFECTS = ("Static", "Breathing", "Cycle", "Off")


class MouseProfileError(Exception):
    """A friendly profile validation or file error."""


def _clamp_int(value, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _clamp_float(value, low: float, high: float, default: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return default


def _polling_rate(value, default: int = 1000) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if number in POLLING_RATES:
        return number
    return min(POLLING_RATES, key=lambda item: abs(item - number))


def _hex_color(value, default: str = "#22d3ee") -> str:
    text = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        return text.lower()
    return default


def _default_stages() -> list[int]:
    return [400, 800, 1200, 1600, 3200]


def _default_speeds() -> list[int]:
    return [8, 9, 10, 11, 12]


def _default_buttons() -> dict[str, str]:
    return {button: "Default" for button in BUTTONS}


@dataclass
class MouseProfile:
    name: str = "Default"
    dpi_stages: list[int] = field(default_factory=_default_stages)
    windows_speeds: list[int] = field(default_factory=_default_speeds)
    active_stage: int = 2
    polling_rate: int = 1000
    button_map: dict[str, str] = field(default_factory=_default_buttons)
    gshift_enabled: bool = False
    gshift_button: str = "g5"
    sensor: dict = field(default_factory=lambda: {
        "x_dpi": 1600, "y_dpi": 1600, "lift_off": "Medium",
        "calibration": "",
    })
    hits: dict = field(default_factory=lambda: {
        "actuation_mm": 1.0, "rapid_trigger_mm": 0.5, "haptic": 50,
    })
    lighting: dict = field(default_factory=lambda: {
        "color": "#22d3ee", "effect": "Static", "brightness": 80,
    })
    game_profiles: list[dict] = field(default_factory=list)
    streaming: dict = field(default_factory=lambda: {
        "obs_host": "127.0.0.1:4455", "scene": "",
    })

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "dpi_stages": list(self.dpi_stages),
            "windows_speeds": list(self.windows_speeds),
            "active_stage": self.active_stage,
            "polling_rate": self.polling_rate,
            "button_map": dict(self.button_map),
            "gshift_enabled": self.gshift_enabled,
            "gshift_button": self.gshift_button,
            "sensor": dict(self.sensor),
            "hits": dict(self.hits),
            "lighting": dict(self.lighting),
            "game_profiles": [dict(item) for item in self.game_profiles],
            "streaming": dict(self.streaming),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MouseProfile":
        data = data if isinstance(data, dict) else {}
        raw_stages = data.get("dpi_stages")
        stages = []
        for index in range(STAGE_COUNT):
            value = raw_stages[index] if isinstance(raw_stages, list) and index < len(raw_stages) else _default_stages()[index]
            stages.append(_clamp_int(value, MIN_DPI, MAX_DPI, _default_stages()[index]))
        raw_speeds = data.get("windows_speeds")
        speeds = []
        for index in range(STAGE_COUNT):
            value = raw_speeds[index] if isinstance(raw_speeds, list) and index < len(raw_speeds) else _default_speeds()[index]
            speeds.append(_clamp_int(value, 1, 20, _default_speeds()[index]))
        raw_buttons = data.get("button_map")
        buttons = _default_buttons()
        if isinstance(raw_buttons, dict):
            for button in BUTTONS:
                action = str(raw_buttons.get(button, "Default") or "Default")
                buttons[button] = action if action in ACTION_LABELS else "Default"
        sensor = data.get("sensor") if isinstance(data.get("sensor"), dict) else {}
        hits = data.get("hits") if isinstance(data.get("hits"), dict) else {}
        lighting = data.get("lighting") if isinstance(data.get("lighting"), dict) else {}
        streaming = data.get("streaming") if isinstance(data.get("streaming"), dict) else {}
        game_profiles = []
        raw_games = data.get("game_profiles")
        if isinstance(raw_games, list):
            for item in raw_games:
                if not isinstance(item, dict):
                    continue
                exe = str(item.get("exe", "") or "").strip()
                profile = str(item.get("profile", "") or "").strip()
                if exe and profile:
                    game_profiles.append({"exe": exe, "profile": profile})
        return cls(
            name=str(data.get("name", "") or "Profile").strip()[:60],
            dpi_stages=stages,
            windows_speeds=speeds,
            active_stage=_clamp_int(data.get("active_stage", 2), 1, STAGE_COUNT, 2),
            polling_rate=_polling_rate(data.get("polling_rate", 1000)),
            button_map=buttons,
            gshift_enabled=bool(data.get("gshift_enabled", False)),
            gshift_button=str(data.get("gshift_button", "g5") or "g5")
            if str(data.get("gshift_button", "g5") or "g5") in BUTTONS else "g5",
            sensor={
                "x_dpi": _clamp_int(sensor.get("x_dpi", stages[1]), MIN_DPI, MAX_DPI, stages[1]),
                "y_dpi": _clamp_int(sensor.get("y_dpi", stages[1]), MIN_DPI, MAX_DPI, stages[1]),
                "lift_off": str(sensor.get("lift_off", "Medium") or "Medium")
                if str(sensor.get("lift_off", "Medium") or "Medium") in LIFT_OFF else "Medium",
                "calibration": str(sensor.get("calibration", "") or "")[:80],
            },
            hits={
                "actuation_mm": _clamp_float(hits.get("actuation_mm", 1.0), 0.1, 5.0, 1.0),
                "rapid_trigger_mm": _clamp_float(hits.get("rapid_trigger_mm", 0.5), 0.0, 5.0, 0.5),
                "haptic": _clamp_int(hits.get("haptic", 50), 0, 100, 50),
            },
            lighting={
                "color": _hex_color(lighting.get("color", "#22d3ee")),
                "effect": str(lighting.get("effect", "Static") or "Static")
                if str(lighting.get("effect", "Static") or "Static") in LIGHTING_EFFECTS else "Static",
                "brightness": _clamp_int(lighting.get("brightness", 80), 0, 100, 80),
            },
            game_profiles=game_profiles,
            streaming={
                "obs_host": str(streaming.get("obs_host", "127.0.0.1:4455") or "127.0.0.1:4455")[:80],
                "scene": str(streaming.get("scene", "") or "")[:80],
            },
        )

    def active_dpi(self) -> int:
        return self.dpi_stages[max(0, min(STAGE_COUNT - 1, self.active_stage - 1))]

    def active_windows_speed(self) -> int:
        return self.windows_speeds[max(0, min(STAGE_COUNT - 1, self.active_stage - 1))]

    def summary(self) -> str:
        return "%s - %d DPI - %d Hz - Windows speed %d/20" % (
            self.name, self.active_dpi(), self.polling_rate,
            self.active_windows_speed(),
        )


@dataclass
class MouseProfileStore:
    profiles: list[MouseProfile] = field(default_factory=lambda: [MouseProfile()])
    active_name: str = "Default"
    auto_switch: bool = True

    def active(self) -> MouseProfile | None:
        for profile in self.profiles:
            if profile.name == self.active_name:
                return profile
        return self.profiles[0] if self.profiles else None

    def to_dict(self) -> dict:
        return {
            "profiles": [profile.to_dict() for profile in self.profiles],
            "active_name": self.active_name,
            "auto_switch": self.auto_switch,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MouseProfileStore":
        data = data if isinstance(data, dict) else {}
        raw = data.get("profiles")
        profiles = [
            MouseProfile.from_dict(item) for item in raw if isinstance(item, dict)
        ] if isinstance(raw, list) else []
        if not profiles:
            profiles = [MouseProfile()]
        return cls(
            profiles=profiles,
            active_name=str(data.get("active_name", "") or profiles[0].name),
            auto_switch=bool(data.get("auto_switch", True)),
        )


def _path(path: Path | str | None = None) -> Path:
    return Path(path) if path is not None else data_dir() / CONFIG_FILE


def default_store() -> MouseProfileStore:
    return MouseProfileStore()


def load_store(path: Path | str | None = None) -> MouseProfileStore:
    data = load_json(_path(path), {})
    if not isinstance(data, dict) or not data:
        return default_store()
    try:
        store = MouseProfileStore.from_dict(data)
        validate_store(store)
        return store
    except (MouseProfileError, TypeError, ValueError, KeyError):
        # A hand-edited or older file should not stop the Mouse Studio from
        # opening.  The original file is left untouched on disk.
        return default_store()


def save_store(store: MouseProfileStore, path: Path | str | None = None) -> None:
    validate_store(store)
    if not save_json(_path(path), store.to_dict()):
        raise MouseProfileError("Could not save mouse profiles.")


def validate_store(store: MouseProfileStore) -> None:
    if not isinstance(store, MouseProfileStore):
        raise MouseProfileError("Invalid mouse profile store.")
    if not store.profiles:
        store.profiles = [MouseProfile()]
    names: set[str] = set()
    for profile in store.profiles:
        name = profile.name.strip()
        if not name:
            raise MouseProfileError("Every mouse profile needs a name.")
        lowered = name.lower()
        if lowered in names:
            raise MouseProfileError("Mouse profile names must be unique.")
        names.add(lowered)
        if len(profile.dpi_stages) != STAGE_COUNT:
            raise MouseProfileError("Each profile needs exactly five DPI stages.")
        if len(profile.windows_speeds) != STAGE_COUNT:
            raise MouseProfileError("Each profile needs five Windows speeds.")
        for dpi in profile.dpi_stages:
            if not MIN_DPI <= int(dpi) <= MAX_DPI:
                raise MouseProfileError("DPI must be between 100 and 25600.")
        for speed in profile.windows_speeds:
            if not 1 <= int(speed) <= 20:
                raise MouseProfileError("Windows pointer speed must be 1-20.")
    if store.active_name not in {profile.name for profile in store.profiles}:
        store.active_name = store.profiles[0].name


def new_profile(name: str = "New profile") -> MouseProfile:
    profile = MouseProfile(name=name.strip()[:60] or "New profile")
    return profile


def duplicate_profile(profile: MouseProfile, name: str) -> MouseProfile:
    clone = MouseProfile.from_dict(copy.deepcopy(profile.to_dict()))
    clone.name = name.strip()[:60] or (profile.name + " copy")
    return clone


def add_game_profile(profile: MouseProfile, exe: str, target: str) -> None:
    exe = exe.strip()
    target = target.strip()
    if not exe or not target:
        raise MouseProfileError("Enter an executable and a profile name.")
    if any(item.get("exe", "").lower() == exe.lower()
           for item in profile.game_profiles):
        raise MouseProfileError("That executable already has a game profile.")
    profile.game_profiles.append({"exe": exe, "profile": target})


def export_profile(profile: MouseProfile, path: Path | str) -> Path:
    target = Path(path)
    if not save_json(target, profile.to_dict()):
        raise MouseProfileError("Could not export the mouse profile.")
    return target


def import_profile(path: Path | str) -> MouseProfile:
    data = load_json(Path(path), {})
    if not isinstance(data, dict):
        raise MouseProfileError("The selected file is not a mouse profile.")
    profile = MouseProfile.from_dict(data)
    validate_store(MouseProfileStore(profiles=[profile], active_name=profile.name))
    return profile


def apply_active_stage(profile: MouseProfile) -> dict:
    """Return the real Windows value and the reference-only hardware value."""
    return {
        "windows_speed": profile.active_windows_speed(),
        "hardware_dpi": profile.active_dpi(),
        "polling_rate": profile.polling_rate,
        "note": (
            "Windows pointer speed is real and reversible. Hardware DPI, "
            "polling rate and lighting require Logitech G HUB/SDK hardware."
        ),
    }
