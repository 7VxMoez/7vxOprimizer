# 7vxOptimizer

<p align="center">
  <img src="assets/icon.png" width="96" alt="7vxOptimizer icon" />
</p>

<p align="center">
  <strong>PUBG Mobile graphics editor + GameLoop, Windows &amp; overlay toolkit</strong><br />
  Real ADB. Real registry. Real backups. No root. No fake success.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-3.1.0-7c3aed" alt="Version 3.1.0" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0ea5e9" alt="Windows 10 and 11" />
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT License" />
  <img src="https://img.shields.io/badge/root-not%20required-111827" alt="No root required" />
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
> fields and documented Windows/Android settings. No tool can guarantee account
> safety. Back up your data and use at your own risk.

---

## What is 7vxOptimizer?

7vxOptimizer is a Windows desktop tool for PUBG Mobile Global
(`com.tencent.ig`) and GameLoop. It combines:

- a real `Active.sav` graphics editor with verified backups and rollback;
- a GameLoop resolution editor that reads real Windows monitor modes;
- a real Windows **Display Resolution** changer with automatic Keep/Revert;
- a complete **GameLoop Settings** page for general, display, audio, device,
  resolution, quality, and FPS controls;
- a **Mouse Studio** page with five DPI stages, polling reference, button
  maps, G-Shift, sensor/HITS/lighting notes, game profiles and verified
  Windows pointer controls;
- a **Jump + Prone** key-simulation page for the GameLoop key map you configure;
- a **Macro / Recoil** page with UMT-style Right/Down/Left/Up values,
  RapidFire, auto clicker, custom actions and INI/UMT import/export;
- a measured **RAM Cleaner** with protected game/anti-cheat processes;
- an **Overlay & Visuals** page with a draggable/click-through performance
  monitor, preset screen tints and reversible Windows gamma/color tuning;
- the original eight GameLoop/Windows tweaks plus twenty reversible
  Windows options, a startup manager and built-in Windows tool shortcuts;
- thirteen real Android ADB boost profiles;
- a one-click GameLoop killer;
- a safe joystick speed editor, Deep Clean, and app-data snapshots.

Closing the window hides it to the notification area (tray). Use **Quit
7vxOptimizer** from the tray menu to exit completely.

This is not a mockup. Every button performs real work, every write is verified,
and the app refuses to claim success when the device, save file, registry, or
ADB command does not actually change.

**No root. No anti-cheat bypass. No invented properties. No invented sensor values.**

---

## Screenshots

| Dashboard | Graphics Editor |
| --- | --- |
| ![Dashboard](assets/screenshots/dashboard.png) | ![Graphics Editor](assets/screenshots/editor.png) |

| GameLoop Resolution | Display Resolution |
| --- | --- |
| ![GameLoop Resolution](assets/screenshots/resolution.png) | ![Display Resolution](assets/screenshots/display_resolution.png) |

| GameLoop Settings | Mouse Studio |
| --- | --- |
| ![GameLoop Settings](assets/screenshots/gameloop_settings.png) | ![Mouse Studio](assets/screenshots/mouse_dpi.png) |

| Jump + Prone | Macro |
| --- | --- |
| ![Jump + Prone](assets/screenshots/jump_prone.png) | ![Macro](assets/screenshots/macro.png) |

| Optimizer + Tools | ADB Boost |
| --- | --- |
| ![Optimizer + Tools](assets/screenshots/optimize.png) | ![ADB Boost](assets/screenshots/adb_boost.png) |

| Overlay & Visuals | GameLoop Launcher |
| --- | --- |
| ![Overlay & Visuals](assets/screenshots/display_studio.png) | ![GameLoop Launcher](assets/screenshots/launcher.png) |

<details>
<summary>More screenshots: Joystick Speed, Deep Clean, Backup &amp; Restore</summary>

| Joystick Speed | Deep Clean | Backup &amp; Restore |
| --- | --- | --- |
| ![Joystick Speed](assets/screenshots/joystick.png) | ![Deep Clean](assets/screenshots/clean.png) | ![Backup & Restore](assets/screenshots/backups.png) |

| Settings |
| --- |
| ![Settings](assets/screenshots/settings.png) |

</details>

---

## Feature tour

### Dashboard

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
  workflow.

### GameLoop Resolution

- Enumerates real Windows monitors and their real Win32 display modes.
- Selects the target monitor that drives support checks.
- Reads GameLoop's real `VMResWidth` and `VMResHeight` registry values.
- Shows the current GameLoop resolution even when it is not a preset. If the
  current size is missing from the list, **ADD THIS RESOLUTION** adds it locally.
- Presets: Low End `1280 x 1080`, Classic `1440 x 1080`, Sharp `1920 x 1440`,
  Native `2880 x 2160`, Wide `1720 x 1080`, iPad Square `2300 x 1920`,
  iPad Pro View `2200 x 2180`, Ultra Wide Tall `1920 x 1800`, and
  UltraWide Max `1920 x 1900`.
- Custom width and height inputs, **SCAN MONITORS**, **MATCH MY DESKTOP
  RESOLUTION** ON/OFF, and verified writes.
- **STRETCH TO FILL / REMOVE BLACK BARS** applies real per-app Windows
  compatibility flags and restores the exact previous value when switched off.
- **GPU SCALING** applies documented Windows high-performance GPU,
  swap-effect upgrade, and VRR preferences.
- **GPU SCALING HELP** explains the driver-level Stretch/Full-panel settings
  that only NVIDIA, Intel, or AMD control panels can change. The app never
  pretends to change a driver setting it cannot.

### Display Resolution

- Changes the **real Windows desktop mode** on the selected monitor, not just
  a GameLoop registry value.
- Scans the active displays with Win32 and lists the exact modes Windows and
  the graphics driver report.
- Includes the current GameLoop VM size in the list as a reference. If the
  monitor does not expose that exact size, Windows can reject it; the app does
  not claim it will work.
