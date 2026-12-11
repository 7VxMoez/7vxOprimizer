"""Real, reversible GameLoop Settings backed by Windows registry values.

The GameLoop UI stores its Basic / Engine / Phone / Game tabs in
``HKCU\\Software\\Tencent\\MobileGamePC``.  This module mirrors those controls
using the exact value names the installed client reads, verifies every write by
reading it back, and keeps a small stack of exact previous values so the last
apply can be restored.

Nothing here touches anti-cheat components, injects into the game, or invents a
value.  Controls whose GameLoop meaning is only a best-effort mapping are
labelled in the page and documented in ``README.md``.
"""
from __future__ import annotations

import datetime as _dt
import os
import time
import uuid
import winreg
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..core import registry
from ..core.registry import RegistryChange, RegistryError, Snapshot
from ..core.utils import data_dir, load_json, save_json

ROOT = r"Software\Tencent\MobileGamePC"
AUTO_START_HIVE = "HKLM"
AUTO_START_PATH = r"SOFTWARE\WOW6432Node\Tencent\MobileGamePC\AppMarket"
BACKUP_FILE = "gameloop_settings_backups.json"
MAX_BACKUPS = 25

GAME_PACKAGE = "com.tencent.ig"
GAME_CONTENT_SCALE = GAME_PACKAGE + "_ContentScale"
GAME_RENDER_QUALITY = GAME_PACKAGE + "_RenderQuality"
GAME_FPS_LEVEL = GAME_PACKAGE + "_FPSLevel"

# Value names.  Capitalisation follows the live registry so snapshots and
# comparisons stay byte-for-byte identical.
AUTO_START = "AutoStart"
HIDE_WATERMARK = "HideAdvancedWatermark"
DPI_AWARE = "dpiAware"
PREORDER_AUTO_DOWNLOAD = "PreorderGameAutoDownload"
LANGUAGE = "UserLanguage"
REGION = "Region"
FORCE_DIRECTX = "ForceDirectX"
ENABLE_GLESV3 = "EnableGLESv3"
FXAA = "FxaaQuality"
SHADER_CACHE = "ShaderCacheEnabled"
LOCAL_SHADER_CACHE = "LocalShaderCacheEnabled"
GPU_ENABLED = "GraphicsCardEnabled"
GPU_SET = "SetGraphicsCard"
RENDER_OPTIMIZE = "RenderOptimizeEnabled"
VSYNC = "VSyncEnabled"
MEMORY_MB = "VMMemorySizeInMB"
CPU_COUNT = "VMCpuCount"
VM_DPI = "VMDPI"
VM_WIDTH = "VMResWidth"
VM_HEIGHT = "VMResHeight"
MANUFACTURER = "VMDeviceManufacturer"
MODEL = "VMDeviceModel"
PHONE_DEVICE = "VMPhoneDevice"
AUDIO_CHANNEL = "audioRenderType"
AUDIO_RENDER_ENDPOINT = "AudioRenderEndpoint"
AUDIO_CAPTURE_ENDPOINT = "AudioCaptureEndpoint"

KEEP_CURRENT = "__keep__"
REMOVE_OVERRIDE = "__delete__"

RENDER_MODES = (
    ("auto", "Auto (remove explicit renderer overrides)"),
    ("opengl", "OpenGL+ (legacy override)"),
    ("directx", "DirectX+ (verified current GameLoop path)"),
)

FXAA_PRESETS = (
    (0, "Off"),
    (1, "Balanced"),
    (2, "Ultra"),
)

AUDIO_CHANNELS = (
    (0, "WaveOut"),
    (1, "DirectSound"),
)

MEMORY_PRESETS = (
    (0, "Automatic"),
    (512, "512 MB"),
    (1024, "1024 MB"),
    (1536, "1536 MB"),
    (2024, "2048 MB (GameLoop stores 2024)"),
    (4096, "4096 MB"),
    (8192, "8192 MB"),
)

CPU_PRESETS = (
    (0, "Automatic"),
    (1, "1 core"),
    (2, "2 cores"),
    (4, "4 cores"),
    (8, "8 cores"),
)

VM_DPI_PRESETS = (
    (120, "120 DPI"),
    (160, "160 DPI"),
    (240, "240 DPI"),
    (320, "320 DPI (GameLoop default)"),
    (400, "400 DPI"),
    (480, "480 DPI"),
)

