"""Measured overlay data with honest Windows-only sources.

The monitor is a normal always-on-top Qt window.  It does **not** inject into a
game, read game memory or hook DirectX.  FPS is derived from DWM's unique-frame
counter, which reflects windowed/borderless presentation; exclusive fullscreen
games may not report useful numbers.  CPU, memory, network, battery and the
foreground-process GPU-engine counter are read from documented Windows APIs.
Motherboard voltage, CPU/GPU temperature, power and NPU counters need a vendor
driver or a third-party sensor service, so this module returns ``None`` and the
UI shows ``N/A`` instead of inventing values.
"""
from __future__ import annotations

import ctypes
import os
import re
import time
import winreg
from collections import deque
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..core.utils import data_dir, load_json, save_json

CONFIG_FILE = "performance_monitor.json"
MONITOR_TITLE = "7vxOptimizer Performance Monitor"

LAYOUTS = (
    "horizontal", "horizontal 2", "upright", "upright 2",
    "Evaluation", "Advanced Mode", "Immersion", "NARAKA Only",
)

SENSOR_CATEGORIES = {
    "Basic": (
        "fps", "fps_low_1", "fps_low_01", "frame_time", "time",
        "running_time", "motherboard_voltage", "net_down", "net_up",
        "battery", "npu_clock", "npu_usage",
    ),
    "CPU": (
        "cpu_model", "cpu_usage", "cpu_temp", "cpu_voltage", "cpu_power",
        "cpu_clock",
    ),
    "GPU": (
        "gpu_model", "gpu_usage", "gpu_temp", "gpu_voltage", "gpu_power",
        "gpu_clock",
    ),
    "Memory": ("ram_usage", "ram_used", "ram_total"),
}

SENSOR_LABELS = {
    "fps": "FPS",
    "fps_low_1": "1% LOW",
    "fps_low_01": "0.1% LOW",
    "frame_time": "FRAME TIME",
    "time": "TIME",
    "running_time": "RUN TIME",
    "motherboard_voltage": "MB VOLTAGE",
    "net_down": "DOWNLOAD",
    "net_up": "UPLOAD",
    "battery": "BATTERY",
    "npu_clock": "NPU CLOCK",
    "npu_usage": "NPU USAGE",
    "cpu_model": "CPU",
    "cpu_usage": "CPU USAGE",
    "cpu_temp": "CPU TEMP",
    "cpu_voltage": "CPU VOLT",
    "cpu_power": "CPU POWER",
    "cpu_clock": "CPU CLOCK",
    "gpu_model": "GPU",
    "gpu_usage": "GPU USAGE",
    "gpu_temp": "GPU TEMP",
    "gpu_voltage": "GPU VOLT",
    "gpu_power": "GPU POWER",
    "gpu_clock": "GPU CLOCK",
    "ram_usage": "RAM USAGE",
    "ram_used": "RAM USED",
    "ram_total": "RAM TOTAL",
}

DEFAULT_SENSORS = {
    "fps": True, "frame_time": True, "cpu_usage": True, "gpu_usage": True,
    "ram_usage": True, "time": True,
}

PERCENTILE_SAMPLES = 240
CREATE_NO_WINDOW = 0x08000000

# --- Win32 constants -------------------------------------------------------
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

IF_OPER_STATUS_OPERATIONAL = 1
ERROR_INSUFFICIENT_BUFFER = 122
PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2


