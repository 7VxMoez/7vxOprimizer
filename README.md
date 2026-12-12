# 7vxOptimizer

<p align="center">
  <img src="assets/icon.png" width="96" alt="7vxOptimizer icon" />
</p>

<p align="center">
  <strong>All-in-one PUBG Mobile + GameLoop toolkit for Windows</strong><br />
  Graphics editor · FPS overlay & benchmark · crosshair · screen recorder with instant replay ·
  Jump & Prone combos · macros · safe Windows tweaks · RAM cleaner<br />
  Real ADB. Real registry. Real backups. No root. No fake success.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-3.1.0-FFC61A" alt="Version 3.1.0" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0ea5e9" alt="Windows 10 and 11" />
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT License" />
  <img src="https://img.shields.io/badge/root-not%20required-111827" alt="No root required" />
  <img src="https://img.shields.io/badge/tests-149%20passing-3FD68A" alt="149 tests passing" />
</p>

<p align="center">
  <a href="https://discord.gg/5W94sffEj">Discord</a> |
  <a href="https://www.youtube.com/@TDMxRUSH">YouTube</a> |
  <a href="https://www.tiktok.com/@7vxfps">TikTok</a>
</p>

> [!WARNING]
> 7vxOptimizer is an unofficial community tool. It is not affiliated with
> Tencent, PUBG Mobile, or GameLoop. It does not use root, anti-cheat bypass,
> memory injection, or modified APKs. It edits the local `Active.sav` graphics
> fields and documented Windows/Android settings, and it can draw overlays and
> send normal Windows keystrokes for you. No tool can guarantee account safety.
> Back up your data and use it at your own risk.

---

## Contents

