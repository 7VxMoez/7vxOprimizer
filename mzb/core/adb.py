"""Minimal, real ADB client for the MOEZ Active.sav editor.

We call the platform-tools ``adb.exe`` directly instead of bundling a Python
adb wrapper.  That keeps the connection behaviour identical to Android Studio,
avoids adb-version conflicts, and makes every operation auditable.

No serial number is hardcoded: the first authorized device is used, or the
last device remembered in settings when it is still online.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .utils import CREATE_NO_WINDOW, data_dir

PACKAGE = "com.tencent.ig"
ACTIVE_SAV_REMOTE = (
    "/sdcard/Android/data/%s/files/UE4Game/ShadowTrackerExtra/"
    "ShadowTrackerExtra/Saved/SaveGames/Active.sav" % PACKAGE
)
DEFAULT_TIMEOUT = 25
PULL_TIMEOUT = 90
PUSH_TIMEOUT = 90
# GameLoop's Android VM exposes ADB on the standard emulator port. It is not
# listed by `adb devices` until the server is told to connect to it.
GAMELOOP_ADB_ENDPOINTS = ("127.0.0.1:5555",)


class AdbError(Exception):
    """A friendly, user-facing ADB / device error."""


@dataclass
class DeviceInfo:
    serial: str
    state: str = "unknown"
    model: str = ""
    manufacturer: str = ""
    android: str = ""
    sdk: str = ""
    product: str = ""
    transport: str = ""

    @property
    def display_name(self) -> str:
        bits = [b for b in (self.manufacturer, self.model) if b]
        return " ".join(bits) if bits else (self.model or self.serial)

    @property
    def details(self) -> str:
        bits = [self.display_name]
        if self.android:
            bits.append("Android %s" % self.android)
        if self.serial:
            bits.append(self.serial)
        return " · ".join(bits)


def _kill_adb_server(adb_path: str = "") -> None:
    """Recover a wedged / version-mismatched adb server.

    Prefer a clean ``adb kill-server`` so GameLoop's own adb client is not
    force-killed.  Only fall back to taskkill when the server does not respond.
    """
    if adb_path:
        try:
            result = subprocess.run(
                [adb_path, "kill-server"],
                capture_output=True, timeout=10,
                creationflags=CREATE_NO_WINDOW,
            )
            if result.returncode == 0:
                return
        except Exception:
            pass
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "adb.exe"],
            capture_output=True, timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def _gameloop_running() -> bool:
    """True when GameLoop's Android VM is actually running."""
    try:
        from . import gameloop
        return gameloop.is_running()
    except Exception:
        return False


