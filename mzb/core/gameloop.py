"""Real GameLoop launcher for the PUBG Mobile / GameLoop launcher page.

GameLoop exposes its Android VM through ``AndroidEmulatorEn.exe`` (and the
older ``AndroidEmulator.exe``).  The launcher uses the requested ``-vm 100``
profile and never fakes a successful start: the page reports success only when
a GameLoop VM process appears in ``tasklist``.

The emulator is started as a detached child process, so closing MOEZ GAME
BOOSTER does not close the game or the VM.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .utils import CREATE_NO_WINDOW

PROCESS_NAMES = (
    "AndroidEmulatorEn.exe",
    "AndroidEmulator.exe",
    "AndroidEmulatorEx.exe",
)
SERVICE_NAME = "QMEmulatorService"
KILL_NAMES = {
    "androidemulatoren.exe", "androidemulator.exe", "androidemulatorex.exe",
    "androidrenderer.exe", "aow_exe.exe", "qmemulatorservice.exe",
    "appmarket.exe", "tsettingcenter.exe", "tp3helper.exe",
    "gamedownload.exe", "gamelogin.exe", "syzs_dl_svr.exe",
    "pcyybassistant.exe", "qqminigame.exe", "qqpcexternal.exe",
    "cef_frame_demo.exe", "adb.exe", "txgadcc.exe",
}
VM_ARGS = ("-vm", "100")


class GameLoopError(Exception):
    """A friendly, safe-to-show GameLoop error."""


@dataclass
class LaunchResult:
    path: str
    pid: int
    running: bool
    message: str


def _needs_elevation(exc: OSError) -> bool:
    """Popen raises WinError 740 when the target manifest requires admin."""
    code = getattr(exc, "winerror", None)
    if code is None:
        code = getattr(exc, "errno", None)
    return code == 740 or "requires elevation" in str(exc).lower()


def _shell_execute_runas(exe: str, progress=None) -> None:
    """Start GameLoop through Windows so its admin manifest can show UAC.

    ``subprocess.Popen`` cannot satisfy a requireAdministrator manifest; it
    fails with WinError 740.  ShellExecuteW with the ``runas`` verb shows the
    real Windows elevation prompt and launches the same executable/arguments.
    The app itself stays non-elevated.
    """
    if progress:
        progress("Windows is asking for administrator permissionâ€¦")
    try:
        import ctypes
        shell32 = ctypes.windll.shell32
        shell32.ShellExecuteW.restype = ctypes.c_void_p
        shell32.ShellExecuteW.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
        ]
        result = shell32.ShellExecuteW(
            None, "runas", exe, " ".join(VM_ARGS),
            os.path.dirname(exe), 1,  # SW_SHOWNORMAL
        )
    except Exception as exc:
        raise GameLoopError(
            "GameLoop needs administrator permission, but Windows could not "
            "show the elevation prompt:\n\n%s" % exc
        )

    code = int(result or 0)
    if code > 32:
        return
    if code in (5, 1223):
        raise GameLoopError(
            "GameLoop needs administrator permission to start.\n\n"
            "Windows showed a UAC prompt, but it was cancelled or denied. "
            "Press LAUNCH GAMELOOP again and choose Yes on the Windows prompt."
        )
    raise GameLoopError(
        "Windows could not start GameLoop (shell error %d):\n%s\n\n"
        "Try starting GameLoop from its desktop shortcut once, then launch it "
        "again from this page." % (code, exe)
    )


def _add_path(out: list[str], value: str | None) -> None:
    if not value:
        return
    value = os.path.expandvars(os.path.expanduser(str(value).strip().strip('"')))
    if value and value not in out:
        out.append(value)


def _registry_roots() -> list[str]:
    """Find GameLoop install roots from the usual uninstall entries."""
    roots: list[str] = []
    try:
        import winreg
    except Exception:
        return roots

    views = (winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0),
             winreg.KEY_READ | getattr(winreg, "KEY_WOW64_32KEY", 0))
    locations = (
        (winreg.HKEY_CURRENT_USER,
         r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for hive, base in locations:
        for view in views:
            try:
                with winreg.OpenKey(hive, base, 0, view) as root:
                    count = winreg.QueryInfoKey(root)[0]
                    for index in range(count):
                        try:
                            name = winreg.EnumKey(root, index)
                            with winreg.OpenKey(root, name) as entry:
                                display = str(winreg.QueryValueEx(
                                    entry, "DisplayName")[0])
                                if "gameloop" not in display.lower():
                                    continue
                                try:
                                    icon = str(winreg.QueryValueEx(
                                        entry, "DisplayIcon")[0])
                                except OSError:
                                    icon = ""
                                try:
                                    install = str(winreg.QueryValueEx(
                                        entry, "InstallLocation")[0])
                                except OSError:
                                    install = ""
                                for raw in (install, icon):
                                    if not raw:
                                        continue
                                    raw = raw.strip().strip('"').split(",")[0]
                                    path = Path(raw)
                                    if path.suffix.lower() in (".exe", ".ico"):
                                        path = path.parent
                                    # AppMarket.exe lives one level below the
                                    # TxGameAssistant install root.
                                    if path.name.lower() == "appmarket":
                                        path = path.parent
                                    _add_path(roots, str(path))
                        except OSError:
                            continue
            except OSError:
                continue
    return roots


def candidate_paths(override: str = "") -> list[str]:
    """Every reasonable place GameLoop may be installed, override first."""
    out: list[str] = []
    _add_path(out, override)
    _add_path(out, os.environ.get("GAMELOOP_PATH"))

    # The exact locations requested for this launcher, across the common drives.
    for drive in ("C:", "D:", "E:", "F:", "G:"):
        for folder in (
            r"Program Files\TxGameAssistant\ui",
            r"Program Files (x86)\TxGameAssistant\ui",
            r"TxGameAssistant\ui",
            r"TGB NEW\TxGameAssistant\ui",
        ):
            base = os.path.join(drive + os.sep, folder)
            _add_path(out, os.path.join(base, "AndroidEmulatorEn.exe"))
            _add_path(out, os.path.join(base, "AndroidEmulator.exe"))

    local = os.environ.get("LOCALAPPDATA")
    if local:
        _add_path(out, os.path.join(
            local, "Programs", "TxGameAssistant", "ui",
            "AndroidEmulatorEn.exe"))
        _add_path(out, os.path.join(
            local, "Programs", "TxGameAssistant", "ui",
            "AndroidEmulator.exe"))

    for root in _registry_roots():
        _add_path(out, os.path.join(root, "ui", "AndroidEmulatorEn.exe"))
        _add_path(out, os.path.join(root, "ui", "AndroidEmulator.exe"))
        _add_path(out, os.path.join(root, "AndroidEmulatorEn.exe"))
        _add_path(out, os.path.join(root, "AndroidEmulator.exe"))
    return out


def locate(override: str = "") -> str:
    """Return the existing GameLoop executable, or raise a helpful error."""
    override = os.path.expandvars(
        os.path.expanduser((override or "").strip().strip('"'))
    )
    if override:
        if os.path.isfile(override):
            return override
        raise GameLoopError(
            "The GameLoop path set on this page does not exist:\n%s\n\n"
            "Use Browse to choose AndroidEmulatorEn.exe, or clear the path "
            "and let the app detect GameLoop." % override
        )

    for path in candidate_paths():
        if path and os.path.isfile(path):
            return path
    raise GameLoopError(
        "GameLoop was not found.\n\n"
        "Install GameLoop, or use Browse to choose:\n"
        r"...\TxGameAssistant\ui\AndroidEmulatorEn.exe"
    )


def is_running() -> bool:
    """Return True only when a real GameLoop VM process is visible."""
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, errors="replace", timeout=12,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return False
    if result.returncode != 0:
        return False
    wanted = {name.lower() for name in PROCESS_NAMES}
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        image = line.split('"', 2)[1].lower()
        if image in wanted:
            return True
    return False


def install_roots() -> list[str]:
    """Real GameLoop install roots derived from existing candidate executables."""
    roots: list[str] = []

    def add(root: str) -> None:
        root = os.path.normpath(root)
        if root and os.path.isdir(root) and root.lower() not in {
            item.lower() for item in roots
        }:
            roots.append(root)

    for path in candidate_paths():
        if not path or not os.path.isfile(path):
            continue
        root = os.path.normpath(os.path.dirname(os.path.abspath(path)))
        add(root)
        # AppMarket.exe, the settings centre and the updater live beside the
        # ``ui`` folder (or beside AppMarket itself), not inside it.  Include
        # the TxGameAssistant parent so one click also stops those helpers.
        if os.path.basename(root).lower() in ("ui", "appmarket"):
            add(os.path.dirname(root))
    return roots


def _tasklist_names() -> set[str]:
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, errors="replace", timeout=12,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return set()
    if result.returncode != 0:
        return set()
    names: set[str] = set()
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        parts = line.split('","')
        if parts:
            names.add(parts[0].strip('"').lower())
    return names


def has_game_loop_processes() -> bool:
    """True when a GameLoop VM, helper process or its service is present.

    A same-named process elsewhere (for example a developer's platform-tools
    ``adb.exe``) is not enough: candidate processes are confirmed against the
    detected TxGameAssistant install roots before the kill button is enabled.
    """
    names = _tasklist_names()
    if not (names & KILL_NAMES):
        return False
    if service_running():
        return True
    return bool(list_game_loop_processes())


def service_state() -> str:
    """Return ``running``, ``stopped`` or ``missing`` for QMEmulatorService."""
    try:
        result = subprocess.run(
            ["sc.exe", "query", SERVICE_NAME],
            capture_output=True, text=True, errors="replace", timeout=12,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return "missing"
    text = (result.stdout or "").upper()
    if "RUNNING" in text:
        return "running"
    if "STOPPED" in text:
        return "stopped"
    return "missing"


def service_running() -> bool:
    return service_state() == "running"


def ensure_service(progress=None) -> bool:
    """Start GameLoop's emulator daemon if it was stopped by KILL GAMELOOP.

    GameLoop's ``QMEmulatorService`` is the Windows service that its own UI
    calls the emulator daemon.  When it is stopped, launching the VM can fail
    with a "daemon" error.  The service runs as SYSTEM, so starting it needs one
    real Windows administrator prompt.  This function never fakes success: it
    waits for the service to report RUNNING and raises a clear error otherwise.
    """
    state = service_state()
    if state == "running":
        return False
    if state == "missing":
        return False
    if progress:
        progress("Starting GameLoop's QMEmulatorService daemon...")
    sc = os.path.join(
        os.environ.get("WINDIR", r"C:\Windows"), "System32", "sc.exe",
    )
    try:
        from . import registry
        registry.run_elevated(sc, ["start", SERVICE_NAME], timeout=75)
    except Exception as exc:
        if service_running():
            return True
        raise GameLoopError(
            "GameLoop's emulator daemon (QMEmulatorService) is stopped and "
            "Windows could not start it.\n\n"
            "This is the service GameLoop reports as a \"daemon\" error. "
            "Windows must show an administrator prompt; choose Yes.\n\n%s"
            % exc
        )
    deadline = time.time() + 20.0
    while time.time() < deadline:
        if service_running():
            if progress:
                progress("QMEmulatorService is running.")
            return True
        time.sleep(0.5)
    raise GameLoopError(
        "QMEmulatorService was started, but Windows still reports it as "
        "stopped.\n\nRestart Windows or start GameLoop from its own shortcut "
        "once, then try this launcher again."
    )


def list_game_loop_processes() -> list[dict]:
    """Return real processes whose executable lives under a GameLoop root."""
    roots = install_roots()
    if not roots:
        return []
    quoted = ",".join("'" + r.replace("'", "''") + "'" for r in roots)
    script = (
        "$roots=@(%s); "
        "Get-CimInstance Win32_Process | Where-Object { "
        "$p=$_.ExecutablePath; $p -and ($roots | Where-Object { "
        "$p.StartsWith($_, [System.StringComparison]::OrdinalIgnoreCase) "
        "}) } | Select-Object Name,ProcessId,ExecutablePath | ConvertTo-Json -Compress"
        % quoted
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", script],
            capture_output=True, text=True, errors="replace", timeout=25,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return []
    text = (result.stdout or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        out.append({
            "name": str(item.get("Name", "")),
            "pid": int(item.get("ProcessId", 0) or 0),
            "path": str(item.get("ExecutablePath", "")),
        })
    return out


def _kill_script(roots: list[str]) -> str:
    quoted = ",".join("'" + r.replace("'", "''") + "'" for r in roots)
    return (
        "$ErrorActionPreference='SilentlyContinue'\n"
        "$roots=@(%s)\n"
        "$me=$PID\n"
        "$svc=Get-Service -Name '%s' -ErrorAction SilentlyContinue\n"
        "if ($svc) { Stop-Service -Name '%s' -Force -ErrorAction SilentlyContinue }\n"
        "$procs=Get-CimInstance Win32_Process | Where-Object {\n"
        "  $p=$_.ExecutablePath\n"
        "  $_.ProcessId -ne $me -and $p -and\n"
        "  ($roots | Where-Object { $p.StartsWith($_, "
        "[System.StringComparison]::OrdinalIgnoreCase) })\n"
        "}\n"
        "if ($procs) {\n"
        "  $procs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
        "-ErrorAction SilentlyContinue }\n"
        "}\n"
        "Write-Output 'MOEZ_KILL_DONE'\n"
        % (quoted, SERVICE_NAME, SERVICE_NAME)
    )


def _run_ps(script: str, timeout: int = 40) -> tuple[int, str, str]:
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", script],
            capture_output=True, text=True, errors="replace", timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return 1, "", str(exc)
    return result.returncode, (result.stdout or "").strip(), (result.stderr or "").strip()


@dataclass
class KillResult:
    killed: list[str] = field(default_factory=list)
    remaining: list[str] = field(default_factory=list)
    service_stopped: bool = False
    elevated: bool = False
    message: str = ""


def kill_all(progress=None) -> KillResult:
    """One-click stop of GameLoop's real processes and QMEmulatorService.

    Non-elevated emulator/helper processes are stopped first.  The Windows
    service runs as SYSTEM, so if it survives, one UAC prompt runs a small
    PowerShell script that stops the service and kills any remaining GameLoop
    executables.  The result is based on a real before/after process list.
    """
    roots = install_roots()
    before = list_game_loop_processes()
    before_names = sorted({p["name"] for p in before if p.get("name")})
    before_service = service_running()
    if not before and not before_service:
        return KillResult(message="No GameLoop processes or service were running.")

    if progress:
        progress("Stopping GameLoop processes...")
    elevated = False
    rc, out, err = _run_ps(_kill_script(roots), timeout=45)
    combined = "\n".join(x for x in (out, err) if x)
    if progress and combined:
        progress(combined.splitlines()[-1][:240])

    # QMEmulatorService normally needs administrator rights.  Stop it only if
    # it is still running after the first pass, so a normal user session does
    # not receive a pointless UAC prompt.
    if service_running() and roots:
        if progress:
            progress("QMEmulatorService needs administrator permission...")
        from . import registry
        pwsh = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "System32", "WindowsPowerShell", "v1.0",
                            "powershell.exe")
        fd, name = tempfile.mkstemp(prefix="moez-gameloop-", suffix=".ps1")
        os.close(fd)
        script_path = Path(name)
        try:
            script_path.write_text(_kill_script(roots), encoding="utf-8")
            registry.run_elevated(
                pwsh, ["-NoProfile", "-ExecutionPolicy", "Bypass",
                       "-File", str(script_path)],
                timeout=60,
            )
            elevated = True
        except Exception as exc:
            if progress:
                progress("The administrator cleanup was not completed: %s" % exc)
        finally:
            try:
                script_path.unlink()
            except OSError:
                pass

    after = list_game_loop_processes()
    after_names = {p["name"] for p in after if p.get("name")}
    service_left = service_running()
    killed = [name for name in before_names if name not in after_names]
    remaining = sorted(after_names)
    if service_left:
        remaining = sorted(set(remaining) | {SERVICE_NAME})
    stopped_service = before_service and not service_left
    if not remaining:
        message = "GameLoop is stopped."
        if killed:
            message += " Stopped: %s." % ", ".join(killed)
        if stopped_service:
            message += " QMEmulatorService stopped."
    else:
        message = "GameLoop cleanup finished with remaining process(es): %s." % (
            ", ".join(remaining)
        )
    return KillResult(
        killed=killed, remaining=remaining,
        service_stopped=stopped_service, elevated=elevated,
        message=message,
    )


def _wait_for_vm(progress, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_running():
            return True
        time.sleep(0.8)
    return False


def launch(override: str = "", progress=None) -> LaunchResult:
    """Start GameLoop with ``-vm 100`` and report whether the VM appeared."""
    exe = locate(override)
    if is_running():
        raise GameLoopError(
            "GameLoop is already running.\n\n"
            "Close the current GameLoop VM before starting another one."
        )
    if progress:
        progress("Checking the GameLoop emulator daemon...")
    ensure_service(progress)
    if progress:
        progress("Starting GameLoop with the -vm 100 profileâ€¦")
    pid = 0
    try:
        process = subprocess.Popen(
            [exe, *VM_ARGS],
            cwd=os.path.dirname(exe),
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            close_fds=True,
        )
        pid = process.pid
    except OSError as exc:
        if not _needs_elevation(exc):
            raise GameLoopError(
                "GameLoop could not be started:\n%s\n\n%s" % (exe, exc)
            )
        # The executable carries a requireAdministrator manifest. Popen
        # cannot show UAC, so use the shell's runas verb instead.
        _shell_execute_runas(exe, progress)

    if progress:
        progress("Waiting for the GameLoop VM to appearâ€¦")
    running = _wait_for_vm(progress)
    if running:
        message = (
            "GameLoop started with the -vm 100 profile. "
            "The Android VM is running."
        )
    else:
        message = (
            "The GameLoop launch command was sent, but no AndroidEmulator "
            "process appeared within 12 seconds. Open GameLoop manually and "
            "check its installation."
        )
    return LaunchResult(path=exe, pid=pid, running=running,
                        message=message)