- Supports a reported resolution/refresh pair or a **custom width, height and
  Hz** combination.
- **TEST MODE** asks Windows to validate a mode without changing the screen.
- **APPLY** uses `ChangeDisplaySettingsExW`, reads the real mode back, and
  verifies it before recording the change.
- After a change, a topmost **KEEP CHANGES / REVERT** dialog counts down
  from 15 seconds. If you do nothing, the previous mode is restored
  automatically.
- **RESTORE PREVIOUS DISPLAY MODE** uses the last verified change history.
- **OPEN WINDOWS DISPLAY SETTINGS** opens the native Windows page for advanced
  driver options.
- If Windows or the driver rejects a mode, no fake success is shown and the
  previous mode is kept.

### GameLoop Settings

- Mirrors the installed GameLoop client's Basic, Engine, Phone, and Game
  settings using the exact registry value names it reads.
- **General:** run at Windows startup (machine-wide), hide advanced watermarks,
  best fixed window ratio / DPI aware, auto-download reserved game, language,
  and country/district.
- **Screen & engine:** Auto / OpenGL+ / DirectX+ renderer override,
  anti-aliasing Off / Balanced / Ultra, rendering cache, global rendering cache,
  dedicated GPU priority, rendering optimization, VSync, memory, processor,
  screen DPI, and the real VM width/height.
- **Audio:** WaveOut or DirectSound, plus real Windows MMDevice playback and
  recording endpoints read from the active Windows endpoint registry.
- **Device / model:** custom brand and model fields, the requested
  `SAMSUNG S24 ULTRA` / `22081212C` preset, additional real phone models, and
  any `phone_device.json` profiles found in the local GameLoop installation.
- **Game resolution presets:** SD 720p default, HD 1080p for GTX 660 or better,
  and FHD 2K for GTX 1060 or better.
- **Quality and FPS:** Automatic / Smooth / Balanced / HD, plus 30, 40, 60, 90,
  and the current 120 value. These write GameLoop's real
  `com.tencent.ig_ContentScale`, `com.tencent.ig_RenderQuality`, and
  `com.tencent.ig_FPSLevel` values.
- **One Apply action** writes only changed values, reads every value back, and
  stores the exact previous values in `gameloop_settings_backups.json`.
- **RESTORE LAST APPLIED** puts the exact previous values back, including
  deleting values that did not exist before.
- **Honest notes:** DirectX+ matches the verified current GameLoop path.
  OpenGL+ is a legacy override and this build may still choose DirectX+; Auto
  removes both explicit overrides. FPS and resolution are requests, not measured
  frame rates. Restart GameLoop after applying.

### Mouse Studio

- **G HUB-style profiles:** five DPI stages, polling-rate reference, editable
  button maps, G-Shift, HERO 2 sensor fields, HITS values, LIGHTSYNC color,
  game profiles, local JSON export/import and stored OBS fields. Hardware-only
  values are clearly labelled and never claimed to be written to the mouse.
  Use Logitech G HUB for real on-board memory, sensor, polling and lighting.
- Changes real Windows pointer settings through documented
  `SystemParametersInfoW` calls, then reads them back from both Windows and the
  registry. No driver, anti-cheat, game file or memory is touched.
- **Apply Active Stage** writes only the real Windows pointer speed for the
  selected stage; the DPI value remains a local reference.
- **Pointer:** 1-20 Windows pointer speed with presets, Enhance pointer
  precision (acceleration) and its two thresholds.
- **Click:** double-click speed with presets, swapped primary button, and
  snap-to-default-button.
- **Scroll:** wheel scroll lines with presets, including 0 to disable.
- **Hardware DPI:** entered by you from your mouse driver. Windows has no
  generic hardware-sensor DPI API, so the app never guesses or claims to write
  it. The entered DPI and in-game sensitivity are saved locally and used only
  for an informational eDPI calculation.
- **Windows defaults** loads the stock values into the form without applying
  them; **APPLY MOUSE SETTINGS** writes only changed values and makes them
  active immediately.
- **RESTORE LAST APPLIED** puts the exact previous values back. A failed
  read-back automatically rolls back and reports the mismatch instead of
  showing success. No FPS or account-safety claim is made.

### RAM Cleaner

- **FREE UP RAM** calls `EmptyWorkingSet` on accessible background processes,
  then reads the real Windows physical-memory counters again. The log reports
  the actual available-memory delta, including a negative delta if Windows
  reclaims pages immediately.
- **Protect GameLoop** is on by default: GameLoop, AndroidEmulator, the
  foreground game and known anti-cheat processes are skipped because trimming
  them can cause stutter.
- **DEEP CLEAN (ADMIN)** purges the Windows standby list through
  `NtSetSystemInformation` and is only available when 7vxOptimizer is elevated.
  It is never run silently and it does not delete personal files.
- The page lists the largest accessible working sets, reports every protected
  or skipped process honestly, and makes no FPS or account-safety claim.

### Overlay & Visuals

- **Performance monitor:** an always-on-top Qt card with eight layouts
  (horizontal, horizontal 2, upright, upright 2, Evaluation, Advanced Mode,
  Immersion and NARAKA Only), a click-through lock, edge snapping
  ("adsorption"), opacity and refresh timing controls.
- **Sensors:** Basic, CPU, GPU and Memory categories. FPS, 1% low, 0.1% low,
  frame time, current time, run time, download/upload rate, battery percentage,
  CPU usage/model/clock, foreground-process GPU-engine usage, GPU model and
  system RAM are read from documented Windows APIs. Motherboard voltage,
  CPU/GPU temperature, voltage, power, GPU clock and NPU counters need a vendor
  driver or third-party sensor service; they show **N/A** rather than a guess.
- **FPS source:** DWM unique-frame timing. This is a real measurement for
  windowed/borderless presentation, not a DirectX hook. Exclusive-fullscreen,
  anti-cheat-protected games, remote-desktop sessions and machines with DWM
  composition disabled may report **N/A** instead of a usable frame rate.