RESOLUTION_PRESETS = (
    ("1024 x 576 (16:9)", 1024, 576),
    ("1280 x 720 (HD)", 1280, 720),
    ("1366 x 768 (16:9)", 1366, 768),
    ("1600 x 900 (16:9)", 1600, 900),
    ("1920 x 1080 (FHD)", 1920, 1080),
    ("2560 x 1440 (QHD)", 2560, 1440),
)

GAME_DEFINITIONS = (
    (0, "SD 720p (default, lower load)"),
    (1, "HD 1080p (GTX 660 or better)"),
    (2, "FHD 2K (GTX 1060 or better)"),
)

GAME_QUALITY_PRESETS = (
    (-1, "Automatic"),
    (0, "Smooth"),
    (1, "Balanced"),
    (2, "HD"),
)

GAME_FPS_PRESETS = (
    (0, "Default (no override)"),
    (30, "30 FPS"),
    (40, "40 FPS"),
    (60, "60 FPS"),
    (90, "90 FPS"),
    (120, "120 FPS (extra; may be clamped)"),
)

LANGUAGE_PRESETS = (
    ("en", "English"),
    ("zh_CN", "Simplified Chinese"),
    ("zh_TW", "Traditional Chinese"),
    ("id", "Indonesian"),
    ("th", "Thai"),
    ("vi", "Vietnamese"),
    ("es", "Spanish"),
    ("pt", "Portuguese"),
    ("ru", "Russian"),
    ("tr", "Turkish"),
    ("ar", "Arabic"),
    ("hi", "Hindi"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("de", "German"),
    ("fr", "French"),
)

REGION_PRESETS = (
    ("US", "US"),
    ("SA", "Saudi Arabia"),
    ("MY", "Malaysia"),
    ("FR", "France"),
    ("EG", "Egypt"),
    ("CA", "Canada"),
    ("AR", "Argentina"),
    ("BR", "Brazil"),
    ("CN", "China"),
    ("CO", "Columbia"),
    ("DE", "Germany"),
    ("GB", "UK"),
    ("HK", "Hong Kong, China"),
    ("ID", "Indonesia"),
    ("IN", "India"),
    ("JP", "Japan"),
    ("KR", "Korea"),
    ("MX", "Mexico"),
    ("PE", "Peru"),
    ("PH", "Philippines"),
    ("PK", "Pakistan"),
    ("RU", "Russia"),
    ("SG", "Singapore"),
    ("TH", "Thailand"),
    ("TR", "Turkey"),
    ("TW", "Taiwan, China"),
    ("VN", "Vietnam"),
)

CURATED_MODELS = (
    ("SAMSUNG S24 ULTRA / 22081212C (requested preset)", "SAMSUNG S24 ULTRA", "22081212C"),
    ("Samsung Galaxy S24 Ultra / SM-S928B", "samsung", "SM-S928B"),
    ("Samsung Galaxy S23 Ultra / SM-S918B", "samsung", "SM-S918B"),
    ("Samsung Galaxy S22 Ultra / SM-S908B", "samsung", "SM-S908B"),
    ("Google Pixel 8 Pro / GC3VE", "Google", "GC3VE"),
    ("Google Pixel 7 Pro / GE2AE", "Google", "GE2AE"),
    ("Google Pixel 6 / GB7N6", "Google", "GB7N6"),
    ("OnePlus 11 / CPH2449", "OnePlus", "CPH2449"),
    ("OnePlus 9 Pro / LE2123", "OnePlus", "LE2123"),
    ("Xiaomi 13 Pro / 2210132G", "Xiaomi", "2210132G"),
    ("Xiaomi 12T Pro / 22081212G", "Xiaomi", "22081212G"),
    ("ASUS ROG Phone 7 / ASUS_AI2205", "asus", "ASUS_AI2205"),
    ("Sony Xperia 1 V / XQ-DQ72", "Sony", "XQ-DQ72"),
    ("Huawei P60 Pro / MNA-LX9", "HUAWEI", "MNA-LX9"),
    ("Realme GT 3 / RMX3709", "realme", "RMX3709"),
)


class SettingsError(Exception):
    """A friendly GameLoop Settings error."""


@dataclass(frozen=True)
class ModelPreset:
    label: str
    manufacturer: str
    model: str
    source: str = "Curated"

    @property
    def key(self) -> str:
        return self.manufacturer + "\x1f" + self.model


@dataclass(frozen=True)
class AudioEndpoint:
    flow: str
    id: str
    name: str
    state: int

    @property
    def active(self) -> bool:
        return bool(self.state & 0x1)

    @property
    def short_id(self) -> str:
        text = self.id.rsplit(".", 1)[-1].strip("{}")
        return text[:8] if text else "unknown"

    @property
    def label(self) -> str:
        return "%s  [%s]" % (self.name, self.short_id)


@dataclass
class GameLoopState:
    auto_start: bool = False
    hide_watermark: bool = False
    dpi_aware: bool = True
    preorder_auto_download: bool = False
    language: str = "en"
    region: str = "US"
    render_mode: str = "auto"
    anti_aliasing: int = 0
    shader_cache: bool = True
    local_shader_cache: bool = True
    gpu_priority: bool = True
    render_optimize: bool = True
    vsync: bool = False
    memory_mb: int = 0
    cpu_count: int = 0
    vm_dpi: int = 320
    vm_width: int = 1280
    vm_height: int = 720
    audio_channel: int = 1
    audio_render_endpoint: str = ""
    audio_capture_endpoint: str = ""
    manufacturer: str = ""
    model: str = ""
    phone_device: str = ""
    game_definition: int = 0
    game_quality: int = -1
    game_fps: int = 0
    raw: dict = field(default_factory=dict)


@dataclass
class ApplyResult:
    changed: int
    snapshots: list[Snapshot]
    backup_id: str
    message: str

    def __str__(self) -> str:
        return self.message


@dataclass
class RestoreResult:
    restored: int
    created: str
    message: str

    def __str__(self) -> str:
        return self.message


# --------------------------------------------------------------------------- reading
def _read(hive: str, path: str, name: str) -> tuple[bool, object | None, int]:
    try:
        return registry.read_value(hive, path, name)
    except RegistryError as exc:
        raise SettingsError(str(exc)) from exc


def _as_int(value: object | None, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _as_bool(value: object | None, default: bool = False) -> bool:
    return bool(_as_int(value, 1 if default else 0))


def _signed_dword(value: int) -> int:
    return value - 0x100000000 if value > 0x7FFFFFFF else value


def read_settings(
    root: str = ROOT,
    auto_start_hive: str = AUTO_START_HIVE,
    auto_start_path: str = AUTO_START_PATH,
) -> GameLoopState:
    """Read the real GameLoop values. Missing values fall back to safe defaults."""
    raw: dict[str, tuple[bool, object | None, int]] = {}

    def get(key: str, hive: str, path: str, name: str):
        item = _read(hive, path, name)
        raw[key] = item
        return item

    auto_start = get("auto_start", auto_start_hive, auto_start_path, AUTO_START)
    hide = get("hide_watermark", "HKCU", root, HIDE_WATERMARK)
    dpi = get("dpi_aware", "HKCU", root, DPI_AWARE)
    preorder = get("preorder_auto_download", "HKCU", root, PREORDER_AUTO_DOWNLOAD)
    language = get("language", "HKCU", root, LANGUAGE)
    region = get("region", "HKCU", root, REGION)
    dx = get("force_directx", "HKCU", root, FORCE_DIRECTX)
    gles = get("enable_glesv3", "HKCU", root, ENABLE_GLESV3)
    fxaa = get("anti_aliasing", "HKCU", root, FXAA)
    shader = get("shader_cache", "HKCU", root, SHADER_CACHE)
    local_shader = get("local_shader_cache", "HKCU", root, LOCAL_SHADER_CACHE)
    gpu_enabled = get("gpu_enabled", "HKCU", root, GPU_ENABLED)
    gpu_set = get("gpu_set", "HKCU", root, GPU_SET)
    render_opt = get("render_optimize", "HKCU", root, RENDER_OPTIMIZE)
    vsync = get("vsync", "HKCU", root, VSYNC)
    memory = get("memory_mb", "HKCU", root, MEMORY_MB)
    cpu = get("cpu_count", "HKCU", root, CPU_COUNT)
    vm_dpi = get("vm_dpi", "HKCU", root, VM_DPI)
    width = get("vm_width", "HKCU", root, VM_WIDTH)
    height = get("vm_height", "HKCU", root, VM_HEIGHT)
    manufacturer = get("manufacturer", "HKCU", root, MANUFACTURER)
    model = get("model", "HKCU", root, MODEL)
    phone_device = get("phone_device", "HKCU", root, PHONE_DEVICE)
    audio_channel = get("audio_channel", "HKCU", root, AUDIO_CHANNEL)
    audio_render = get("audio_render_endpoint", "HKCU", root, AUDIO_RENDER_ENDPOINT)
    audio_capture = get("audio_capture_endpoint", "HKCU", root, AUDIO_CAPTURE_ENDPOINT)
    game_definition = get("game_definition", "HKCU", root, GAME_CONTENT_SCALE)
    game_quality = get("game_quality", "HKCU", root, GAME_RENDER_QUALITY)
    game_fps = get("game_fps", "HKCU", root, GAME_FPS_LEVEL)

    if dx[0] and _as_int(dx[1]) != 0:
        render_mode = "directx"
    elif dx[0] and gles[0] and _as_int(gles[1]) != 0:
        render_mode = "opengl"
    else:
        render_mode = "auto"

    quality = _signed_dword(_as_int(game_quality[1], 0xFFFFFFFF)) if game_quality[0] else -1

    return GameLoopState(
        auto_start=_as_bool(auto_start[1]) if auto_start[0] else False,
        hide_watermark=_as_bool(hide[1]) if hide[0] else False,
        dpi_aware=_as_bool(dpi[1], True) if dpi[0] else True,
        preorder_auto_download=_as_bool(preorder[1]) if preorder[0] else False,
        language=str(language[1]) if language[0] else "en",
        region=str(region[1]) if region[0] else "US",
        render_mode=render_mode,
        anti_aliasing=_as_int(fxaa[1], 0) if fxaa[0] else 0,
        shader_cache=_as_bool(shader[1], True) if shader[0] else True,
        local_shader_cache=_as_bool(local_shader[1], True) if local_shader[0] else True,
        gpu_priority=bool(
            (_as_bool(gpu_enabled[1], True) if gpu_enabled[0] else True)
            and (_as_bool(gpu_set[1], True) if gpu_set[0] else True)
        ),
        render_optimize=_as_bool(render_opt[1], True) if render_opt[0] else True,
        vsync=_as_bool(vsync[1]) if vsync[0] else False,
        memory_mb=_as_int(memory[1], 0) if memory[0] else 0,
        cpu_count=_as_int(cpu[1], 0) if cpu[0] else 0,
        vm_dpi=_as_int(vm_dpi[1], 320) if vm_dpi[0] else 320,
        vm_width=_as_int(width[1], 1280) if width[0] else 1280,
        vm_height=_as_int(height[1], 720) if height[0] else 720,
        audio_channel=_as_int(audio_channel[1], 1) if audio_channel[0] else 1,
        audio_render_endpoint=str(audio_render[1]) if audio_render[0] else "",
        audio_capture_endpoint=str(audio_capture[1]) if audio_capture[0] else "",
        manufacturer=str(manufacturer[1]) if manufacturer[0] else "",
        model=str(model[1]) if model[0] else "",
        phone_device=str(phone_device[1]) if phone_device[0] else "",
        game_definition=_as_int(game_definition[1], 0) if game_definition[0] else 0,
        game_quality=quality,
        game_fps=_as_int(game_fps[1], 0) if game_fps[0] else 0,
        raw=raw,
    )


# --------------------------------------------------------------------------- changes
def _validate(desired: dict, current: GameLoopState) -> None:
    def value(key: str):
        return desired.get(key, getattr(current, key))

    render_mode = value("render_mode")
    if render_mode not in {item[0] for item in RENDER_MODES}:
        raise SettingsError("Unknown screen rendering mode: %r" % (render_mode,))

    anti = _as_int(value("anti_aliasing"), 0)
    if anti not in {item[0] for item in FXAA_PRESETS}:
        raise SettingsError("Anti-aliasing must be Off, Balanced, or Ultra.")

    memory = _as_int(value("memory_mb"), 0)
    if memory not in {item[0] for item in MEMORY_PRESETS}:
        raise SettingsError("Memory must be one of the values GameLoop exposes.")

    cpu = _as_int(value("cpu_count"), 0)
    if cpu not in {item[0] for item in CPU_PRESETS}:
        raise SettingsError("Processor must be Automatic, 1, 2, 4, or 8 cores.")

    dpi = _as_int(value("vm_dpi"), 320)
    if dpi not in {item[0] for item in VM_DPI_PRESETS}:
        raise SettingsError("Screen DPI must be one of the values GameLoop exposes.")

    width = _as_int(value("vm_width"), 1280)
    height = _as_int(value("vm_height"), 720)
    if not (320 <= width <= 7680 and 240 <= height <= 4320):
        raise SettingsError("The GameLoop resolution is outside the supported range.")

    channel = _as_int(value("audio_channel"), 1)
    if channel not in {item[0] for item in AUDIO_CHANNELS}:
        raise SettingsError("Audio channel must be WaveOut or DirectSound.")

    definition = _as_int(value("game_definition"), 0)
    if definition not in {item[0] for item in GAME_DEFINITIONS}:
        raise SettingsError("Game definition must be SD 720p, HD 1080p, or FHD 2K.")

    quality = _as_int(value("game_quality"), -1)
    if quality not in {item[0] for item in GAME_QUALITY_PRESETS}:
        raise SettingsError("Graphics quality must be Automatic, Smooth, Balanced, or HD.")

    fps = _as_int(value("game_fps"), 0)
    if fps != 0 and not (1 <= fps <= 240):
        raise SettingsError("FPS must be Default or a value from 1 to 240.")

    language = str(value("language") or "").strip()
    if not language or len(language) > 32:
        raise SettingsError("Enter a valid GameLoop language code.")
    region = str(value("region") or "").strip()
    if not region or len(region) > 16:
        raise SettingsError("Enter a valid GameLoop country/region code.")

    manufacturer = str(value("manufacturer") or "").strip()
    model = str(value("model") or "").strip()
    if manufacturer != current.manufacturer or model != current.model:
        if not manufacturer or not model:
            raise SettingsError(
                "The custom device brand and model must both be filled in."
            )
        if len(manufacturer) > 120 or len(model) > 120:
            raise SettingsError("The custom device brand or model is too long.")


def build_changes(
    desired: dict,
    current: GameLoopState | None = None,
    root: str = ROOT,
    auto_start_hive: str = AUTO_START_HIVE,
    auto_start_path: str = AUTO_START_PATH,
) -> list[RegistryChange]:
    """Return only the real registry changes needed for ``desired``."""
    if current is None:
        current = read_settings(
            root=root,
            auto_start_hive=auto_start_hive,
            auto_start_path=auto_start_path,
        )
    _validate(desired, current)
    changes: list[RegistryChange] = []

    def value(key: str):
        return desired.get(key, getattr(current, key))

    def add_bool(key: str, hive: str, path: str, name: str) -> None:
        wanted = bool(value(key))
        if wanted == bool(getattr(current, key)):
            return
        changes.append(RegistryChange(
            hive=hive, path=path, name=name, value=1 if wanted else 0,
            kind=winreg.REG_DWORD,
        ))

    def add_int(key: str, hive: str, path: str, name: str) -> None:
        wanted = _as_int(value(key), _as_int(getattr(current, key), 0))
        if wanted == _as_int(getattr(current, key), 0):
            return
        changes.append(RegistryChange(
            hive=hive, path=path, name=name, value=wanted,
            kind=winreg.REG_DWORD,
        ))

    def add_str(key: str, hive: str, path: str, name: str) -> None:
        wanted = str(value(key) or "").strip()
        if wanted == str(getattr(current, key) or ""):
            return
        changes.append(RegistryChange(
            hive=hive, path=path, name=name, value=wanted,
            kind=winreg.REG_SZ,
        ))

    add_bool("auto_start", auto_start_hive, auto_start_path, AUTO_START)
    add_bool("hide_watermark", "HKCU", root, HIDE_WATERMARK)
    add_bool("dpi_aware", "HKCU", root, DPI_AWARE)
    add_bool("preorder_auto_download", "HKCU", root, PREORDER_AUTO_DOWNLOAD)

    language = str(value("language") or "").strip()
    if language != current.language:
        changes.append(RegistryChange(
            "HKCU", root, LANGUAGE, language, winreg.REG_SZ,
        ))
    region = str(value("region") or "").strip()
    if region != current.region:
        changes.append(RegistryChange(
            "HKCU", root, REGION, region, winreg.REG_SZ,
        ))

    render_mode = str(value("render_mode"))
    dx_present = bool(current.raw.get("force_directx", (False, None, 0))[0])
    gles_present = bool(current.raw.get("enable_glesv3", (False, None, 0))[0])
    if render_mode == "directx":
        if not (current.raw.get("force_directx", (False, None, 0))[1] == 1):
            changes.append(RegistryChange(
                "HKCU", root, FORCE_DIRECTX, 1, winreg.REG_DWORD,
            ))
        if not (current.raw.get("enable_glesv3", (False, None, 0))[1] == 1):
            changes.append(RegistryChange(
                "HKCU", root, ENABLE_GLESV3, 1, winreg.REG_DWORD,
            ))
    elif render_mode == "opengl":
        if not (current.raw.get("force_directx", (False, None, 0))[1] == 0):
            changes.append(RegistryChange(
                "HKCU", root, FORCE_DIRECTX, 0, winreg.REG_DWORD,
            ))
        if not (current.raw.get("enable_glesv3", (False, None, 0))[1] == 1):
            changes.append(RegistryChange(
                "HKCU", root, ENABLE_GLESV3, 1, winreg.REG_DWORD,
            ))
    else:  # auto: remove the explicit override so GameLoop chooses
        if dx_present:
            changes.append(RegistryChange(
                "HKCU", root, FORCE_DIRECTX, delete=True,
            ))
        if gles_present:
            changes.append(RegistryChange(
                "HKCU", root, ENABLE_GLESV3, delete=True,
            ))

    add_int("anti_aliasing", "HKCU", root, FXAA)
    add_bool("shader_cache", "HKCU", root, SHADER_CACHE)
    add_bool("local_shader_cache", "HKCU", root, LOCAL_SHADER_CACHE)

    # GameLoop stores the single "prioritize dedicated GPU" switch in two
    # values.  Normalise both whenever either one disagrees with the UI, while
    # leaving a completely absent pair alone for an untouched page.
    gpu_wanted = 1 if bool(value("gpu_priority")) else 0
    for raw_key, name in (("gpu_enabled", GPU_ENABLED), ("gpu_set", GPU_SET)):
        existed, raw_value, _raw_kind = current.raw.get(
            raw_key, (False, None, 0)
        )
        if existed:
            current_int = _as_int(raw_value, 0)
        else:
            current_int = 1 if current.gpu_priority else 0
        if current_int != gpu_wanted:
            changes.append(RegistryChange(
                "HKCU", root, name, gpu_wanted, winreg.REG_DWORD,
            ))

    add_bool("render_optimize", "HKCU", root, RENDER_OPTIMIZE)
    add_bool("vsync", "HKCU", root, VSYNC)
    add_int("memory_mb", "HKCU", root, MEMORY_MB)
    add_int("cpu_count", "HKCU", root, CPU_COUNT)
    add_int("vm_dpi", "HKCU", root, VM_DPI)
    add_int("vm_width", "HKCU", root, VM_WIDTH)
    add_int("vm_height", "HKCU", root, VM_HEIGHT)

    audio_channel = _as_int(value("audio_channel"), current.audio_channel)
    if audio_channel != current.audio_channel:
        changes.append(RegistryChange(
            "HKCU", root, AUDIO_CHANNEL, audio_channel, winreg.REG_DWORD,
        ))
    for key, name, current_value in (
        ("audio_render_endpoint", AUDIO_RENDER_ENDPOINT, current.audio_render_endpoint),
        ("audio_capture_endpoint", AUDIO_CAPTURE_ENDPOINT, current.audio_capture_endpoint),
    ):
        selected = value(key)
        if selected is None or selected == KEEP_CURRENT:
            continue
        if selected == REMOVE_OVERRIDE:
            if current_value:
                changes.append(RegistryChange(
                    "HKCU", root, name, delete=True,
                ))
            continue
        selected = str(selected).strip()
        if selected and selected != current_value:
            changes.append(RegistryChange(
                "HKCU", root, name, selected, winreg.REG_SZ,
            ))

    add_str("manufacturer", "HKCU", root, MANUFACTURER)
    add_str("model", "HKCU", root, MODEL)
    add_int("game_definition", "HKCU", root, GAME_CONTENT_SCALE)
    quality = _as_int(value("game_quality"), current.game_quality)
    if quality != current.game_quality:
        stored = 0xFFFFFFFF if quality == -1 else quality
        changes.append(RegistryChange(
            "HKCU", root, GAME_RENDER_QUALITY, stored, winreg.REG_DWORD,
        ))
    add_int("game_fps", "HKCU", root, GAME_FPS_LEVEL)
    return changes


# --------------------------------------------------------------------------- apply / restore
def _backup_path(path: Path | str | None = None) -> Path:
    return Path(path) if path is not None else data_dir() / BACKUP_FILE


def load_backup_stack(path: Path | str | None = None) -> list[dict]:
    data = load_json(_backup_path(path), {})
    if not isinstance(data, dict):
        return []
    stack = data.get("stack", [])
    return [item for item in stack if isinstance(item, dict)] if isinstance(stack, list) else []


def _save_backup_stack(stack: list[dict], path: Path | str | None = None) -> None:
    if not save_json(_backup_path(path), {"stack": stack[-MAX_BACKUPS:]}):
        raise SettingsError("Could not save the GameLoop Settings backup file.")


def last_backup(path: Path | str | None = None) -> dict | None:
    stack = load_backup_stack(path)
    return stack[-1] if stack else None


def _push_backup(
    snapshots: Iterable[Snapshot],
    changes: Iterable[RegistryChange],
    path: Path | str | None = None,
) -> dict:
    snap_list = list(snapshots)
    change_list = list(changes)
    entry = {
        "id": time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
        "created": _dt.datetime.now().isoformat(timespec="seconds"),
        "label": "GameLoop Settings",
        "count": len(snap_list),
        "changes": [change.describe() for change in change_list],
        "snapshots": [snap.to_dict() for snap in snap_list],
    }
    stack = load_backup_stack(path)
    stack.append(entry)
    _save_backup_stack(stack, path)
    return entry


def _discard_backup(entry_id: str, path: Path | str | None = None) -> None:
    """Remove a pre-apply snapshot after a clean cancel or successful rollback."""
    try:
        stack = load_backup_stack(path)
        kept = [item for item in stack if item.get("id") != entry_id]
        if len(kept) != len(stack):
            _save_backup_stack(kept, path)
    except Exception:
        # A leftover snapshot is harmless: restoring it reapplies the values
        # that are already current.  Do not hide the original error.
        pass


def _safe_restore(snapshots: list[Snapshot], progress=None) -> bool:
    try:
        registry.restore_snapshots(snapshots, progress=progress)
        return True
    except Exception as exc:
        if progress:
            progress("Automatic rollback failed: %s" % exc)
        return False


def apply_settings(
    desired: dict,
    current: GameLoopState | None = None,
    progress=None,
    backup_file: Path | str | None = None,
    root: str = ROOT,
    auto_start_hive: str = AUTO_START_HIVE,
    auto_start_path: str = AUTO_START_PATH,
) -> ApplyResult:
    """Apply, verify, and snapshot real GameLoop registry values."""
    if current is None:
        current = read_settings(
            root=root,
            auto_start_hive=auto_start_hive,
            auto_start_path=auto_start_path,
        )
    changes = build_changes(
        desired, current, root=root,
        auto_start_hive=auto_start_hive,
        auto_start_path=auto_start_path,
    )
    if not changes:
        return ApplyResult(0, [], "", "No changes. GameLoop already has these values.")

    snapshots = [registry.snapshot(change) for change in changes]
    # Save the snapshot *before* writing.  If the process is interrupted during
    # the apply, or a later rollback fails, “Restore last applied” still has the
    # exact previous values.
    try:
        entry = _push_backup(snapshots, changes, backup_file)
    except Exception as exc:
        raise SettingsError(
            "Could not save the GameLoop Settings snapshot before applying. "
            "No values were written.\n\n%s" % exc
        ) from exc
    if progress:
        progress("Snapshot saved for %d registry value%s."
                 % (len(changes), "" if len(changes) == 1 else "s"))
    try:
        registry.apply_changes(changes, progress=progress)
    except Exception as exc:
        cancelled = "cancel" in str(exc).lower() or "1223" in str(exc)
        if cancelled:
            _discard_backup(entry["id"], backup_file)
            raise
        if progress:
            progress("Apply failed; restoring the exact previous values...")
        if _safe_restore(snapshots, progress=progress):
            _discard_backup(entry["id"], backup_file)
            raise
        raise SettingsError(
            "%s\n\nAutomatic rollback also failed. The pre-apply snapshot was "
            "kept; use “Restore last applied” to try again." % exc
        ) from exc

    message = (
        "Applied and verified %d GameLoop registry value%s. Restart GameLoop "
        "to apply engine, resolution, audio, and device changes."
        % (len(changes), "" if len(changes) == 1 else "s")
    )
    return ApplyResult(len(changes), snapshots, entry["id"], message)


def restore_last(
    progress=None,
    backup_file: Path | str | None = None,
) -> RestoreResult:
    """Restore the exact values from the most recent apply."""
    stack = load_backup_stack(backup_file)
    if not stack:
        raise SettingsError("No GameLoop Settings backup is available yet.")
    entry = stack[-1]
    raw_snaps = entry.get("snapshots", [])
    if not isinstance(raw_snaps, list) or not raw_snaps:
        raise SettingsError("The last GameLoop Settings backup is empty.")
    snapshots = [Snapshot.from_dict(item) for item in raw_snaps if isinstance(item, dict)]
    if not snapshots:
        raise SettingsError("The last GameLoop Settings backup is not readable.")
    if progress:
        progress("Restoring %d previous GameLoop value%s..."
                 % (len(snapshots), "" if len(snapshots) == 1 else "s"))
    registry.restore_snapshots(snapshots, progress=progress)
    stack.pop()
    _save_backup_stack(stack, backup_file)
    message = (
        "Restored %d previous GameLoop registry value%s. Restart GameLoop to "
        "apply the restored values."
        % (len(snapshots), "" if len(snapshots) == 1 else "s")
    )
    return RestoreResult(len(snapshots), str(entry.get("created", "")), message)


# --------------------------------------------------------------------------- device models
def _emoji_safe(value: object) -> str:
    return str(value or "").strip()


def _installed_model_files() -> list[Path]:
    candidates: list[Path] = []
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    for base in (program_files, program_files_x86):
        if base:
            candidates.append(Path(base) / "TxGameAssistant" / "ui" / "phone_device.json")
            candidates.append(
                Path(base) / "TxGameAssistant" / "ui" / "phone_device_oversea.json"
            )
    seen: set[str] = set()
    out: list[Path] = []
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            out.append(candidate)
    return out


def model_presets() -> list[ModelPreset]:
    """Curated real models plus GameLoop's installed device profiles."""
    presets: list[ModelPreset] = [
        ModelPreset(label, manufacturer, model, "Curated")
        for label, manufacturer, model in CURATED_MODELS
    ]
    seen = {
        (preset.manufacturer.casefold(), preset.model.casefold())
        for preset in presets
    }
    for path in _installed_model_files():
        data = load_json(path, {})
        if not isinstance(data, dict):
            continue
        for name, spec in data.items():
            if not isinstance(spec, dict):
                continue
            manufacturer = _emoji_safe(
                spec.get("ro.product.manufacturer")
                or spec.get("ro.product.brand")
            )
            model = _emoji_safe(spec.get("ro.product.model"))
            if not manufacturer or not model:
                continue
            key = (manufacturer.casefold(), model.casefold())
            if key in seen:
                continue
            seen.add(key)
            presets.append(ModelPreset(
                "%s / %s" % (name, model), manufacturer, model,
                "GameLoop built-in",
            ))
    return presets


# --------------------------------------------------------------------------- audio devices
def _endpoint_flow(flow: str) -> tuple[str, str, str]:
    text = flow.strip().lower()
    if text in {"capture", "record", "recording", "microphone"}:
        return "Capture", "capture", "{0.0.1.00000000}."
    return "Render", "render", "{0.0.0.00000000}."


def enumerate_audio_endpoints(
    flow: str = "render",
    active_only: bool = True,
) -> list[AudioEndpoint]:
    """Enumerate real Windows MMDevice endpoints from the registry."""
    registry_flow, flow_id, prefix = _endpoint_flow(flow)
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio" + "\\" + registry_flow
    friendly = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
    out: list[AudioEndpoint] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            index = 0
            while True:
                try:
                    guid = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root, guid) as endpoint_key:
                        state = int(winreg.QueryValueEx(endpoint_key, "DeviceState")[0])
                    name = "Unknown device"
                    try:
                        with winreg.OpenKey(root, guid + r"\Properties") as props:
                            raw_name = winreg.QueryValueEx(props, friendly)[0]
                            if raw_name:
                                name = str(raw_name).strip()
                    except OSError:
                        pass
                except (OSError, ValueError):
                    continue
                endpoint = AudioEndpoint(
                    flow=flow_id,
                    id=prefix + guid,
                    name=name,
                    state=state,
                )
                if active_only and not endpoint.active:
                    continue
                out.append(endpoint)
    except OSError:
        return []
    out.sort(key=lambda item: (item.name.casefold(), item.id.casefold()))
    return out


def endpoint_label(endpoint_id: str) -> str:
    text = str(endpoint_id or "").strip()
    if not text:
        return "Not set"
    tail = text.rsplit(".", 1)[-1].strip("{}")
    return "Endpoint " + (tail[:8] if tail else text)