def _gameloop_adb_disabled() -> bool:
    """Read GameLoop's own ADB switch without changing it."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Tencent\MobileGamePC",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AdbDisable")
            return int(value) == 1
    except Exception:
        return False


def _candidate_paths(override: str = "") -> list[str]:
    out: list[str] = []

    def add(value: str | None):
        if not value:
            return
        value = os.path.expandvars(os.path.expanduser(value.strip().strip('"')))
        if value and value not in out:
            out.append(value)

    add(override)
    add(os.environ.get("MOEZ_ADB"))
    add(os.environ.get("ADB_PATH"))
    add(shutil.which("adb"))

    local = os.environ.get("LOCALAPPDATA")
    user = os.environ.get("USERPROFILE")
    if local:
        add(os.path.join(local, "Android", "Sdk", "platform-tools", "adb.exe"))
    if user:
        add(os.path.join(user, "AppData", "Local", "Android", "Sdk",
                         "platform-tools", "adb.exe"))
    add(r"C:\Android\platform-tools\adb.exe")
    add(r"C:\platform-tools\adb.exe")
    # GameLoop / Tencent emulator
    add(r"C:\Program Files\TxGameAssistant\ui\adb.exe")
    add(r"C:\Program Files (x86)\TxGameAssistant\ui\adb.exe")
    # Common emulator installs
    add(r"C:\LDPlayer\LDPlayer9\adb.exe")
    add(r"C:\LDPlayer\LDPlayer4.0\adb.exe")
    add(r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe")
    return out


def locate_adb(override: str = "") -> str:
    """Return a working adb.exe path, or raise a helpful AdbError.

    An explicit override is validated on its own. We never silently fall back
    to a different adb.exe when the user chose one in Settings.
    """
    override = os.path.expandvars(
        os.path.expanduser((override or "").strip().strip('"'))
    )
    if override:
        if not os.path.isfile(override):
            raise AdbError(
                "The ADB path set in Settings does not exist:\n%s\n\n"
                "Choose your platform-tools\\adb.exe or clear the override."
                % override
            )
        try:
            p = subprocess.run(
                [override, "version"], capture_output=True, text=True,
                errors="replace", timeout=10, creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            raise AdbError(
                "The ADB path set in Settings could not be started:\n%s\n\n%s"
                % (override, exc)
            )
        if p.returncode != 0:
            raise AdbError(
                "The ADB path set in Settings is not a working adb.exe:\n%s\n\n%s"
                % (override, (p.stderr or p.stdout or "").strip())
            )
        return override

    tried = []
    for path in _candidate_paths():
        if not path or not os.path.isfile(path):
            continue
        tried.append(path)
        try:
            p = subprocess.run(
                [path, "version"], capture_output=True, text=True,
                errors="replace", timeout=10, creationflags=CREATE_NO_WINDOW,
            )
            if p.returncode == 0:
                return path
        except Exception:
            continue

    if tried:
        raise AdbError(
            "adb.exe was found but would not start:\n%s\n\n"
            "Try reinstalling Android SDK Platform-Tools." % "\n".join(tried[:4])
        )
    raise AdbError(
        "adb.exe was not found.\n\n"
        "Install Android SDK Platform-Tools and add its folder to PATH, or set "
        "the full path to adb.exe in Settings → Connection.\n"
        "Typical path: %LOCALAPPDATA%\\Android\\Sdk\\platform-tools\\adb.exe"
    )


def _friendly(text: str) -> str:
    low = (text or "").lower()
    if "unauthorized" in low:
        return (
            "The device is not authorized for USB debugging.\n\n"
            "Unlock the phone, tap Allow on the 'Allow USB debugging?' prompt, "
            "tick 'Always allow from this computer', then press Connect again."
        )
    if "offline" in low:
        return (
            "The device is offline.\n\n"
            "Unplug and reconnect the USB cable, unlock the phone, then press "
            "Connect again."
        )
    if "no devices" in low or "device not found" in low:
        return (
            "No Android device detected.\n\n"
            "GameLoop: start the VM from the GameLoop Launcher page, wait for "
            "Android to finish booting, then press Connect again. The editor "
            "automatically connects to GameLoop's 127.0.0.1:5555 ADB endpoint "
            "when the VM is running.\n\n"
            "Phone: connect it by USB, enable Developer options → USB debugging, "
            "and accept the RSA authorization prompt."
        )
    if "more than one device" in low:
        return "More than one Android device is connected. Disconnect the extra device."
    if "permission denied" in low:
        return (
            "ADB was refused access to the save file.\n\n"
            "Close PUBG Mobile and check that USB debugging is authorized. "
            "On Android 11+ some app-specific folders are protected; this tool "
            "does not use root and will not bypass those protections."
        )
    if "cannot connect to daemon" in low or "failed to start daemon" in low:
        return (
            "The ADB daemon (server) could not start.\n\n"
            "GameLoop or another Android tool may already be using adb.exe on "
            "port 5037. Close other Android tools, then press Connect again. "
            "If GameLoop was just killed, open the GameLoop Launcher page and "
            "press “Start daemon”, then reconnect."
        )
    return (text or "ADB command failed.").strip()


@dataclass
class DeviceSession:
    """ADB connection plus the state shown in the editor."""

    adb_path_override: str = ""
    serial: str = ""
    adb_path: str = ""
    adb_version: str = ""
    info: DeviceInfo | None = None
    connected: bool = False
    package_found: bool = False
    save_exists: bool = False
    save_access_error: str = ""
    game_running: bool = False
    last_error: str = ""
    _last_probe: float = field(default=0.0, repr=False)

    # ------------------------------------------------------------------ adb plumbing
    def _invoke(self, args: list[str], timeout: int = DEFAULT_TIMEOUT):
        p = subprocess.run(
            [self.adb_path] + args,
            capture_output=True, text=True, errors="replace",
            timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()

    def _run(self, args: list[str], timeout: int = DEFAULT_TIMEOUT):
        rc, out, err = self._invoke(args, timeout)
        combined = (out + "\n" + err).lower()
        if rc != 0 and (
            "adb server version" in combined
            or "cannot connect to daemon" in combined
            or "failed to start daemon" in combined
        ):
            _kill_adb_server(self.adb_path)
            time.sleep(1.0)
            rc, out, err = self._invoke(args, timeout)
        return rc, out, err

    def _require_adb(self) -> None:
        if not self.adb_path:
            self.adb_path = locate_adb(self.adb_path_override)
            try:
                rc, out, _ = self._invoke(["version"], timeout=10)
                if rc == 0:
                    for line in out.splitlines():
                        if "version" in line.lower():
                            self.adb_version = line.strip()
                            break
            except Exception:
                pass
        if not os.path.isfile(self.adb_path):
            self.adb_path = locate_adb(self.adb_path_override)

    # ------------------------------------------------------------------ devices
    def list_devices(self) -> list[DeviceInfo]:
        self._require_adb()
        rc, out, err = self._run(["devices", "-l"], timeout=DEFAULT_TIMEOUT)
        if rc != 0:
            raise AdbError(_friendly(err or out))
        devices: list[DeviceInfo] = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            attrs = {}
            for part in parts[2:]:
                if ":" in part:
                    key, val = part.split(":", 1)
                    attrs[key] = val
            devices.append(DeviceInfo(
                serial=parts[0], state=parts[1],
                model=attrs.get("model", "").replace("_", " "),
                product=attrs.get("product", "").replace("_", " "),
                transport=attrs.get("transport_id", ""),
            ))
        return devices

    def _connect_emulator_endpoints(self, note,
                                    wait_seconds: float = 0.0) -> list[DeviceInfo]:
        """Connect to GameLoop's local ADB port if its VM is running.

        GameLoop does not advertise 127.0.0.1:5555 to `adb devices`; MK-style
        tools connect to that endpoint explicitly. We do the same, but only
        when a real GameLoop emulator process exists.

        A cold GameLoop boot can take longer than the emulator process takes to
        appear. ``wait_seconds`` lets the optimized-launch path poll the port
        while Android finishes booting, instead of failing on the first attempt.
        """
        if not _gameloop_running():
            return []
        if _gameloop_adb_disabled():
            raise AdbError(
                "GameLoop is running, but ADB is disabled in GameLoop's own "
                "settings (AdbDisable = 1).\n\n"
                "Open GameLoop settings and enable ADB, restart the VM, then "
                "press Connect again."
            )

        note("GameLoop is running. Connecting to its ADB endpoint…")
        deadline = time.monotonic() + max(0.0, float(wait_seconds))
        announced_wait = False
        attempt = 0
        # Keep a hard attempt cap so a mocked clock/sleep cannot spin forever.
        while attempt < 30:
            attempt += 1
            for endpoint in GAMELOOP_ADB_ENDPOINTS:
                try:
                    rc, out, err = self._run(["connect", endpoint], timeout=15)
                except Exception as exc:
                    if attempt == 1:
                        note("Could not connect to %s: %s" % (endpoint, exc))
                    continue
                text = (out + "\n" + err).strip()
                low = text.lower()
                if "unable" in low or "failed" in low or "cannot" in low:
                    if attempt == 1 or attempt % 5 == 0:
                        note("GameLoop ADB endpoint %s did not accept the "
                             "connection." % endpoint)
                    continue
                if "connected" in low or rc == 0:
                    note("ADB connected to GameLoop at %s." % endpoint)
                    time.sleep(0.4)
                    devices = self.list_devices()
                    if any(d.state == "device" for d in devices):
                        return devices
                    if attempt == 1 or attempt % 5 == 0:
                        note("GameLoop endpoint %s is connected but not "
                             "online yet." % endpoint)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if not announced_wait:
                note("Waiting for GameLoop's Android boot to finish…")
                announced_wait = True
            time.sleep(min(3.0, max(0.2, remaining)))
        return []

    def connect(self, progress=None, prefer_serial: str = "",
                wait_for_emulator: float = 0.0) -> DeviceInfo:
        """Find and authorize a device, then verify PUBG Mobile is installed."""
        def note(msg):
            if progress:
                progress(msg)

        note("Locating adb.exe…")
        self._require_adb()
        note("Checking connected devices…")
        devices = self.list_devices()
        if not any(d.state == "device" for d in devices) and not any(
            d.state == "unauthorized" for d in devices
        ):
            extra = self._connect_emulator_endpoints(
                note, wait_seconds=wait_for_emulator,
            )
            if extra:
                devices = extra
        if not devices:
            if _gameloop_running():
                raise AdbError(
                    "GameLoop is running, but its ADB endpoint is not online "
                    "yet.\n\n"
                    "Wait for Android to finish booting and press Connect again. "
                    "If it still fails, make sure ADB is enabled in GameLoop "
                    "settings and restart the VM from the GameLoop Launcher page."
                )
            raise AdbError(_friendly("no devices"))

        online = [d for d in devices if d.state == "device"]
        if not online:
            states = {d.state for d in devices}
            if "unauthorized" in states:
                raise AdbError(_friendly("unauthorized"))
            if "offline" in states:
                raise AdbError(_friendly("offline"))
            raise AdbError(_friendly("; ".join(d.state for d in devices)))

        preferred = prefer_serial or self.serial
        chosen = next((d for d in online if d.serial == preferred), online[0])
        self.serial = chosen.serial
        self.info = chosen
        note("Using %s…" % chosen.serial)

        # Device properties give the UI a real name instead of a serial number.
        props = {}
        for key, prop in (
            ("manufacturer", "ro.product.manufacturer"),
            ("model", "ro.product.model"),
            ("android", "ro.build.version.release"),
            ("sdk", "ro.build.version.sdk"),
        ):
            try:
                props[key] = self.shell("getprop %s" % prop, timeout=10, check=False).strip()
            except Exception:
                props[key] = ""
        chosen.manufacturer = props.get("manufacturer") or chosen.manufacturer
        chosen.model = props.get("model") or chosen.model
        chosen.android = props.get("android") or chosen.android
        chosen.sdk = props.get("sdk") or chosen.sdk

        note("Waiting for the device to finish booting…")
        boot_deadline = time.time() + 20
        booted = False
        while time.time() < boot_deadline:
            try:
                boot = self.shell("getprop sys.boot_completed", timeout=10,
                                  check=False).strip()
            except AdbError:
                boot = ""
            if boot == "1":
                booted = True
                break
            time.sleep(0.5)
        if not booted:
            # A few emulators do not expose sys.boot_completed. The package
            # check below is the real test; do not fail a working device early.
            note("Boot flag was not reported; checking the package instead…")

        note("Checking PUBG Mobile (%s)…" % PACKAGE)
        packages = self.shell("pm list packages %s" % PACKAGE, check=False)
        self.package_found = any(
            line.strip() == "package:%s" % PACKAGE for line in packages.splitlines()
        )
        if not self.package_found:
            raise AdbError(
                "PUBG Mobile Global (%s) is not installed on this device.\n\n"
                "Install PUBG Mobile from the Play Store, launch it once, then "
                "press Connect again." % PACKAGE
            )

        self.connected = True
        self.last_error = ""
        self.refresh(progress=note, verify_device=False)
        note("Connected to %s." % chosen.display_name)
        return chosen

    def refresh(self, progress=None, verify_device: bool = True) -> dict:
        """Refresh save/game/package flags. Raises if the device disappeared."""
        if not self.connected:
            raise AdbError("Not connected to a device. Press Connect first.")
        if verify_device:
            devices = self.list_devices()
            if not any(d.serial == self.serial and d.state == "device" for d in devices):
                self.disconnect()
                raise AdbError(
                    _friendly("device offline") +
                    "\n\nThe device is no longer available; press Connect again."
                )
        if progress:
            progress("Checking PUBG Mobile…")
        packages = self.shell("pm list packages %s" % PACKAGE, check=False)
        self.package_found = any(
            line.strip() == "package:%s" % PACKAGE for line in packages.splitlines()
        )
        if progress:
            progress("Checking Active.sav…")
        self.save_exists = self._remote_file_exists()
        if progress:
            progress("Checking game status…")
        self.game_running = self.is_game_running()
        return {
            "serial": self.serial,
            "package_found": self.package_found,
            "save_exists": self.save_exists,
            "save_access_error": self.save_access_error,
            "game_running": self.game_running,
        }

    def disconnect(self) -> None:
        self.connected = False
        self.info = None
        self.package_found = False
        self.save_exists = False
        self.save_access_error = ""
        self.game_running = False
        self.serial = ""

    # ------------------------------------------------------------------ shell
    def shell(self, cmd: str, timeout: int = DEFAULT_TIMEOUT, check: bool = True) -> str:
        if not self.serial:
            raise AdbError("No device is selected.")
        rc, out, err = self._run(["-s", self.serial, "shell", cmd], timeout=timeout)
        if check and rc != 0:
            raise AdbError(_friendly(err or out))
        return out

    def shell_result(self, cmd: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[int, str, str]:
        """Run a shell command and return its real exit code/stdout/stderr.

        Android's shell often returns 0 even for an unsupported ``cmd`` verb, so
        callers should also inspect the text.  This method never raises for a
        non-zero command exit; the Boost page needs to show partial/failed
        results instead of pretending every Android build supports every knob.
        """
        if not self.serial:
            raise AdbError("No device is selected.")
        return self._run(["-s", self.serial, "shell", cmd], timeout=timeout)

    def _remote_file_exists(self) -> bool:
        self.save_access_error = ""
        command = (
            "if [ -f %s ]; then echo MOEZ_FOUND; else echo MOEZ_MISSING; fi"
            % _quote(ACTIVE_SAV_REMOTE)
        )
        try:
            rc, out, err = self._run(
                ["-s", self.serial, "shell", command], timeout=15,
            )
        except Exception as exc:
            self.save_access_error = str(exc)
            return False
        combined = (out + "\n" + err)
        if "permission denied" in combined.lower():
            self.save_access_error = _friendly(combined)
            return False
        if rc != 0 and err.strip():
            self.save_access_error = _friendly(err)
            return False
        return "MOEZ_FOUND" in out and "MOEZ_MISSING" not in out

    def is_game_running(self) -> bool:
        try:
            rc, out, err = self._run(
                ["-s", self.serial, "shell", "pidof %s" % PACKAGE], timeout=12
            )
            if rc == 0 and out.strip():
                return True
        except Exception:
            pass
        try:
            out = self.shell(
                "ps -A 2>/dev/null | grep -F %s | grep -v grep" % PACKAGE,
                timeout=12, check=False,
            )
            return PACKAGE in out
        except AdbError:
            return False

    # ------------------------------------------------------------------ file transfer
    def _temp_path(self, suffix: str = ".sav") -> str:
        work = Path(data_dir()) / "active_work"
        work.mkdir(parents=True, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix="moez_", suffix=suffix, dir=str(work))
        os.close(fd)
        return path

    def pull_save(self, progress=None) -> bytes:
        if not self.connected:
            raise AdbError("Not connected to a device. Press Connect first.")
        if progress:
            progress("Pulling Active.sav from the device…")
        temp = self._temp_path()
        try:
            rc, out, err = self._run(
                ["-s", self.serial, "pull", ACTIVE_SAV_REMOTE, temp],
                timeout=PULL_TIMEOUT,
            )
            if rc != 0:
                raise AdbError(
                    "Could not pull Active.sav from the device.\n\n%s"
                    % _friendly(err or out)
                )
            try:
                with open(temp, "rb") as fh:
                    data = fh.read()
            except OSError as exc:
                raise AdbError("Could not read the pulled file: %s" % exc)
            if not data:
                raise AdbError(
                    "Active.sav is empty on the device. Launch PUBG Mobile once, "
                    "finish loading the lobby, then try again."
                )
            return data
        finally:
            try:
                os.unlink(temp)
            except OSError:
                pass

    def push_save(self, data: bytes, progress=None) -> None:
        if not self.connected:
            raise AdbError("Not connected to a device. Press Connect first.")
        if not data:
            raise AdbError("Refusing to push an empty Active.sav.")
        if progress:
            progress("Pushing Active.sav to the device…")
        temp = self._temp_path()
        try:
            with open(temp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            rc, out, err = self._run(
                ["-s", self.serial, "push", temp, ACTIVE_SAV_REMOTE],
                timeout=PUSH_TIMEOUT,
            )
            if rc != 0:
                raise AdbError(
                    "Could not write Active.sav to the device.\n\n%s"
                    % _friendly(err or out)
                )
        finally:
            try:
                os.unlink(temp)
            except OSError:
                pass

    # ------------------------------------------------------------------ game control
    def force_stop(self, progress=None) -> None:
        if progress:
            progress("Closing PUBG Mobile…")
        self.shell("am force-stop %s" % PACKAGE, timeout=20)
        deadline = time.time() + 8
        while time.time() < deadline:
            if not self.is_game_running():
                self.game_running = False
                return
            time.sleep(0.4)
        raise AdbError(
            "PUBG Mobile is still running after the stop command.\n\n"
            "Close it manually on the device, then press Connect / Retry."
        )

    def restart_game(self, progress=None) -> bool:
        if progress:
            progress("Starting PUBG Mobile…")
        component = self._launcher_component()
        if component:
            self.shell("am start -n %s" % component, timeout=30, check=False)
        else:
            self.shell(
                "monkey -p %s -c android.intent.category.LAUNCHER 1" % PACKAGE,
                timeout=30, check=False,
            )
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.is_game_running():
                self.game_running = True
                return True
            time.sleep(0.6)
        return False

    def _launcher_component(self) -> str:
        try:
            out = self.shell(
                "cmd package resolve-activity --brief %s" % PACKAGE,
                timeout=15, check=False,
            )
            for line in out.splitlines():
                line = line.strip()
                if line.startswith(PACKAGE + "/"):
                    return line
        except AdbError:
            pass
        return ""


def _quote(value: str) -> str:
    """POSIX single-quote a remote path for Android's shell."""
    return "'" + value.replace("'", "'\\''") + "'"
