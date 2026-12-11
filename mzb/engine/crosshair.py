"""Crosshair overlay settings.

The crosshair is a small click-through, always-on-top window drawn by the app.
It does not read or change the game; it simply paints over the screen.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..core.utils import data_dir, load_json, save_json

CONFIG_FILE = "crosshair.json"

SHAPES = {
    "cross": "Classic cross",
    "cross_dot": "Cross + dot",
    "dot": "Dot",
    "circle": "Circle",
    "circle_dot": "Circle + dot",
    "circle_cross": "Circle + cross",
    "t_shape": "T shape",
    "x_cross": "X cross",
    "chevron": "Chevron",
    "square": "Square",
    "square_dot": "Square + dot",
    "triangle": "Triangle",
    "diamond": "Diamond",
    "sniper": "Sniper scope",
    "brackets": "Brackets",
    "plus_ring": "Ring + ticks",
}

COLORS = {
    "Neon green": "#00FF4C",
    "Cyan": "#00F0FF",
    "Red": "#FF2D2D",
    "Yellow": "#FFF200",
    "Amber": "#FFC61A",
    "Magenta": "#FF2BD6",
    "White": "#FFFFFF",
    "Orange": "#FF8A00",
    "Purple": "#A855F7",
    "Pink": "#FF6FAE",
    "Lime": "#B6FF00",
    "Blue": "#3B82F6",
}

# Ready-made designs shown in the gallery.
PRESETS = {
    "Classic green": dict(shape="cross", color="#00FF4C", size=10, thickness=2, gap=4, dot=False),
    "Red dot": dict(shape="dot", color="#FF2D2D", size=4, thickness=2, gap=0, dot=True, dot_size=4),
    "Cyan cross dot": dict(shape="cross_dot", color="#00F0FF", size=8, thickness=2, gap=3, dot=True, dot_size=2),
    "Amber ring": dict(shape="circle_dot", color="#FFC61A", size=12, thickness=2, gap=0, dot=True, dot_size=2),
    "White T": dict(shape="t_shape", color="#FFFFFF", size=9, thickness=2, gap=3, dot=False),
    "Magenta X": dict(shape="x_cross", color="#FF2BD6", size=8, thickness=2, gap=3, dot=False),
    "Yellow chevron": dict(shape="chevron", color="#FFF200", size=9, thickness=2, gap=0, dot=False),
    "Sniper": dict(shape="sniper", color="#FF2D2D", size=40, thickness=1, gap=10, dot=True, dot_size=2),
    "Tiny pixel": dict(shape="dot", color="#00FF4C", size=2, thickness=1, gap=0, dot=True, dot_size=2),
    "Square box": dict(shape="square_dot", color="#00F0FF", size=10, thickness=2, gap=0, dot=True, dot_size=2),
    "Brackets": dict(shape="brackets", color="#FFFFFF", size=14, thickness=2, gap=6, dot=True, dot_size=2),
    "Ring + ticks": dict(shape="plus_ring", color="#B6FF00", size=16, thickness=2, gap=4, dot=True, dot_size=2),
}


def _clamp(value, low, high, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _color(value: object, default: str) -> str:
    text = str(value or "").strip()
    if len(text) == 7 and text.startswith("#"):
        try:
            int(text[1:], 16)
            return text.upper()
        except ValueError:
            pass
    return default


@dataclass
class CrosshairConfig:
    enabled: bool = False
    shape: str = "cross_dot"
    color: str = "#00FF4C"
    size: int = 10
    thickness: int = 2
    gap: int = 4
    dot: bool = True
    dot_size: int = 2
    outline: bool = True
    outline_width: int = 1
    outline_color: str = "#000000"
    opacity: int = 100
    monitor: str = ""
    offset_x: int = 0
    offset_y: int = 0
    follow_gameloop: bool = True
    only_gameloop: bool = False
    hide_from_capture: bool = False
    hotkey: str = "Ctrl+F8"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CrosshairConfig":
        data = data if isinstance(data, dict) else {}
        shape = str(data.get("shape", "cross_dot") or "cross_dot")
        return cls(
            enabled=bool(data.get("enabled", False)),
            shape=shape if shape in SHAPES else "cross_dot",
            color=_color(data.get("color"), "#00FF4C"),
            size=_clamp(data.get("size"), 1, 120, 10),
            thickness=_clamp(data.get("thickness"), 1, 12, 2),
            gap=_clamp(data.get("gap"), 0, 60, 4),
            dot=bool(data.get("dot", True)),
            dot_size=_clamp(data.get("dot_size"), 1, 16, 2),
            outline=bool(data.get("outline", True)),
            outline_width=_clamp(data.get("outline_width"), 1, 4, 1),
            outline_color=_color(data.get("outline_color"), "#000000"),
            opacity=_clamp(data.get("opacity"), 10, 100, 100),
            monitor=str(data.get("monitor", "") or ""),
            offset_x=_clamp(data.get("offset_x"), -2000, 2000, 0),
            offset_y=_clamp(data.get("offset_y"), -2000, 2000, 0),
            follow_gameloop=bool(data.get("follow_gameloop", True)),
            only_gameloop=bool(data.get("only_gameloop", False)),
            hide_from_capture=bool(data.get("hide_from_capture", False)),
            hotkey=str(data.get("hotkey", "Ctrl+F8") or ""),
        )

    def apply_preset(self, name: str) -> None:
        preset = PRESETS.get(name)
        if not preset:
            return
        merged = self.to_dict()
        merged.update(preset)
        updated = CrosshairConfig.from_dict(merged)
        for key, value in updated.to_dict().items():
            setattr(self, key, value)

    def extent(self) -> int:
        """Half-width in pixels the drawing needs, outline included."""
        reach = self.size + self.gap
        if self.shape == "sniper":
            reach = self.size + self.gap
        if self.shape in ("circle_cross", "plus_ring"):
            reach = self.size + self.gap + self.thickness
        return reach + self.thickness + self.outline_width * 2 + self.dot_size + 4


def load_config() -> CrosshairConfig:
    return CrosshairConfig.from_dict(load_json(data_dir() / CONFIG_FILE, {}))


def save_config(config: CrosshairConfig) -> bool:
    return save_json(data_dir() / CONFIG_FILE, config.to_dict())
