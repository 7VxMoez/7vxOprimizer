"""Jump + prone simultaneous-key helper for GameLoop key mapping.

The app sends real Windows key events.  It does not edit PUBG Mobile, do
anti-cheat bypass, or guarantee the game accepted the input.  You must split
Jump/Climb in PUBG Mobile and assign the second letter in GameLoop's key map
yourself; this page only presses both chosen keys at the same time.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ..core.utils import data_dir, load_json, save_json
from . import input_sim

CONFIG_FILE = "jump_prone.json"
TRIGGERS = ("left", "right", "middle", "g4", "g5")
DEFAULT_NOTES = (
    "1) PUBG Mobile -> Settings -> Controls: set Jump / Climb to separate "
    "buttons.\n"
    "2) GameLoop -> Key Mapping: assign an unused letter to Climb / second "
    "jump.\n"
    "3) Type that letter in the Climb box below and your normal prone letter "
    "in the Prone box.\n"
    "4) Choose the mouse button that will press both letters instantly "
    "together."
)


class JumpProneError(Exception):
    """Friendly configuration error."""


@dataclass
class JumpProneConfig:
    prone_key: str = "C"
    climb_key: str = "V"
    trigger: str = "middle"
    enabled: bool = False
    consent: bool = False
    require_gameloop: bool = True
    hold_ms: int = 45

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "JumpProneConfig":
        data = data if isinstance(data, dict) else {}
        return cls(
            prone_key=str(data.get("prone_key", "") or "C"),
            climb_key=str(data.get("climb_key", "") or "V"),
            trigger=str(data.get("trigger", "") or "middle"),
            enabled=bool(data.get("enabled", False)),
            consent=bool(data.get("consent", False)),
            require_gameloop=bool(data.get("require_gameloop", True)),
            hold_ms=int(data.get("hold_ms", 45) or 45),
        )


def _path(path: Path | str | None) -> Path:
    return Path(path) if path is not None else data_dir() / CONFIG_FILE


def load_config(path: Path | str | None = None) -> JumpProneConfig:
    data = load_json(_path(path), {})
    return JumpProneConfig.from_dict(data if isinstance(data, dict) else {})


def save_config(config: JumpProneConfig, path: Path | str | None = None) -> None:
    if not save_json(_path(path), config.to_dict()):
        raise JumpProneError("Could not save the Jump + Prone configuration.")


def validate(config: JumpProneConfig) -> None:
    for label, value in (("Prone", config.prone_key), ("Climb", config.climb_key)):
        try:
            input_sim.parse_key(value)
        except input_sim.InputError as exc:
            raise JumpProneError("%s key is not valid: %s" % (label, exc)) from exc
    if config.trigger.lower() not in TRIGGERS:
        raise JumpProneError("Trigger must be a mouse button (Left, Right, Middle, G4 or G5).")
    if not 5 <= config.hold_ms <= 500:
        raise JumpProneError("Hold time must be between 5 and 500 ms.")


class JumpProneRuntime:
    """Polls one mouse button and presses both configured keys together."""

    def __init__(self, config: JumpProneConfig, sim=None, clock=None):
        self.config = config
        self.sim = sim or input_sim
        self.clock = clock or time.monotonic
        self._was_down = False
        self._status = "Idle"
        self._count = 0

    @property
    def status(self) -> str:
        return self._status

    @property
    def count(self) -> int:
        return self._count

    def stop(self) -> list[str]:
        self._was_down = False
        self._status = "Stopped"
        return []

    def update(self, allowed: bool = True) -> list[str]:
        config = self.config
        if not config.enabled or not config.consent:
            self._was_down = False
            self._status = "Idle - arm the toggle first"
            return []
        if not allowed:
            self._was_down = False
            self._status = "Blocked - GameLoop is not foreground"
            return []
        try:
            down = self.sim.is_down(config.trigger)
        except Exception as exc:
            self._status = "Input read failed: %s" % exc
            self._was_down = False
            return []
        edge = down and not self._was_down
        self._was_down = down
        if not edge:
            return []
        try:
            count = 0
            count += self.sim.keys_down(config.prone_key, config.climb_key)
            if config.hold_ms > 0:
                time.sleep(config.hold_ms / 1000.0)
            count += self.sim.keys_up(config.prone_key, config.climb_key)
            self._count += 1
            self._status = "Sent %d input events (%d times)" % (count, self._count)
            return [
                "Pressed %s + %s together (%d input events accepted by Windows)"
                % (str(config.prone_key).upper(), str(config.climb_key).upper(), count)
            ]
        except Exception as exc:
            self._status = "Failed: %s" % exc
            return ["Input failed: %s" % exc]