- **Hotkeys:** `Ctrl+Shift+Tab` opens this page, `Ctrl+F10` shows/hides the
  monitor, and `Ctrl+F5` toggles the visual effect. They use documented
  `RegisterHotKey`, not a keyboard hook.
- **General controls:** reset the FPS sample history, change refresh timing,
  move the card after unlocking position, and open the native Windows
  display/OLED settings page.
- **Visual enhancement:** Bright, Gentle, High Brightness, BenQ, Movie, Snow
  Prevention, Daytime, APEX, COD 16 and Genshin presets; tint color/opacity,
  effect strength, a simulated before/after divider and a real click-through
  screen tint.
- **Display color:** Dark Scene Balance, Digital Vibration (gamma/channel
  approximation), channel selection, brightness, contrast, gamma and hue,
  reference patches, and **RESTORE DEFAULTS**. The original gamma ramp is
  captured before the first change and restored by **RESTORE DEFAULTS** or when
  the app exits.
- **Honest limits:** the tint is an overlay, not a game-driver filter. NVIDIA
  Digital Vibrance, GPU color pipelines and exclusive-fullscreen hooks are not
  claimed. If the process is killed, Windows keeps the last gamma ramp until
  the session ends.

### Jump + Prone

This page sends two keys at the same instant with one documented Win32
`SendInput` call. It does not edit PUBG Mobile, GameLoop files, game memory, or
anti-cheat components.

1. In **PUBG Mobile -> Settings -> Controls**, set **Jump / Climb** to separate
   buttons.
2. Open **GameLoop -> Key Mapping** and assign an unused letter to **Climb /
   second jump**.
3. Type that letter in the **Climb / second jump key** box and your normal prone
   letter in the **Prone key** box.
4. Choose the button that fires both letters: left, right, middle, or a side
   button mapped by the mouse driver as **G4 / G5**.
5. Tick the risk acknowledgement and press **ARM JUMP + PRONE**.

**REPEAT WHILE HOLDING** is not used here: each press fires the pair once.
**SAVE CONFIG** stores the letters and button locally. By default the page fires
only while GameLoop is the foreground window. The log reports how many input
events Windows accepted; it never claims the game reacted. This is input
automation and may violate game/emulator rules - use at your own risk.

### Macro / Recoil

The Macro page is a local, visible input-automation studio. It uses `SendInput`
only: no process injection, no memory reads/writes, no anti-cheat bypass, and no
hidden driver.

- **UMT-style recoil:** each macro stores Right, Down, Left, Up and Delay in
  the same signed format as UMT (`Down=2`, `Up=-1` moves 1 pixel down per
  tick). **IMPORT UMT** reads `[scope]` INI sections and **EXPORT UMT** writes
  them back. Classic directional pulses remain available when all offsets are 0.
- **Recoil control:** adjustable Left, Right, Up and Down pulses, recoil delay
  (ms), movement strength, a custom AIM key, and Recoil **ON/OFF** key bindings.
  The built-in crosshair overlay shows the current macro and status.
- **Custom macros:** add, rename, select and delete macros; choose a color and
  one of four play modes: **Play once (no repeat)**, **Repeat while holding**,
  **Toggle on/off**, and **Sequence** (tap plays once, hold repeats while held).
- **Actions:** key down/up, tap, mouse down/up, click, relative move, scroll,
  delay, text and emojis, launch application, and system key combinations.
  **RECORD KEYSTROKES** appends keys/clicks pressed on the window;
  **SHOW KEY DOWN/KEY UP** adds event lines to the log.
- **Standard delays:** optional fixed delay between actions (50 ms by default)
  plus per-action delay values; **RESET** clears the current action list and
  **SAVE CONFIG** persists everything locally.
- **RapidFire:** enable Pistol and/or DMR profiles, separate adjustable delays
  for each, and a custom RapidFire AIM key.
- **Auto clicker:** choose left/right/middle/G4/G5, click delay (ms), and
  repeat-while-holding or toggle mode.
- **In-game menu:** draggable always-on-top status panel with SHOW/HIDE key
  bindings, live macro status, and current macro display.
- **Export/import:** choose your own `.ini` name when exporting. Exported files
  are listed in the app and saved only under the local app-data folder;
  nothing is uploaded or attached to releases.

Arming requires an explicit risk acknowledgement. By default all automation is
blocked unless GameLoop is the foreground window. The app reports only the input
events Windows accepted and never claims an in-game effect, FPS result, or
account-safety outcome.

### Optimizer + Tools

Header: *Safe, reversible GameLoop and Windows tweaks for priority, GPU
preferences, latency and background overhead.*

Real options:

1. **Emulator High Priority (CPU + GPU)** - IFEO `CpuPriorityClass` for the
   emulator executables plus running-process priority.
2. **Force Dedicated GPU + VRR / Swap Upgrade** - Windows per-app
   `GpuPreference=2;` and DirectX global swap/VRR tokens.
3. **Prefer VT-x over Hyper-V (Emulator)** - toggles Tencent AppMarket
   `AutoStart` and reports the real Windows hypervisor status. It does not
   silently rewrite the machine-wide Hyper-V boot policy.
4. **Engine Render Boost** - real GameLoop render optimization, shader cache,
   DirectX path, and VSync registry values.
5. **MMCSS Games Priority Profile** - Windows Multimedia Class Scheduler
   `Tasks\Games` priority values.
6. **System Responsiveness + Network Throttle Off** - MMCSS
   `SystemResponsiveness` and `NetworkThrottlingIndex`.
7. **Disable Game DVR / Xbox Game Bar** - HKCU Game DVR and Game Bar values.
8. **Disable Update Delivery Optimization (P2P)** - Delivery Optimization
   `DODownloadMode=0`.

