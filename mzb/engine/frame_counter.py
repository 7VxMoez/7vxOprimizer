"""Frame counting for the FPS overlay and the benchmark.

Two sources, best first:

1. DWM composition counters (``DwmGetCompositionTimingInfo``).  Free, but on
   some Windows 11 builds the ``cFramesDisplayed`` counter stays at 0.
2. Desktop Duplication: ffmpeg's ``ddagrab`` filter (the same capture the
   screen recorder uses) with ``dup_frames=0`` emits one frame per real screen
   update on the monitor the game is on.  The frames stay on the GPU and are
   thrown away (``-f null``), so it costs very little.  It counts what reached
   the screen, like the frame counter of a capture tool, and needs no game
   hook.

``shared()`` returns one process-wide source.  The ffmpeg helper starts when
somebody asks for frames and stops itself after a few idle seconds.
"""
from __future__ import annotations

import atexit
import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes

CREATE_NO_WINDOW = 0x08000000
IDLE_STOP_SECONDS = 4.0
MONITOR_CHECK_SECONDS = 1.0
MONITOR_DEFAULTTONEAREST = 2
ENUM_CURRENT_SETTINGS = -1


def duplication_args(ffmpeg: str, output_index: int) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
        "-init_hw_device", "d3d11va",
        "-filter_complex",
        "ddagrab=output_idx=%d:framerate=1000:dup_frames=0:draw_mouse=0" % int(output_index),
        "-f", "null", "-", "-progress", "pipe:1", "-stats_period", "0.1", "-nostats",
    ]


def parse_progress_line(line: str) -> tuple[str, int] | None:
    """(key, value) for the ``frame=`` and ``out_time_us=`` progress lines."""
    key, sep, value = line.strip().partition("=")
    if not sep or key not in ("frame", "out_time_us"):
        return None
    try:
        return key, int(value)
    except ValueError:
        return None


class DuplicationCounter:
    """Counts screen updates on one output with ffmpeg ddagrab."""

    def __init__(self, ffmpeg: str):
        self.ffmpeg = ffmpeg
        self.output_index: int | None = None
        self._proc: subprocess.Popen | None = None
        self._base = 0          # frames from earlier processes (keeps it monotonic)
        self._current = 0       # frames reported by the running process
        # Timeline in seconds: time of the newest counted frame.  ffmpeg gives
        # it as out_time (frame pts, from the capture timestamps), so rates do
        # not suffer from the 100 ms progress period.
        self._time_base = 0.0
        self._out_time = 0.0
        self._pending_frame: int | None = None
        self._stopped_at: float | None = None
        self._lock = threading.Lock()
        self.failures = 0

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def frames(self) -> int:
        with self._lock:
            return self._base + self._current

    def sample(self) -> tuple[int, float]:
        """(cumulative frames, seconds of the newest frame on one timeline)."""
        with self._lock:
            return self._base + self._current, self._time_base + self._out_time

    def start(self, output_index: int) -> bool:
        if self.running and self.output_index == output_index:
            return True
        self.stop()
        try:
            proc = subprocess.Popen(
                duplication_args(self.ffmpeg, output_index),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError:
            self.failures += 1
            return False
        with self._lock:
            if self._stopped_at is not None:
                self._time_base += max(0.0, time.monotonic() - self._stopped_at)
                self._stopped_at = None
        try:
            from ..core import child_jobs
            child_jobs.adopt(proc)  # dies with the app, even on a crash
        except Exception:
            pass
        self._proc = proc
        self.output_index = output_index
        threading.Thread(target=self._read, args=(proc,), name="7vx-frames",
                         daemon=True).start()
        return True

    def _read(self, proc: subprocess.Popen) -> None:
        try:
            for line in proc.stdout:  # type: ignore[union-attr]
                parsed = parse_progress_line(line)
                if parsed is None or proc is not self._proc:
                    continue
                key, value = parsed
                if key == "frame":
                    self._pending_frame = value
                elif self._pending_frame is not None:
                    # frame= comes before out_time_us= in every progress block;
                    # publish both together.
                    with self._lock:
                        if self._pending_frame >= self._current:
                            self._current = self._pending_frame
                            self._out_time = max(self._out_time, value / 1_000_000.0)
                    self._pending_frame = None
        except Exception:
            pass
        if proc is self._proc and proc.poll() not in (None, 0):
            self.failures += 1

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.kill()
                proc.wait(timeout=2)
            except Exception:
                pass
        with self._lock:
            self._base += self._current
            self._current = 0
            self._time_base += self._out_time
            self._out_time = 0.0
            self._pending_frame = None
            if proc is not None:
                self._stopped_at = time.monotonic()


def _monitor_size(hwnd: int | None) -> tuple[int, int] | None:
    """Physical mode size of the monitor showing ``hwnd`` (or the primary one)."""
    if os.name != "nt":
        return None
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

        class MONITORINFOEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                        ("szDevice", wintypes.WCHAR * 32)]

        class DEVMODEW(ctypes.Structure):
            _fields_ = [("dmDeviceName", wintypes.WCHAR * 32),
                        ("dmSpecVersion", wintypes.WORD), ("dmDriverVersion", wintypes.WORD),
                        ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD),
                        ("dmFields", wintypes.DWORD), ("dmPositionX", wintypes.LONG),
                        ("dmPositionY", wintypes.LONG),
                        ("dmDisplayOrientation", wintypes.DWORD),
                        ("dmDisplayFixedOutput", wintypes.DWORD),
                        ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                        ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
                        ("dmCollate", ctypes.c_short),
                        ("dmFormName", wintypes.WCHAR * 32),
                        ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                        ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD),
                        ("dmDisplayFlags", wintypes.DWORD),
                        ("dmDisplayFrequency", wintypes.DWORD),
                        ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                        ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                        ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                        ("dmPanningWidth", wintypes.DWORD),
                        ("dmPanningHeight", wintypes.DWORD)]

        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFOEXW)]
        user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                                ctypes.POINTER(DEVMODEW)]
        monitor = user32.MonitorFromWindow(hwnd or None, MONITOR_DEFAULTTONEAREST)
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(mode)
        if not user32.EnumDisplaySettingsW(info.szDevice, ENUM_CURRENT_SETTINGS & 0xFFFFFFFF,
                                           ctypes.byref(mode)):
            return None
        return int(mode.dmPelsWidth), int(mode.dmPelsHeight)
    except Exception:
        return None