def _clamp(value, low, high):
    return max(low, min(high, value))


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class MonitorConfig:
    enabled: bool = False
    layout: str = "horizontal"
    sensors: dict[str, bool] = field(default_factory=lambda: dict(DEFAULT_SENSORS))
    x: int = 24
    y: int = 24
    opacity: int = 88
    lock_position: bool = True
    edge_snap: bool = True
    refresh_ms: int = 250
    refresh_timing_ms: int = 1000
    show_on_start: bool = False

    def to_dict(self) -> dict:
        return {
            "enabled": bool(self.enabled),
            "layout": self.layout if self.layout in LAYOUTS else "horizontal",
            "sensors": {
                key: bool(self.sensors.get(key, DEFAULT_SENSORS.get(key, False)))
                for key in SENSOR_LABELS
            },
            "x": int(self.x),
            "y": int(self.y),
            "opacity": _clamp(int(self.opacity), 30, 100),
            "lock_position": bool(self.lock_position),
            "edge_snap": bool(self.edge_snap),
            "refresh_ms": _clamp(int(self.refresh_ms), 120, 2000),
            "refresh_timing_ms": _clamp(int(self.refresh_timing_ms), 250, 5000),
            "show_on_start": bool(self.show_on_start),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MonitorConfig":
        data = data if isinstance(data, dict) else {}
        raw_sensors = data.get("sensors", {})
        sensors = {}
        for key in SENSOR_LABELS:
            if isinstance(raw_sensors, dict) and key in raw_sensors:
                sensors[key] = bool(raw_sensors.get(key))
            else:
                sensors[key] = bool(DEFAULT_SENSORS.get(key, False))
        layout = str(data.get("layout", "horizontal") or "horizontal")
        if layout not in LAYOUTS:
            layout = "horizontal"
        return cls(
            enabled=bool(data.get("enabled", False)),
            layout=layout,
            sensors=sensors,
            x=_int(data.get("x", 24), 24),
            y=_int(data.get("y", 24), 24),
            opacity=_clamp(_int(data.get("opacity", 88), 88), 30, 100),
            lock_position=bool(data.get("lock_position", True)),
            edge_snap=bool(data.get("edge_snap", True)),
            refresh_ms=_clamp(_int(data.get("refresh_ms", 250), 250), 120, 2000),
            refresh_timing_ms=_clamp(
                _int(data.get("refresh_timing_ms", 1000), 1000), 250, 5000
            ),
            show_on_start=bool(data.get("show_on_start", False)),
        )


def load_config() -> MonitorConfig:
    return MonitorConfig.from_dict(load_json(data_dir() / CONFIG_FILE, {}))


def save_config(config: MonitorConfig) -> bool:
    return save_json(data_dir() / CONFIG_FILE, config.to_dict())


@dataclass(frozen=True)
class Snapshot:
    fps: float | None = None
    fps_low_1: float | None = None
    fps_low_01: float | None = None
    frame_time_ms: float | None = None
    time_text: str = ""
    running_text: str = ""
    cpu_model: str = "Unknown CPU"
    cpu_usage: float | None = None
    cpu_temp: float | None = None
    cpu_voltage: float | None = None
    cpu_power: float | None = None
    cpu_clock_mhz: float | None = None
    gpu_model: str = "Unknown GPU"
    gpu_usage: float | None = None
    gpu_temp: float | None = None
    gpu_voltage: float | None = None
    gpu_power: float | None = None
    gpu_clock_mhz: float | None = None
    ram_usage: float | None = None
    ram_used: int | None = None
    ram_total: int | None = None
    net_down: float | None = None
    net_up: float | None = None
    battery: int | None = None
    motherboard_voltage: float | None = None
    npu_clock_mhz: float | None = None
    npu_usage: float | None = None
    foreground_pid: int = 0
    foreground_title: str = ""
    graphics_api: str = "DWM unique frames"

    def text(self, key: str) -> str:
        if key == "time":
            return self.time_text or "--:--:--"
        if key == "running_time":
            return self.running_text or "00:00:00"
        if key == "cpu_model":
            return self.cpu_model or "Unknown CPU"
        if key == "gpu_model":
            return self.gpu_model or "Unknown GPU"
        value = getattr(self, key, None)
        if value is None:
            return "N/A"
        if key in ("fps", "fps_low_1", "fps_low_01"):
            return "%.1f" % float(value)
        if key == "frame_time":
            return "%.1f ms" % float(value)
        if key in ("cpu_usage", "gpu_usage", "ram_usage", "npu_usage"):
            return "%.0f%%" % float(value)
        if key in ("cpu_temp", "gpu_temp"):
            return "%.1f \u00b0C" % float(value)
        if key in ("cpu_voltage", "gpu_voltage", "motherboard_voltage"):
            return "%.3f V" % float(value)
        if key in ("cpu_power", "gpu_power"):
            return "%.1f W" % float(value)
        if key in ("cpu_clock_mhz", "gpu_clock_mhz", "npu_clock_mhz"):
            return "%.0f MHz" % float(value)
        if key == "battery":
            return "%d%%" % int(value)
        if key in ("net_down", "net_up"):
            return format_rate(float(value))
        if key == "ram_used":
            return format_bytes(int(value))
        if key == "ram_total":
            return format_bytes(int(value))
        return str(value)

    def tooltip(self, key: str) -> str:
        if key in ("fps", "fps_low_1", "fps_low_01", "frame_time"):
            return (
                "Measured from DWM unique-frame timing. This is accurate for "
                "windowed/borderless presentation, not a DirectX hook."
            )
        if key in (
            "cpu_temp", "cpu_voltage", "cpu_power", "gpu_temp",
            "gpu_voltage", "gpu_power", "gpu_clock_mhz",
            "motherboard_voltage", "npu_clock_mhz", "npu_usage",
        ):
            return (
                "Windows has no generic sensor API for this value. It needs a "
                "vendor driver or a sensor service; N/A is shown rather than "
                "a guessed number."
            )
        if key == "gpu_usage":
            return (
                "Foreground-process GPU-engine utilization from Windows PDH "
                "counters, falling back to all GPU engines when unavailable."
            )
        return ""


def format_bytes(value: int) -> str:
    size = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return "%d B" % int(size)
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f TB" % size


def format_rate(value: float) -> str:
    rate = max(0.0, float(value))
    if rate < 1024.0:
        return "%.0f B/s" % rate
    if rate < 1024.0 * 1024.0:
        return "%.1f KB/s" % (rate / 1024.0)
    return "%.1f MB/s" % (rate / (1024.0 * 1024.0))


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%02d:%02d" % (minutes, secs)


def fps_from_frame_delta(delta: int, elapsed: float) -> float | None:
    """Convert a unique-frame delta over ``elapsed`` seconds into FPS.

    ``None`` is returned when no new frames were presented (idle desktop or
    DWM composition disabled) so callers keep the last real reading instead of
    reporting a misleading ``0``.
    """
    if delta is None or elapsed is None or elapsed <= 0:
        return None
    if delta <= 0:
        return None
    return max(0.0, min(1000.0, float(delta) / float(elapsed)))


def percentile_low(values: Iterable[float], fraction: float) -> float | None:
    data = sorted(float(value) for value in values if value is not None)
    if not data:
        return None
    index = max(0, min(len(data) - 1, int(round((len(data) - 1) * fraction))))
    return data[index]


def network_rates(previous: dict[int, tuple[int, int]],
                  current: dict[int, tuple[int, int]],
                  seconds: float) -> tuple[float, float]:
    """Return download/upload bytes per second from per-interface DWORDs."""
    if seconds <= 0:
        return 0.0, 0.0
    down = 0
    up = 0
    for index, (in_now, out_now) in current.items():
        old = previous.get(index)
        if old is None:
            continue
        in_delta = in_now - old[0]
        out_delta = out_now - old[1]
        if in_delta < 0:
            in_delta += 2 ** 32
        if out_delta < 0:
            out_delta += 2 ** 32
        down += max(0, in_delta)
        up += max(0, out_delta)
    return down / seconds, up / seconds


def layout_rows(layout: str, sensors: dict[str, bool]) -> list[list[str]]:
    selected = [key for key in SENSOR_LABELS if sensors.get(key)]
    if layout == "Evaluation":
        wanted = ("fps", "frame_time", "cpu_usage", "gpu_usage")
        selected = [key for key in wanted if key in selected]
    elif layout == "NARAKA Only":
        wanted = ("fps", "frame_time", "cpu_usage", "gpu_usage", "ram_usage")
        selected = [key for key in wanted if key in selected]
    elif layout == "Immersion":
        wanted = ("fps", "frame_time", "time", "cpu_usage", "gpu_usage")
        selected = [key for key in wanted if key in selected]
    if not selected:
        selected = ["fps"]
    if layout == "horizontal":
        return [selected]
    if layout == "horizontal 2":
        midpoint = (len(selected) + 1) // 2
        return [selected[:midpoint], selected[midpoint:]]
    if layout == "upright":
        return [[key] for key in selected]
    if layout == "upright 2":
        return [selected[index:index + 2] for index in range(0, len(selected), 2)]
    if layout == "Immersion":
        first = "fps" if sensors.get("fps") else selected[0]
        rest = [key for key in selected if key != first]
        return [[first], rest]
    if layout in ("Evaluation", "NARAKA Only"):
        return [selected]
    # Advanced Mode is a two-column grid that keeps every selected sensor.
    return [selected[index:index + 2] for index in range(0, len(selected), 2)]


# --- Win32 structures -------------------------------------------------------
class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


class _MIB_IFROW(ctypes.Structure):
    _fields_ = [
        ("wszName", wintypes.WCHAR * 256),
        ("dwIndex", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("dwMtu", wintypes.DWORD),
        ("dwSpeed", wintypes.DWORD),
        ("dwPhysAddrLen", wintypes.DWORD),
        ("bPhysAddr", wintypes.BYTE * 8),
        ("dwAdminStatus", wintypes.DWORD),
        ("dwOperStatus", wintypes.DWORD),
        ("dwLastChange", wintypes.DWORD),
        ("dwInOctets", wintypes.DWORD),
        ("dwInUcastPkts", wintypes.DWORD),
        ("dwInNUcastPkts", wintypes.DWORD),
        ("dwInDiscards", wintypes.DWORD),
        ("dwInErrors", wintypes.DWORD),
        ("dwInUnknownProtos", wintypes.DWORD),
        ("dwOutOctets", wintypes.DWORD),
        ("dwOutUcastPkts", wintypes.DWORD),
        ("dwOutNUcastPkts", wintypes.DWORD),
        ("dwOutDiscards", wintypes.DWORD),
        ("dwOutErrors", wintypes.DWORD),
        ("dwOutQLen", wintypes.DWORD),
        ("dwDescrLen", wintypes.DWORD),
        ("bDescr", wintypes.BYTE * 256),
    ]


class _MIB_IFTABLE(ctypes.Structure):
    _fields_ = [("dwNumEntries", wintypes.DWORD), ("table", _MIB_IFROW * 1)]


class _UNSIGNED_RATIO(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("uiNumerator", wintypes.UINT), ("uiDenominator", wintypes.UINT)]


class _DWM_TIMING_INFO(ctypes.Structure):
    # dwmapi.h declares DWM_TIMING_INFO as a byte-packed struct (no padding),
    # which is 292 bytes on 64-bit Windows.  Without _pack_ = 1, ctypes inserts
    # alignment padding and reports 320 bytes, and DwmGetCompositionTimingInfo
    # rejects it with MILERR_MISMATCHED_SIZE (0x88980090).
    _pack_ = 1
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("rateRefresh", _UNSIGNED_RATIO),
        ("qpcRefreshPeriod", ctypes.c_ulonglong),
        ("rateCompose", _UNSIGNED_RATIO),
        ("qpcVBlank", ctypes.c_ulonglong),
        ("cRefresh", ctypes.c_ulonglong),
        ("cDXRefresh", wintypes.UINT),
        ("qpcCompose", ctypes.c_ulonglong),
        ("cFrame", ctypes.c_ulonglong),
        ("cDXPresent", wintypes.UINT),
        ("cRefreshFrame", ctypes.c_ulonglong),
        ("cFrameSubmitted", ctypes.c_ulonglong),
        ("cDXPresentSubmitted", wintypes.UINT),
        ("cFrameConfirmed", ctypes.c_ulonglong),
        ("cDXPresentConfirmed", wintypes.UINT),
        ("cRefreshConfirmed", ctypes.c_ulonglong),
        ("cDXRefreshConfirmed", wintypes.UINT),
        ("cFramesLate", ctypes.c_ulonglong),
        ("cFramesOutstanding", wintypes.UINT),
        ("cFrameDisplayed", ctypes.c_ulonglong),
        ("qpcFrameDisplayed", ctypes.c_ulonglong),
        ("cRefreshFrameDisplayed", ctypes.c_ulonglong),
        ("cFrameComplete", ctypes.c_ulonglong),
        ("qpcFrameComplete", ctypes.c_ulonglong),
        ("cFramePending", ctypes.c_ulonglong),
        ("qpcFramePending", ctypes.c_ulonglong),
        ("cFramesDisplayed", ctypes.c_ulonglong),
        ("cFramesComplete", ctypes.c_ulonglong),
        ("cFramesPending", ctypes.c_ulonglong),
        ("cFramesAvailable", ctypes.c_ulonglong),
        ("cFramesDropped", ctypes.c_ulonglong),
        ("cFramesMissed", ctypes.c_ulonglong),
        ("cRefreshNextDisplayed", ctypes.c_ulonglong),
        ("cRefreshNextPresented", ctypes.c_ulonglong),
        ("cRefreshesDisplayed", ctypes.c_ulonglong),
        ("cRefreshesPresented", ctypes.c_ulonglong),
        ("cRefreshStarted", ctypes.c_ulonglong),
        ("cPixelsReceived", ctypes.c_ulonglong),
        ("cPixelsDrawn", ctypes.c_ulonglong),
        ("cBuffersEmpty", ctypes.c_ulonglong),
    ]


class _PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [
        ("szName", wintypes.LPWSTR),
        ("FmtValue", _PDH_FMT_COUNTERVALUE),
    ]


_WIN32_READY = False


def _configure_win32() -> None:
    global _WIN32_READY
    if _WIN32_READY or os.name != "nt":
        return
    k = ctypes.windll.kernel32
    k.GetSystemTimes.argtypes = [
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    k.GetSystemTimes.restype = wintypes.BOOL
    k.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
    k.GlobalMemoryStatusEx.restype = wintypes.BOOL
    k.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]
    k.GetSystemPowerStatus.restype = wintypes.BOOL
    k.GetTickCount64.restype = ctypes.c_ulonglong
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    k.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    k.QueryFullProcessImageNameW.restype = wintypes.BOOL

    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
    ]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetWindowTextW.restype = ctypes.c_int

    ip = ctypes.windll.iphlpapi
    ip.GetIfTable.argtypes = [
        wintypes.LPVOID, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
    ]
    ip.GetIfTable.restype = wintypes.DWORD

    dwm = ctypes.windll.dwmapi
    dwm.DwmGetCompositionTimingInfo.argtypes = [
        wintypes.HWND, ctypes.POINTER(_DWM_TIMING_INFO),
    ]
    dwm.DwmGetCompositionTimingInfo.restype = ctypes.c_long

    pdh = ctypes.windll.pdh
    pdh.PdhOpenQueryW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE),
    ]
    pdh.PdhOpenQueryW.restype = ctypes.c_long
    pdh.PdhAddEnglishCounterW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_size_t,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    pdh.PdhAddEnglishCounterW.restype = ctypes.c_long
    pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
    pdh.PdhCollectQueryData.restype = ctypes.c_long
    pdh.PdhGetFormattedCounterArrayW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_long
    pdh.PdhCloseQuery.argtypes = [wintypes.HANDLE]
    pdh.PdhCloseQuery.restype = ctypes.c_long
    _WIN32_READY = True