Every option that actually changes a value snapshots the exact previous
registry value first. `APPLY SELECTED` verifies the new values. `REVERT SELECTED`
restores the saved values or removes values that did not exist before. System
Restore point creation is optional and its real result is reported.

The **Windows Optimizer** area adds twenty reversible documented values
(Game Mode, Game Bar/DVR, mouse acceleration, background apps, dark mode,
Explorer options, taskbar options, long paths, hardware GPU scheduling,
Developer Mode and more), a startup-item manager, and shortcuts to Task
Scheduler, Installed apps, Power options, System Restore, Disk Cleanup,
Device Manager, Windows Update, Storage settings and Services. Machine-wide
options use one UAC prompt; every option has a saved pre-change snapshot.

### ADB Boost

Select Android boosts, press `SAVE SELECTED`, then `LAUNCH OPTIMIZED ENGINE`.
The page starts GameLoop with `-vm 100`, connects ADB, and applies the saved
selection when the VM is online. A cold boot can take a while, so the optimized
launch waits and retries the `127.0.0.1:5555` endpoint for up to 60 seconds
before reporting that it is still offline.

Thirteen profiles:

- 240Hz Compositor & Frame Pacing
- Hyper Input (low-latency touch)
- Zero Animations
- Sustained Performance Mode
- GPU Render Tune (HWUI)
- Network TCP Tune
- Game Foreground Lock
- Memory & Runtime (Dalvik/GC)
- Pre-Match Memory Lock
- Storage & Dex
- Updatable Game Driver
- Low-Latency Audio
- Vibrance

Commands use real `settings`, `getprop`, `setprop`, `cmd`, and `am` calls.
Unsupported commands and optional settings are reported instead of being shown
as success. No root or invented property is used.

Android boost commands are documented Android settings, not a magic FPS switch.
You can change them back in Android Settings or with the same ADB command. The
app's automatic backup/revert system applies to the Windows optimization page.

### GameLoop / PUBG Mobile Launcher

- Detects a real GameLoop installation, including `AndroidEmulatorEn.exe` on
  C:, D:, E:, F:, and G:.
- Shows the real `QMEmulatorService` daemon state. If **KILL GAMELOOP** stopped
  it, the launcher starts it automatically before starting the VM.
- **START DAEMON** repairs a stopped `QMEmulatorService` manually.
- Starts the Android VM with the exact `-vm 100` profile.
- Shows the detected executable and real process state.
- Success is reported only when an `AndroidEmulator` process actually appears.
- Refuses to start a second VM while GameLoop is already running.
- Uses the Windows UAC prompt when GameLoop's manifest requires administrator
  rights. The app itself stays non-elevated. Cancelling UAC is reported honestly.
- Browse to a custom executable, auto-detect again, or refresh status.

### Joystick Speed Editor

- Edits GameLoop's real key-map file at
  `%APPDATA%\AndroidTbox\TVM_100.xml`.
- Shows the four WASD `CrossKey` speeds: Normal 720P, Smart 720P, Smart 1080P,
  and Smart 2K.
- Each mode has its own speed field. `USE RECOMMENDED 150` and
  `RESET ALL TO DEFAULT 0` only fill the fields; they do not write immediately.
- Changes only the four lower-case `speed` attributes. Every other byte is
  preserved.
- Writes a timestamped, read-back-verified snapshot to the app-data
  `snapshots/joystick` folder before every apply or restore.
- Warns when GameLoop is running because GameLoop can rewrite the key-map file
  when it exits.

### Deep Clean

- **CLEAN ALL** empties the Recycle Bin, flushes the DNS resolver cache, and
  removes safe temporary files and caches: user temp, Windows temp, Windows
  Update downloads, DirectX and GPU shader caches, crash dumps, Windows Error
  Reporting, Windows internet cache, and Edge / Chrome / Brave browser caches.
- Measures every location before and after cleaning.
- Locked or access-protected files are reported as skipped, not counted as
  deleted.
- **SELECT FOLDER** cleans the contents of one folder after a permanent-delete
  confirmation. The folder itself stays.
- Refuses drive roots, Windows, Program Files, ProgramData, personal account
  roots, and the app's own app-data snapshot folders.
- Protects the running PyInstaller `_MEI` extraction folder and the app-data
  snapshot folders.

### Backup & Restore

- Every apply and restore creates a timestamped snapshot first.
- Snapshots live in `%LOCALAPPDATA%\7vxOptimizer\snapshots`, never in a
  visible backup folder next to the executable, and are never automatically
  deleted.
- Every backup is read back from disk and parsed before it is trusted.
- Restore backs up the current save first, pushes the selected backup, verifies
  every byte, and rolls back if verification fails.
- Any backup can be verified in place. Invalid backups cannot be restored.

### Settings

- ADB path override with Browse and Auto-detect.
- Connection status, reconnect, and disconnect.
- Accent colors: cyan, blue, violet, and emerald.
- Auto-connect on editor open.
- Safety model and version information.

---

## How it works

### 1. ADB connection

The app uses a real `adb.exe`. It can auto-detect Android SDK Platform-Tools,
GameLoop's bundled ADB, or a path you choose. Every device command is sent to a
specific serial with `adb -s <serial> ...`; no serial is hardcoded.

When GameLoop is running, the app also tries its local endpoint
`127.0.0.1:5555`. If the device is unauthorized or offline, the UI shows the
real ADB state and stops.

### 2. `Active.sav` apply pipeline

`APPLY TO ACTIVE.SAV` runs these steps in order:

1. Validate the connection, PUBG package, and target save path.
2. Force-stop PUBG Mobile and wait for its process to exit.
3. Pull the latest `Active.sav` from the device.
4. Parse the complete GVAS file and validate all six target records.
5. Write a timestamped backup and read it back from disk.
6. Patch only the requested 4-byte integer fields in place.
7. Push the patched file to the device.
8. Pull it back and compare every byte.
9. Restart PUBG Mobile and report whether its process appeared.
10. On a write or verification failure, push and verify the original save
    automatically. If rollback also fails, the UI says so honestly and offers
    the verified backup for manual restore.

