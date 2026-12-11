"""Mouse-button key combos (Jump + Prone and more) for GameLoop key mapping.

A mouse button sends one or more letters - all at the same instant, as a very fast sequence,
or held for as long as the button is held.  Keys are sent with ``SendInput``
using hardware scan codes, which is what emulator key mapping reads.

The app does not edit PUBG Mobile, bypass anti-cheat or guarantee the game
accepted the input.  Split Jump / Climb in PUBG Mobile, assign the letters in
GameLoop's key map yourself, then type the same letters here.
"""
from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from ..core.utils import data_dir, load_json, save_json
from . import input_sim

CONFIG_FILE = "jump_prone.json"
TRIGGERS = ("left", "right", "middle", "g4", "g5")
MODES = ("together", "sequence", "rolling")
WHEN = ("press", "release", "while_held", "repeat")
MAX_BINDINGS = 8
POLL_SECONDS = 0.002
DEFAULT_NOTES = (
    "1) PUBG Mobile -> Settings -> Controls: set Jump / Climb to separate "
    "buttons.\n"
    "2) GameLoop -> Key Mapping: put an unused letter (for example K) on "
    "Climb / second jump and keep your prone letter (for example Z).\n"
    "3) Type the same letters below, e.g. kz.\n"
    "4) Pick the mouse button. Together = every letter goes down at the same "
    "instant."
)


class JumpProneError(Exception):
    """Friendly configuration error."""


@dataclass
class KeyBinding:
    name: str = "Jump + Prone"
    trigger: str = "middle"
    keys: str = "KZ"
    mode: str = "together"
    when: str = "press"
    hold_ms: int = 45
    gap_ms: int = 8
    repeat_ms: int = 120
    enabled: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "KeyBinding":
        data = data if isinstance(data, dict) else {}

        def _num(key, default, low, high):
            try:
                value = int(data.get(key, default))
            except (TypeError, ValueError):
                value = default
            return max(low, min(high, value))

        mode = str(data.get("mode", "together") or "together")
        when = str(data.get("when", "press") or "press")
        trigger = str(data.get("trigger", "middle") or "middle").lower()
        return cls(
            name=str(data.get("name", "") or "Combo")[:40],
            trigger=trigger if trigger in TRIGGERS else "middle",
            keys=str(data.get("keys", "") or "")[:40],
            mode=mode if mode in MODES else "together",
            when=when if when in WHEN else "press",
            hold_ms=_num("hold_ms", 45, 1, 500),
            gap_ms=_num("gap_ms", 8, 0, 200),
            repeat_ms=_num("repeat_ms", 120, 20, 2000),
            enabled=bool(data.get("enabled", True)),
        )

    def codes(self) -> list[int]:
        return input_sim.parse_keys(self.keys)

    def describe(self) -> str:
        try:
            keys = " + ".join(input_sim.key_label(code) for code in self.codes())
        except input_sim.InputError:
            keys = self.keys or "(no keys)"
        how = {
            "together": "together",
            "sequence": "one after another",
            "rolling": "rolled",
        }[self.mode]
        when = {
            "press": "on press",
            "release": "on release",
            "while_held": "held while the button is held",
            "repeat": "repeated while held",
        }[self.when]
        return "%s -> %s (%s, %s)" % (self.trigger.upper(), keys, how, when)


def _default_bindings() -> list[KeyBinding]:
    return [KeyBinding()]


