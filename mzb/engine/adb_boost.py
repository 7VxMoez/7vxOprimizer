"""Real in-VM Android boost commands applied through the normal ADB shell.

The user selects the boosts once; the selection is stored in settings and the
ADB Boost page can launch GameLoop and apply the selection as soon as the
emulator's ADB endpoint comes online.

Every command is a documented Android ``settings`` / ``getprop`` / ``cmd`` /
``am`` command.  Android builds differ, so unsupported commands are reported as
failed or unsupported instead of being presented as success.  No root, no
invented properties and no anti-cheat changes are used.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..core.adb import AdbError, DeviceSession

PACKAGE = "com.tencent.ig"


class BoostError(Exception):
    """A friendly, user-facing ADB boost error."""


@dataclass(frozen=True)
class BoostCommand:
    command: str
    timeout: int = 25
    verify: str = ""
    expected: str = ""
    optional: bool = False
    note: str = ""
    preflight: str = ""


@dataclass(frozen=True)
class Boost:
    id: str
    title: str
    category: str
    description: str
    commands: tuple[BoostCommand, ...]


@dataclass
class BoostResult:
    boost_id: str
    ok: bool
    detail: str
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _sett(cmd: str, verify: str, expected: str,
          optional: bool = False, note: str = "",
          preflight: str = "") -> BoostCommand:
    return BoostCommand(cmd, verify=verify, expected=expected,
                        optional=optional, note=note, preflight=preflight)


def _setp(cmd: str, verify: str, expected: str,
          optional: bool = False, note: str = "",
          preflight: str = "") -> BoostCommand:
    return BoostCommand(cmd, verify=verify, expected=expected,
                        optional=optional, note=note, preflight=preflight)


BOOSTS: tuple[Boost, ...] = (
    Boost(
        "compositor_240",
        "240Hz Compositor & Frame Pacing",
        "DISPLAY",
        "Requests the VM's minimum and peak refresh rate at 240Hz. If the "
        "Android build exposes a lower panel mode, Android clamps the request; "
        "no frame-rate number is invented.",
        (
            _sett("settings put system min_refresh_rate 240.0",
                  "settings get system min_refresh_rate", "240"),
            _sett("settings put system peak_refresh_rate 240.0",
                  "settings get system peak_refresh_rate", "240"),
        ),
    ),
    Boost(
        "hyper_input",
        "Hyper Input (low-latency touch)",
        "INPUT",
        "Reduces Android's long-press/multi-press timing thresholds and turns "
        "off touch sounds and haptic feedback overhead. It does not change "
        "movement speed or bypass server validation.",
        (
            _sett("settings put system sound_effects_enabled 0",
                  "settings get system sound_effects_enabled", "0"),
            _sett("settings put system haptic_feedback_enabled 0",
                  "settings get system haptic_feedback_enabled", "0"),
            _sett("settings put secure long_press_timeout 300",
                  "settings get secure long_press_timeout", "300"),
            _sett("settings put secure multi_press_timeout 300",
                  "settings get secure multi_press_timeout", "300"),
            _sett("settings put secure touch_blocking_period 0",
                  "settings get secure touch_blocking_period", "0",
                  optional=True),
        ),
    ),
    Boost(
        "zero_animations",
        "Zero Animations",
        "SYSTEM",
        "Sets all three Android animation scales to zero. Menus and "
        "transitions become immediate; the setting is fully reversible from "
        "the Android Settings app.",
        (
            _sett("settings put global window_animation_scale 0",
                  "settings get global window_animation_scale", "0"),
            _sett("settings put global transition_animation_scale 0",
                  "settings get global transition_animation_scale", "0"),
            _sett("settings put global animator_duration_scale 0",
                  "settings get global animator_duration_scale", "0"),
        ),
    ),
    Boost(
        "sustained_performance",
        "Sustained Performance Mode",
        "POWER",
        "Clears battery saver/dynamic power saving, turns on Android's "
        "sustained performance setting and requests fixed performance mode "
        "where the VM supports it.",
        (
            _sett("settings put global low_power 0",
                  "settings get global low_power", "0"),
            _sett("settings put global adaptive_battery_management_enabled 0",
                  "settings get global adaptive_battery_management_enabled", "0"),
            _sett("settings put global dynamic_power_savings_enabled 0",
                  "settings get global dynamic_power_savings_enabled", "0",
                  optional=True),
            _sett("settings put global sustained_performance_mode 1",
                  "settings get global sustained_performance_mode", "1",
                  optional=True),
            BoostCommand("cmd power set-fixed-performance-mode-enabled true",
                         optional=True, timeout=25),
        ),
    ),
    Boost(
        "gpu_render_tune",
        "GPU Render Tune (HWUI)",
        "GPU",
        "Sets Android's HWUI renderer to SkiaGL, requests the render thread "
        "and buffer-age path, and disables HWUI VSync where the build exposes "
        "those debug properties.",
        (
            _setp("setprop debug.hwui.renderer skiagl",
                  "getprop debug.hwui.renderer", "skiagl"),
            _setp("setprop debug.hwui.render_thread 1",
                  "getprop debug.hwui.render_thread", "1", optional=True),
            _setp("setprop debug.hwui.use_buffer_age 1",
                  "getprop debug.hwui.use_buffer_age", "1", optional=True),
            _setp("setprop debug.hwui.disable_vsync true",
                  "getprop debug.hwui.disable_vsync", "true", optional=True),
        ),
    ),
    Boost(
        "network_tcp",
        "Network TCP Tune",
        "NETWORK",
        "Disables background Wi-Fi scanning and wake-up scanning so Android "
        "does not periodically disturb the connection. Kernel TCP buffer "
        "resizing requires root, so this tool does not pretend to change it.",
        (
            _sett("settings put global wifi_scan_always_enabled 0",
                  "settings get global wifi_scan_always_enabled", "0"),
            _sett("settings put global wifi_wakeup_enabled 0",
                  "settings get global wifi_wakeup_enabled", "0",
                  optional=True),
            _sett("settings put global wifi_scan_throttle_enabled 0",
                  "settings get global wifi_scan_throttle_enabled", "0",
                  optional=True),
        ),
    ),
    Boost(
        "game_foreground",
        "Game Foreground Lock",
        "GAME",
        "Marks PUBG Mobile as an active standby app, whitelists it from Doze "
        "and requests Android's performance game mode on builds that provide "
        "the Game Mode API.",
        (
            BoostCommand(
                "cmd game set --mode performance --user current " + PACKAGE,
                verify="cmd game get --user current " + PACKAGE,
                expected="performance", optional=True, timeout=30,
            ),
            BoostCommand(
                "am set-standby-bucket %s active" % PACKAGE,
                verify="am get-standby-bucket " + PACKAGE,
                expected="active", timeout=25,
            ),
            BoostCommand("cmd deviceidle whitelist +" + PACKAGE, timeout=25),
        ),
    ),
    Boost(
        "memory_runtime",
        "Memory & Runtime (Dalvik/GC)",
        "RUNTIME",
        "Precompiles PUBG Mobile's dex code ahead of time so the Android "
        "runtime does less JIT work during a match. This can take a minute; "
        "no memory or GC value is fabricated.",
        (
            BoostCommand("cmd package compile -m speed -f " + PACKAGE,
                         timeout=240),
        ),
    ),
    Boost(
        "prematch_memory",
        "Pre-Match Memory Lock",
        "MEMORY",
        "Runs Android's real background-process cleanup (am kill-all) so "
        "cached apps release RAM before a match starts. Run it while you are "
        "in the lobby, not during a match.",
        (
            BoostCommand("am kill-all", timeout=30),
        ),
    ),
    Boost(
        "storage_dex",
        "Storage & Dex",
        "STORAGE",
        "Runs Android's background dex optimization job so apps and assets "
        "are pre-compiled. The first run can take several minutes.",
        (
            BoostCommand("cmd package bg-dexopt-job", timeout=300),
        ),
    ),
    Boost(
        "updatable_driver",
        "Updatable Game Driver",
        "GPU",
        "Opts the VM into Android's updatable game-driver path and dynamic "
        "GPU boost on builds that expose those global settings.",
        (
            _sett("settings put global updatable_driver_all_apps 1",
                  "settings get global updatable_driver_all_apps", "1"),
            _sett("settings put global updatable_driver_production_opt_in 1",
                  "settings get global updatable_driver_production_opt_in",
                  "1", optional=True),
        ),
    ),
    Boost(
        "low_latency_audio",
        "Low-Latency Audio",
        "AUDIO",
        "Asks Android to disable compressed audio offload/deep buffering so "
        "gunfire and footsteps can be mixed with less buffering. Some builds "
        "only apply this after a restart.",
        (
            _setp("setprop audio.offload.disable 1",
                  "getprop audio.offload.disable", "1"),
            _setp("setprop audio.deep_buffer.media 0",
                  "getprop audio.deep_buffer.media", "0", optional=True),
        ),
    ),
    Boost(
        "vibrance",
        "Vibrance (color pop)",
        "DISPLAY",
        "Requests the VM's vivid display color mode where the Android build "
        "exposes one. If no color-mode setting exists, the result is reported "
        "as unsupported instead of pretending to change the screen.",
        (
            _sett("settings put system display_color_mode 1",
                  "settings get system display_color_mode", "1",
                  preflight="settings get system display_color_mode"),
            _sett("settings put system screen_color_enhance 1",
                  "settings get system screen_color_enhance", "1",
                  optional=True,
                  preflight="settings get system screen_color_enhance"),
        ),
    ),
)

BOOST_MAP = {boost.id: boost for boost in BOOSTS}
ALL_IDS = tuple(boost.id for boost in BOOSTS)
DEFAULT_SELECTED: tuple[str, ...] = ()


def selected_from_state(state) -> list[str]:
    raw = state.get("adb_boost_selected", [])
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if str(item) in BOOST_MAP]


def _clean_text(text: str) -> str:
    return " ".join((text or "").strip().splitlines()[-2:])[:280]


def _has_error(text: str) -> bool:
    low = (text or "").lower()
    return any(token in low for token in (
        "error:", "unknown command", "unknown option", "usage:",
        "not found", "exception", "permission denied", "failed",
    ))


def _verify_command(session: DeviceSession, command: BoostCommand) -> tuple[bool, str]:
    if not command.verify:
        return True, ""
    try:
        rc, out, err = session.shell_result(command.verify, timeout=20)
    except (AdbError, Exception) as exc:
        return False, "verification failed: %s" % _clean_text(str(exc))
    text = (out or err or "").strip()
    if rc != 0:
        return False, "verification returned an ADB error: %s" % _clean_text(text)
    if command.expected:
        actual = text.lower()
        expected = command.expected.lower()
        if not actual.startswith(expected):
            return False, "read back %r (expected %r)" % (
                text[:120], command.expected,
            )
    return True, text


def apply_boost(session: DeviceSession, boost: Boost, progress=None) -> BoostResult:
    """Apply one boost and return the real per-command result."""
    if not session.connected or not session.serial:
        raise BoostError(
            "No Android device is connected. Launch GameLoop and connect ADB "
            "first."
        )
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []
    for command in boost.commands:
        if progress:
            progress(boost.title + ": " + command.command)
        if command.preflight:
            try:
                prc, pout, perr = session.shell_result(command.preflight,
                                                       timeout=20)
            except Exception as exc:
                prc, pout, perr = 1, "", str(exc)
            probe = (pout or perr or "").strip().lower()
            if prc != 0 or not probe or probe in ("null", "undefined"):
                message = ("%s -> not exposed by this Android build (%r)"
                           % (command.command,
                              _clean_text(pout or perr or "null")))
                if command.optional:
                    warnings.append(message)
                else:
                    failed.append(message)
                continue
        try:
            rc, out, err = session.shell_result(command.command,
                                                timeout=command.timeout)
        except Exception as exc:
            failed.append("%s -> %s" % (command.command, _clean_text(str(exc))))
            continue
        text = (out + "\n" + err).strip()
        if rc != 0 or _has_error(text):
            message = "%s -> %s" % (
                command.command, _clean_text(text) or "command failed",
            )
            if command.optional:
                warnings.append(message)
            else:
                failed.append(message)
            continue
        ok, detail = _verify_command(session, command)
        if not ok:
            message = "%s -> %s" % (command.command, detail)
            if command.optional:
                warnings.append(message)
            else:
                failed.append(message)
            continue
        passed.append(command.command)
        if command.note and progress:
            progress(command.note)

    if failed:
        return BoostResult(
            boost.id, False,
            "%d command%s applied, %d failed." % (
                len(passed), "" if len(passed) == 1 else "s", len(failed),
            ),
            passed, failed, warnings,
        )
    if warnings:
        return BoostResult(
            boost.id, True,
            "%d command%s applied; optional settings were not exposed by this "
            "Android build." % (len(passed), "" if len(passed) == 1 else "s"),
            passed, failed, warnings,
        )
    return BoostResult(
        boost.id, True,
        "%d command%s completed; stored values were read back." % (
            len(passed), "" if len(passed) == 1 else "s",
        ),
        passed, failed, warnings,
    )


def apply_selected(session: DeviceSession, ids: list[str],
                   progress=None) -> list[BoostResult]:
    if not session.connected or not session.serial:
        raise BoostError("No ADB device is connected.")
    selected = [i for i in ids if i in BOOST_MAP]
    if not selected:
        raise BoostError("Select at least one Android boost first.")
    results: list[BoostResult] = []
    for boost_id in selected:
        results.append(apply_boost(session, BOOST_MAP[boost_id], progress=progress))
    return results


def summary(results: list[BoostResult]) -> tuple[int, int]:
    ok = sum(1 for r in results if r.ok)
    return ok, len(results)