The original is never overwritten before a verified backup exists. The app does
not invent properties, add checksums, use root, or bypass anti-cheat.

Required device path:

```text
/sdcard/Android/data/com.tencent.ig/files/UE4Game/ShadowTrackerExtra/ShadowTrackerExtra/Saved/SaveGames/Active.sav
```

### 3. Windows optimization writes

- HKCU values are written directly with `winreg`, then read back.
- HKLM values are written through one elevated `reg.exe import` and one UAC
  prompt.
- Every change is snapshotted before writing.
- Revert restores the exact previous value or deletes a value that did not exist
  before.
- A failed verification is reported as a failure, never as success.
- System Restore points are created through Windows `Checkpoint-Computer` and
  the real result is shown.

### 4. GameLoop and Windows display handling

- Windows monitors and modes come from Win32 `EnumDisplayDevicesW` and
  `EnumDisplaySettingsW`.
- GameLoop's current VM size comes from `HKCU\Software\Tencent\MobileGamePC`
  values `VMResWidth` and `VMResHeight`.
- GameLoop resolution writes are read back and verified. If Windows does not
  keep the values, the previous size is restored and the UI reports the failure.
- GameLoop resolution writes are blocked while the GameLoop VM is running
  because GameLoop can overwrite them on exit.
- The separate **Display Resolution** page changes Windows itself with
  `ChangeDisplaySettingsExW`. It runs a driver-supported `CDS_TEST` first, then
  applies with `CDS_UPDATEREGISTRY`, reads the real mode back, and records a
  small `display_mode_history.json` entry.
- A countdown **KEEP CHANGES / REVERT** dialog protects the new mode. If the
  driver does not keep it, the previous mode is restored and an error is shown.

### 5. GameLoop Settings writes

- The page reads the exact values under
  `HKCU\Software\Tencent\MobileGamePC` and the machine-wide
  `HKLM\SOFTWARE\WOW6432Node\Tencent\MobileGamePC\AppMarket\AutoStart`.
- Only values that differ from the current registry state are written.
- Each changed value is snapshotted before the write. HKCU writes are verified
  by reading them back; HKLM auto-start uses one normal Windows UAC prompt.
- The full changed-value snapshot is stored in
  `gameloop_settings_backups.json`. **RESTORE LAST APPLIED** restores the exact
  previous values or deletes values that did not exist before.
- Audio endpoints are enumerated from Windows MMDevice registry data and are
  written as real endpoint IDs.
- Render mode, game definition, quality, and FPS are written to the same values
  the installed GameLoop client uses. The page labels inferred legacy overrides
  and never claims a measured FPS gain.
- Anti-cheat components, game memory, and game code are not touched.

### 6. Mouse settings writes

- The page uses documented `SystemParametersInfoW` actions for pointer speed,
  acceleration and thresholds, double-click time, button order, snap-to-default
  and wheel scroll lines. Every write uses `SPIF_UPDATEINIFILE | SPIF_SENDCHANGE`.
- The same values are written and verified in
  `HKCU\Control Panel\Mouse` and `HKCU\Control Panel\Desktop`.
- Only changed values are written. A snapshot is saved to
  `mouse_settings_backups.json` before any write.
- After the write, each live value is read back from Windows. Any mismatch
  automatically restores the exact previous registry values and previous live
  values, then reports the mismatch.
- **RESTORE LAST APPLIED** restores the snapshot and removes values that did not
  exist before. A failed rollback keeps the snapshot for another attempt.
- Hardware mouse DPI is never written or guessed; it is a local reference value
  from your own mouse driver.

### 7. ADB boost handling

- Each boost is a set of real shell commands.
- Commands with a verifier are read back and compared with the expected value.
- Optional commands that an Android build does not expose are logged as
  optional warnings.
- A command that fails or returns an error is logged as failed. The page never
  turns a failed command into a success message.

### 8. KILL GAMELOOP

The killer:

- finds real GameLoop install roots from existing emulator executables;
- lists processes whose executable path starts with those roots;
- stops only those processes;
- stops `QMEmulatorService` through UAC when required;
- lists the remaining processes and service after the attempt;
- reports exactly what is still running.

Because stopping `QMEmulatorService` can make GameLoop show a daemon/demon
error, the launcher checks the service before every launch and starts it again
with one normal Windows UAC prompt. It does not kill unrelated Windows
processes.

---

## The six edited properties

The save is an Unreal Engine 4 **GVAS** save with a `SettingConfig_C` object.
Only these `IntProperty` values are ever changed:

| Property | Section |
| --- | --- |
| `LobbyRenderQuality` | Lobby |
| `LobbyRenderStyle` | Lobby |
| `LobbyFPS` | Lobby |
| `BattleRenderQuality` | Battle |
| `BattleRenderStyle` | Battle |
| `BattleFPS` | Battle |

### Quality values

| Value | Name |
| ---: | --- |
| 1 | Super Smooth |
| 2 | Smooth |
| 3 | Balanced |
| 4 | HD |
| 5 | HDR |
| 6 | Ultra HD |

### FPS values

| Value | Name | Target |
| ---: | --- | ---: |
| 3 | Medium | 20 FPS |
| 4 | High | 30 FPS |
| 5 | Ultra | 40 FPS |
| 6 | Extreme | 60 FPS |
| 7 | Extreme+ | 90 FPS |
| 8 | Ultra Extreme | 120 FPS |

### Render style values

| Value | Name |
| ---: | --- |
| 1 | Classic |
| 2 | Colorful |
| 3 | Realistic |
| 4 | Soft |
| 5 | Movie |

The target FPS is a configuration target, not a measured frame rate. The
Overlay & Visuals monitor reports measured DWM frame timing; it does not invent
per-game FPS numbers or claim that a saved FPS target was achieved.

---

## Safety and reversibility