if os.name == "nt":
    _configure_win32()


def _filetime_value(value: wintypes.FILETIME) -> int:
    return (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)


class GpuUsageCounter:
    """Per-foreground-process GPU engine utilization through PDH."""

    def __init__(self):
        self._query = wintypes.HANDLE()
        self._counter = wintypes.HANDLE()
        self._ready = False
        if os.name != "nt":
            return
        try:
            pdh = ctypes.windll.pdh
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)) != 0:
                return
            path = r"\GPU Engine(*)\Utilization Percentage"
            if pdh.PdhAddEnglishCounterW(
                self._query, path, 0, ctypes.byref(self._counter)
            ) != 0:
                pdh.PdhCloseQuery(self._query)
                self._query = wintypes.HANDLE()
                return
            pdh.PdhCollectQueryData(self._query)
            self._ready = True
        except Exception:
            self._ready = False

    def close(self) -> None:
        if self._ready and self._query:
            try:
                ctypes.windll.pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
        self._ready = False
        self._query = wintypes.HANDLE()
        self._counter = wintypes.HANDLE()

    def __del__(self):
        self.close()

    def usage(self, pid: int = 0) -> float | None:
        if not self._ready:
            return None
        try:
            pdh = ctypes.windll.pdh
            if pdh.PdhCollectQueryData(self._query) != 0:
                return None
            size = wintypes.DWORD(0)
            count = wintypes.DWORD(0)
            status = pdh.PdhGetFormattedCounterArrayW(
                self._counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                ctypes.byref(count), None,
            )
            if status not in (0, ctypes.c_long(PDH_MORE_DATA).value) or size.value == 0:
                return None
            buffer = ctypes.create_string_buffer(size.value)
            status = pdh.PdhGetFormattedCounterArrayW(
                self._counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                ctypes.byref(count), buffer,
            )
            if status != 0 or count.value == 0:
                return None
            items = ctypes.cast(
                buffer, ctypes.POINTER(_PDH_FMT_COUNTERVALUE_ITEM_W)
            )
            total = 0.0
            matched = 0.0
            marker = "pid_%d_" % pid if pid else ""
            for index in range(count.value):
                item = items[index]
                name = item.szName or ""
                value = float(item.FmtValue.doubleValue)
                if not (value == value):  # NaN
                    continue
                if marker and marker in name:
                    matched += value
                total += value
            if pid and matched > 0:
                return _clamp(matched, 0.0, 100.0)
            return _clamp(total, 0.0, 100.0) if total else 0.0
        except Exception:
            return None


