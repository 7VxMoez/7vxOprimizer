# 7vxOptimizer v3.1.0

GameLoop, Windows, mouse and overlay optimizer with a real graphics editor,
honest measurements and reversible changes.

## Highlights

- **Overlay & Visuals:** a new always-on-top performance monitor with eight
  layouts, Basic/CPU/GPU/Memory sensor selection, opacity, refresh timing,
  edge snapping ("adsorption"), edge-safe position restore, a click-through
  lock and a draggable unlocked mode.
- **Measured, not invented:** FPS, 1% low, 0.1% low and frame time come from
  DWM unique-frame timing. CPU, memory, network, battery and foreground-process
  GPU-engine usage are read from documented Windows APIs. Motherboard voltage,
  CPU/GPU temperature, voltage, power, GPU clock and NPU counters show **N/A**
  because Windows has no generic sensor API for them.
- **Global hotkeys:** `Ctrl+Shift+Tab` opens the page, `Ctrl+F10` shows/hides
  the monitor and `Ctrl+F5` toggles the visual effect through documented
  `RegisterHotKey`, not a keyboard hook.
- **Visual enhancement presets:** Bright, Gentle, High Brightness, BenQ, Movie,
  Snow Prevention, Daytime, APEX, COD 16 and Genshin, with effect strength,
  tint color/opacity, a simulated draggable before/after divider and a real
  click-through tint overlay.
- **Display & color tuning:** Dark Scene Balance, Digital Vibration (clearly a
  gamma/channel approximation), channel selection, brightness, contrast, gamma
  and hue, reference patches and **RESTORE DEFAULTS**. The original primary
  display gamma ramp is captured before the first change and restored on exit.
- **Macro / Recoil retained:** UMT-style per-macro Right, Down, Left, Up and
  Delay values, plus **IMPORT UMT** / **EXPORT UMT**, classic directional
  recoil, RapidFire for Pistol and DMR, auto clicker, custom macros, four play
  modes, custom AIM key, Recoil ON/OFF keys, SHOW/HIDE bindings, crosshair
  overlay, live status, current macro display and INI import/export.
- **Mouse Studio retained:** five DPI stages, polling-rate reference, editable
  button maps, G-Shift, HERO 2 sensor fields, HITS values, LIGHTSYNC color,
  game profiles, local JSON export/import and streaming host/scene fields.
  Hardware-only values are labelled unsupported instead of being faked; the
  Windows pointer speed for each stage is real and reversible.
- **RAM Cleaner retained:** measured working-set trim with GameLoop, emulator,
  foreground-game and anti-cheat protection; optional Administrator
  standby-list purge with a real before/after memory delta.
- **Optimizer + Tools retained:** the existing eight GameLoop/Windows tweaks
  plus twenty reversible Windows options, a startup-item manager, power-plan
  switching and shortcuts to built-in Windows tools.
- **Snapshots in app data:** rollback snapshots stay in
  `%LOCALAPPDATA%\7vxOptimizer\snapshots`. No visible `backup active`,
  `backup joystick` or `dist` backup folders are created.
- **Low-startup shell:** pages are created only when opened, and closing the
  window hides it to the notification area (tray). Use **Quit 7vxOptimizer**
  from the tray menu to exit. Tray hotkeys continue to work while hidden.

## Retained tools

- Real `Active.sav` editor with verified snapshots and rollback.
- GameLoop resolution editor and Windows Display Resolution changer with
  Keep/Revert.
- GameLoop Settings page for general, display, audio, device, resolution,
  quality and FPS controls.
- Jump + Prone key pairing, joystick speed editor, ADB Boost profiles, GameLoop
  launcher/killer, Deep Clean and snapshot manager.

## Safety

- No root, no anti-cheat bypass, no memory injection, no game-memory access and
  no DirectX hook. The monitor and tint are ordinary click-through windows.
- Input pages use ordinary Win32 `SendInput` only and report how many events
  Windows accepted, never what the game did with them.
- Every registry, GameLoop and pointer change is verified and reversible.
- Active.sav writes require a verified snapshot; invalid snapshots are rejected.
- Gamma changes capture the previous ramp and restore it on **RESTORE
  DEFAULTS** or normal exit. If the process is killed, Windows keeps the last
  ramp until the session ends.
- The visual tint is not a GPU game filter; exclusive-fullscreen games may not
  show it. No Digital Vibrance/NVIDIA driver control is claimed.
- Hardware-only mouse features are stored as local profiles and clearly marked
  unsupported. Real DPI, polling, on-board memory, HITS and LIGHTSYNC changes
  require Logitech G HUB and compatible hardware.

## Download

Download `7vxOptimizer.exe` from this release. The EXE is unsigned, so Windows
SmartScreen may warn. Only run it if you trust this build.

Local build verification:

```text
Size:   48,275,992 bytes
SHA256: D6A12F1C8EF3927D6D3B271F24A8A4D27C743D9253138D5478CB5046168E5ABD
```

## Requirements

- Windows 10 or Windows 11, 64-bit.
- GameLoop for the GameLoop-specific pages.
- ADB/USB debugging for device-backed features.
- Administrator only for the options that explicitly ask for it (deep RAM
  purge, HKLM tweaks, System Restore creation and similar).