- **Verified backup first.** No `Active.sav` write happens without a backup that
  was read back from disk.
- **Byte-for-byte verification.** The patched save is pulled back and compared.
- **Automatic rollback.** A failed write triggers a push and verify of the
  original save.
- **Exact registry snapshots.** Optimize, GameLoop Settings, Mouse Studio and system tweaks save
  the previous value before every change and restore it on revert.
- **GameLoop Settings verification.** Only changed values are written, every
  write is read back, and the last apply can be restored exactly.
- **Mouse read-back.** Windows mouse values are verified live after apply; any
  mismatch rolls back both the registry and the live values.
- **Gamma restore.** Display color changes capture the previous primary-display
  gamma ramp and restore it with **RESTORE DEFAULTS** or on normal exit. The
  overlay and tint are click-through windows; neither injects into a game.
- **One UAC prompt when needed.** HKLM changes, System Restore points, and
  `QMEmulatorService` use normal Windows elevation. The app itself stays
  non-elevated.
- **Keep/Revert display safety.** A Windows display-mode change is verified and
  protected by a 15-second automatic revert.
- **No root.** The tool does not root the phone or emulator.
- **No anti-cheat bypass.** It does not inject into the game, modify memory, or
  patch game code.
- **No fake success.** Failed commands, unsupported Android settings, missing
  modes, and denied UAC prompts are reported honestly.
- **Path guards.** Deep Clean and the GameLoop killer refuse dangerous system
  roots and only touch their intended targets.

---

## Requirements

- Windows 10 or 11, 64-bit.
- Python 3.10+ only if you run from source.
- `PySide6` for running from source.
- Android SDK Platform-Tools `adb.exe`, or a working ADB bundled with an
  emulator. The app can auto-detect common locations.
- An Android device or emulator with USB debugging enabled and authorized.
- PUBG Mobile Global (`com.tencent.ig`) installed and launched at least once so
  `Active.sav` exists.
- GameLoop installed for the GameLoop launcher, resolution, settings, killer,
  and ADB boost pages. The save editor itself does not require GameLoop.

### Phone setup

1. Enable **Developer options -> USB debugging**.
2. Connect the USB cable and unlock the phone.
3. Accept **Allow USB debugging?** on the device.
4. Launch PUBG Mobile once and reach the lobby.
5. Open 7vxOptimizer, press **CONNECT DEVICE**, then **RELOAD FROM DEVICE**.

On Android 11+, some app-specific folders are protected. If ADB reports
`permission denied`, the tool stops safely instead of using root or an unsafe
workaround.

### GameLoop setup

1. Install GameLoop and start it once so it creates its registry values and
   `TVM_100.xml`.
2. In GameLoop, enable the ADB bridge in Control Panel.
3. In 7vxOptimizer, confirm the detected `AndroidEmulatorEn.exe`.
4. Start the VM with `LAUNCH GAMELOOP`, wait for Android to boot, then connect.
5. The editor can also auto-connect to `127.0.0.1:5555`.

---

## Download and run

### Prebuilt EXE

Download the latest `7vxOptimizer.exe` from the GitHub **Releases** page, or
build it yourself with the steps below.

The EXE is unsigned. Windows SmartScreen may show a warning for an unsigned
application. Only choose **More info -> Run anyway** if you trust the source.

Local build verification for v3.1.0:

```text
Size:   48,275,992 bytes
SHA256: D6A12F1C8EF3927D6D3B271F24A8A4D27C743D9253138D5478CB5046168E5ABD
```

Re-run the build and compare the hash if you want to verify the binary.

### Run from source

```bat
git clone https://github.com/YOUR-USERNAME/7vxOptimizer.git
cd 7vxOptimizer
python -m pip install -r requirements.txt
python main.py
```

Optional packaged smoke test:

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

The EXE runs unprivileged. Windows asks for administrator permission only when
you choose an HKLM tweak, create a restore point, stop `QMEmulatorService`, or
launch GameLoop when its manifest requires elevation.

---

## Tests

```bat
python tests\selftest.py
python tests\ui_smoke.py
```

The suite covers:

- GVAS parsing and byte-level patch safety;
- verified registry write/restore;
- Win32 display/mode parsing and Windows display-mode validation;
- ADB boost command and read-back handling;
- GameLoop daemon state, launch ordering, and killer targeting;
- backup creation and validation;
- fake-device apply, restore, verification, and rollback;
- ADB parsing, clean daemon recovery, and GameLoop endpoint handling;
- GameLoop Settings presets, real value names, temp-HKCU apply/restore, and
  audio endpoint IDs;
- Mouse settings SPI actions, value clamping, temp-HKCU apply/restore, and
  failed-verification rollback;
- synthetic key parsing, mocked Jump + Prone key pairing, macro play modes,
  RapidFire/recoil/auto-clicker state, and INI export/import;
- overlay layout/FPS/network math and the honest N/A sensor contract;
- gamma-ramp construction, channel isolation, presets and visual config
  validation;
- offscreen navigation across all seventeen pages.

Current status: **115 self-tests passing** (the suite can skip one real-save
test on a clean clone without the private save) and **UI smoke test passing**. Set
`MOEZ_TEST_SYNTHETIC=1` to force the synthetic GVAS fixture. The input tests use
a mocked sink, so no real keystroke or click is sent during testing.

---

## Project layout