def memory_status() -> tuple[float | None, int | None, int | None]:
    if os.name != "nt":
        return None, None, None
    try:
        status = _MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None, None, None
        total = int(status.ullTotalPhys)
        available = int(status.ullAvailPhys)
        used = max(0, total - available)
        return (
            (used * 100.0 / total) if total else None,
            used,
            total,
        )
    except Exception:
        return None, None, None


def battery_percent() -> int | None:
    if os.name != "nt":
        return None
    try:
        status = _SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        if int(status.BatteryLifePercent) == 255:
            return None
        return _clamp(int(status.BatteryLifePercent), 0, 100)
    except Exception:
        return None


def network_counters() -> dict[int, tuple[int, int]]:
    if os.name != "nt":
        return {}
    try:
        ip = ctypes.windll.iphlpapi
        size = wintypes.DWORD(0)
        status = ip.GetIfTable(None, ctypes.byref(size), False)
        if status not in (0, ERROR_INSUFFICIENT_BUFFER) or size.value == 0:
            return {}
        buffer = ctypes.create_string_buffer(size.value)
        if ip.GetIfTable(
            ctypes.cast(buffer, wintypes.LPVOID), ctypes.byref(size), False
        ) != 0:
            return {}
        table = ctypes.cast(buffer, ctypes.POINTER(_MIB_IFTABLE)).contents
        base = ctypes.addressof(table.table)
        counters: dict[int, tuple[int, int]] = {}
        for index in range(int(table.dwNumEntries)):
            row = ctypes.cast(
                base + index * ctypes.sizeof(_MIB_IFROW),
                ctypes.POINTER(_MIB_IFROW),
            ).contents
            if int(row.dwOperStatus) != IF_OPER_STATUS_OPERATIONAL:
                continue
            if int(row.dwType) == 24:  # loopback
                continue
            counters[int(row.dwIndex)] = (
                int(row.dwInOctets), int(row.dwOutOctets)
            )
        return counters
    except Exception:
        return {}


