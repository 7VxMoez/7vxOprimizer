"""Persistent macro/rapid-fire/auto-clicker configuration and runtime.

This engine sends plain Windows ``SendInput`` events.  It never injects into a
process, never reads or writes game memory, and never hides from anti-cheat.
The only verifiable result is how many events Windows accepted; any in-game
effect is deliberately not claimed.
"""
from __future__ import annotations

import configparser
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from ..core.utils import data_dir, load_json, save_json
from . import input_sim

CONFIG_FILE = "macros.json"
MODES = ("once", "hold", "toggle", "sequence")
ACTION_KINDS = (
    "key_down", "key_up", "tap", "mouse_down", "mouse_up", "click",
    "move", "scroll", "delay", "text", "launch", "system",
)


class MacroError(Exception):
    """A friendly macro configuration error."""


def normalize_key(text: object) -> str:
    """Canonical trigger name used by the UI polling loop."""
    try:
        vk = input_sim.parse_key(text)
    except input_sim.InputError:
        return ""
    return input_sim.key_label(vk).upper()


@dataclass
class Action:
    kind: str = "tap"
    key: str = ""
    value: str = ""
    ms: int = 0
    dx: int = 0
    dy: int = 0

    def summary(self) -> str:
        if self.kind in ("key_down", "key_up", "tap"):
            return "%s %s" % (self.kind.replace("_", " ").upper(), self.key or "-")
        if self.kind in ("mouse_down", "mouse_up", "click"):
            return "%s %s" % (self.kind.replace("_", " ").upper(), self.key or "left")
        if self.kind == "move":
            return "MOVE %d,%d" % (self.dx, self.dy)
        if self.kind == "scroll":
            return "SCROLL %d" % self.ms
        if self.kind == "delay":
            return "DELAY %d ms" % self.ms
        if self.kind in ("text", "launch", "system"):
            return "%s %s" % (self.kind.upper(), (self.value or self.key or "")[:36])
        return self.kind.upper()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Action":
        data = data if isinstance(data, dict) else {}
        return cls(
            kind=str(data.get("kind", "tap")),
            key=str(data.get("key", "") or ""),
            value=str(data.get("value", "") or ""),
            ms=int(data.get("ms", 0) or 0),
            dx=int(data.get("dx", 0) or 0),
            dy=int(data.get("dy", 0) or 0),
        )