```text
main.py                    Application entry point
7vxOptimizer.spec       PyInstaller one-file build
build_exe.bat              Install deps, run tests, build
requirements.txt           PySide6 only
assets/app.ico             Application icon
assets/icon.png            README icon (256x256)
assets/check.png           Checkbox tick asset
assets/fonts/              Bundled Outfit + JetBrains Mono (SIL OFL)
assets/social/             Animated Discord, YouTube and TikTok GIF icons
assets/screenshots/        README screenshots
mzb/
  core/
    adb.py                 Real adb.exe client and device session
    gameloop.py            GameLoop detection, -vm 100 launch and killer
    display.py             Win32 monitor modes, VMRes and scaling helpers
    registry.py            Verified HKCU/HKLM writes, backups, UAC helper
    utils.py               Paths, JSON settings, activity log
  engine/
    sav.py                 Strict GVAS parser, in-place patcher, value maps
    backups.py             Timestamped verified backup manager
    tvm.py                 Safe TVM_100.xml joystick speed editor
    editor.py              Connect, load, apply and restore workflows
    optimizer.py           Eight reversible GameLoop/Windows optimizations
    system_tweaks.py       Twenty reversible Windows values with snapshots
    system_tools.py        System info, startup manager, power plans and tools
    ram_cleaner.py         Measured working-set trim and standby purge
    performance_monitor.py DWM frame timing, CPU/GPU/network/battery sensors
    visual_tuning.py       Presets, gamma ramps and reversible color control
    mouse_profiles.py      G HUB-style local mouse profiles
    adb_boost.py           Thirteen real Android ADB boost profiles
    gameloop_settings.py   Real GameLoop registry settings, presets and restore
    mouse_settings.py      Verified Windows mouse controls, snapshot and restore
    input_sim.py           Documented Win32 SendInput and key-name helpers
    jump_prone.py          Simultaneous key-pair config and runtime
    macro_engine.py        Macro config, UMT values, runtime and INI export
    state.py               Persistent user settings
  ui/
    main_window.py         Sidebar, top bar, task runner, tray and hotkeys
    overlay.py             Monitor card and click-through visual tint windows
    theme.py               Liquid-glass QSS and accent palettes
    widgets.py             Glass panels, cards, nav and progress widgets
    pages/
      dashboard.py         Live status, quick actions, KILL GAMELOOP
      editor.py            Graphics Editor page
      joystick.py          Joystick Speed Editor page
      resolution.py        GameLoop resolution, monitor and scaling page
      display_resolution.py Real Windows display mode + Keep/Revert page
      gameloop_settings.py GameLoop general/display/audio/device/game page
      mouse_dpi.py         Mouse Studio profiles + Windows pointer controls
      display_studio.py    Overlay, filters and display color tuning page
      jump_prone.py        Jump + Prone simultaneous key simulation page
      macro.py             UMT recoil, RapidFire, auto clicker and macro page
      ram_cleaner.py       RAM Cleaner page
      optimize.py          Optimizer + Tools page
      adb_boost.py         ADB Boost and optimized launch page
      launcher.py          GameLoop / PUBG Mobile Launcher page
      deep_clean.py        Deep Clean page
      backups.py           Snapshot manager page
      settings.py          Settings page
tests/selftest.py          Headless engine/workflow self-tests
tests/ui_smoke.py          Offscreen UI navigation smoke test
tools/
  make_icon.py             Dependency-free icon generator
  capture_ui.py            Offscreen UI preview generator
```

---

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `adb.exe was not found` | Install Android SDK Platform-Tools, or set the full path in **Settings -> Connection**. |
| Device `unauthorized` | Unlock the phone, accept the USB debugging prompt, tick **Always allow**, then reconnect. |
| Device `offline` | Reconnect the USB cable, unlock the device, then press Connect again. |
| `PUBG Mobile Global is not installed` | Install `com.tencent.ig` on the connected device and launch it once. |
| `Active.sav was not found` | Launch PUBG Mobile, finish loading the lobby, then press **RELOAD FROM DEVICE**. |
| Permission denied on the save file | Close PUBG Mobile. On Android 11+ the folder may be protected; the tool will not root the device or bypass it. |
| Game did not restart | The save is already applied and verified. Open PUBG Mobile manually. |
| `GameLoop was not found` | Install GameLoop, or open **GameLoop Launcher -> BROWSE** and select `AndroidEmulatorEn.exe`. |
| `No Android device detected` while using GameLoop | Start the VM on the **GameLoop Launcher** page, wait for Android to boot, then press **Connect**. The editor also tries `127.0.0.1:5555`. |
| `GameLoop is already running` | Close the existing GameLoop VM, press **REFRESH STATUS**, then launch again. |
| GameLoop needs administrator permission | Accept the Windows UAC prompt. If it was cancelled, press **LAUNCH GAMELOOP** again and choose **Yes**. |
| GameLoop reports a daemon or demon error | `KILL GAMELOOP` can stop `QMEmulatorService`. Open **GameLoop Launcher**; it shows **DAEMON / SERVICE** and starts the service automatically before launch. You can also press **START DAEMON** and accept the UAC prompt. |
| Launch command sent but VM not detected | Open GameLoop manually and check the installation. The page does not claim success without a real process. |
| The new display mode looks wrong | Do nothing for 15 seconds and the previous Windows mode is restored automatically. Or press **REVERT**. If the app is unresponsive, use Windows Settings > Display. |
| **RESTORE PREVIOUS DISPLAY MODE** is disabled | No display-mode change has been recorded yet. Apply a mode once; each verified change writes a history entry. |
| Windows rejects a custom display mode | The graphics driver does not expose that exact width/height/Hz. Use **TEST MODE** first, or add the custom mode in the NVIDIA, Intel, or AMD control panel. |
| `TVM_100.xml was not found` | Start GameLoop once so it creates `%APPDATA%\AndroidTbox\TVM_100.xml`, then press **RELOAD FILE** on the Joystick Speed page. |
| Joystick page says `Expected exactly 4...` | The key-map file belongs to a different GameLoop layout. Nothing is written; keep a backup and do not edit it with another tool. |
| Joystick changes were lost after closing GameLoop | Close GameLoop before applying. GameLoop can rewrite the key-map file when it exits; restore the latest verified backup if needed. |
| `KILL GAMELOOP` leaves `QMEmulatorService` running | Accept the Windows UAC prompt. The service runs as SYSTEM; declining UAC is reported honestly and unrelated processes are never killed. |
| GameLoop Resolution button refuses to write | Close GameLoop first. GameLoop can overwrite `VMResWidth`/`VMResHeight` when it exits, so writes are blocked while the VM is running. |
| GameLoop Settings says no snapshot yet | That is the first run. Press **APPLY GAMELOOP SETTINGS** once; the applied values are snapshotted and **RESTORE LAST APPLIED** becomes available. |
| GameLoop Settings changes do not appear until restart | GameLoop reads most engine, audio, resolution, and device values at startup. Close and restart the VM after applying. |
| OpenGL+ still shows DirectX+ | On this GameLoop build the legacy OpenGL+ override may be ignored. Choose **Auto** to remove both explicit renderer overrides, or keep DirectX+ for the verified path. |
| Game FPS looks lower than the selected value | The FPS combo writes a request to `com.tencent.ig_FPSLevel`; the game/device can clamp it. The app does not measure or promise a frame rate. |
| Mouse Studio cannot change the sensor DPI | Windows exposes pointer speed and acceleration, not hardware sensor DPI. Use your mouse vendor's driver (for example Logitech G HUB or Razer Synapse) for hardware DPI. |
| Mouse Studio says no snapshot yet | That is the first run. Press **APPLY MOUSE SETTINGS** once; the previous values are snapshotted and **RESTORE LAST APPLIED** becomes available. |
| Mouse apply says Windows did not keep a value | The live read-back did not match. The exact previous registry and live values were restored; the mismatch is shown instead of a fake success. |
| Jump + Prone says `Blocked - GameLoop is not foreground` | The safety guard is working. Focus the GameLoop window, or untick the foreground-only checkbox after reading the risk notice. |
| Jump + Prone does not change the game | Confirm PUBG has separate Jump/Climb controls and that the exact letters are assigned in GameLoop key mapping. The app reports Windows input events; it cannot verify the game's reaction. |
| Macro says `Input failed` | Windows refused a synthetic event (for example, the target is elevated or input is blocked). Nothing is retried silently and nothing is reported as success. |
| Macro fires while I am using Windows | Disarm immediately. Keep **Only fire while GameLoop is foreground** enabled and make sure GameLoop has focus before arming. |
| Exported INI is not in the list | Exports are saved under the app-data folder in `macro_exports`. Use **OPEN EXPORT FOLDER** to inspect them; no additional files are written. |
| **REVERT SELECTED** says no saved previous values | Those values were already matching before 7vxOptimizer changed them, so there is nothing this app backed up. It will not invent a rollback state. |
| An ADB Boost is reported as optional/failed | That Android/GameLoop build does not expose the setting. The exact command and read-back error are shown in the log; success is not faked. |
| The EXE shows a SmartScreen warning | The build is unsigned. Use **More info -> Run anyway** only if you downloaded it from this repository or built it yourself. |