def _foreground_hwnd() -> int | None:
    if os.name != "nt":
        return None
    try:
        return int(ctypes.WinDLL("user32").GetForegroundWindow()) or None
    except Exception:
        return None


class FrameSource:
    """Cumulative frame counter: DWM when it works, else Desktop Duplication."""

    def __init__(self, dwm_reader=None, caps_loader=None, clock=None):
        self._dwm_reader = dwm_reader
        self._caps_loader = caps_loader
        self.clock = clock or time.monotonic
        self.mode = ""           # "dwm", "screen" or "" (none)
        self._dwm_values: list[int] = []
        self._dwm_broken = False
        self._dup: DuplicationCounter | None = None
        self._caps = None
        self._caps_checked = False
        self._last_use = 0.0
        self._last_monitor_check = 0.0
        self._lock = threading.Lock()
        self._watchdog: threading.Thread | None = None

    # -- DWM -------------------------------------------------------------
    def _read_dwm(self) -> int | None:
        if self._dwm_reader is None:
            from . import performance_monitor as pm
            self._dwm_reader = pm.dwm_frames_displayed
        try:
            return self._dwm_reader()
        except Exception:
            return None

    # -- Desktop duplication --------------------------------------------
    def _caps_now(self):
        if not self._caps_checked:
            self._caps_checked = True
            try:
                if self._caps_loader is None:
                    from . import screen_recorder as sr
                    self._caps_loader = lambda: sr.detect()
                caps = self._caps_loader()
                self._caps = caps if caps is not None and getattr(caps, "ddagrab", False) else None
            except Exception:
                self._caps = None
        return self._caps

    def _output_index(self, caps) -> int:
        from . import screen_recorder as sr
        size = _monitor_size(_foreground_hwnd())
        return sr.output_index_for(size, caps, 0)

    def _ensure_duplication(self) -> DuplicationCounter | None:
        caps = self._caps_now()
        if caps is None:
            return None
        if self._dup is None:
            self._dup = DuplicationCounter(caps.path)
        if self._dup.failures >= 5:
            return None
        now = self.clock()
        if not self._dup.running or now - self._last_monitor_check >= MONITOR_CHECK_SECONDS:
            self._last_monitor_check = now
            try:
                index = self._output_index(caps)
            except Exception:
                index = self._dup.output_index or 0
            self._dup.start(index)
            self._start_watchdog()
        return self._dup

    def _start_watchdog(self) -> None:
        if self._watchdog is not None and self._watchdog.is_alive():
            return

        def watch():
            while True:
                time.sleep(1.0)
                with self._lock:
                    dup = self._dup
                    idle = self.clock() - self._last_use
                    if dup is None or not dup.running:
                        return
                    if idle >= IDLE_STOP_SECONDS:
                        dup.stop()
                        return

        self._watchdog = threading.Thread(target=watch, name="7vx-frames-idle", daemon=True)
        self._watchdog.start()

    # -- public ----------------------------------------------------------
    def frames(self) -> int | None:
        sample = self.sample()
        return None if sample is None else sample[0]

    def sample(self) -> tuple[int, float] | None:
        """(cumulative frames, timestamp in seconds) or None when unavailable."""
        with self._lock:
            self._last_use = self.clock()
            if not self._dwm_broken:
                value = self._read_dwm()
                if value is not None and value > 0:
                    self.mode = "dwm"
                    return value, self.clock()
                self._dwm_values.append(0 if value is None else value)
                # A few zero readings in a row: the DWM counter is not kept on
                # this system, so switch to Desktop Duplication for good.
                if len(self._dwm_values) >= 3:
                    self._dwm_broken = True
                else:
                    return None
            dup = self._ensure_duplication()
            if dup is None:
                self.mode = ""
                return None
            self.mode = "screen"
            return dup.sample()

    @property
    def label(self) -> str:
        if self.mode == "dwm":
            return "DWM unique frames"
        if self.mode == "screen":
            return "Desktop Duplication (screen updates)"
        return "No frame counter (FFmpeg not found)" if self._dwm_broken else "DWM unique frames"

    def stop(self) -> None:
        with self._lock:
            if self._dup is not None:
                self._dup.stop()


_DWM_COUNTS: bool | None = None


def dwm_counts() -> bool:
    """True when this PC's DWM keeps a presented-frames counter."""
    global _DWM_COUNTS
    if _DWM_COUNTS is None:
        from . import performance_monitor as pm
        _DWM_COUNTS = pm.dwm_frames_displayed() is not None
    return _DWM_COUNTS


_SHARED: FrameSource | None = None


def shared() -> FrameSource:
    global _SHARED
    if _SHARED is None:
        _SHARED = FrameSource()
        atexit.register(_SHARED.stop)
    return _SHARED


def shared_sample() -> tuple[int, float] | None:
    return shared().sample()