def foreground_window() -> tuple[int, str]:
    if os.name != "nt":
        return 0, ""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return 0, ""
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title, 512)
        return int(pid.value), str(title.value or "")
    except Exception:
        return 0, ""


def _cpu_registry() -> tuple[str, float | None]:
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        ) as key:
            name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
            try:
                mhz = float(winreg.QueryValueEx(key, "~MHz")[0])
            except (OSError, TypeError, ValueError):
                mhz = None
            return name or "Unknown CPU", mhz
    except OSError:
        return "Unknown CPU", None


def _gpu_registry() -> str:
    root = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as key:
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                if not re.match(r"^\d{4}$", sub):
                    continue
                try:
                    with winreg.OpenKey(key, sub) as child:
                        name = str(
                            winreg.QueryValueEx(child, "DriverDesc")[0]
                        ).strip()
                        if name:
                            return name
                except OSError:
                    continue
    except OSError:
        pass
    return "Unknown GPU"


class MetricsCollector:
    """Read real Windows counters and keep a small FPS sample history."""

    def __init__(self, refresh_timing_ms: int = 1000):
        self.refresh_timing_ms = _clamp(int(refresh_timing_ms), 250, 5000)
        self._started = time.monotonic()
        self._cpu_model, self._cpu_clock = _cpu_registry()
        self._gpu_model = _gpu_registry()
        self._last_cpu: tuple[int, int, int] | None = None
        self._cpu_usage: float | None = None
        self._last_net: dict[int, tuple[int, int]] = {}
        self._last_net_time: float | None = None
        self._net_down = 0.0
        self._net_up = 0.0
        self._fps_samples: deque[float] = deque(maxlen=PERCENTILE_SAMPLES)
        self._fps: float | None = None
        self._fps_baseline: tuple[float, int] | None = None
        self._fps_time: float | None = None
        self._gpu = GpuUsageCounter()
        self._sample_cpu()
        self._last_net = network_counters()
        self._last_net_time = time.monotonic()

    def close(self) -> None:
        self._gpu.close()

    def reset_fps(self) -> None:
        self._fps_samples.clear()
        self._fps = None
        self._fps_baseline = None
        self._fps_time = None

    def set_refresh_timing(self, milliseconds: int) -> None:
        self.refresh_timing_ms = _clamp(int(milliseconds), 250, 5000)

    def _sample_cpu(self) -> float | None:
        if os.name != "nt":
            return None
        try:
            idle = wintypes.FILETIME()
            kernel = wintypes.FILETIME()
            user = wintypes.FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return self._cpu_usage
            values = (
                _filetime_value(idle),
                _filetime_value(kernel),
                _filetime_value(user),
            )
            previous = self._last_cpu
            self._last_cpu = values
            if previous is None:
                return None
            idle_delta = values[0] - previous[0]
            kernel_delta = values[1] - previous[1]
            user_delta = values[2] - previous[2]
            total = kernel_delta + user_delta
            if total <= 0:
                return self._cpu_usage
            busy = max(0, total - idle_delta)
            self._cpu_usage = _clamp(busy * 100.0 / total, 0.0, 100.0)
            return self._cpu_usage
        except Exception:
            return self._cpu_usage

    def _sample_network(self, now: float) -> tuple[float, float]:
        current = network_counters()
        if self._last_net_time is None:
            self._last_net = current
            self._last_net_time = now
            return 0.0, 0.0
        seconds = max(0.001, now - self._last_net_time)
        down, up = network_rates(self._last_net, current, seconds)
        self._last_net = current
        self._last_net_time = now
        self._net_down = down
        self._net_up = up
        return down, up

    def _sample_fps(self, now: float) -> float | None:
        if os.name != "nt":
            return None
        try:
            timing = _DWM_TIMING_INFO()
            timing.cbSize = ctypes.sizeof(timing)
            if ctypes.windll.dwmapi.DwmGetCompositionTimingInfo(
                None, ctypes.byref(timing)
            ) != 0:
                return self._fps
            frames = int(timing.cFramesDisplayed)
            if frames <= 0:
                frames = int(timing.cFrameDisplayed)
            if frames <= 0:
                return self._fps
            if self._fps_baseline is None:
                self._fps_baseline = (now, frames)
                return self._fps
            last_time, last_frames = self._fps_baseline
            elapsed = now - last_time
            if elapsed * 1000.0 < self.refresh_timing_ms:
                return self._fps
            delta = frames - last_frames
            if delta < 0:
                # The composition counter restarted; rebaseline without a sample.
                self._fps_baseline = (now, frames)
                return self._fps
            fps = fps_from_frame_delta(delta, elapsed)
            self._fps_baseline = (now, frames)
            if fps is None:
                # No unique frames presented: idle desktop or DWM composition
                # disabled.  Keep the last real reading rather than showing 0.
                return self._fps
            self._fps = fps
            self._fps_samples.append(fps)
            return self._fps
        except Exception:
            return self._fps

    def snapshot(self) -> Snapshot:
        now = time.monotonic()
        cpu_usage = self._sample_cpu()
        down, up = self._sample_network(now)
        fps = self._sample_fps(now)
        ram_usage, ram_used, ram_total = memory_status()
        pid, title = foreground_window()
        gpu_usage = self._gpu.usage(pid)
        lows = list(self._fps_samples)
        return Snapshot(
            fps=fps,
            fps_low_1=percentile_low(lows, 0.01),
            fps_low_01=percentile_low(lows, 0.001),
            frame_time_ms=(1000.0 / fps) if fps and fps > 0 else None,
            time_text=time.strftime("%H:%M:%S"),
            running_text=format_duration(now - self._started),
            cpu_model=self._cpu_model,
            cpu_usage=cpu_usage,
            cpu_clock_mhz=self._cpu_clock,
            gpu_model=self._gpu_model,
            gpu_usage=gpu_usage,
            ram_usage=ram_usage,
            ram_used=ram_used,
            ram_total=ram_total,
            net_down=down,
            net_up=up,
            battery=battery_percent(),
            foreground_pid=pid,
            foreground_title=title,
        )