---

## FAQ

### Is this a hack or a cheat?

The graphics/performance tools are local configuration editors: they change
`Active.sav`, documented Windows settings, and GameLoop values. They do not
inject into PUBG Mobile, modify game memory, bypass anti-cheat, or patch game
code. The **Jump + Prone** and **Macro** pages are different: they simulate
normal Windows keystrokes and clicks for you. That is input automation, it may
violate game or emulator rules, and no account-safety result is promised.

### Does it need root?

No. It uses normal ADB access. On Android 11+, protected app folders may still
be inaccessible; the app stops instead of trying to root the device.

### Will I get banned?

No tool can guarantee account safety. This project avoids root, memory
injection, anti-cheat bypass, and modified game packages, but you are still
changing game data and system settings. The Macro and Jump + Prone pages also
send automated input to the foreground window. Use all of it at your own risk.

### Does it increase FPS?

It changes the game's stored FPS target and applies performance settings. The
FPS target in `Active.sav` is a configuration value, not a measured frame rate.
Real FPS depends on your PC, GPU, driver, GameLoop version, and in-game scene.

### Does it change my Windows resolution?

Only when you open **Display Resolution** and press **APPLY**. The GameLoop
Resolution page changes only GameLoop's VM size. A Windows display change runs
a driver check, verifies the result, and shows **KEEP CHANGES / REVERT** with
automatic rollback after 15 seconds. The app does not change your display while
starting up.

### Why does it ask for administrator permission?

HKLM registry changes, System Restore points, and `QMEmulatorService` require
Windows administrator rights. The app itself stays non-elevated and shows the
real UAC result.

### Why is a boost marked "optional" or "failed"?

Android builds differ. A setting or command that your GameLoop image does not
expose is reported as optional or failed. The app never pretends it worked.

### Does it work with PUBG Mobile Korea/China/Taiwan?

The editor is built for PUBG Mobile Global (`com.tencent.ig`). Other packages
are not hardcoded or supported by the current build.

### Does it work on iPhone?

No. It uses Android ADB and GameLoop.

### Does the app upload my data?

No. It communicates with your local ADB device and opens the community links you
click. It does not upload saves, serials, or settings to a server.

---

## Community

- Discord: <https://discord.gg/5W94sffEj>
- YouTube: <https://www.youtube.com/@TDMxRUSH>
- TikTok: <https://www.tiktok.com/@7vxfps>

---

## Credits

- Application and design: **7Vx MOEZ**.
- Bundled fonts: **Outfit** and **JetBrains Mono**, licensed under the SIL Open
  Font License. See `assets/fonts/`.
- Animated Discord, YouTube, and TikTok icons: **Icons8**
  (<https://icons8.com>), used under the Icons8 free license with attribution.
- Built with **Python**, **PySide6**, and **PyInstaller**.

---

## License

MIT License. See [LICENSE](LICENSE).

---

## Disclaimer

7vxOptimizer is provided as-is, without warranty. It is not affiliated with
Tencent, PUBG Mobile, or GameLoop. You are responsible for complying with the
terms of service of any game, emulator, or platform you use. Back up important
files before applying changes.

No root. No anti-cheat bypass. No fake success states.