- [What is 7vxOptimizer?](#what-is-7vxoptimizer)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Feature tour](#feature-tour)
- [Global shortcuts](#global-shortcuts)
- [Administrator mode](#administrator-mode)
- [How it works](#how-it-works)
- [The six edited save properties](#the-six-edited-save-properties)
- [Safety and reversibility](#safety-and-reversibility)
- [Requirements](#requirements)
- [Download, run and build](#download-run-and-build)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Community, credits and license](#community)

---

## What is 7vxOptimizer?

7vxOptimizer is a Windows desktop app for PUBG Mobile Global
(`com.tencent.ig`) players on GameLoop. Instead of five different tools, you
get one dark graphite + amber workspace with twenty pages in three groups:

| Gameplay | Tuning | System |
| --- | --- | --- |
| Overview (dashboard) | Mouse Studio | Launcher |
| Graphics Editor (`Active.sav`) | FPS Overlay & Visuals | Storage Clean |
| Joystick Speed | Crosshair | Snapshots & Recovery |
| GameLoop Resolution | Screen Recorder | Settings |
| Display Resolution | Jump & Prone | |
| GameLoop Settings | Macro & Recoil | |
| | RAM Cleaner | |
| | Performance & Boost | |
| | Safe Tweaks (power plan) | |
| | ADB Boost | |

Highlights:

- **Graphics editor** for the real `Active.sav` with Lobby and Battle edited
  separately, verified backups and automatic rollback.
- **In-game FPS overlay** in 10 styles with a 60-second benchmark (average FPS,
  1% low, 0.1% low, frame time, CPU and GPU averages).
- **Crosshair overlay** with 15+ shapes, 12 ready-made styles, size, gap,
  thickness, outline, opacity and colour, on a click-through window.
- **Screen recorder + instant replay** using Windows Desktop Duplication and
  your GPU's hardware encoder (NVENC, Quick Sync or AMF), with your own
  shortcuts and an optional on-screen REC badge.
- **Jump & Prone** combos: one mouse button sends several GameLoop keys at the
  same instant, using hardware scan codes that emulator key mapping reads.
- **Macro & Recoil** studio with RapidFire, auto clicker and custom macros.
- **Safe Tweaks:** a "7vx Optimized" Windows power plan plus reversible Windows
  tweaks, a startup-app manager and built-in Windows tool shortcuts.
- **GameLoop tools:** resolution, settings, ADB boosts, launcher, joystick
  speed and a one-click GameLoop killer.
- **RAM Cleaner, Storage Clean and Snapshots** - every change can be undone.

Closing the window hides it to the notification area (tray), so overlays and
shortcuts keep working. Use **Quit 7vxOptimizer** from the tray menu to exit.

This is not a mockup. Every button performs real work, every write is verified,
and the app refuses to claim success when the device, save file, registry, or
command did not actually change.

---

## Screenshots

| Overview | Graphics Editor |
| --- | --- |
| ![Overview](assets/screenshots/dashboard.png) | ![Graphics Editor](assets/screenshots/editor.png) |

| FPS Overlay & Visuals | Crosshair |
| --- | --- |
| ![FPS Overlay & Visuals](assets/screenshots/display_studio.png) | ![Crosshair](assets/screenshots/crosshair.png) |

| Screen Recorder | Jump & Prone |
| --- | --- |
| ![Screen Recorder](assets/screenshots/recorder.png) | ![Jump & Prone](assets/screenshots/jump_prone.png) |

| Safe Tweaks | Performance & Boost |
| --- | --- |
| ![Safe Tweaks](assets/screenshots/safe_tweaks.png) | ![Performance & Boost](assets/screenshots/optimize.png) |

| GameLoop Settings | Mouse Studio |
| --- | --- |
| ![GameLoop Settings](assets/screenshots/gameloop_settings.png) | ![Mouse Studio](assets/screenshots/mouse_dpi.png) |

<details>
<summary>More screenshots (10 more pages)</summary>

| GameLoop Resolution | Display Resolution |
| --- | --- |
| ![GameLoop Resolution](assets/screenshots/resolution.png) | ![Display Resolution](assets/screenshots/display_resolution.png) |

| Macro & Recoil | RAM Cleaner |
| --- | --- |
| ![Macro & Recoil](assets/screenshots/macro.png) | ![RAM Cleaner](assets/screenshots/ram_cleaner.png) |

| ADB Boost | Launcher |
| --- | --- |
| ![ADB Boost](assets/screenshots/adb_boost.png) | ![Launcher](assets/screenshots/launcher.png) |

| Joystick Speed | Storage Clean |
| --- | --- |
| ![Joystick Speed](assets/screenshots/joystick.png) | ![Storage Clean](assets/screenshots/clean.png) |

| Snapshots & Recovery | Settings |
| --- | --- |
| ![Snapshots & Recovery](assets/screenshots/backups.png) | ![Settings](assets/screenshots/settings.png) |

</details>

---

## Quick start

1. Download `7vxOptimizer.exe` (see [Download, run and build](#download-run-and-build)).
2. Start GameLoop and PUBG Mobile once so the game creates its files.
3. Run `7vxOptimizer.exe`. If you want **Jump & Prone** or **Macro** to reach
   GameLoop, accept the **Restart as administrator** banner
   ([why](#administrator-mode)).
4. Pick a page from the sidebar:
   - **Graphics Editor** -> **CONNECT DEVICE** -> choose Lobby/Battle values ->
     **APPLY TO ACTIVE.SAV**.
   - **FPS Overlay & Visuals** -> pick a style -> **Ctrl+F10** shows it in game.
   - **Crosshair** -> pick a style -> **Ctrl+F8** shows it.
   - **Screen Recorder** -> **Alt+F9** records, **Alt+F10** saves the last
     moments.
   - **Safe Tweaks** -> **Create & activate** (power plan), then **Select
     recommended for gaming** -> **Apply selected tweaks**.
5. Everything you change can be put back from the same page or from
   **Snapshots & Recovery**.

---

## Feature tour

### Overview

- Live status for the ADB device, GameLoop process, verified `Active.sav`
  backups, and the four current WASD joystick speeds.
- **KILL GAMELOOP** stops GameLoop processes whose executable really lives
  under the detected `TxGameAssistant` installation and stops
  `QMEmulatorService`. One UAC prompt is used only when Windows requires it.
- Unrelated processes such as `RuntimeBroker.exe` are never touched.
- Quick actions open every tool page.

### Graphics Editor

- Connects to a real Android device or GameLoop over ADB.
- Auto-connects to GameLoop's local endpoint `127.0.0.1:5555` when the VM is
  running.
- Detects the PUBG Mobile package and the exact `Active.sav` path.
- Reads the live save and shows the current Lobby and Battle graphics values.
- **Lobby and Battle are independent.** Changing Lobby never edits Battle, and
  changing Battle never edits Lobby.
- Quality, FPS, and render-style cards show the human name, stored save value,
  and target FPS where applicable.
- Presets: Ultra HD + 120, Balanced + 120, Super Smooth + 120, Ultra HD + 90.
- `APPLY TO ACTIVE.SAV` runs the full backup, patch, push, verify, and restart
  workflow ([details](#2-activesav-apply-pipeline)).

### Joystick Speed

- Edits GameLoop's real key-map file at
  `%APPDATA%\AndroidTbox\TVM_100.xml`.
- Shows the four WASD `CrossKey` speeds: Normal 720P, Smart 720P, Smart 1080P,
  and Smart 2K.
- Each mode has its own speed field. `USE RECOMMENDED 150` and
  `RESET ALL TO DEFAULT 0` only fill the fields; they do not write immediately.
- Changes only the four lower-case `speed` attributes. Every other byte is
  preserved.
- Writes a timestamped, read-back-verified snapshot before every apply or
  restore.
- Warns when GameLoop is running because GameLoop can rewrite the key-map file
  when it exits.

### GameLoop Resolution

- Enumerates real Windows monitors and their real Win32 display modes.
- Reads GameLoop's real `VMResWidth` and `VMResHeight` registry values and
  shows the current size even when it is not a preset.
- Presets: Low End `1280 x 1080`, Classic `1440 x 1080`, Sharp `1920 x 1440`,
  Native `2880 x 2160`, Wide `1720 x 1080`, iPad Square `2300 x 1920`,
  iPad Pro View `2200 x 2180`, Ultra Wide Tall `1920 x 1800`, and
  UltraWide Max `1920 x 1900`.
- Custom width and height, **SCAN MONITORS**, **MATCH MY DESKTOP
  RESOLUTION**, and verified writes.
- **STRETCH TO FILL / REMOVE BLACK BARS** applies real per-app Windows
  compatibility flags and restores the exact previous value when switched off.
- **GPU SCALING** applies documented Windows high-performance GPU,
  swap-effect upgrade, and VRR preferences. Driver-only options (NVIDIA, Intel,
  AMD control panels) are explained, never faked.

### Display Resolution

- Changes the **real Windows desktop mode** on the selected monitor.
- Lists the exact modes Windows and the graphics driver report, or takes a
  **custom width, height and Hz**.
- **TEST MODE** asks Windows to validate a mode without changing the screen.
- **APPLY** uses `ChangeDisplaySettingsExW`, reads the real mode back, and
  verifies it.
- A topmost **KEEP CHANGES / REVERT** dialog counts down from 15 seconds. If
  you do nothing, the previous mode comes back automatically.
- **RESTORE PREVIOUS DISPLAY MODE** uses the verified change history.

### GameLoop Settings

- Mirrors the installed GameLoop client's Basic, Engine, Phone, and Game
  settings using the exact registry value names it reads.
- **General:** run at Windows startup, hide advanced watermarks, best fixed
  window ratio / DPI aware, auto-download reserved game, language, and
  country/district.
- **Screen & engine:** Auto / OpenGL+ / DirectX+ renderer, anti-aliasing,
  rendering cache, global rendering cache, dedicated GPU priority, rendering
  optimization, VSync, memory, processor, screen DPI, and VM width/height.
- **Audio:** WaveOut or DirectSound, plus the real Windows playback and
  recording endpoints.
- **Device / model:** custom brand and model fields, a `SAMSUNG S24 ULTRA` /
  `22081212C` preset, more real phone models, and any `phone_device.json`
  profiles found in the GameLoop installation.
- **Quality and FPS:** Automatic / Smooth / Balanced / HD, plus 30, 40, 60, 90,
  and 120 FPS requests written to `com.tencent.ig_ContentScale`,
  `com.tencent.ig_RenderQuality`, and `com.tencent.ig_FPSLevel`.
- **One Apply action** writes only changed values, reads every value back, and
  stores the exact previous values. **RESTORE LAST APPLIED** puts them back.

### Mouse Studio

- **Profiles:** five DPI stages, polling-rate reference, editable button maps,
  G-Shift, sensor fields, HITS values, lighting color, game profiles, local
  JSON export/import and streaming fields. Hardware-only values are clearly
  labelled and never claimed to be written to the mouse - use your mouse
  vendor's software for on-board memory, sensor, polling and lighting.
- Changes real Windows pointer settings through documented
  `SystemParametersInfoW` calls, then reads them back from both Windows and the
  registry.
- **Pointer:** 1-20 Windows pointer speed, Enhance pointer precision
  (acceleration) and its thresholds.
- **Click:** double-click speed, swapped primary button, snap-to-default.
- **Scroll:** wheel scroll lines, including 0 to disable.
- **Hardware DPI** is entered by you and used only for an informational eDPI
  calculation. Windows has no generic API for sensor DPI.
- **RESTORE LAST APPLIED** puts the exact previous values back. A failed
  read-back rolls back automatically and reports the mismatch.

### FPS Overlay & Visuals

- **10 overlay styles:** Compact OSD + graph, Top bar, Big FPS only,
  Frame-time graph, Pill badge, Neon gauge, Classic text lines, Pro HUD with
  bars, Tiny corner number, and Tiles with your own sensor selection.
- **Placement:** eight screen positions, size, opacity, refresh timing, a
  click-through lock, edge snapping and a draggable unlocked mode. The overlay
  follows the GameLoop game window and is hidden from screen recordings.
- **60-second benchmark** (`Ctrl+F11`): countdown, then a result card with
  average FPS, 1% low, 0.1% low, frame time, CPU average and GPU average.
- **Sensors:** FPS, 1% low, 0.1% low, frame time, clock, run time,
  download/upload rate, battery, CPU usage/model/clock, foreground-process GPU
  usage, GPU model and RAM are read from documented Windows APIs. Temperatures,
  voltages, power, GPU clock and NPU counters need a vendor driver, so they
  show **N/A** instead of a guess.
- **FPS source:** DWM unique-frame timing. On PCs where DWM reports no frames,
  the app switches automatically to Desktop Duplication frame counting
  (needs FFmpeg, see [Requirements](#requirements)).
- **Visual enhancement:** Bright, Gentle, High Brightness, BenQ, Movie, Snow
  Prevention, Daytime, APEX, COD 16 and Genshin presets; tint color/opacity,
  effect strength, a before/after divider and a click-through screen tint.
- **Display color:** Dark Scene Balance, Digital Vibration (a gamma/channel
  approximation), brightness, contrast, gamma and hue, and **RESTORE
  DEFAULTS**. The original gamma ramp is captured first and restored on exit.

### Crosshair

- A small click-through, always-on-top window drawn by the app. It never reads
  or changes the game.
- **15+ shapes:** classic cross, cross + dot, dot, circle, circle + dot,
  circle + cross, T shape, X cross, chevron, square, square + dot, triangle,
  diamond, sniper scope, brackets and more.
- **12 ready-made styles** in a gallery (Classic green, Red dot, Cyan cross dot,
  Amber ring, White T, Magenta X, Yellow chevron, Sniper, Tiny pixel, Square
  box, Brackets, Ring + ticks), then fine-tune size, thickness, gap, centre dot,
  black outline, outline width, opacity and colour.
- Live preview, and a show/hide shortcut you choose (default `Ctrl+F8`).
- Centred on the GameLoop game window, not just the middle of the monitor.

### Screen Recorder

- **Record** the screen GameLoop is on with Windows Desktop Duplication and a
  hardware encoder when one works (NVIDIA NVENC, Intel Quick Sync, AMD AMF),
  so the game keeps its frames.
- **Instant replay:** a rolling buffer of the last 10 s to 5 min. Press your
  Save replay shortcut after a great play and the clip is written in about a
  second, without re-encoding.
- **Screenshot** of the game screen with one key.
- Resolution (native, 1080p, ...), 30-120+ FPS, quality, MP4 or MKV, optional
  microphone, mouse pointer on/off, time limit, and an on-screen **REC** badge
  that is hidden from the recording itself.
- Your own shortcuts for every action (defaults below), checked for conflicts.
- Files go to `Videos\7vxOptimizer`. Replay buffer files live in your TEMP
  folder and are cleaned up.
- Background FFmpeg helpers are tied to the app, so they close when the app
  closes. If another program is already using screen capture, the page says so
  in plain words.

### Jump & Prone

Several GameLoop keys from one mouse button. Keys are sent with the documented
Win32 `SendInput` call using hardware scan codes, which is what emulator key
mapping reads. The app does not edit PUBG Mobile or GameLoop files.

1. In **PUBG Mobile -> Settings -> Controls**, set **Jump / Climb** to separate
   buttons.
2. In **GameLoop -> Key Mapping**, put an unused letter (for example `K`) on
   **Climb / second jump** and keep your prone letter (for example `Z`).
3. In **Keys to send**, type the same letters, for example `kz`. Key names
   such as `SPACE`, `CTRL`, `SHIFT` and `F1`-`F12` also work.
4. Pick the mouse button: left, right, middle, or side buttons **G4 / G5**.
5. Choose **how the keys go out** (all at the same instant, one after another,
   or rolled) and **when** (on press, on release, while held, or repeat while
   held), with adjustable key-down time, gap and repeat interval.
6. Tick the risk acknowledgement and arm it.

You can add several combos. A live tester box shows exactly which letters were
sent. By default combos fire only while GameLoop is the foreground window.
GameLoop runs as administrator, so this page needs
[administrator mode](#administrator-mode). This is input automation and may
violate game or emulator rules - use at your own risk.

### Macro & Recoil

A local, visible input-automation studio. It uses `SendInput` only: no process
injection, no memory reads/writes, no anti-cheat bypass, and no hidden driver.

- **Recoil values:** each macro stores Right, Down, Left, Up and Delay as signed
  pixels per tick, with INI import/export (UMT-format `[scope]` sections are
  supported). Classic directional pulses remain available.
- **Recoil control:** adjustable pulses, delay, strength, a custom AIM key and
  Recoil ON/OFF keys.
- **Custom macros:** add, rename, select and delete macros; four play modes -
  **Play once**, **Repeat while holding**, **Toggle on/off**, and
  **Sequence**.
- **Actions:** key down/up, tap, mouse down/up, click, relative move, scroll,
  delay, text, launch application, and system key combinations.
  **RECORD KEYSTROKES** appends what you press.
- **RapidFire** for Pistol and DMR with separate delays and an AIM key.
- **Auto clicker** for left/right/middle/G4/G5, hold or toggle.
- **In-game status panel** with show/hide keys and the current macro.

Arming needs an explicit risk acknowledgement, and by default nothing fires
unless GameLoop is the foreground window.

### RAM Cleaner

- **FREE UP RAM** trims working sets of background processes, then reads the
  real Windows memory counters again and reports the actual change.
- **Protect GameLoop** is on by default: GameLoop, the emulator, the
  foreground game and known anti-cheat processes are skipped.
- **DEEP CLEAN (ADMIN)** purges the Windows standby list; it is only available
  when the app runs elevated and never runs silently.

### Performance & Boost

Safe, reversible GameLoop and Windows tweaks:

1. **Emulator High Priority (CPU + GPU)** - IFEO `CpuPriorityClass` for the
   emulator executables plus running-process priority.
2. **Force Dedicated GPU + VRR / Swap Upgrade** - Windows per-app
   `GpuPreference=2;` and DirectX swap/VRR tokens.
3. **Prefer VT-x over Hyper-V (Emulator)** - toggles GameLoop AppMarket
   `AutoStart` and reports the real hypervisor status.
4. **Engine Render Boost** - GameLoop render optimization, shader cache,
   DirectX path, and VSync values.
5. **MMCSS Games Priority Profile** - Multimedia Class Scheduler
   `Tasks\Games` priority values.
6. **System Responsiveness + Network Throttle Off** - MMCSS
   `SystemResponsiveness` and `NetworkThrottlingIndex`.
7. **Disable Game DVR / Xbox Game Bar** - HKCU Game DVR and Game Bar values.
8. **Disable Update Delivery Optimization (P2P)** - `DODownloadMode=0`.

Every option snapshots the exact previous value first. `APPLY SELECTED`
verifies the new values; `REVERT SELECTED` restores them. Creating a System
Restore point is optional and its real result is shown.

### Safe Tweaks

- **7vx Optimized power plan:** a copy of Windows' fastest built-in plan
  (Ultimate Performance, otherwise High performance, otherwise Balanced) tuned
  for gaming while plugged in - 100 % minimum/maximum processor state,
  aggressive boost, max-performance energy preference, no core parking, active
  cooling, no PCI Express / USB / Wi-Fi power saving, and disk/sleep never off.
  Battery values are left alone. No administrator prompt is needed.
  **Switch back** returns to your previous plan and **Delete 7vx plan**
  removes it.
- **Windows tweaks** in Gaming, Performance, Privacy, Customize and System
  groups (Game Mode, Game Bar overlay, background recording, mouse
  acceleration, background apps, Explorer and taskbar options, hardware GPU
  scheduling and more), each with a risk label and a **Select recommended for
  gaming** button. Every tweak saves the exact previous value first.
- **Startup apps** manager and shortcuts to Task Scheduler, Installed apps,
  Power options, System Restore, Disk Cleanup, Device Manager, Windows Update,
  Storage settings and Services.

### ADB Boost

Select Android boosts, press `SAVE SELECTED`, then `LAUNCH OPTIMIZED ENGINE`.
The page starts GameLoop with `-vm 100`, connects ADB, and applies the
selection when the VM is online (it waits up to 60 seconds on a cold boot).

Thirteen profiles: 240Hz Compositor & Frame Pacing, Hyper Input (low-latency
touch), Zero Animations, Sustained Performance Mode, GPU Render Tune (HWUI),
Network TCP Tune, Game Foreground Lock, Memory & Runtime (Dalvik/GC),
Pre-Match Memory Lock, Storage & Dex, Updatable Game Driver, Low-Latency Audio,
and Vibrance.

Commands use real `settings`, `getprop`, `setprop`, `cmd`, and `am` calls.
Unsupported commands are reported as optional or failed, never as success.

### Launcher

- Detects a real GameLoop installation (`AndroidEmulatorEn.exe` on C: to G:).
- Shows the real `QMEmulatorService` state and starts it before launch if it was
  stopped; **START DAEMON** repairs it manually.
- Starts the Android VM with the `-vm 100` profile and reports success only
  when an emulator process really appears.
- Refuses to start a second VM while GameLoop is already running.

### Storage Clean

- **CLEAN ALL** empties the Recycle Bin, flushes the DNS cache, and removes
  safe temporary files: user and Windows temp, Windows Update downloads,
  DirectX and GPU shader caches, crash dumps, error reports, and Edge / Chrome /
  Brave caches.
- Measures every location before and after. Locked files are reported as
  skipped, not counted as deleted.
- **SELECT FOLDER** cleans one folder after a confirmation. Drive roots,
  Windows, Program Files, ProgramData and personal account roots are refused.

### Snapshots & Recovery

- Every apply and restore creates a timestamped snapshot first.
- Snapshots live in `%LOCALAPPDATA%\7vxOptimizer\snapshots` and are never
  deleted automatically.
- Every backup is read back and parsed before it is trusted. Restore backs up
  the current file first, verifies every byte, and rolls back on failure.

### Settings

- ADB path override with Browse and Auto-detect; connect/disconnect.
- Accent colors: amber (default), violet, cyan, blue and emerald.
- Auto-connect on editor open, version and safety information.

---

## Global shortcuts

All shortcuts use the documented Windows `RegisterHotKey` API (no keyboard
hook) and keep working while the app is in the tray.

| Action | Default | Change it on |
| --- | --- | --- |
| Show / hide FPS overlay | `Ctrl+F10` | FPS Overlay & Visuals |
| Toggle visual filter | `Ctrl+F5` | FPS Overlay & Visuals |
| Open the overlay page | `Ctrl+Shift+Tab` | - |
| Start / stop 60 s benchmark | `Ctrl+F11` | FPS Overlay & Visuals |
| Show / hide crosshair | `Ctrl+F8` | Crosshair |
| Start / stop recording | `Alt+F9` | Screen Recorder |
| Save instant replay | `Alt+F10` | Screen Recorder |
| Instant replay on / off | `Alt+Shift+F10` | Screen Recorder |
| Screenshot | `Alt+F12` | Screen Recorder |

If another program already owns a shortcut, the page tells you and you can pick
a different one.

---

## Administrator mode

GameLoop runs as administrator. Windows silently drops keys and clicks that a
normal (non-admin) app sends to an administrator window, so **Jump & Prone**
and **Macro** combos would never reach the game.

When that is the case, the app shows a red banner with **Restart as
administrator**. You can also tick **Always start 7vxOptimizer as
administrator**. Overlays,
the crosshair and recording work either way. Without this option the app stays
non-elevated and asks for one UAC prompt only for actions that need it (HKLM
tweaks, restore points, `QMEmulatorService`, deep RAM clean).

---

## How it works

### 1. ADB connection

The app uses a real `adb.exe`: Android SDK Platform-Tools, GameLoop's bundled
ADB, or a path you choose. Every device command targets a specific serial with
`adb -s <serial> ...`. When GameLoop is running, the app also tries
`127.0.0.1:5555`. Unauthorized or offline devices are shown as they are.

### 2. `Active.sav` apply pipeline

`APPLY TO ACTIVE.SAV` runs these steps in order:

1. Validate the connection, PUBG package, and save path.
2. Force-stop PUBG Mobile and wait for its process to exit.
3. Pull the latest `Active.sav` from the device.
4. Parse the complete GVAS file and validate all six target records.
5. Write a timestamped backup and read it back from disk.
6. Patch only the requested 4-byte integer fields in place.
7. Push the patched file to the device.
8. Pull it back and compare every byte.
9. Restart PUBG Mobile and report whether its process appeared.
10. On a write or verification failure, push and verify the original save
    automatically.

Device path:

```text
/sdcard/Android/data/com.tencent.ig/files/UE4Game/ShadowTrackerExtra/ShadowTrackerExtra/Saved/SaveGames/Active.sav
```

### 3. Windows writes

- HKCU values are written with `winreg`, then read back.
- HKLM values go through one elevated `reg.exe import` and one UAC prompt.
- Every change is snapshotted first. Revert restores the exact previous value
  or deletes a value that did not exist before.
- Display modes use `EnumDisplaySettingsW` / `ChangeDisplaySettingsExW` with a
  `CDS_TEST` first and a 15-second Keep/Revert guard.
- Mouse values use `SystemParametersInfoW` with `SPIF_UPDATEINIFILE |
  SPIF_SENDCHANGE` and are verified live.
- The power plan uses documented `powercfg` commands on a copy of a built-in
  plan.

### 4. Overlays, crosshair and recording

- The FPS overlay, crosshair, REC badge and screen tint are separate Qt windows
  that are click-through and always on top. They find the GameLoop game window
  (not its side panels) and follow it.
- They never inject into the game, read game memory or hook DirectX.
- FPS comes from DWM unique-frame timing, with Desktop Duplication frame
  counting as the fallback.
- Recording runs FFmpeg's `ddagrab` filter with a hardware encoder. Helper
  processes are placed in a Windows Job Object so they close with the app.

### 5. Key combos and macros

- Keys go out through one `SendInput` call per step with hardware scan codes.
- Mouse buttons are read with a fast 2 ms poll only while a combo is armed (no
  hook, no driver).
- The log shows how many events Windows accepted. The app never claims the
  game reacted.

### 6. KILL GAMELOOP

Finds real GameLoop install roots, stops only processes whose executable lives
there, stops `QMEmulatorService` through UAC when required, and lists what is
still running afterwards. The launcher starts the service again before the next
launch.

---

## The six edited save properties

The save is an Unreal Engine 4 **GVAS** file with a `SettingConfig_C` object.
Only these `IntProperty` values are ever changed:

| Property | Section |
| --- | --- |
| `LobbyRenderQuality` | Lobby |
| `LobbyRenderStyle` | Lobby |
| `LobbyFPS` | Lobby |
| `BattleRenderQuality` | Battle |
| `BattleRenderStyle` | Battle |
| `BattleFPS` | Battle |

| Quality | Name |
| ---: | --- |
| 1 | Super Smooth |
| 2 | Smooth |
| 3 | Balanced |
| 4 | HD |
| 5 | HDR |
| 6 | Ultra HD |

| FPS value | Name | Target |
| ---: | --- | ---: |
| 3 | Medium | 20 FPS |
| 4 | High | 30 FPS |
| 5 | Ultra | 40 FPS |
| 6 | Extreme | 60 FPS |
| 7 | Extreme+ | 90 FPS |
| 8 | Ultra Extreme | 120 FPS |

| Style | Name |
| ---: | --- |
| 1 | Classic |
| 2 | Colorful |
| 3 | Realistic |
| 4 | Soft |
| 5 | Movie |

The FPS value is a target the game may clamp, not a measured frame rate. Use
the FPS overlay or benchmark to see what you really get.

---

## Safety and reversibility

- **Verified backup first.** No `Active.sav` write happens without a backup that
  was read back from disk.
- **Byte-for-byte verification** and **automatic rollback** for save writes.
- **Exact snapshots** for every registry, mouse, power-plan and GameLoop change.
- **Keep/Revert** with a 15-second automatic revert for display modes.
- **Gamma restore** on **RESTORE DEFAULTS** or normal exit.
- **Overlays only paint.** Crosshair, FPS overlay, REC badge and tint are
  click-through windows; none of them touch the game.
- **Input automation is opt-in.** Jump & Prone and Macro need a risk
  acknowledgement and, by default, GameLoop in the foreground.
- **No root, no anti-cheat bypass, no memory editing, no modified APKs.**
- **No fake success.** Failed commands, unsupported settings, busy capture and
  denied UAC prompts are reported honestly.
- **Path guards.** Storage Clean and the GameLoop killer refuse dangerous system
  folders.
- **Nothing is uploaded.** The app talks to your local ADB device and Windows
  only.

---

## Requirements

- Windows 10 or 11, 64-bit.
- GameLoop, for the GameLoop pages, overlays on the game window, combos and
  ADB boosts.
- PUBG Mobile Global (`com.tencent.ig`) launched at least once so `Active.sav`
  exists (Graphics Editor).
- `adb.exe` (Android SDK Platform-Tools or GameLoop's bundled copy) for the
  Graphics Editor and ADB Boost. The app auto-detects common locations.
- **FFmpeg** for the Screen Recorder and the Desktop Duplication FPS fallback.
  FFmpeg is not bundled; the app finds an `ffmpeg.exe` already on your PC
  (PATH, WinGet or other programs). To install it:

  ```bat
  winget install Gyan.FFmpeg
  ```

- Python 3.10+ and `PySide6` only if you run from source.

### GameLoop setup

1. Install GameLoop and start it once so it creates its registry values and
   `TVM_100.xml`.
2. Enable the ADB bridge in GameLoop's settings.
3. Start the VM with **LAUNCH GAMELOOP** (or normally), wait for Android to
   boot, then press **CONNECT DEVICE**. The editor also auto-connects to
   `127.0.0.1:5555`.

### Phone setup (optional)

1. Enable **Developer options -> USB debugging**.
2. Connect the cable, unlock the phone and accept **Allow USB debugging?**.
3. Launch PUBG Mobile once, then press **CONNECT DEVICE** and **RELOAD FROM
   DEVICE**.

On Android 11+, some app folders are protected. If ADB reports
`permission denied`, the tool stops safely instead of using root.

---

## Download, run and build

### Prebuilt EXE

Download `7vxOptimizer.exe` from the **Releases** page of this repository, or
build it yourself with the steps below. It is a single file - no installer.

### Is it safe? Verify your download

Every release EXE is built by **GitHub Actions** on GitHub's own Windows
machines, straight from the source code in this repository. Nobody uploads it by
hand. The build log is public under the **Actions** tab, and each release lists
the commit it was built from.

You can check the file yourself:

1. **Checksum.** Each release page shows a SHA-256 hash and attaches
   `SHA256SUMS.txt`. In PowerShell, in the folder with the download:

   ```powershell
   Get-FileHash .\7vxOptimizer.exe
   ```

   The hash must match the one on the release page.
2. **Build provenance.** With the [GitHub CLI](https://cli.github.com):

   ```powershell
   gh attestation verify .\7vxOptimizer.exe --repo 7VxMoez/7vxOprimizer
   ```

   This proves the EXE came from this repository's build, not from somewhere
   else.
3. **VirusTotal.** Search the SHA-256 at <https://www.virustotal.com>.

What the app does **not** do: no root, no anti-cheat bypass, no game-memory
reading or injection, no hidden network traffic. Every system change is
reversible from the app, and the full source is in this repository.

The EXE is not code-signed yet, so Windows SmartScreen may say "unknown
publisher". Choose **More info -> Run anyway** only if the checksum matches.

### Run from source

```bat
git clone https://github.com/7VxMoez/7vxOprimizer.git
cd 7vxOprimizer
python -m pip install -r requirements.txt
python main.py
```

Smoke test (starts, builds the window, exits with `SMOKE_OK`):

```bat
python main.py --smoke
```

### Build the EXE

```bat
build_exe.bat
```

Or manually:

```bat
python -m pip install pyinstaller
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean 7vxOptimizer.spec
```

Output: `dist\7vxOptimizer.exe` - a single-file, windowed application.

---

## Tests

```bat
python -m unittest tests.selftest
python tests\ui_smoke.py
```

Current status: **149 self-tests passing** and the **UI smoke test passing**
(it opens all twenty pages offscreen). One real-save test is skipped on a clean
clone without a private save; set `MOEZ_TEST_SYNTHETIC=1` to force the synthetic
GVAS fixture. Input tests use a mocked sink, so no real key or click is sent.

The suite covers GVAS parsing and patch safety, verified registry
write/restore, display-mode parsing, ADB boosts and parsing, GameLoop launch and
killer targeting, backups and rollback, GameLoop and mouse settings, key
parsing and scan codes, combo and macro modes, shortcut parsing, overlay
math and the N/A sensor contract, frame counting and benchmarks, recorder
command lines and replay saving, crosshair settings, the power plan, and gamma
ramps.

---

## Project layout

```text
main.py                    Entry point (tray app, --smoke, admin relaunch)
7vxOptimizer.spec          PyInstaller one-file build
build_exe.bat              Install deps, run tests, build
requirements.txt           PySide6
assets/                    Icon, fonts (SIL OFL), social icons, screenshots
mzb/
  version.py               App name and version
  core/
    adb.py                 adb.exe client and device session
    gameloop.py            GameLoop detection, -vm 100 launch and killer
    display.py             Win32 monitor modes and scaling helpers
    registry.py            Verified HKCU/HKLM writes, snapshots, UAC helper
    elevation.py           Admin detection and "restart as administrator"
    child_jobs.py          Job Object so helper processes close with the app
    utils.py               Paths, JSON settings, activity log
  engine/
    sav.py                 Strict GVAS parser, in-place patcher, value maps
    editor.py              Connect, load, apply and restore workflows
    backups.py             Timestamped verified snapshots
    tvm.py                 TVM_100.xml joystick speed editor
    gameloop_settings.py   GameLoop registry settings, presets and restore
    optimizer.py           Eight reversible GameLoop/Windows optimizations
    system_tweaks.py       Reversible Windows tweaks with snapshots
    system_tools.py        System info, startup manager and Windows tools
    power_plan.py          "7vx Optimized" power plan create/apply/restore
    ram_cleaner.py         Measured working-set trim and standby purge
    cleaner.py             Storage Clean targets and guards
    performance_monitor.py Sensors, overlay styles and the 60 s benchmark
    frame_counter.py       DWM and Desktop Duplication frame counters
    visual_tuning.py       Presets, gamma ramps and color control
    crosshair.py           Crosshair shapes, styles and settings
    screen_recorder.py     FFmpeg recording, instant replay, screenshots
    hotkeys.py             Shortcut parsing for RegisterHotKey
    input_sim.py           SendInput with hardware scan codes
    jump_prone.py          Mouse-button key combos
    macro_engine.py        Macros, recoil, RapidFire, INI import/export
    mouse_profiles.py      Local mouse profiles
    mouse_settings.py      Verified Windows mouse controls
    adb_boost.py           Thirteen Android ADB boost profiles
    state.py               Persistent user settings
  ui/
    main_window.py         Sidebar, top bar, tray, global shortcuts
    theme.py               Graphite + amber stylesheet and accents
    widgets.py, icons.py   Cards, buttons, toggles and line icons
    fps_overlay.py         Painted FPS overlay styles
    overlay.py             Tile monitor and screen tint windows
    crosshair_overlay.py   Click-through crosshair window
    notice_overlay.py      On-screen REC badge and notices
    win_overlay.py         Finds and follows the GameLoop game window
    admin_banner.py        "Restart as administrator" banner
    hotkey_field.py        Shortcut capture field
    fonts.py               Bundled font loader
    pages/                 One module per sidebar page (20 pages)
tests/
  selftest.py              Headless engine/workflow tests
  ui_smoke.py              Offscreen UI navigation test
tools/
  make_icon.py             Dependency-free icon generator
  capture_ui.py            Offscreen screenshot generator for this README
```

---

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Jump & Prone / Macro does nothing in game | GameLoop runs as administrator. Press **Restart as administrator** on the red banner (or tick **Always start 7vxOptimizer as administrator**). |
| Jump & Prone says `Blocked - GameLoop is not foreground` | The safety guard is working. Click into GameLoop, or untick the foreground-only option. |
| Combo fires but the game ignores it | Check that PUBG has separate Jump/Climb buttons and that the same letters are set in GameLoop key mapping. |
| FPS overlay shows 0 or N/A | Some PCs report no DWM frames. Install FFmpeg so the Desktop Duplication counter can take over. Exclusive fullscreen and remote desktop can also block counting. |
| Overlay or crosshair sits beside the game | Press the shortcut again after GameLoop finishes loading; the app looks for the main game window, not GameLoop's side panels. |
| Recorder: "FFmpeg was not found" | Run `winget install Gyan.FFmpeg` and reopen the app, or press **Use another ffmpeg.exe** on the Screen Recorder page. |
| Recorder: "screen capture is busy" | Another program is capturing the screen (Discord screen share, other recorders, an overlay). Close it; the app retries automatically. |
| A shortcut does not work | Another program owns it. Pick a different shortcut on the page; it shows whether it was registered. |
| `adb.exe was not found` | Install Android SDK Platform-Tools, or set the path in **Settings**. |
| Device `unauthorized` / `offline` | Unlock the phone, accept the USB debugging prompt, reconnect. |
| `Active.sav was not found` | Launch PUBG Mobile, reach the lobby, then **RELOAD FROM DEVICE**. |
| `GameLoop was not found` | Install GameLoop, or **Launcher -> BROWSE** to `AndroidEmulatorEn.exe`. |
| GameLoop daemon / "demon" error | Open **Launcher**; it starts `QMEmulatorService` before launch. Or press **START DAEMON**. |
| GameLoop Resolution refuses to write | Close GameLoop first; it overwrites `VMResWidth`/`VMResHeight` on exit. |
| GameLoop Settings changes do not show | GameLoop reads most values at startup. Restart the VM after applying. |
| New display mode looks wrong | Wait 15 seconds for the automatic revert, or press **REVERT**. |
| Power plan does not stick | Some laptops' vendor software switches plans. Re-apply on **Safe Tweaks** or turn off the vendor's power mode. |
| **REVERT SELECTED** says nothing to restore | Those values already matched before the app changed anything, so there was nothing to back up. |
| SmartScreen warning | The EXE is unsigned. Use **More info -> Run anyway** only for a copy from this repository or your own build. |

---

## FAQ

### Is this a hack or a cheat?

The graphics and performance tools are configuration editors: they change
`Active.sav`, documented Windows settings, and GameLoop values. The crosshair
and FPS overlay are windows drawn on top of the screen. Nothing injects into
PUBG Mobile, edits game memory, bypasses anti-cheat or patches game code. The
**Jump & Prone** and **Macro** pages are different: they send normal Windows
keystrokes and clicks for you. That is input automation, it may break game or
emulator rules, and no account-safety result is promised.

### Will I get banned?

No tool can guarantee account safety. This project avoids root, memory
injection, anti-cheat bypass, and modified game packages, but you are still
changing settings and, on two pages, sending automated input. Use it at your
own risk.

### Does it increase FPS?

It sets the game's FPS target, cleans up Windows and GameLoop settings, and
gives you a power plan tuned for gaming. Real FPS depends on your PC, GPU,
driver, GameLoop version and the scene. Run the 60-second benchmark before and
after to see the real difference on your PC.

### Does it need root?

No. It uses normal ADB access.

### Why does it ask for administrator permission?

GameLoop runs as administrator, so combos and macros need the app elevated too
([details](#administrator-mode)). HKLM tweaks, restore points,
`QMEmulatorService` and deep RAM clean also need it. Everything else works
without it.

### Does recording lower my FPS?

Very little on most PCs: capture uses Desktop Duplication and the GPU's video
encoder, not the CPU. Lower the recording resolution or frame rate if you see
a drop.

### Does it work with PUBG Mobile Korea/China/Taiwan?

The Graphics Editor is built for PUBG Mobile Global (`com.tencent.ig`). The
overlays, crosshair, recorder, combos and Windows tools work with any game.

### Does the app upload my data?

No. It talks to your local ADB device and Windows only, and opens the community
links you click.

---

## Community

- Discord: <https://discord.gg/5W94sffEj>
- YouTube: <https://www.youtube.com/@TDMxRUSH>
- TikTok: <https://www.tiktok.com/@7vxfps>

Bug reports and ideas are welcome in GitHub Issues or on Discord.

## Credits

- Application and design: **7Vx MOEZ**.
- Bundled fonts: **Outfit** and **JetBrains Mono**, SIL Open Font License 1.1
  (see [assets/fonts/OFL.txt](assets/fonts/OFL.txt)).
- Animated Discord, YouTube and TikTok icons: **Icons8**
  (<https://icons8.com>), used with attribution.
- Built with **Python**, **PySide6** and **PyInstaller**. Recording uses
  **FFmpeg** when it is installed on your PC (not bundled).

## License

MIT License. See [LICENSE](LICENSE).

## Disclaimer

7vxOptimizer is provided as-is, without warranty. It is not affiliated with
Tencent, PUBG Mobile, or GameLoop. You are responsible for following the terms
of service of any game, emulator, or platform you use. Back up important files
before applying changes.
