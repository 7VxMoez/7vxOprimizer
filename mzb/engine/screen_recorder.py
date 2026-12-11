"""Screen recording and instant replay through FFmpeg.

Capture uses FFmpeg's ``ddagrab`` filter (the Windows Desktop Duplication
API) and a hardware encoder when one works
(NVIDIA NVENC, Intel Quick Sync, AMD AMF), so the game keeps its frames.

Instant replay keeps a rolling buffer of short MPEG-TS segments on disk.  On
"save" the newest segments that cover the chosen length are joined without
re-encoding, so saving takes about a second whatever the quality.

FFmpeg is not bundled.  The app looks for an ``ffmpeg.exe`` that is already
on this PC (PATH, WinGet, the app's own tools folder, or other programs that
ship one) and checks that it supports ``ddagrab`` before using it.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..core import child_jobs
from ..core.utils import data_dir, load_json, save_json

CONFIG_FILE = "screen_recorder.json"
CAPS_FILE = "ffmpeg_caps.json"
CREATE_NO_WINDOW = 0x08000000

QUALITIES = {
    "low": "Low (small files)",
    "medium": "Medium",
    "high": "High",
    "ultra": "Ultra",
    "max": "Near lossless (huge files)",
}
RESOLUTIONS = {
    "native": "Native (monitor size)",
    "2160": "2160p (4K)",
    "1440": "1440p",
    "1080": "1080p",
    "900": "900p",
    "720": "720p",
    "480": "480p",
}
FPS_CHOICES = (24, 30, 48, 60, 90, 120, 144)
REPLAY_CHOICES = (10, 15, 20, 30, 45, 60, 90, 120, 180, 300)
LIMIT_CHOICES = (0, 1, 2, 5, 10, 15, 30, 60, 120)
CONTAINERS = ("mp4", "mkv")
ENCODER_LABELS = {
    "auto": "Auto (best that works)",
    "h264_nvenc": "NVIDIA NVENC H.264",
    "hevc_nvenc": "NVIDIA NVENC HEVC (H.265)",
    "av1_nvenc": "NVIDIA NVENC AV1 (RTX 40+)",
    "h264_qsv": "Intel Quick Sync H.264",
    "hevc_qsv": "Intel Quick Sync HEVC",
    "h264_amf": "AMD AMF H.264",
    "hevc_amf": "AMD AMF HEVC",
    "libx264": "x264 (CPU)",
    "h264_mf": "Windows Media Foundation H.264",
}
AUTO_ORDER = ("h264_nvenc", "h264_qsv", "h264_amf", "libx264", "h264_mf")
GPU_ENCODERS = ("h264_nvenc", "hevc_nvenc", "av1_nvenc", "h264_amf", "hevc_amf")
SEGMENT_SECONDS = 2


class RecorderError(Exception):
    """A friendly, user-facing recorder problem."""


def default_folder() -> str:
    videos = Path.home() / "Videos"
    if not videos.exists():
        videos = Path.home()
    return str(videos / "7vxOptimizer")


@dataclass
class RecorderConfig:
    monitor: str = ""
    quality: str = "high"
    resolution: str = "native"
    fps: int = 60
    encoder: str = "auto"
    container: str = "mp4"
    folder: str = field(default_factory=default_folder)
    limit_minutes: int = 0
    replay_seconds: int = 30
    replay_on_start: bool = False
    audio_device: str = ""
    draw_mouse: bool = True
    ffmpeg_path: str = ""
    hotkey_record: str = "Alt+F9"
    hotkey_replay_save: str = "Alt+F10"
    hotkey_replay_toggle: str = "Alt+Shift+F10"
    hotkey_screenshot: str = "Alt+F12"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RecorderConfig":
        data = data if isinstance(data, dict) else {}
        base = cls()

        def pick(key, allowed, default):
            value = data.get(key, default)
            return value if value in allowed else default

        def number(key, allowed, default):
            try:
                value = int(data.get(key, default))
            except (TypeError, ValueError):
                return default
            return value if value in allowed else default

        return cls(
            monitor=str(data.get("monitor", "") or ""),
            quality=pick("quality", QUALITIES, "high"),
            resolution=pick("resolution", RESOLUTIONS, "native"),
            fps=number("fps", FPS_CHOICES, 60),
            encoder=pick("encoder", ENCODER_LABELS, "auto"),
            container=pick("container", CONTAINERS, "mp4"),
            folder=str(data.get("folder", "") or base.folder),
            limit_minutes=number("limit_minutes", LIMIT_CHOICES, 0),
            replay_seconds=number("replay_seconds", REPLAY_CHOICES, 30),
            replay_on_start=bool(data.get("replay_on_start", False)),
            audio_device=str(data.get("audio_device", "") or ""),
            draw_mouse=bool(data.get("draw_mouse", True)),
            ffmpeg_path=str(data.get("ffmpeg_path", "") or ""),
            hotkey_record=str(data.get("hotkey_record", base.hotkey_record) or ""),
            hotkey_replay_save=str(
                data.get("hotkey_replay_save", base.hotkey_replay_save) or ""
            ),
            hotkey_replay_toggle=str(
                data.get("hotkey_replay_toggle", base.hotkey_replay_toggle) or ""
            ),
            hotkey_screenshot=str(
                data.get("hotkey_screenshot", base.hotkey_screenshot) or ""
            ),
        )


def load_config() -> RecorderConfig:
    return RecorderConfig.from_dict(load_json(data_dir() / CONFIG_FILE, {}))


def save_config(config: RecorderConfig) -> bool:
    return save_json(data_dir() / CONFIG_FILE, config.to_dict())


# --------------------------------------------------------------- ffmpeg lookup
def _candidates(explicit: str = "") -> list[str]:
    found: list[str] = []
    if explicit:
        found.append(explicit)
    found.append(str(data_dir() / "ffmpeg" / "ffmpeg.exe"))
    on_path = shutil.which("ffmpeg")
    if on_path:
        found.append(on_path)
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        found.append(os.path.join(local, "Microsoft", "WinGet", "Links", "ffmpeg.exe"))
        found.extend(sorted(glob.glob(os.path.join(
            local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "*", "bin",
            "ffmpeg.exe",
        ))))
    for root in ("C:\\ffmpeg\\bin", "C:\\Program Files\\ffmpeg\\bin",
                 "C:\\ProgramData\\chocolatey\\bin"):
        found.append(os.path.join(root, "ffmpeg.exe"))
    for program_files in (os.environ.get("ProgramFiles", "C:\\Program Files"),
                          os.environ.get("ProgramFiles(x86)", "")):
        if program_files:
            found.extend(sorted(glob.glob(os.path.join(program_files, "*", "ffmpeg.exe"))))
            found.extend(sorted(glob.glob(os.path.join(program_files, "*", "*", "ffmpeg.exe"))))
    unique: list[str] = []
    for path in found:
        norm = os.path.normcase(os.path.abspath(path))
        if norm not in (os.path.normcase(os.path.abspath(p)) for p in unique):
            unique.append(path)
    return unique


def _run(args: list[str], timeout: float = 20.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


@dataclass
class FfmpegCaps:
    path: str = ""
    version: str = ""
    ddagrab: bool = False
    encoders: list[str] = field(default_factory=list)
    working: list[str] = field(default_factory=list)
    outputs: list[tuple[int, int]] = field(default_factory=list)
    audio_devices: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return bool(self.path and self.ddagrab and self.working)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "FfmpegCaps":
        data = data if isinstance(data, dict) else {}
        return cls(
            path=str(data.get("path", "")),
            version=str(data.get("version", "")),
            ddagrab=bool(data.get("ddagrab", False)),
            encoders=[str(x) for x in data.get("encoders", []) if x],
            working=[str(x) for x in data.get("working", []) if x],
            outputs=[tuple(int(v) for v in pair)[:2]
                     for pair in data.get("outputs", []) if len(pair) >= 2],
            audio_devices=[str(x) for x in data.get("audio_devices", []) if x],
        )


def _signature(path: str) -> str:
    try:
        stat = os.stat(path)
        return "%s|%d|%d" % (os.path.normcase(path), stat.st_size, int(stat.st_mtime))
    except OSError:
        return ""


def parse_encoders(text: str) -> list[str]:
    names = []
    for line in text.splitlines():
        match = re.match(r"\s*V[\.A-Z]{5}\s+(\S+)", line)
        if match and match.group(1) in ENCODER_LABELS:
            names.append(match.group(1))
    return names


def parse_audio_devices(text: str) -> list[str]:
    devices = []
    for line in text.splitlines():
        match = re.search(r'"([^"]+)"\s+\(audio\)', line)
        if match:
            devices.append(match.group(1))
    return devices


def parse_output_size(text: str) -> tuple[int, int] | None:
    match = re.search(r"Stream #0:0.*?\b(\d{3,5})x(\d{3,5})\b", text, re.S)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None


def probe(path: str, test_encoders: bool = True) -> FfmpegCaps:
    """Inspect one ffmpeg.exe (version, ddagrab, working encoders, outputs)."""
    caps = FfmpegCaps(path=path)
    if not path or not os.path.isfile(path):
        return caps
    try:
        version = _run([path, "-hide_banner", "-version"], 10).stdout
        first = (version.splitlines() or [""])[0]
        caps.version = first.split(" Copyright")[0].strip()[:60]
        filters = _run([path, "-hide_banner", "-filters"], 10).stdout
        caps.ddagrab = " ddagrab " in filters
        caps.encoders = parse_encoders(_run([path, "-hide_banner", "-encoders"], 10).stdout)
    except Exception:
        return caps
    if test_encoders:
        for name in caps.encoders:
            args = [path, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=black:s=320x240:r=30:d=0.3"]
            if name.endswith("_qsv"):
                args += ["-vf", "format=nv12"]
            args += ["-c:v", name, "-f", "null", "-"]
            try:
                if _run(args, 20).returncode == 0:
                    caps.working.append(name)
            except Exception:
                pass
    if caps.ddagrab:
        for index in range(6):
            try:
                result = _run([
                    path, "-hide_banner", "-v", "info", "-init_hw_device", "d3d11va",
                    "-filter_complex", "ddagrab=output_idx=%d:framerate=5" % index,
                    "-frames:v", "1", "-f", "null", "-",
                ], 15)
            except Exception:
                break
            size = parse_output_size(result.stderr) if result.returncode == 0 else None
            if size is None:
                break
            caps.outputs.append(size)
    try:
        listing = _run([path, "-hide_banner", "-list_devices", "true", "-f", "dshow",
                        "-i", "dummy"], 15)
        caps.audio_devices = parse_audio_devices(listing.stderr)
    except Exception:
        pass
    return caps


def detect(explicit: str = "", refresh: bool = False) -> FfmpegCaps:
    """Find a usable ffmpeg (cached per exe size/mtime)."""
    cache = load_json(data_dir() / CAPS_FILE, {})
    cache = cache if isinstance(cache, dict) else {}
    first_seen = FfmpegCaps()
    for path in _candidates(explicit):
        if not os.path.isfile(path):
            continue
        signature = _signature(path)
        cached = cache.get(signature)
        if cached and not refresh:
            caps = FfmpegCaps.from_dict(cached)
        else:
            caps = probe(path)
            cache[signature] = caps.to_dict()
            save_json(data_dir() / CAPS_FILE, cache)
        if caps.usable:
            return caps
        if not first_seen.path:
            first_seen = caps
    return first_seen


# --------------------------------------------------------------- commands
def output_index_for(size: tuple[int, int] | None, caps: FfmpegCaps,
                     fallback: int = 0) -> int:
    """Map a monitor's physical size to ddagrab's output index."""
    if size:
        matches = [i for i, out in enumerate(caps.outputs) if tuple(out) == tuple(size)]
        if len(matches) == 1:
            return matches[0]
        if matches and 0 <= fallback < len(caps.outputs) and fallback in matches:
            return fallback
        if matches:
            return matches[0]
    if 0 <= fallback < max(1, len(caps.outputs)):
        return fallback
    return 0


def choose_encoder(config: RecorderConfig, caps: FfmpegCaps) -> str:
    if config.encoder != "auto" and config.encoder in caps.working:
        return config.encoder
    for name in AUTO_ORDER:
        if name in caps.working:
            return name
    if caps.working:
        return caps.working[0]
    raise RecorderError("This ffmpeg has no working H.264 encoder.")


def target_height(config: RecorderConfig, native: tuple[int, int] | None) -> int | None:
    if config.resolution == "native":
        return None
    height = int(config.resolution)
    if native and height >= native[1]:
        return None
    return height


def quality_args(encoder: str, quality: str, height: int, fps: int) -> list[str]:
    level = {"low": 0, "medium": 1, "high": 2, "ultra": 3, "max": 4}.get(quality, 2)
    if encoder.endswith("_nvenc"):
        cq = (32, 27, 23, 19, 15)[level]
        return ["-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(cq),
                "-b:v", "0", "-spatial-aq", "1"]
    if encoder.endswith("_qsv"):
        q = (32, 27, 23, 19, 16)[level]
        return ["-preset", "medium", "-global_quality", str(q)]
    if encoder.endswith("_amf"):
        q = (32, 27, 23, 19, 16)[level]
        return ["-quality", "quality", "-rc", "cqp", "-qp_i", str(q),
                "-qp_p", str(q), "-qp_b", str(q)]
    if encoder == "libx264":
        crf = (30, 25, 21, 18, 14)[level]
        return ["-preset", "veryfast", "-crf", str(crf)]
    # Media Foundation and anything else: a bitrate scaled to the output.
    pixels = max(1, height) * max(1, height) * 16 // 9
    mbps = pixels * fps / 1_000_000 * (0.04, 0.07, 0.11, 0.17, 0.3)[level]
    return ["-b:v", "%dk" % max(1500, int(mbps * 1000))]


def build_capture_args(caps: FfmpegCaps, config: RecorderConfig, output_index: int,
                       native: tuple[int, int] | None, encoder: str) -> list[str]:
    """Input + filter + encoder arguments shared by recording and replay."""
    height = target_height(config, native)
    gpu_path = height is None and encoder in GPU_ENCODERS
    grab = "ddagrab=output_idx=%d:framerate=%d:draw_mouse=%d" % (
        output_index, config.fps, 1 if config.draw_mouse else 0,
    )
    if gpu_path:
        chain = grab
    else:
        chain = grab + ",hwdownload,format=bgra"
        if height:
            chain += ",scale=-2:%d:flags=bicubic" % height
        chain += ",format=nv12" if encoder.endswith("_qsv") else ",format=yuv420p"
    args = [caps.path, "-hide_banner", "-loglevel", "error", "-y",
            "-init_hw_device", "d3d11va", "-filter_complex", chain + "[v]"]
    audio = bool(config.audio_device)
    if audio:
        args += ["-f", "dshow", "-audio_buffer_size", "50",
                 "-i", "audio=%s" % config.audio_device]
    args += ["-map", "[v]"]
    if audio:
        args += ["-map", "0:a"]
    out_height = height or (native[1] if native else 1080)
    args += ["-c:v", encoder] + quality_args(encoder, config.quality, out_height, config.fps)
    args += ["-g", str(max(1, config.fps * SEGMENT_SECONDS))]
    if audio:
        args += ["-c:a", "aac", "-b:a", "160k"]
    return args


def timestamped(folder: str, prefix: str, ext: str) -> Path:
    Path(folder).mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    path = Path(folder) / ("%s_%s.%s" % (prefix, stamp, ext))
    counter = 2
    while path.exists():
        path = Path(folder) / ("%s_%s_%d.%s" % (prefix, stamp, counter, ext))
        counter += 1
    return path


# --------------------------------------------------------------- processes
class _Process:
    def __init__(self, args: list[str], log_path: Path):
        self.args = args
        self.log_path = log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = open(log_path, "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=self._log,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        child_jobs.adopt(self.proc)
        self.started = time.monotonic()

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def stop(self, timeout: float = 6.0) -> int | None:
        if self.alive:
            try:
                self.proc.stdin.write(b"q")
                self.proc.stdin.flush()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        try:
            self._log.close()
        except Exception:
            pass
        return self.proc.returncode

    def error_text(self) -> str:
        try:
            self._log.flush()
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        return friendly_error(text)


BUSY_MARKERS = ("Too many open duplication sessions", "Device or resource busy",
                "DXGI_ERROR_NOT_CURRENTLY_AVAILABLE")


def capture_busy(text: str) -> bool:
    return any(marker in (text or "") for marker in BUSY_MARKERS)


def friendly_error(text: str) -> str:
    """The cause of an ffmpeg failure in plain words (not its last 3 lines)."""
    if capture_busy(text):
        return ("Windows has no free screen-capture slot. Another recorder or "
                "overlay is using it (OBS, Discord screen share, NVIDIA Instant "
                "Replay, Xbox Game Bar). Close it and try again.")
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    for marker in ("No NVENC capable devices", "OpenEncodeSessionEx failed",
                   "Error opening output", "Permission denied", "No such file",
                   "Error initializing", "Failed to", "Invalid argument"):
        for line in lines:
            if marker in line:
                return line[:300]
    return " | ".join(lines[-3:])[:400]


class Recorder:
    """Owns the recording process and the instant-replay buffer process."""

    def __init__(self, caps: FfmpegCaps | None = None):
        self.caps = caps or FfmpegCaps()
        self.record: _Process | None = None
        self.record_path: Path | None = None
        self.replay: _Process | None = None
        self.replay_dir = Path(tempfile.gettempdir()) / "7vxOptimizer" / "replay"
        self.replay_seconds = 30
        self.replay_config: RecorderConfig | None = None
        self.last_error = ""
        self._save_lock = threading.Lock()

    # ------------------------------------------------------------ helpers
    def _require(self) -> None:
        if not self.caps.path:
            raise RecorderError(
                "FFmpeg was not found. Install it (WinGet: Gyan.FFmpeg) or pick "
                "an ffmpeg.exe in Recorder settings."
            )
        if not self.caps.ddagrab:
            raise RecorderError(
                "This ffmpeg.exe is too old for Desktop Duplication capture "
                "(ddagrab). Use FFmpeg 6.0 or newer."
            )
        if not self.caps.working:
            raise RecorderError("No video encoder in this ffmpeg.exe works on this PC.")

    @property
    def recording(self) -> bool:
        return self.record is not None and self.record.alive

    @property
    def replay_running(self) -> bool:
        return self.replay is not None and self.replay.alive

    def record_elapsed(self) -> float:
        if self.record is None:
            return 0.0
        return time.monotonic() - self.record.started

    def record_size(self) -> int:
        try:
            return self.record_path.stat().st_size if self.record_path else 0
        except OSError:
            return 0

    # ------------------------------------------------------------ recording
    def start_recording(self, config: RecorderConfig, output_index: int,
                        native: tuple[int, int] | None) -> Path:
        self._require()
        if self.recording:
            raise RecorderError("Already recording.")
        encoder = choose_encoder(config, self.caps)
        path = timestamped(config.folder, "7vx", config.container)
        args = build_capture_args(self.caps, config, output_index, native, encoder)
        if config.limit_minutes:
            args += ["-t", str(int(config.limit_minutes) * 60)]
        if config.container == "mp4":
            args += ["-movflags", "+faststart"]
        args.append(str(path))
        self.record = self._launch(args, "recorder.log")
        if self.record is None:
            raise RecorderError("Recording did not start: %s" % self.last_error)
        self.record_path = path
        return path

    def _launch(self, args: list[str], log_name: str) -> "_Process | None":
        """Start a capture; if Windows has no free capture slot, give back the
        one the FPS counter holds and try once more."""
        for attempt in range(2):
            proc = _Process(args, data_dir() / "logs" / log_name)
            time.sleep(0.6)
            if proc.alive:
                return proc
            raw = ""
            try:
                proc._log.flush()
                raw = proc.log_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                pass
            self.last_error = proc.error_text() or "ffmpeg exited at once"
            proc.stop()
            if attempt == 0 and capture_busy(raw):
                try:
                    from . import frame_counter
                    frame_counter.shared().stop()
                except Exception:
                    pass
                time.sleep(0.4)
                continue
            break
        return None

    def stop_recording(self) -> Path | None:
        if self.record is None:
            return None
        code = self.record.stop()
        path = self.record_path
        error = self.record.error_text()
        self.record = None
        if path is None or not path.exists() or path.stat().st_size == 0:
            self.last_error = error or "ffmpeg ended with code %s" % code
            return None
        return path

    def poll_recording(self) -> Path | None:
        """Return the file once a time-limited recording ends by itself."""
        if self.record is not None and not self.record.alive:
            return self.stop_recording()
        return None

    # ------------------------------------------------------------ replay
    def start_replay(self, config: RecorderConfig, output_index: int,
                     native: tuple[int, int] | None) -> None:
        self._require()
        if self.replay_running:
            return
        encoder = choose_encoder(config, self.caps)
        shutil.rmtree(self.replay_dir, ignore_errors=True)
        self.replay_dir.mkdir(parents=True, exist_ok=True)
        self.replay_seconds = int(config.replay_seconds)
        wrap = self.replay_seconds // SEGMENT_SECONDS + 3
        args = build_capture_args(self.caps, config, output_index, native, encoder)
        args += [
            "-f", "segment", "-segment_time", str(SEGMENT_SECONDS),
            "-segment_wrap", str(wrap), "-segment_format", "mpegts",
            "-reset_timestamps", "1",
            str(self.replay_dir / "seg%03d.ts"),
        ]
        self.replay = self._launch(args, "replay.log")
        if self.replay is None:
            raise RecorderError("Instant replay did not start: %s" % self.last_error)
        self.replay_config = config

    def stop_replay(self) -> None:
        if self.replay is not None:
            self.replay.stop()
            self.replay = None
        shutil.rmtree(self.replay_dir, ignore_errors=True)

    def buffered_seconds(self) -> float:
        if not self.replay_running:
            return 0.0
        return min(float(self.replay_seconds), time.monotonic() - self.replay.started)

    def save_replay(self, folder: str, container: str = "mp4",
                    seconds: int | None = None) -> Path:
        """Join the newest buffered segments into one file (no re-encode)."""
        if not self.replay_running:
            raise RecorderError("Instant replay is off. Turn it on first.")
        if not self._save_lock.acquire(blocking=False):
            raise RecorderError("A replay is already being saved.")
        try:
            wanted = int(seconds or self.replay_seconds)
            segments = sorted(
                (p for p in self.replay_dir.glob("seg*.ts") if p.stat().st_size > 0),
                key=lambda p: p.stat().st_mtime,
            )
            if not segments:
                raise RecorderError("The replay buffer is still empty - wait a moment.")
            count = wanted // SEGMENT_SECONDS + 1
            chosen = segments[-count:]
            listing = self.replay_dir / ("concat_%d.txt" % int(time.time() * 1000))
            listing.write_text(
                "".join("file '%s'\n" % str(p).replace("'", "'\\''") for p in chosen),
                encoding="utf-8",
            )
            path = timestamped(folder, "7vx_replay", container)
            args = [self.caps.path, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy"]
            if container == "mp4":
                args += ["-movflags", "+faststart"]
            args.append(str(path))
            result = _run(args, 60)
            try:
                listing.unlink()
            except OSError:
                pass
            if result.returncode != 0 or not path.exists():
                raise RecorderError(
                    "Saving the replay failed: %s" % (result.stderr.strip()[-300:] or result.returncode)
                )
            return path
        finally:
            self._save_lock.release()

    # ------------------------------------------------------------ screenshot
    def screenshot(self, folder: str, output_index: int) -> Path:
        self._require()
        path = timestamped(folder, "7vx_shot", "png")
        result = _run([
            self.caps.path, "-hide_banner", "-loglevel", "error", "-y",
            "-init_hw_device", "d3d11va", "-filter_complex",
            "ddagrab=output_idx=%d:framerate=10,hwdownload,format=bgra" % output_index,
            "-frames:v", "1", str(path),
        ], 20)
        if result.returncode != 0 or not path.exists():
            raise RecorderError("Screenshot failed: %s" % result.stderr.strip()[-300:])
        return path

    def shutdown(self) -> None:
        try:
            self.stop_recording()
        except Exception:
            pass
        try:
            self.stop_replay()
        except Exception:
            pass


def describe_caps(caps: FfmpegCaps) -> str:
    if not caps.path:
        return "FFmpeg not found"
    parts = [caps.version.replace("ffmpeg version ", "FFmpeg ") or "FFmpeg"]
    if not caps.ddagrab:
        parts.append("no ddagrab (too old)")
    if caps.working:
        parts.append(", ".join(ENCODER_LABELS.get(e, e) for e in caps.working[:3]))
    return " - ".join(parts)


def caps_json(caps: FfmpegCaps) -> str:
    return json.dumps(caps.to_dict(), indent=2)