@dataclass
class Macro:
    name: str = "Macro 1"
    mode: str = "once"
    trigger: str = "F1"
    color: str = "#22d3ee"
    actions: list[Action] = field(default_factory=list)
    # UMT-style directional recoil values for this macro.  The runtime scales
    # these small offsets by the global recoil strength, so a value of -1 with
    # strength 8 moves the view 8 pixels up per recoil tick.
    recoil_left: int = 0
    recoil_right: int = 0
    recoil_up: int = 0
    recoil_down: int = 0
    recoil_delay_ms: int = 35

    def to_dict(self) -> dict:
        return {
            "name": self.name, "mode": self.mode, "trigger": self.trigger,
            "color": self.color, "actions": [a.to_dict() for a in self.actions],
            "recoil_left": self.recoil_left,
            "recoil_right": self.recoil_right,
            "recoil_up": self.recoil_up,
            "recoil_down": self.recoil_down,
            "recoil_delay_ms": self.recoil_delay_ms,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Macro":
        data = data if isinstance(data, dict) else {}
        raw = data.get("actions", [])
        actions = [
            Action.from_dict(item) for item in raw if isinstance(item, dict)
        ] if isinstance(raw, list) else []
        def number(key: str, default: int) -> int:
            try:
                return int(data.get(key, default) or 0)
            except (TypeError, ValueError):
                return default
        return cls(
            name=str(data.get("name", "") or "Macro"),
            mode=str(data.get("mode", "once") or "once"),
            trigger=str(data.get("trigger", "") or ""),
            color=str(data.get("color", "") or "#22d3ee"),
            actions=actions,
            recoil_left=max(-50, min(50, number("recoil_left", 0))),
            recoil_right=max(-50, min(50, number("recoil_right", 0))),
            recoil_up=max(-50, min(50, number("recoil_up", 0))),
            recoil_down=max(-50, min(50, number("recoil_down", 0))),
            recoil_delay_ms=max(1, min(1000, number("recoil_delay_ms", 35))),
        )


@dataclass
class RecoilConfig:
    enabled: bool = False
    aim_key: str = "right"
    delay_ms: int = 35
    strength: int = 8
    left: bool = False
    right: bool = False
    up: bool = True
    down: bool = False
    on_key: str = "F7"
    off_key: str = "F8"
    crosshair: bool = False

    def directions(self) -> list[str]:
        return [
            name for name, enabled in (
                ("left", self.left), ("right", self.right),
                ("up", self.up), ("down", self.down),
            ) if enabled
        ]


@dataclass
class RapidFireConfig:
    enabled: bool = False
    aim_key: str = "right"
    pistol_delay_ms: int = 90
    dmr_delay_ms: int = 220
    weapon: str = "pistol"  # pistol | dmr
    pistol_support: bool = True
    dmr_support: bool = True

    def delay(self) -> int:
        return self.dmr_delay_ms if self.weapon == "dmr" else self.pistol_delay_ms


@dataclass
class AutoClickerConfig:
    enabled: bool = False
    button: str = "left"
    delay_ms: int = 120
    mode: str = "hold"  # hold | toggle


@dataclass
class MacroConfig:
    macros: list[Macro] = field(default_factory=list)
    active_name: str = ""
    enabled: bool = False
    consent: bool = False
    require_gameloop: bool = True
    aim_key: str = "right"
    show_key: str = "F9"
    hide_key: str = "F10"
    standard_delay_ms: int = 50
    use_standard_delays: bool = False
    show_key_events: bool = False
    in_game_menu: bool = True
    recoil: RecoilConfig = field(default_factory=RecoilConfig)
    rapidfire: RapidFireConfig = field(default_factory=RapidFireConfig)
    autoclicker: AutoClickerConfig = field(default_factory=AutoClickerConfig)

    def active(self) -> Macro | None:
        for macro in self.macros:
            if macro.name == self.active_name:
                return macro
        return self.macros[0] if self.macros else None

    def to_dict(self) -> dict:
        return {
            "macros": [m.to_dict() for m in self.macros],
            "active_name": self.active_name,
            "enabled": self.enabled,
            "consent": self.consent,
            "require_gameloop": self.require_gameloop,
            "aim_key": self.aim_key,
            "show_key": self.show_key,
            "hide_key": self.hide_key,
            "standard_delay_ms": self.standard_delay_ms,
            "use_standard_delays": self.use_standard_delays,
            "show_key_events": self.show_key_events,
            "in_game_menu": self.in_game_menu,
            "recoil": asdict(self.recoil),
            "rapidfire": asdict(self.rapidfire),
            "autoclicker": asdict(self.autoclicker),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MacroConfig":
        data = data if isinstance(data, dict) else {}
        raw_macros = data.get("macros", [])
        macros = [
            Macro.from_dict(item) for item in raw_macros if isinstance(item, dict)
        ] if isinstance(raw_macros, list) else []
        recoil = RecoilConfig(**{
            k: v for k, v in (data.get("recoil") or {}).items()
            if k in RecoilConfig.__dataclass_fields__
        }) if isinstance(data.get("recoil"), dict) else RecoilConfig()
        rapid = RapidFireConfig(**{
            k: v for k, v in (data.get("rapidfire") or {}).items()
            if k in RapidFireConfig.__dataclass_fields__
        }) if isinstance(data.get("rapidfire"), dict) else RapidFireConfig()
        auto = AutoClickerConfig(**{
            k: v for k, v in (data.get("autoclicker") or {}).items()
            if k in AutoClickerConfig.__dataclass_fields__
        }) if isinstance(data.get("autoclicker"), dict) else AutoClickerConfig()
        return cls(
            macros=macros,
            active_name=str(data.get("active_name", "") or ""),
            enabled=bool(data.get("enabled", False)),
            consent=bool(data.get("consent", False)),
            require_gameloop=bool(data.get("require_gameloop", True)),
            aim_key=str(data.get("aim_key", "") or "right"),
            show_key=str(data.get("show_key", "") or "F9"),
            hide_key=str(data.get("hide_key", "") or "F10"),
            standard_delay_ms=int(data.get("standard_delay_ms", 50) or 50),
            use_standard_delays=bool(data.get("use_standard_delays", False)),
            show_key_events=bool(data.get("show_key_events", False)),
            in_game_menu=bool(data.get("in_game_menu", True)),
            recoil=recoil, rapidfire=rapid, autoclicker=auto,
        )


def default_config() -> MacroConfig:
    macro = Macro(
        name="Recoil pull", mode="hold", trigger="F1",
        actions=[Action("mouse_down", "right"), Action("delay", ms=30),
                 Action("move", dy=-8), Action("delay", ms=30),
                 Action("mouse_up", "right")],
    )
    return MacroConfig(macros=[macro], active_name=macro.name)


def _config_path(path: Path | str | None) -> Path:
    return Path(path) if path is not None else data_dir() / CONFIG_FILE


def load_config(path: Path | str | None = None) -> MacroConfig:
    data = load_json(_config_path(path), {})
    if not isinstance(data, dict) or not data:
        return default_config()
    return MacroConfig.from_dict(data)


def save_config(config: MacroConfig, path: Path | str | None = None) -> None:
    if not save_json(_config_path(path), config.to_dict()):
        raise MacroError("Could not save the macro configuration file.")


def validate(config: MacroConfig) -> None:
    names: set[str] = set()
    for macro in config.macros:
        name = macro.name.strip()
        if not name:
            raise MacroError("Every macro needs a name.")
        if name.lower() in names:
            raise MacroError("Two macros cannot share the name '%s'." % name)
        names.add(name.lower())
        if macro.mode not in MODES:
            raise MacroError("Unknown play mode '%s'." % macro.mode)
        if not normalize_key(macro.trigger):
            raise MacroError("Trigger '%s' is not a supported key." % macro.trigger)
        for action in macro.actions:
            if action.kind not in ACTION_KINDS:
                raise MacroError("Unknown action '%s'." % action.kind)
            if action.kind in ("key_down", "key_up", "tap", "mouse_down",
                               "mouse_up", "click") and not normalize_key(action.key):
                raise MacroError("Action '%s' needs a valid key." % action.kind)
            if action.ms < 0:
                raise MacroError("Delays cannot be negative.")
    for key in (config.aim_key, config.show_key, config.hide_key,
                config.recoil.on_key, config.recoil.off_key,
                config.rapidfire.aim_key):
        if key and not normalize_key(key):
            raise MacroError("Key binding '%s' is not supported." % key)


def safe_ini_name(name: object) -> str:
    raw = str(name or "macros").strip() or "macros"
    cleaned = "".join(char for char in raw if char not in '\\/:*?"<>|')
    return (cleaned[:60] or "macros") + ".ini"


def export_ini(config: MacroConfig, path: Path | str) -> Path:
    target = Path(path)
    parser = configparser.ConfigParser()
    parser.optionxform = str
    parser["general"] = {
        "version": "1",
        "active": config.active_name,
        "enabled": str(config.enabled),
        "require_gameloop": str(config.require_gameloop),
        "aim_key": config.aim_key,
        "show_key": config.show_key,
        "hide_key": config.hide_key,
        "standard_delay_ms": str(config.standard_delay_ms),
        "use_standard_delays": str(config.use_standard_delays),
        "show_key_events": str(config.show_key_events),
        "in_game_menu": str(config.in_game_menu),
    }
    parser["recoil"] = {
        key: str(value) for key, value in asdict(config.recoil).items()
    }
    parser["rapidfire"] = {
        key: str(value) for key, value in asdict(config.rapidfire).items()
    }
    parser["autoclicker"] = {
        key: str(value) for key, value in asdict(config.autoclicker).items()
    }
    for index, macro in enumerate(config.macros):
        section = "macro.%d" % (index + 1)
        parser[section] = {
            "name": macro.name, "mode": macro.mode,
            "trigger": macro.trigger, "color": macro.color,
            "recoil_left": str(macro.recoil_left),
            "recoil_right": str(macro.recoil_right),
            "recoil_up": str(macro.recoil_up),
            "recoil_down": str(macro.recoil_down),
            "recoil_delay_ms": str(macro.recoil_delay_ms),
        }
        for step, action in enumerate(macro.actions, 1):
            parser[section]["action%02d" % step] = "|".join([
                action.kind, action.key, action.value.replace("\n", "\\n"),
                str(action.ms), str(action.dx), str(action.dy),
            ])
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        parser.write(handle)
    return target


def _coerce(raw: str, current):
    if isinstance(current, bool):
        return raw.strip().lower() == "true"
    if isinstance(current, str):
        return raw
    return int(raw or 0)


def import_umt_ini(path: Path | str,
                   base: MacroConfig | None = None) -> MacroConfig:
    """Import a UMT-style ``[scope]`` config with Right/Down/Left/Up/Delay.

    UMT uses signed pixel offsets (for example ``Up=-1``).  This parser keeps
    those values as per-macro recoil offsets and assigns F1..F12 triggers so
    the macros are immediately usable in the existing runtime.
    """
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        with Path(path).open("r", encoding="utf-8-sig") as handle:
            parser.read_file(handle)
    except (OSError, configparser.Error) as exc:
        raise MacroError("Could not read the UMT config: %s" % exc) from exc
    keys = ("right", "down", "left", "up", "delay")
    sections = [
        section for section in parser.sections()
        if any(key in {name.lower() for name in parser[section]} for key in keys)
    ]
    if not sections:
        raise MacroError(
            "No UMT-style sections with Right/Down/Left/Up/Delay were found."
        )
    macros: list[Macro] = []
    for index, section in enumerate(sections):
        values = {
            str(name).strip().lower(): value
            for name, value in parser[section].items()
        }
        def value(key: str, default: int = 0) -> int:
            try:
                return int(str(values.get(key.lower(), default)).strip() or default)
            except (TypeError, ValueError):
                return default
        macros.append(Macro(
            name=section.strip() or ("Macro %d" % (index + 1)),
            mode="hold",
            trigger="F%d" % ((index % 12) + 1),
            recoil_right=max(-50, min(50, value("right"))),
            recoil_down=max(-50, min(50, value("down"))),
            recoil_left=max(-50, min(50, value("left"))),
            recoil_up=max(-50, min(50, value("up"))),
            recoil_delay_ms=max(1, min(1000, value("delay", 35))),
        ))
    config = base if base is not None else MacroConfig()
    config.macros = macros
    config.active_name = macros[0].name
    return config


def export_umt_ini(config: MacroConfig, path: Path | str) -> Path:
    """Write the active macro set in UMT's simple scope/offset format."""
    target = Path(path)
    parser = configparser.ConfigParser()
    parser.optionxform = str
    for index, macro in enumerate(config.macros, 1):
        name = macro.name.strip() or ("scope%d" % index)
        if parser.has_section(name):
            name = "%s %d" % (name, index)
        parser[name] = {
            "Right": str(macro.recoil_right),
            "Down": str(macro.recoil_down),
            "Left": str(macro.recoil_left),
            "Up": str(macro.recoil_up),
            "Delay": str(macro.recoil_delay_ms),
        }
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        parser.write(handle)
    return target


def import_ini(path: Path | str) -> MacroConfig:
    parser = configparser.ConfigParser()
    parser.optionxform = str
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        parser.read_file(handle)
    general = parser["general"] if parser.has_section("general") else {}
    config = MacroConfig(
        active_name=general.get("active", ""),
        enabled=general.get("enabled", "false").lower() == "true",
        require_gameloop=general.get("require_gameloop", "true").lower() == "true",
        aim_key=general.get("aim_key", "right"),
        show_key=general.get("show_key", "F9"),
        hide_key=general.get("hide_key", "F10"),
        standard_delay_ms=int(general.get("standard_delay_ms", 50) or 50),
        use_standard_delays=general.get("use_standard_delays", "false").lower() == "true",
        show_key_events=general.get("show_key_events", "false").lower() == "true",
        in_game_menu=general.get("in_game_menu", "true").lower() == "true",
    )
    if parser.has_section("recoil"):
        for key in RecoilConfig.__dataclass_fields__:
            if key not in parser["recoil"]:
                continue
            raw = parser["recoil"][key]
            current = getattr(config.recoil, key)
            setattr(config.recoil, key, _coerce(raw, current))
    if parser.has_section("rapidfire"):
        for key in RapidFireConfig.__dataclass_fields__:
            if key not in parser["rapidfire"]:
                continue
            raw = parser["rapidfire"][key]
            current = getattr(config.rapidfire, key)
            setattr(config.rapidfire, key, _coerce(raw, current))
    if parser.has_section("autoclicker"):
        for key in AutoClickerConfig.__dataclass_fields__:
            if key not in parser["autoclicker"]:
                continue
            raw = parser["autoclicker"][key]
            current = getattr(config.autoclicker, key)
            setattr(config.autoclicker, key, _coerce(raw, current))
    for section in parser.sections():
        if not section.startswith("macro."):
            continue
        values = parser[section]
        def macro_number(key: str, default: int) -> int:
            try:
                return int(str(values.get(key, default)).strip() or default)
            except (TypeError, ValueError):
                return default
        macro = Macro(
            name=values.get("name", section), mode=values.get("mode", "once"),
            trigger=values.get("trigger", ""), color=values.get("color", "#22d3ee"),
            recoil_left=macro_number("recoil_left", 0),
            recoil_right=macro_number("recoil_right", 0),
            recoil_up=macro_number("recoil_up", 0),
            recoil_down=macro_number("recoil_down", 0),
            recoil_delay_ms=max(1, macro_number("recoil_delay_ms", 35)),
        )
        for key in sorted(k for k in values if k.startswith("action")):
            parts = (values[key] + "|||||").split("|")[:6]
            macro.actions.append(Action(
                kind=parts[0], key=parts[1], value=parts[2].replace("\\n", "\n"),
                ms=int(parts[3] or 0), dx=int(parts[4] or 0), dy=int(parts[5] or 0),
            ))
        config.macros.append(macro)
    validate(config)
    return config


# --------------------------------------------------------------------------- runtime
class MacroRuntime:
    """State-machine driven by a UI timer; never blocks the UI thread."""

    def __init__(self, config: MacroConfig, sim=None, clock=None):
        self.config = config
        self.sim = sim or input_sim
        self.clock = clock or time.monotonic
        self._prev: set[str] = set()
        self._playing = False
        self._loop = False
        self._index = 0
        self._next_at = 0.0
        self._press_start: dict[str, float] = {}
        self._held: list[tuple[str, str]] = []  # (kind, name)
        self._recoil_active = False
        self._auto_active = False
        self._last_click = 0.0
        self._last_recoil = 0.0
        self._direction_index = 0
        self.status = "Idle"
        self.current = ""

    def stop(self) -> list[str]:
        events = self._release_held()
        self._playing = False
        self._loop = False
        self.status = "Stopped"
        return events

    def _edge(self, pressed: set[str], key: object) -> bool:
        name = normalize_key(key)
        return bool(name and name in pressed and name not in self._prev)

    def _held_key(self, pressed: set[str], key: object) -> bool:
        name = normalize_key(key)
        return bool(name and name in pressed)

    def _release_held(self) -> list[str]:
        events: list[str] = []
        for kind, name in reversed(self._held):
            try:
                if kind == "key":
                    self.sim.key_up(name)
                else:
                    self.sim.mouse_button(name, False)
                events.append("Released %s" % name)
            except Exception as exc:
                events.append("Release %s failed: %s" % (name, exc))
        self._held.clear()
        return events

    def _remember(self, kind: str, name: str) -> None:
        key = (kind, name)
        if key not in self._held:
            self._held.append(key)

    def _execute(self, action: Action) -> str:
        kind = action.kind
        if kind == "key_down":
            self.sim.key_down(action.key)
            self._remember("key", normalize_key(action.key))
        elif kind == "key_up":
            self.sim.key_up(action.key)
            self._held = [h for h in self._held if not (h[0] == "key" and h[1] == normalize_key(action.key))]
        elif kind == "tap":
            self.sim.tap_key(action.key, min(action.ms, 200) if action.ms > 0 else 20)
        elif kind == "mouse_down":
            self.sim.mouse_button(action.key or "left", True)
            self._remember("mouse", (action.key or "left").lower())
        elif kind == "mouse_up":
            self.sim.mouse_button(action.key or "left", False)
            self._held = [h for h in self._held if h != ("mouse", (action.key or "left").lower())]
        elif kind == "click":
            self.sim.click(action.key or "left", min(action.ms, 200) if action.ms > 0 else 20)
        elif kind == "move":
            self.sim.move_relative(action.dx, action.dy)
        elif kind == "scroll":
            self.sim.scroll(action.ms)
        elif kind == "text":
            self.sim.type_text(action.value or action.key)
        elif kind == "launch":
            subprocess.Popen([action.value or action.key], shell=False)
        elif kind == "system":
            parts = [normalize_key(part) for part in (action.value or action.key).split("+") if part.strip()]
            for part in parts:
                self.sim.key_down(part)
            for part in reversed(parts):
                self.sim.key_up(part)
        return action.summary()

    def update(self, pressed: set[str], allowed: bool = True) -> list[str]:
        """Advance the state machine. ``pressed`` uses canonical key names."""
        now = self.clock()
        events: list[str] = []
        config = self.config

        if self._edge(pressed, config.recoil.on_key):
            self._recoil_active = True
            events.append("Recoil ON")
        if self._edge(pressed, config.recoil.off_key):
            self._recoil_active = False
            events.append("Recoil OFF")
        if self._edge(pressed, config.show_key):
            events.append("SHOW")
        if self._edge(pressed, config.hide_key):
            events.append("HIDE")

        if not config.enabled or not config.consent:
            if self._playing:
                events.extend(self.stop())
            self.status = "Disabled - arm the toggle and accept the notice"
            self._prev = set(pressed)
            return events
        if not allowed:
            if self._playing:
                events.extend(self.stop())
            self.status = "Blocked - GameLoop is not the foreground window"
            self._prev = set(pressed)
            return events

        for key in pressed:
            self._press_start.setdefault(key, now)
        for key in list(self._press_start):
            if key not in pressed:
                self._press_start.pop(key, None)

        macro = config.active()
        if macro and macro.trigger:
            trigger = normalize_key(macro.trigger)
            down = trigger in pressed
            edge = self._edge(pressed, trigger)
            if macro.mode == "once" and edge and not self._playing:
                self._start(macro, False, now, events)
            elif macro.mode == "toggle" and edge:
                if self._playing:
                    events.extend(self.stop())
                    events.append("Macro stopped")
                else:
                    self._start(macro, True, now, events)
            elif macro.mode == "hold":
                if down and not self._playing:
                    self._start(macro, True, now, events)
                elif not down and self._playing:
                    events.extend(self.stop())
            elif macro.mode == "sequence":
                if edge and not self._playing:
                    self._start(macro, False, now, events)
                if down and self._playing and now - self._press_start.get(trigger, now) >= 0.25:
                    self._loop = True
                elif not down and self._playing and self._loop:
                    events.extend(self.stop())

        if self._playing and macro and now >= self._next_at:
            if self._index >= len(macro.actions):
                if self._loop:
                    self._index = 0
                    self._next_at = now + max(0, config.standard_delay_ms if config.use_standard_delays else 0) / 1000.0
                else:
                    events.extend(self.stop())
                    self.status = "Finished one pass"
            else:
                action = macro.actions[self._index]
                try:
                    label = self._execute(action)
                    events.append("Action: %s" % label)
                    self.status = "Running %s" % macro.name
                except Exception as exc:
                    events.extend(self.stop())
                    self.status = "Failed: %s" % exc
                    events.append("Input failed: %s" % exc)
                self._index += 1
                between = config.standard_delay_ms if config.use_standard_delays else 0
                self._next_at = now + max(0, between + (action.ms if action.kind == "delay" else 0)) / 1000.0
                if self._playing and not self._loop and self._index >= len(macro.actions):
                    events.extend(self.stop())
                    self.status = "Finished one pass"

        rapid = config.rapidfire
        if rapid.enabled and rapid.weapon in ("pistol", "dmr"):
            supported = rapid.pistol_support if rapid.weapon == "pistol" else rapid.dmr_support
            if supported and self._held_key(pressed, rapid.aim_key or config.aim_key):
                if now - self._last_click >= max(10, rapid.delay()) / 1000.0:
                    try:
                        self.sim.click("left", 10)
                        self._last_click = now
                        events.append("RapidFire: %s click" % rapid.weapon)
                    except Exception as exc:
                        events.append("RapidFire failed: %s" % exc)

        auto = config.autoclicker
        auto_down = self._held_key(pressed, auto.button)
        if auto.enabled and auto.mode == "toggle" and self._edge(pressed, auto.button):
            self._auto_active = not self._auto_active
            events.append("Auto clicker %s" % ("ON" if self._auto_active else "OFF"))
        active_auto = auto.enabled and (
            self._auto_active if auto.mode == "toggle" else auto_down
        )
        if active_auto and now - self._last_click >= max(10, auto.delay_ms) / 1000.0:
            try:
                self.sim.click(auto.button or "left", 10)
                self._last_click = now
                events.append("Auto click")
            except Exception as exc:
                events.append("Auto click failed: %s" % exc)

        recoil = config.recoil
        directions = recoil.directions()
        if recoil.enabled and self._recoil_active and self._held_key(
            pressed, recoil.aim_key or config.aim_key
        ):
            strength = max(1, min(60, recoil.strength))
            umt_values = (
                macro.recoil_left, macro.recoil_right,
                macro.recoil_up, macro.recoil_down,
            ) if macro is not None else (0, 0, 0, 0)
            if any(umt_values):
                delay_ms = max(
                    10, (macro.recoil_delay_ms if macro else recoil.delay_ms)
                    or recoil.delay_ms,
                )
                # UMT stores signed offsets: Right/Down positive, Left/Up
                # negative.  A scope with Down=2 and Up=-1 therefore moves the
                # view 1 pixel down per tick at strength 1.
                dx = (macro.recoil_right + macro.recoil_left) * strength
                dy = (macro.recoil_down + macro.recoil_up) * strength
                if now - self._last_recoil >= delay_ms / 1000.0 and (dx or dy):
                    try:
                        self.sim.move_relative(dx, dy)
                        self._last_recoil = now
                        events.append("Recoil pattern %+d,%+d" % (dx, dy))
                    except Exception as exc:
                        events.append("Recoil failed: %s" % exc)
            elif directions:
                if now - self._last_recoil >= max(10, recoil.delay_ms) / 1000.0:
                    direction = directions[self._direction_index % len(directions)]
                    self._direction_index += 1
                    delta = {
                        "left": (-strength, 0), "right": (strength, 0),
                        "up": (0, -strength), "down": (0, strength),
                    }[direction]
                    try:
                        self.sim.move_relative(*delta)
                        self._last_recoil = now
                        events.append("Recoil %s %d" % (direction, strength))
                    except Exception as exc:
                        events.append("Recoil failed: %s" % exc)

        if not self._playing and self.status.startswith("Running"):
            self.status = "Idle"
        self.current = macro.name if macro and self._playing else (macro.name if macro else "")
        self._prev = set(pressed)
        return events

    def _start(self, macro: Macro, loop: bool, now: float, events: list[str]) -> None:
        self._playing = True
        self._loop = loop
        self._index = 0
        self._next_at = now
        self.current = macro.name
        self.status = "Running %s" % macro.name
        events.append("Started %s (%s)" % (macro.name, macro.mode))
