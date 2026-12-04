"""Reversible display tuning and a simple screen tint/visual filter.

Windows exposes per-channel gamma ramps through ``GetDeviceGammaRamp`` and
``SetDeviceGammaRamp``.  That is what the color controls really change.  A
translucent click-through Qt window provides the optional visual-enhancement
tint.  Windows has no public API for NVIDIA Digital Vibrance or a generic
game-filter pipeline, so the vibrance control is explicitly a gamma
approximation and the tint cannot be injected into an exclusive-fullscreen
game.  The original gamma ramp is restored on exit.
"""
from __future__ import annotations

import ctypes
import math
import os
from ctypes import wintypes
from dataclasses import dataclass, field

from ..core.utils import data_dir, load_json, save_json

CONFIG_FILE = "visual_tuning.json"
CHANNELS = ("All", "Red", "Green", "Blue")

PRESETS = {
    "Bright": {
        "tint": "#FFF2DE", "opacity": 8, "brightness": 3.0,
        "contrast": 0.0, "gamma": 8.0, "saturation": 4.0,
    },
    "Gentle": {
        "tint": "#FFE8D6", "opacity": 4, "brightness": 1.5,
        "contrast": -1.0, "gamma": 3.0, "saturation": 2.0,
    },
    "High Brightness": {
        "tint": "#FFFFFF", "opacity": 16, "brightness": 6.0,
        "contrast": 2.0, "gamma": 12.0, "saturation": 5.0,
    },
    "BenQ": {
        "tint": "#E8F4FF", "opacity": 6, "brightness": 2.5,
        "contrast": 1.0, "gamma": 5.0, "saturation": 3.0,
    },
    "Movie": {
        "tint": "#FFD7A8", "opacity": 8, "brightness": 1.0,
        "contrast": 1.5, "gamma": 3.0, "saturation": 6.0,
    },
    "Snow Prevention": {
        "tint": "#FFE0B8", "opacity": 10, "brightness": -1.0,
        "contrast": 0.0, "gamma": 4.0, "saturation": 2.0,
    },
    "Daytime": {
        "tint": "#FFF3D6", "opacity": 12, "brightness": 5.0,
        "contrast": 1.0, "gamma": 10.0, "saturation": 5.0,
    },
    "APEX": {
        "tint": "#E6F3FF", "opacity": 6, "brightness": 2.0,
        "contrast": 2.0, "gamma": 6.0, "saturation": 7.0,
    },
    "COD 16": {
        "tint": "#FFE3C0", "opacity": 7, "brightness": 2.0,
        "contrast": 2.5, "gamma": 5.0, "saturation": 8.0,
    },
    "Genshin": {
        "tint": "#FFEAF2", "opacity": 5, "brightness": 1.5,
        "contrast": 1.0, "gamma": 4.0, "saturation": 6.0,
    },
}


def _clamp(value, low, high):
    return max(low, min(high, value))