@dataclass
class JumpProneConfig:
    bindings: list[KeyBinding] = field(default_factory=_default_bindings)
    enabled: bool = False
    consent: bool = False
    require_gameloop: bool = True

    # Older builds stored one pair of keys; keep them readable for callers.
    @property
    def trigger(self) -> str:
        return self.bindings[0].trigger if self.bindings else "middle"

    @property
    def hold_ms(self) -> int:
        return self.bindings[0].hold_ms if self.bindings else 45

    def to_dict(self) -> dict:
        return {
            "bindings": [binding.to_dict() for binding in self.bindings],
            "enabled": bool(self.enabled),
            "consent": bool(self.consent),
            "require_gameloop": bool(self.require_gameloop),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "JumpProneConfig":
        data = data if isinstance(data, dict) else {}
        raw = data.get("bindings")
        if isinstance(raw, list) and raw:
            bindings = [KeyBinding.from_dict(item) for item in raw[:MAX_BINDINGS]]
        elif "prone_key" in data or "climb_key" in data:
            # Migrate the old two-box layout (prone + climb letters).
            prone = str(data.get("prone_key", "") or "C").strip()
            climb = str(data.get("climb_key", "") or "V").strip()
            bindings = [KeyBinding(
                trigger=str(data.get("trigger", "middle") or "middle").lower(),
                keys="%s %s" % (prone, climb),
                hold_ms=int(data.get("hold_ms", 45) or 45),
            )]
            bindings = [KeyBinding.from_dict(bindings[0].to_dict())]
        else:
            bindings = _default_bindings()
        return cls(
            bindings=bindings,
            enabled=bool(data.get("enabled", False)),
            consent=bool(data.get("consent", False)),
            require_gameloop=bool(data.get("require_gameloop", True)),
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
    active = [binding for binding in config.bindings if binding.enabled]
    if not active:
        raise JumpProneError("Turn on at least one combo.")
    seen: set[str] = set()
    for binding in active:
        label = binding.name or binding.trigger.upper()
        try:
            binding.codes()
        except input_sim.InputError as exc:
            raise JumpProneError("%s: %s" % (label, exc)) from exc
        if binding.trigger not in TRIGGERS:
            raise JumpProneError(
                "%s: trigger must be Left, Right, Middle, G4 or G5." % label
            )
        if binding.trigger in seen:
            raise JumpProneError(
                "Two combos use the %s button. Give each combo its own "
                "button." % binding.trigger.upper()
            )
        seen.add(binding.trigger)
        if not 1 <= binding.hold_ms <= 500:
            raise JumpProneError("%s: hold time must be 1-500 ms." % label)


class JumpProneRuntime:
    """Watches mouse buttons and sends the configured combos.

    ``update`` is one poll step (used by tests and the UI fallback).  ``start``
    runs the same step on a 2 ms background thread so even very short clicks
    are caught and the keys go out with no UI-timer delay.
    """

    def __init__(self, config: JumpProneConfig, sim=None, clock=None, sleep=None):
        self.config = config
        self.sim = sim or input_sim
        self.clock = clock or time.monotonic
        self.sleep = sleep or time.sleep
        self._was_down: dict[str, bool] = {}
        self._held: dict[str, list[int]] = {}
        self._next_repeat: dict[str, float] = {}
        self._status = "Idle"
        self._count = 0
        self._last_ms = 0.0
        self._events: list[str] = []
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.allowed: Callable[[], bool] = lambda: True

    @property
    def status(self) -> str:
        return self._status

    @property
    def count(self) -> int:
        return self._count

    @property
    def last_latency_ms(self) -> float:
        return self._last_ms

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def drain_events(self) -> list[str]:
        with self._lock:
            events, self._events = self._events, []
        return events

    # ------------------------------------------------------------- thread
    def start(self, allowed: Callable[[], bool] | None = None) -> None:
        if allowed is not None:
            self.allowed = allowed
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="7vx-combo-input", daemon=True
        )
        self._thread.start()

    def _loop(self) -> None:
        gate_checked = 0.0
        gate = True
        while not self._stop.is_set():
            now = self.clock()
            if now - gate_checked > 0.15:
                try:
                    gate = bool(self.allowed())
                except Exception:
                    gate = False
                gate_checked = now
            events = self.update(gate)
            if events:
                with self._lock:
                    self._events.extend(events)
                    del self._events[:-50]
            self._stop.wait(POLL_SECONDS)

    def stop(self) -> list[str]:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._thread = None
        self._release_all()
        self._was_down.clear()
        self._next_repeat.clear()
        self._status = "Stopped"
        return []

    def _release_all(self) -> None:
        for trigger, codes in list(self._held.items()):
            try:
                self.sim.keys_up(*codes)
            except Exception:
                pass
            self._held.pop(trigger, None)

    # ------------------------------------------------------------- one poll
    def update(self, allowed: bool = True) -> list[str]:
        config = self.config
        if not config.enabled or not config.consent:
            self._release_all()
            self._was_down.clear()
            self._status = "Idle - arm the toggle first"
            return []
        if not allowed:
            self._release_all()
            self._was_down.clear()
            self._status = "Waiting - GameLoop is not the active window"
            return []
        if not self._count or self._status.startswith(("Idle", "Waiting", "Stopped")):
            self._status = "Armed - waiting for a button"
        events: list[str] = []
        for binding in config.bindings:
            if not binding.enabled:
                continue
            events.extend(self._poll_binding(binding))
        return events

    def _poll_binding(self, binding: KeyBinding) -> list[str]:
        trigger = binding.trigger
        try:
            down = bool(self.sim.is_down(trigger))
        except Exception as exc:
            self._status = "Input read failed: %s" % exc
            return []
        was = self._was_down.get(trigger, False)
        self._was_down[trigger] = down
        try:
            codes = binding.codes()
        except input_sim.InputError as exc:
            self._status = "Bad keys: %s" % exc
            return []
        try:
            if binding.when == "while_held":
                if down and not was:
                    count = self.sim.keys_down(*codes)
                    self._held[trigger] = codes
                    return [self._fired(binding, count, "down")]
                if was and not down and trigger in self._held:
                    count = self.sim.keys_up(*self._held.pop(trigger))
                    return [self._fired(binding, count, "up", counted=False)]
                return []
            if binding.when == "repeat":
                now = self.clock()
                if down and (not was or now >= self._next_repeat.get(trigger, 0.0)):
                    self._next_repeat[trigger] = now + binding.repeat_ms / 1000.0
                    return [self._fire(binding, codes)]
                return []
            fire = (down and not was) if binding.when == "press" else (was and not down)
            if fire:
                return [self._fire(binding, codes)]
        except Exception as exc:
            self._status = "Failed: %s" % exc
            return ["Input failed: %s" % exc]
        return []

    def _fire(self, binding: KeyBinding, codes: list[int]) -> str:
        started = self.clock()
        count = self._press(binding, codes)
        self._last_ms = max(0.0, (self.clock() - started) * 1000.0)
        return self._fired(binding, count, "")

    def _press(self, binding: KeyBinding, codes: list[int]) -> int:
        press = getattr(self.sim, "press_combo", None)
        if callable(press):
            return int(press(
                codes, binding.hold_ms, binding.mode, binding.gap_ms,
                sleep=self.sleep,
            ))
        count = self.sim.keys_down(*codes)
        self.sleep(binding.hold_ms / 1000.0)
        return count + self.sim.keys_up(*codes)

    def _fired(self, binding: KeyBinding, count: int, phase: str,
               counted: bool = True) -> str:
        if counted:
            self._count += 1
        labels = " + ".join(input_sim.key_label(code) for code in binding.codes())
        self._status = "Sent %s (%d times)" % (labels, self._count)
        suffix = {"down": " held down", "up": " released"}.get(phase, "")
        return "%s: %s%s (%d input events accepted by Windows)" % (
            binding.trigger.upper(), labels, suffix, count,
        )