def _number(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_color(value: str) -> tuple[int, int, int]:
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    if len(text) != 6:
        return 255, 242, 222
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return 255, 242, 222


def color_text(rgb: tuple[int, int, int]) -> str:
    return "#%02X%02X%02X" % tuple(_clamp(int(value), 0, 255) for value in rgb)


@dataclass
class VisualConfig:
    filter_enabled: bool = False
    preset: str = "Bright"
    filter_intensity: int = 100
    tint_color: str = "#FFF2DE"
    tint_opacity: int = 8
    dark_balance: bool = False
    dark_balance_strength: int = 50
    digital_vibrance: bool = False
    digital_vibrance_strength: int = 50
    channel: str = "All"
    brightness: int = 50
    contrast: int = 50
    gamma: int = 50
    hue: int = 0

    def to_dict(self) -> dict:
        return {
            "filter_enabled": bool(self.filter_enabled),
            "preset": self.preset if self.preset in PRESETS else "Bright",
            "filter_intensity": _clamp(int(self.filter_intensity), 0, 100),
            "tint_color": color_text(parse_color(self.tint_color)),
            "tint_opacity": _clamp(int(self.tint_opacity), 0, 40),
            "dark_balance": bool(self.dark_balance),
            "dark_balance_strength": _clamp(
                int(self.dark_balance_strength), 0, 100
            ),
            "digital_vibrance": bool(self.digital_vibrance),
            "digital_vibrance_strength": _clamp(
                int(self.digital_vibrance_strength), 0, 100
            ),
            "channel": self.channel if self.channel in CHANNELS else "All",
            "brightness": _clamp(int(self.brightness), 0, 100),
            "contrast": _clamp(int(self.contrast), 0, 100),
            "gamma": _clamp(int(self.gamma), 0, 100),
            "hue": _clamp(int(self.hue), -180, 180),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VisualConfig":
        data = data if isinstance(data, dict) else {}
        preset = str(data.get("preset", "Bright") or "Bright")
        if preset not in PRESETS:
            preset = "Bright"
        channel = str(data.get("channel", "All") or "All")
        if channel not in CHANNELS:
            channel = "All"
        return cls(
            filter_enabled=bool(data.get("filter_enabled", False)),
            preset=preset,
            filter_intensity=_clamp(
                int(_number(data.get("filter_intensity", 100), 100)), 0, 100
            ),
            tint_color=color_text(parse_color(data.get("tint_color", "#FFF2DE"))),
            tint_opacity=_clamp(
                int(_number(data.get("tint_opacity", 8), 8)), 0, 40
            ),
            dark_balance=bool(data.get("dark_balance", False)),
            dark_balance_strength=_clamp(
                int(_number(data.get("dark_balance_strength", 50), 50)), 0, 100
            ),
            digital_vibrance=bool(data.get("digital_vibrance", False)),
            digital_vibrance_strength=_clamp(
                int(_number(data.get("digital_vibrance_strength", 50), 50)),
                0, 100,
            ),
            channel=channel,
            brightness=_clamp(
                int(_number(data.get("brightness", 50), 50)), 0, 100
            ),
            contrast=_clamp(
                int(_number(data.get("contrast", 50), 50)), 0, 100
            ),
            gamma=_clamp(int(_number(data.get("gamma", 50), 50)), 0, 100),
            hue=_clamp(int(_number(data.get("hue", 0), 0)), -180, 180),
        )


def load_config() -> VisualConfig:
    return VisualConfig.from_dict(load_json(data_dir() / CONFIG_FILE, {}))


def save_config(config: VisualConfig) -> bool:
    return save_json(data_dir() / CONFIG_FILE, config.to_dict())


def preset_values(name: str) -> dict:
    return dict(PRESETS.get(name, PRESETS["Bright"]))


def preset_tint(config: VisualConfig) -> tuple[int, int, int, int]:
    """Return tint RGBA after preset strength is applied."""
    preset = preset_values(config.preset)
    red, green, blue = parse_color(config.tint_color or preset.get("tint"))
    intensity = _clamp(config.filter_intensity, 0, 100) / 100.0
    alpha = _clamp(int(config.tint_opacity), 0, 40)
    alpha = int(round(alpha * intensity))
    return red, green, blue, _clamp(alpha, 0, 60)


def hue_gains(hue: int) -> tuple[float, float, float]:
    """Small channel-gain approximation used for the hue control."""
    angle = math.radians(_clamp(int(hue), -180, 180))
    gains = []
    for phase in (0.0, -2.0 * math.pi / 3.0, 2.0 * math.pi / 3.0):
        raw = math.cos(angle + phase)
        base = math.cos(phase)
        gains.append(_clamp(1.0 + 0.35 * (raw - base), 0.50, 1.50))
    return tuple(gains)


def _curve(value: float, brightness: float, contrast: float, gamma: float,
           vibrance: float, dark: float) -> float:
    value = _clamp(value, 0.0, 1.0)
    value = (value - 0.5) * contrast + 0.5 + brightness
    value = _clamp(value, 0.0, 1.0)
    value = value ** (1.0 / max(0.10, gamma))
    if vibrance > 0:
        value = 0.5 + (value - 0.5) * (1.0 + 0.60 * vibrance / 100.0)
    if dark > 0:
        value += (dark / 100.0) * 0.18 * (1.0 - value) ** 2
    return _clamp(value, 0.0, 1.0)


def build_gamma_ramp(config: VisualConfig) -> list[list[int]]:
    """Build three 256-entry 16-bit gamma tables without touching hardware."""
    preset = preset_values(config.preset)
    intensity = _clamp(config.filter_intensity, 0, 100) / 100.0
    if config.filter_enabled:
        preset_brightness = preset.get("brightness", 0.0) * intensity / 100.0
        preset_contrast = 1.0 + preset.get("contrast", 0.0) * intensity / 100.0
        preset_gamma = 1.0 + preset.get("gamma", 0.0) * intensity / 100.0
    else:
        preset_brightness = 0.0
        preset_contrast = 1.0
        preset_gamma = 1.0
    base_contrast = 0.50 + config.contrast / 100.0
    base_gamma = 2.0 ** (
        ((_clamp(config.gamma, 0, 100) - 50) / 50.0) * 0.70
    )
    base_brightness = ((_clamp(config.brightness, 0, 100) - 50) / 50.0) * 0.30
    vibrance = (
        config.digital_vibrance_strength if config.digital_vibrance else 0.0
    )
    dark = config.dark_balance_strength if config.dark_balance else 0.0
    gains = hue_gains(config.hue)
    names = ("Red", "Green", "Blue")
    ramp: list[list[int]] = []
    for channel_index, name in enumerate(names):
        active = config.channel == "All" or config.channel == name
        table = []
        for step in range(256):
            value = step / 255.0
            if active:
                value = _curve(
                    value,
                    base_brightness + preset_brightness,
                    base_contrast * preset_contrast,
                    base_gamma * preset_gamma,
                    vibrance,
                    dark,
                )
            elif config.filter_enabled:
                value = _curve(
                    value, preset_brightness, preset_contrast, preset_gamma,
                    0.0, 0.0,
                )
            value = _clamp(value * gains[channel_index], 0.0, 1.0)
            table.append(int(round(value * 65535)))
        ramp.append(table)
    return ramp


def neutral_ramp() -> list[list[int]]:
    table = [int(round(index / 255.0 * 65535)) for index in range(256)]
    return [list(table), list(table), list(table)]


class _GAMMA_RAMP(ctypes.Structure):
    _fields_ = [
        ("red", ctypes.c_ushort * 256),
        ("green", ctypes.c_ushort * 256),
        ("blue", ctypes.c_ushort * 256),
    ]


class GammaController:
    """Apply and restore the primary display gamma ramp."""

    def __init__(self):
        self._saved: list[list[int]] | None = None
        self.applied = False
        if os.name == "nt":
            try:
                user32 = ctypes.windll.user32
                user32.GetDC.argtypes = [wintypes.HWND]
                user32.GetDC.restype = wintypes.HDC
                user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
                user32.ReleaseDC.restype = ctypes.c_int
                gdi32 = ctypes.windll.gdi32
                gdi32.GetDeviceGammaRamp.argtypes = [
                    wintypes.HDC, ctypes.POINTER(_GAMMA_RAMP),
                ]
                gdi32.GetDeviceGammaRamp.restype = wintypes.BOOL
                gdi32.SetDeviceGammaRamp.argtypes = [
                    wintypes.HDC, ctypes.POINTER(_GAMMA_RAMP),
                ]
                gdi32.SetDeviceGammaRamp.restype = wintypes.BOOL
            except Exception:
                pass

    def _dc(self):
        if os.name != "nt":
            return None, None
        try:
            hwnd = None
            hdc = ctypes.windll.user32.GetDC(hwnd)
            return hwnd, hdc
        except Exception:
            return None, None

    def capture(self) -> bool:
        if self._saved is not None:
            return True
        hwnd, hdc = self._dc()
        if not hdc:
            return False
        try:
            ramp = _GAMMA_RAMP()
            ok = bool(
                ctypes.windll.gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(ramp))
            )
            if ok:
                self._saved = [
                    list(ramp.red), list(ramp.green), list(ramp.blue)
                ]
            return ok
        except Exception:
            return False
        finally:
            try:
                ctypes.windll.user32.ReleaseDC(hwnd, hdc)
            except Exception:
                pass

    def apply(self, config: VisualConfig) -> tuple[bool, str]:
        if os.name != "nt":
            return False, "Display gamma control is Windows-only."
        if not self.capture():
            return False, (
                "Could not read the current display gamma ramp. HDR mode, a "
                "remote-desktop session, or a driver that blocks application "
                "gamma changes can prevent this; the tint overlay still works."
            )
        hwnd, hdc = self._dc()
        if not hdc:
            return False, "Could not open the primary display device context."
        try:
            tables = build_gamma_ramp(config)
            ramp = _GAMMA_RAMP()
            for target, values in zip(
                (ramp.red, ramp.green, ramp.blue), tables
            ):
                for index, value in enumerate(values):
                    target[index] = value
            ok = bool(
                ctypes.windll.gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
            )
            if ok:
                self.applied = True
                return True, "Display gamma applied."
            return False, (
                "Windows rejected the gamma ramp. HDR mode, a remote-desktop "
                "session, or a driver that locks gamma can cause this; the "
                "tint overlay still works."
            )
        except Exception as exc:
            return False, "Could not apply the gamma ramp: %s" % exc
        finally:
            try:
                ctypes.windll.user32.ReleaseDC(hwnd, hdc)
            except Exception:
                pass

    def restore(self) -> tuple[bool, str]:
        if self._saved is None:
            self.applied = False
            return True, "No saved gamma ramp to restore."
        hwnd, hdc = self._dc()
        if not hdc:
            return False, "Could not open the primary display device context."
        try:
            ramp = _GAMMA_RAMP()
            for target, values in zip(
                (ramp.red, ramp.green, ramp.blue), self._saved
            ):
                for index, value in enumerate(values):
                    target[index] = int(_clamp(value, 0, 65535))
            ok = bool(
                ctypes.windll.gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
            )
            if ok:
                self._saved = None
                self.applied = False
                return True, "Original display gamma restored."
            return False, "Windows rejected the original gamma ramp."
        except Exception as exc:
            return False, "Could not restore the gamma ramp: %s" % exc
        finally:
            try:
                ctypes.windll.user32.ReleaseDC(hwnd, hdc)
            except Exception:
                pass
