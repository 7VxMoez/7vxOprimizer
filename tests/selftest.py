"""Self-tests for the PUBG Mobile Active.sav editor.

Run from the project root:

    python tests/selftest.py

The tests use the real ``Active.sav`` in ``active files and folders`` when it is
present. If it is absent (for example on a clean clone), a minimal valid GVAS
fixture is generated so the rest of the suite still runs. Set
``MOEZ_TEST_SYNTHETIC=1`` to force the synthetic fixture. Every backup is
written to a temporary folder; the tests never touch a phone, a device backup
folder, or the real save.
"""
from __future__ import annotations

import os
import struct
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mzb.core import adb, display, gameloop, registry  # noqa: E402
from mzb.engine import (  # noqa: E402
    adb_boost, backups, cleaner, editor, gameloop_settings, input_sim,
    jump_prone, macro_engine as me, mouse_profiles, mouse_settings, optimizer,
    performance_monitor as pm, ram_cleaner, sav, system_tools, system_tweaks,
    tvm, visual_tuning as vt,
)


def _fstring(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(raw)) + raw


def _fixture_save() -> bytes:
    """Build a minimal valid SettingConfig_C GVAS for clean-clone tests."""
    out = bytearray(b"GVAS")
    out += struct.pack("<ii", 2, 0)
    out += struct.pack("<HHHI", 4, 27, 2, 0)
    out += _fstring("++UE4+Release-4.27")
    out += struct.pack("<ii", 0, 0)
    out += _fstring("SettingConfig_C")
    for name, value in (
        ("LobbyRenderQuality", 6),
        ("LobbyRenderStyle", 2),
        ("LobbyFPS", 8),
        ("BattleRenderQuality", 6),
        ("BattleRenderStyle", 2),
        ("BattleFPS", 8),
    ):
        out += _fstring(name)
        out += _fstring("IntProperty")
        out += struct.pack("<q", 4)
        out += b"\x00"  # has_guid
        out += struct.pack("<i", value)
    out += _fstring("None")
    out += b"\x00" * 4
    return bytes(out)


REAL_SAVE = ROOT / "active files and folders" / "Active.sav"
SYNTHETIC = os.environ.get("MOEZ_TEST_SYNTHETIC") == "1"
USE_REAL_SAVE = REAL_SAVE.exists() and not SYNTHETIC
REAL_BYTES = REAL_SAVE.read_bytes() if USE_REAL_SAVE else _fixture_save()


class FakeSession:
    """In-memory replacement for ``DeviceSession`` used by workflow tests."""

    def __init__(self, data: bytes, corrupt_verify: bool = False,
                 rollback_push_fails: bool = False):
        self.data = bytes(data)
        self.corrupt_verify = corrupt_verify
        self.rollback_push_fails = rollback_push_fails
        self.connected = True
        self.package_found = True
        self.save_exists = True
        self.game_running = True
        self.serial = "FAKE123"
        self.info = SimpleNamespace(
            serial=self.serial, display_name="Fake Device",
            details="Fake Device · Android 14 · FAKE123",
        )
        self.push_count = 0
        self._corrupted_once = False
        self.restarted = False

    def refresh(self, progress=None, verify_device=True):
        return {
            "serial": self.serial, "package_found": True,
            "save_exists": True, "game_running": self.game_running,
        }

    def pull_save(self, progress=None):
        if self.corrupt_verify and self.push_count >= 1 and not self._corrupted_once:
            self._corrupted_once = True
            return self.data + b"\x00"
        return self.data

    def push_save(self, data, progress=None):
        if self.rollback_push_fails and self.push_count >= 1:
            raise adb.AdbError("simulated rollback push failure")
        self.data = bytes(data)
        self.push_count += 1

    def shell(self, cmd, timeout=25, check=True):
        return ""

    def force_stop(self, progress=None):
        self.game_running = False

    def restart_game(self, progress=None):
        self.restarted = True
        self.game_running = True
        return True


class SavTests(unittest.TestCase):
    def test_value_maps_match_requirements(self):
        self.assertEqual(
            sav.QUALITY,
            {1: "Super Smooth", 2: "Smooth", 3: "Balanced",
             4: "HD", 5: "HDR", 6: "Ultra HD"},
        )
        self.assertEqual(
            sav.FPS,
            {3: ("Medium", 20), 4: ("High", 30), 5: ("Ultra", 40),
             6: ("Extreme", 60), 7: ("Extreme+", 90),
             8: ("Ultra Extreme", 120)},
        )
        self.assertEqual(
            sav.STYLE,
            {1: "Classic", 2: "Colorful", 3: "Realistic",
             4: "Soft", 5: "Movie"},
        )

    @unittest.skipUnless(USE_REAL_SAVE, "real Active.sav fixture is not published")
    def test_real_save_parses(self):
        parsed = sav.parse(REAL_BYTES)
        self.assertEqual(parsed.size, 12930)
        self.assertEqual(parsed.class_name, "SettingConfig_C")
        self.assertEqual(len(parsed.tags), 190)
        self.assertEqual(parsed.terminator_offset, 0x3275)
        self.assertEqual(parsed.trailing, b"\x00" * 4)
        values = parsed.values()
        self.assertEqual(len(values), 6)
        self.assertEqual(values["LobbyRenderQuality"], 6)
        self.assertEqual(values["BattleRenderQuality"], 6)
        self.assertEqual(values["LobbyFPS"], 8)
        self.assertEqual(values["BattleFPS"], 8)
        self.assertEqual(values["LobbyRenderStyle"], 2)
        self.assertEqual(values["BattleRenderStyle"], 2)

    def test_patch_roundtrip_changes_only_target_bytes(self):
        target = {
            "LobbyRenderQuality": 3,
            "LobbyRenderStyle": 4,
            "LobbyFPS": 6,
            "BattleRenderQuality": 1,
            "BattleRenderStyle": 5,
            "BattleFPS": 3,
        }
        patched = sav.patch(REAL_BYTES, target)
        self.assertEqual(len(patched), len(REAL_BYTES))
        self.assertEqual(sav.values(patched), target)

        parsed = sav.parse(REAL_BYTES)
        allowed = set()
        for name in target:
            start = parsed.tag(name).value_offset
            allowed.update(range(start, start + 4))
        changed = {
            index for index, (before, after) in enumerate(zip(REAL_BYTES, patched))
            if before != after
        }
        self.assertTrue(changed)
        self.assertLessEqual(changed, allowed)
        self.assertEqual(sav.parse(patched).trailing, parsed.trailing)

    def test_lobby_patch_does_not_touch_battle(self):
        before = sav.values(REAL_BYTES)
        patched = sav.patch(REAL_BYTES, {"LobbyFPS": 3})
        after = sav.values(patched)
        self.assertEqual(after["LobbyFPS"], 3)
        for key in ("BattleRenderQuality", "BattleRenderStyle", "BattleFPS"):
            self.assertEqual(after[key], before[key])

    def test_invalid_saves_are_rejected(self):
        with self.assertRaises(sav.SavError):
            sav.parse(b"")
        with self.assertRaises(sav.SavError):
            sav.parse(b"NOPE" + REAL_BYTES[4:])
        with self.assertRaises(sav.SavError):
            sav.parse(REAL_BYTES[:120])
        with self.assertRaises(sav.SavError):
            sav.parse(REAL_BYTES + b"\x01")
        with self.assertRaises(sav.SavError):
            sav.parse(b"LobbyRenderQuality=6\n")

    def test_invalid_values_are_rejected(self):
        with self.assertRaises(sav.SavError):
            sav.validate_selection({"LobbyFPS": 2})
        with self.assertRaises(sav.SavError):
            sav.validate_selection({"UnknownProperty": 1})
        with self.assertRaises(sav.SavError):
            sav.patch(REAL_BYTES, {"BattleRenderStyle": 9})

    def test_describe_shows_names_and_fps_target(self):
        text = sav.describe(sav.values(REAL_BYTES))
        self.assertIn("Ultra HD (6)", text)
        self.assertIn("Ultra Extreme (8 / 120 FPS)", text)
        self.assertIn("Colorful (2)", text)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self._original_dir = backups.backup_dir
        backups.backup_dir = lambda: str(self.directory)

    def tearDown(self):
        backups.backup_dir = self._original_dir
        self.temp.cleanup()

    def test_create_verify_and_list(self):
        first = backups.create_backup(REAL_BYTES, reason="first", device="FAKE")
        second = backups.create_backup(REAL_BYTES, reason="second", device="FAKE")
        self.assertNotEqual(first.path, second.path)
        self.assertTrue(Path(first.path).exists())
        self.assertTrue(Path(second.path).exists())
        self.assertEqual(Path(first.path).read_bytes(), REAL_BYTES)
        self.assertTrue(Path(first.path + ".json").exists())

        inspects = backups.list_backups()
        self.assertEqual(len(inspects), 2)
        self.assertTrue(all(item.valid for item in inspects))
        self.assertEqual({item.reason for item in inspects}, {"first", "second"})
        self.assertEqual(backups.count(), 2)
        self.assertEqual(backups.latest_backup().path, inspects[0].path)

    def test_corrupt_backup_is_rejected(self):
        with self.assertRaises(sav.SavError):
            backups.create_backup(REAL_BYTES[:80], reason="bad")
        self.assertEqual(backups.list_backups(), [])

    def test_inspect_reports_bad_file(self):
        path = self.directory / "Active_bad.sav"
        path.write_bytes(b"not a save")
        info = backups.inspect_backup(str(path))
        self.assertFalse(info.valid)
        self.assertIn("GVAS", info.error)


class TvmTests(unittest.TestCase):
    """The joystick editor never touches the user's real APPDATA file."""

    NAMES = ("Normal 720P", "Smart 720P", "Smart 1080P", "Smart 2K")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.backup_directory = self.directory / "backup joystick"
        self._original_backup_dir = tvm.backup_dir
        tvm.backup_dir = lambda: self.backup_directory
        (self.backup_directory).mkdir()

    def tearDown(self):
        tvm.backup_dir = self._original_backup_dir
        self.temp.cleanup()

    def make_tvm(self, speeds=(0, 0, 0, 0)) -> bytes:
        parts = [b'<Item ApkName="com.tencent.ig">\n']
        for index, (name, speed) in enumerate(zip(self.NAMES, speeds)):
            parts.append(
                b'<KeyMapMode ModeID="%d" Name="%s">\n'
                % (index + 1, name.encode("ascii"))
            )
            parts.append(
                b'<KeyMappingEx ItemName="WASD" Point_X="0.160938" '
                b'Point_Y="0.756944" Description="\xe7\xa7\xbb\xe5\x8a\xa8" '
                b'MiniVisiable="false" MiniDisable="false" HideTipsAlways="1" '
                b'Type="CrossKey" speed="%d" UP_AsciiCode="87" '
                b'DOWN_AsciiCode="83" LEFT_AsciiCode="65" '
                b'RIGHT_AsciiCode="68"/>\n' % speed
            )
            # Uppercase Speed belongs to mouse-wheel entries and must remain
            # outside this editor's four targets.
            parts.append(
                b'<KeyMappingEx ItemName="Zoom with Scroll Wheel" '
                b'Type="WheelZoom" Speed="10.000000"/>\n'
            )
            parts.append(b"</KeyMapMode>\n")
        parts.append(b"</Item>\n")
        return b"".join(parts)

    def test_parse_finds_exactly_the_four_wasd_speeds(self):
        data = self.make_tvm((0, 150, 200, 250))
        entries = tvm.parse(data)
        self.assertEqual([entry.mode_name for entry in entries], list(self.NAMES))
        self.assertEqual([entry.speed for entry in entries], [0, 150, 200, 250])
        self.assertTrue(all(entry.item_name == "WASD" for entry in entries))
        self.assertEqual(tvm.values(data), [0, 150, 200, 250])

    def test_patch_changes_only_the_four_speed_values(self):
        data = self.make_tvm((0, 0, 0, 0))
        entries = tvm.parse(data)
        target = [150, 160, 170, 180]
        patched = tvm.patch(data, entries, target)
        expected = bytearray(data)
        for entry, value in reversed(list(zip(entries, target))):
            expected[entry.start:entry.end] = str(value).encode("ascii")
        self.assertEqual(patched, bytes(expected))
        self.assertEqual(tvm.values(patched), target)
        self.assertIn("移动".encode("utf-8"), patched)

    def test_apply_creates_verified_backup_then_restore_is_reversible(self):
        target = self.directory / "TVM_100.xml"
        original = self.make_tvm((0, 0, 0, 0))
        target.write_bytes(original)

        result = tvm.JoystickEditor(target).apply([150, 150, 150, 150])
        self.assertEqual(tvm.values(target.read_bytes()), [150, 150, 150, 150])
        self.assertTrue(Path(result.backup.path).exists())
        self.assertEqual(Path(result.backup.path).read_bytes(), original)
        self.assertTrue(Path(result.backup.path + ".json").exists())
        latest = tvm.latest_backup()
        self.assertIsNotNone(latest)
        self.assertTrue(latest.valid)
        self.assertEqual(latest.speeds, [0, 0, 0, 0])

        restored = tvm.JoystickEditor(target).restore(result.backup.path)
        self.assertEqual(tvm.values(target.read_bytes()), [0, 0, 0, 0])
        self.assertIsNotNone(restored.pre_restore_backup)
        self.assertEqual(
            Path(restored.pre_restore_backup.path).read_bytes(),
            data_with_speeds(self.make_tvm((0, 0, 0, 0)), [150] * 4),
        )

    def test_write_failure_reports_unchanged_original(self):
        target = self.directory / "TVM_100.xml"
        original = self.make_tvm((0, 0, 0, 0))
        target.write_bytes(original)
        with mock.patch(
            "mzb.engine.tvm._write_atomic", side_effect=OSError("file locked")
        ):
            with self.assertRaises(tvm.TvmError) as caught:
                tvm.JoystickEditor(target).apply([150, 150, 150, 150])
        self.assertIn("unchanged", str(caught.exception))
        self.assertEqual(target.read_bytes(), original)
        self.assertTrue(Path(caught.exception.backup_path).exists())

    def test_bad_layout_is_rejected_before_any_write(self):
        target = self.directory / "TVM_100.xml"
        original = self.make_tvm((0, 0, 0))
        target.write_bytes(original)
        with self.assertRaises(tvm.TvmError):
            tvm.JoystickEditor(target).apply([150, 150, 150, 150])
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(tvm.list_backups(), [])

    def test_missing_file_and_invalid_values_are_rejected(self):
        missing = self.directory / "TVM_100.xml"
        with self.assertRaises(tvm.TvmError):
            tvm.JoystickEditor(missing).load()
        with self.assertRaises(tvm.TvmError):
            tvm.validate_speeds([150, 150, 150])
        with self.assertRaises(tvm.TvmError):
            tvm.validate_speeds([150, 150, 150, 10000])
        with self.assertRaises(tvm.TvmError):
            tvm.validate_speeds([150, 150, 150, "not-a-number"])
        self.assertEqual(tvm.list_backups(), [])


def data_with_speeds(data: bytes, speeds: list[int]) -> bytes:
    entries = tvm.parse(data)
    out = bytearray(data)
    for entry, value in reversed(list(zip(entries, speeds))):
        out[entry.start:entry.end] = str(value).encode("ascii")
    return bytes(out)


class CleanerTests(unittest.TestCase):
    """Deep-clean tests use isolated temporary folders only."""

    def test_standard_targets_are_fixed_safe_locations(self):
        targets = cleaner.standard_targets()
        keys = {target.key for target in targets}
        for key in (
            "recycle", "dns", "temp", "windows_temp", "d3d",
            "crash", "edge_cache", "chrome_cache", "brave_cache",
        ):
            self.assertIn(key, keys)
        self.assertNotIn(
            os.path.normcase(str(Path.home())),
            {os.path.normcase(str(target.path)) for target in targets
             if target.path is not None},
        )
        self.assertTrue(any(target.kind == "recycle" for target in targets))
        self.assertTrue(any(target.kind == "dns" for target in targets))

    def test_scan_and_clean_remove_only_folder_contents(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "cache"
            root.mkdir()
            (root / "a.txt").write_bytes(b"x" * 10)
            nested = root / "nested"
            nested.mkdir()
            (nested / "b.bin").write_bytes(b"y" * 7)
            target = cleaner.CleanTarget("test", "Test cache", root)

            scan = cleaner.scan_target(target)
            self.assertTrue(scan.exists)
            self.assertEqual(scan.files, 2)
            self.assertEqual(scan.folders, 1)
            self.assertEqual(scan.size, 17)

            result = cleaner.clean_target(target)
            self.assertTrue(result.ok, result.error)
            self.assertEqual(result.removed_files, 2)
            self.assertEqual(result.removed_size, 17)
            self.assertEqual(result.remaining_files, 0)
            self.assertTrue(root.exists())
            self.assertEqual(list(root.iterdir()), [])

    def test_missing_folder_is_harmless(self):
        with tempfile.TemporaryDirectory() as temp:
            target = cleaner.CleanTarget(
                "missing", "Missing cache", Path(temp) / "not-there",
            )
            scan = cleaner.scan_target(target)
            self.assertFalse(scan.exists)
            result = cleaner.clean_target(target)
            self.assertTrue(result.ok)
            self.assertEqual(result.removed_size, 0)

    def test_running_pyinstaller_runtime_is_protected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "cache"
            root.mkdir()
            (root / "normal.tmp").write_bytes(b"x" * 4)
            runtime = root / "_MEI123"
            runtime.mkdir()
            keep = runtime / "python314.dll"
            keep.write_bytes(b"do not delete")
            target = cleaner.CleanTarget("test", "Test cache", root)
            with mock.patch.object(
                cleaner.sys, "_MEIPASS", str(runtime), create=True,
            ):
                scan = cleaner.scan_target(target)
                self.assertEqual(scan.files, 1)
                result = cleaner.clean_target(target)
            self.assertTrue(result.ok, result.error)
            self.assertTrue(keep.exists())
            self.assertFalse((root / "normal.tmp").exists())

    def test_selected_folder_guards_system_roots(self):
        with self.assertRaises(cleaner.CleanError):
            cleaner.validate_selected_folder(Path.home().anchor)
        with self.assertRaises(cleaner.CleanError):
            cleaner.validate_selected_folder(Path.home())
        with tempfile.TemporaryDirectory() as temp:
            selected = cleaner.validate_selected_folder(temp)
            self.assertEqual(selected, Path(temp).resolve())
            app_data = Path(temp) / "app-data"
            app_data.mkdir()
            with mock.patch.object(
                cleaner, "data_dir", return_value=app_data
            ):
                with self.assertRaises(cleaner.CleanError):
                    cleaner.validate_selected_folder(app_data)

    def test_human_size_is_honest(self):
        self.assertEqual(cleaner.human_size(0), "0 B")
        self.assertEqual(cleaner.human_size(1536), "1.5 KB")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self._original_dir = backups.backup_dir
        backups.backup_dir = lambda: str(self.directory)
        self._sleep = mock.patch("mzb.engine.editor.time.sleep", lambda *_: None)
        self._sleep.start()

    def tearDown(self):
        self._sleep.stop()
        backups.backup_dir = self._original_dir
        self.temp.cleanup()

    def _apply(self, session):
        return editor.ActiveEditor(session).apply(
            {"quality": 3, "fps": 6, "style": 4},
            {"quality": 1, "fps": 3, "style": 5},
        )

    def test_apply_writes_only_after_verified_backup(self):
        fake = FakeSession(REAL_BYTES)
        result = self._apply(fake)
        expected = {
            "LobbyRenderQuality": 3, "LobbyRenderStyle": 4, "LobbyFPS": 6,
            "BattleRenderQuality": 1, "BattleRenderStyle": 5, "BattleFPS": 3,
        }
        self.assertEqual(sav.values(fake.data), expected)
        self.assertEqual(result.values, expected)
        self.assertTrue(result.restarted)
        self.assertEqual(Path(result.backup.path).read_bytes(), REAL_BYTES)
        self.assertEqual(result.size, len(fake.data))
        self.assertEqual(len(backups.list_backups()), 1)

    def test_verification_failure_rolls_back_original(self):
        fake = FakeSession(REAL_BYTES, corrupt_verify=True)
        with self.assertRaises(editor.EditorError) as caught:
            self._apply(fake)
        error = caught.exception
        self.assertFalse(error.rollback_failed)
        self.assertIn("original Active.sav was restored", str(error))
        self.assertEqual(fake.data, REAL_BYTES)
        self.assertTrue(Path(error.backup_path).exists())
        self.assertEqual(Path(error.backup_path).read_bytes(), REAL_BYTES)

    def test_rollback_failure_is_reported_honestly(self):
        fake = FakeSession(
            REAL_BYTES, corrupt_verify=True, rollback_push_fails=True,
        )
        with self.assertRaises(editor.EditorError) as caught:
            self._apply(fake)
        error = caught.exception
        self.assertTrue(error.rollback_failed)
        self.assertIn("rollback also failed", str(error))
        self.assertTrue(Path(error.backup_path).exists())
        self.assertNotEqual(fake.data, REAL_BYTES)

    def test_restart_exception_does_not_hide_verified_apply(self):
        fake = FakeSession(REAL_BYTES)

        def fail_restart(progress=None):
            raise adb.AdbError("restart command unavailable")

        fake.restart_game = fail_restart
        result = self._apply(fake)
        self.assertFalse(result.restarted)
        self.assertEqual(
            sav.values(fake.data)["LobbyFPS"], 6,
        )
        self.assertTrue(Path(result.backup.path).exists())

    def test_restore_pushes_backup_and_preserves_current(self):
        target = {
            "LobbyRenderQuality": 5, "LobbyRenderStyle": 3, "LobbyFPS": 7,
            "BattleRenderQuality": 5, "BattleRenderStyle": 3, "BattleFPS": 7,
        }
        backup_bytes = sav.patch(REAL_BYTES, target)
        info = backups.create_backup(backup_bytes, reason="test restore")
        fake = FakeSession(REAL_BYTES)
        result = editor.ActiveEditor(fake).restore(info)
        self.assertEqual(sav.values(fake.data), target)
        self.assertEqual(result.values, target)
        self.assertTrue(result.restarted)
        self.assertIsNotNone(result.pre_restore_backup)
        self.assertEqual(
            Path(result.pre_restore_backup.path).read_bytes(), REAL_BYTES,
        )

    def test_restore_failure_rolls_back_live_save(self):
        target = {"LobbyFPS": 3, "BattleFPS": 3}
        backup_bytes = sav.patch(REAL_BYTES, target)
        info = backups.create_backup(backup_bytes, reason="test restore")
        fake = FakeSession(REAL_BYTES, corrupt_verify=True)
        with self.assertRaises(editor.EditorError) as caught:
            editor.ActiveEditor(fake).restore(info)
        self.assertEqual(fake.data, REAL_BYTES)
        self.assertTrue(caught.exception.backup_path)
        self.assertTrue(Path(caught.exception.backup_path).exists())


class GameLoopTests(unittest.TestCase):
    def test_requested_install_paths_are_checked(self):
        paths = gameloop.candidate_paths()
        self.assertIn(
            r"C:\Program Files\TxGameAssistant\ui\AndroidEmulatorEn.exe",
            paths,
        )
        self.assertIn(
            r"D:\Program Files\TxGameAssistant\ui\AndroidEmulatorEn.exe",
            paths,
        )
        self.assertIn(
            r"C:\TGB NEW\TxGameAssistant\ui\AndroidEmulatorEn.exe",
            paths,
        )
        self.assertEqual(gameloop.VM_ARGS, ("-vm", "100"))

    def test_bad_override_is_rejected(self):
        missing = str(ROOT / "not-gameloop.exe")
        with self.assertRaises(gameloop.GameLoopError) as caught:
            gameloop.locate(missing)
        self.assertIn("does not exist", str(caught.exception))

    def test_existing_override_is_used_verbatim(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "AndroidEmulatorEn.exe"
            exe.write_bytes(b"stub")
            self.assertEqual(gameloop.locate(str(exe)), str(exe))

    def test_process_detection_uses_tasklist_csv(self):
        completed = SimpleNamespace(
            returncode=0,
            stdout='"AndroidEmulatorEn.exe","4321","Console","1","100,000 K"\n',
        )
        with mock.patch("mzb.core.gameloop.subprocess.run", return_value=completed):
            self.assertTrue(gameloop.is_running())

    def test_launch_uses_vm_100_and_reports_real_process(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "AndroidEmulatorEn.exe"
            exe.write_bytes(b"stub")
            fake_process = SimpleNamespace(pid=4321)
            with mock.patch(
                "mzb.core.gameloop.is_running", side_effect=[False, True],
            ), mock.patch(
                "mzb.core.gameloop.ensure_service", return_value=True,
            ) as daemon, mock.patch(
                "mzb.core.gameloop.subprocess.Popen", return_value=fake_process,
            ) as popen:
                result = gameloop.launch(str(exe))
            self.assertTrue(result.running)
            self.assertEqual(result.pid, 4321)
            self.assertEqual(result.path, str(exe))
            daemon.assert_called_once()
            args = popen.call_args[0][0]
            self.assertEqual(args, [str(exe), "-vm", "100"])

    def test_elevation_error_uses_windows_uac_launch(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "AndroidEmulatorEn.exe"
            exe.write_bytes(b"stub")
            with mock.patch(
                "mzb.core.gameloop.is_running", side_effect=[False, True],
            ), mock.patch(
                "mzb.core.gameloop.ensure_service", return_value=True,
            ), mock.patch(
                "mzb.core.gameloop.subprocess.Popen",
                side_effect=OSError(740, "requires elevation"),
            ), mock.patch(
                "mzb.core.gameloop._shell_execute_runas",
            ) as runas:
                result = gameloop.launch(str(exe))
            self.assertTrue(result.running)
            self.assertEqual(result.pid, 0)
            runas.assert_called_once()
            self.assertEqual(runas.call_args[0][0], str(exe))

    def test_daemon_service_states_are_parsed(self):
        stopped = SimpleNamespace(
            returncode=0,
            stdout="SERVICE_NAME: QMEmulatorService\n STATE : 1 STOPPED\n",
        )
        running = SimpleNamespace(
            returncode=0,
            stdout="SERVICE_NAME: QMEmulatorService\n STATE : 4 RUNNING\n",
        )
        with mock.patch("mzb.core.gameloop.subprocess.run", return_value=stopped):
            self.assertEqual(gameloop.service_state(), "stopped")
            self.assertFalse(gameloop.service_running())
        with mock.patch("mzb.core.gameloop.subprocess.run", return_value=running):
            self.assertEqual(gameloop.service_state(), "running")
            self.assertTrue(gameloop.service_running())

    def test_stopped_daemon_is_started_through_windows_uac(self):
        with mock.patch(
            "mzb.core.gameloop.service_state",
            side_effect=["stopped", "running"],
        ), mock.patch(
            "mzb.core.registry.run_elevated", return_value=(0, "", ""),
        ) as elevated:
            started = gameloop.ensure_service()
        self.assertTrue(started)
        self.assertEqual(elevated.call_args[0][1], ["start", "QMEmulatorService"])

    def test_daemon_start_failure_stops_launch_before_the_vm(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "AndroidEmulatorEn.exe"
            exe.write_bytes(b"stub")
            with mock.patch(
                "mzb.core.gameloop.is_running", return_value=False,
            ), mock.patch(
                "mzb.core.gameloop.ensure_service",
                side_effect=gameloop.GameLoopError("daemon could not start"),
            ), mock.patch(
                "mzb.core.gameloop.subprocess.Popen",
            ) as popen:
                with self.assertRaises(gameloop.GameLoopError):
                    gameloop.launch(str(exe))
                popen.assert_not_called()

    def test_launch_refuses_second_vm(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "AndroidEmulatorEn.exe"
            exe.write_bytes(b"stub")
            with mock.patch("mzb.core.gameloop.is_running", return_value=True), \
                    mock.patch("mzb.core.gameloop.subprocess.Popen") as popen:
                with self.assertRaises(gameloop.GameLoopError):
                    gameloop.launch(str(exe))
                popen.assert_not_called()


class AdbTests(unittest.TestCase):
    def test_device_list_parsing(self):
        session = adb.DeviceSession()
        session._require_adb = types.MethodType(lambda self: None, session)
        session._run = types.MethodType(
            lambda self, args, timeout=25: (
                0,
                "List of devices attached\n"
                "emulator-5554 device product:sdk model:Pixel_5 "
                "transport_id:1\n"
                "ABC123 unauthorized usb:1-1 transport_id:2\n",
                "",
            ),
            session,
        )
        devices = session.list_devices()
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0].serial, "emulator-5554")
        self.assertEqual(devices[0].model, "Pixel 5")
        self.assertEqual(devices[0].state, "device")
        self.assertEqual(devices[1].state, "unauthorized")

    def test_gameloop_endpoint_autoconnect(self):
        session = adb.DeviceSession()
        calls = []

        def run(_self, args, timeout=25):
            calls.append(args)
            return 0, "connected to 127.0.0.1:5555", ""

        session._run = types.MethodType(run, session)
        session.list_devices = types.MethodType(
            lambda _self: [adb.DeviceInfo("127.0.0.1:5555", "device")],
            session,
        )
        notes = []
        with mock.patch(
            "mzb.core.adb._gameloop_running", return_value=True,
        ), mock.patch(
            "mzb.core.adb._gameloop_adb_disabled", return_value=False,
        ), mock.patch("mzb.core.adb.time.sleep"):
            devices = session._connect_emulator_endpoints(notes.append)
        self.assertEqual(devices[0].serial, "127.0.0.1:5555")
        self.assertEqual(calls[0], ["connect", "127.0.0.1:5555"])
        self.assertTrue(any("GameLoop" in note for note in notes))

    def test_gameloop_endpoint_retries_during_cold_boot(self):
        session = adb.DeviceSession()
        calls = []

        def run(_self, args, timeout=25):
            calls.append(args)
            if len(calls) == 1:
                return 1, "", "failed to connect to 127.0.0.1:5555"
            return 0, "connected to 127.0.0.1:5555", ""

        session._run = types.MethodType(run, session)
        session.list_devices = types.MethodType(
            lambda _self: [adb.DeviceInfo("127.0.0.1:5555", "device")],
            session,
        )
        notes = []
        with mock.patch(
            "mzb.core.adb._gameloop_running", return_value=True,
        ), mock.patch(
            "mzb.core.adb._gameloop_adb_disabled", return_value=False,
        ), mock.patch("mzb.core.adb.time.sleep"):
            devices = session._connect_emulator_endpoints(
                notes.append, wait_seconds=30,
            )
        self.assertEqual(devices[0].serial, "127.0.0.1:5555")
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("Waiting for GameLoop" in note for note in notes))

    def test_gameloop_adb_disabled_is_reported(self):
        session = adb.DeviceSession()
        with mock.patch(
            "mzb.core.adb._gameloop_running", return_value=True,
        ), mock.patch(
            "mzb.core.adb._gameloop_adb_disabled", return_value=True,
        ):
            with self.assertRaises(adb.AdbError) as caught:
                session._connect_emulator_endpoints(lambda _msg: None)
        self.assertIn("AdbDisable", str(caught.exception))

    def test_friendly_errors(self):
        self.assertIn("USB debugging", adb._friendly("unauthorized"))
        self.assertIn("offline", adb._friendly("device offline").lower())
        self.assertIn("GameLoop", adb._friendly("no devices"))
        self.assertIn("No Android device", adb._friendly("no devices"))
        self.assertIn("refused access", adb._friendly("permission denied").lower())
        self.assertIn("does not use root", adb._friendly("permission denied"))

    def test_adb_recovery_prefers_a_clean_kill_server(self):
        clean = SimpleNamespace(returncode=0, stdout="", stderr="")
        with mock.patch(
            "mzb.core.adb.subprocess.run", return_value=clean,
        ) as run:
            adb._kill_adb_server("C:/platform-tools/adb.exe")
        self.assertEqual(run.call_count, 1)
        self.assertEqual(
            run.call_args[0][0], ["C:/platform-tools/adb.exe", "kill-server"],
        )

    def test_bad_explicit_adb_override_does_not_silently_fallback(self):
        missing = str(ROOT / "definitely-not-adb.exe")
        with self.assertRaises(adb.AdbError) as caught:
            adb.locate_adb(missing)
        self.assertIn("does not exist", str(caught.exception))

    def test_remote_save_path_is_the_required_global_path(self):
        self.assertTrue(adb.ACTIVE_SAV_REMOTE.startswith(
            "/sdcard/Android/data/com.tencent.ig/files/UE4Game/"
        ))
        self.assertTrue(adb.ACTIVE_SAV_REMOTE.endswith("/Active.sav"))


class RegistryTests(unittest.TestCase):
    PATH = r"Software\MOEZGameBoosterSelfTest"

    def tearDown(self):
        import winreg
        for path in (self.PATH + r"\Child", self.PATH):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            except OSError:
                pass

    def test_direct_hkcu_roundtrip_restores_exact_previous_state(self):
        import winreg
        word = registry.RegistryChange(
            "HKCU", self.PATH, "Word", 42, winreg.REG_DWORD,
        )
        text = registry.RegistryChange(
            "HKCU", self.PATH, "Text", r"C:\real\path", winreg.REG_SZ,
        )
        snapshots = [registry.snapshot(word), registry.snapshot(text)]
        self.assertFalse(any(item.existed for item in snapshots))
        registry.apply_changes([word, text])
        self.assertTrue(registry.matches(word))
        self.assertTrue(registry.matches(text))
        self.assertEqual(registry.read_value("HKCU", self.PATH, "Word")[1], 42)
        registry.restore_snapshots(snapshots)
        self.assertFalse(registry.read_value("HKCU", self.PATH, "Word")[0])
        self.assertFalse(registry.read_value("HKCU", self.PATH, "Text")[0])

    def test_command_log_reader_handles_powershell_utf16(self):
        fd, name = tempfile.mkstemp(prefix="moez-test-log-", suffix=".log")
        os.close(fd)
        path = Path(name)
        try:
            path.write_text("cancelled by the user", encoding="utf-16")
            self.assertIn("cancelled", registry._read_text_any(path))
        finally:
            try:
                path.unlink()
            except OSError:
                pass

    def test_reg_file_contains_the_real_types(self):
        import winreg
        path = Path(tempfile.mkdtemp()) / "test.reg"
        registry.write_reg_file([
            registry.RegistryChange(
                "HKCU", self.PATH, "Word", 7, winreg.REG_DWORD,
            ),
            registry.RegistryChange(
                "HKCU", self.PATH, "Text", "hello", winreg.REG_SZ,
            ),
        ], path)
        data = path.read_text(encoding="utf-16")
        self.assertIn(
            "[HKEY_CURRENT_USER\\Software\\MOEZGameBoosterSelfTest]", data
        )
        self.assertIn('"Word"=dword:00000007', data)
        self.assertIn('"Text"="hello"', data)


class GameLoopSettingsTests(unittest.TestCase):
    ROOT = r"Software\MOEZGameBoosterSelfTest\GameLoopSettings"

    def setUp(self):
        self.root = self.ROOT
        self.auto_path = self.root + r"\AppMarket"
        self.backup = Path(tempfile.mkdtemp(prefix="moez-gls-")) / "backups.json"

    def tearDown(self):
        import winreg
        self._delete_tree(winreg.HKEY_CURRENT_USER, self.ROOT)
        for path in self.backup.parent.glob("*"):
            try:
                path.unlink()
            except OSError:
                pass
        try:
            self.backup.parent.rmdir()
        except OSError:
            pass

    @staticmethod
    def _delete_tree(hive, path):
        import winreg
        try:
            with winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS) as key:
                while True:
                    try:
                        child = winreg.EnumKey(key, 0)
                    except OSError:
                        break
                    GameLoopSettingsTests._delete_tree(hive, path + "\\" + child)
        except FileNotFoundError:
            return
        except OSError:
            return
        try:
            winreg.DeleteKey(hive, path)
        except OSError:
            pass

    def _apply(self, desired):
        return gameloop_settings.apply_settings(
            desired,
            progress=lambda _text: None,
            backup_file=self.backup,
            root=self.root,
            auto_start_hive="HKCU",
            auto_start_path=self.auto_path,
        )

    def _read(self):
        return gameloop_settings.read_settings(
            root=self.root,
            auto_start_hive="HKCU",
            auto_start_path=self.auto_path,
        )

    def test_presets_match_the_real_game_loop_controls(self):
        definitions = dict(gameloop_settings.GAME_DEFINITIONS)
        self.assertEqual(definitions[0], "SD 720p (default, lower load)")
        self.assertIn("1080p", definitions[1])
        self.assertIn("2K", definitions[2])
        quality = dict(gameloop_settings.GAME_QUALITY_PRESETS)
        self.assertEqual(quality[-1], "Automatic")
        self.assertEqual(quality[0], "Smooth")
        self.assertEqual(quality[1], "Balanced")
        self.assertEqual(quality[2], "HD")
        fps = dict(gameloop_settings.GAME_FPS_PRESETS)
        self.assertTrue({30, 40, 60, 90}.issubset(fps))
        modes = dict(gameloop_settings.RENDER_MODES)
        self.assertTrue({"auto", "opengl", "directx"}.issubset(modes))
        sizes = {(w, h) for _label, w, h in gameloop_settings.RESOLUTION_PRESETS}
        self.assertTrue({(1280, 720), (1920, 1080), (2560, 1440)}.issubset(sizes))
        models = {(p.manufacturer, p.model) for p in gameloop_settings.model_presets()}
        self.assertIn(("SAMSUNG S24 ULTRA", "22081212C"), models)
        self.assertIn(("samsung", "SM-S928B"), models)

    def test_build_changes_uses_real_names_and_game_values(self):
        current = gameloop_settings.GameLoopState(
            manufacturer="Old", model="OLD-1",
            render_mode="directx",
            game_definition=0,
            game_quality=2,
            game_fps=120,
            raw={
                "force_directx": (True, 1, 4),
                "enable_glesv3": (True, 1, 4),
            },
        )
        changes = gameloop_settings.build_changes({
            "render_mode": "auto",
            "game_definition": 2,
            "game_quality": -1,
            "game_fps": 90,
            "manufacturer": "New",
            "model": "NEW-1",
        }, current)
        names = {change.name: change for change in changes}
        self.assertTrue(names["ForceDirectX"].delete)
        self.assertTrue(names["EnableGLESv3"].delete)
        self.assertEqual(names[gameloop_settings.GAME_CONTENT_SCALE].value, 2)
        self.assertEqual(
            names[gameloop_settings.GAME_RENDER_QUALITY].value, 0xFFFFFFFF
        )
        self.assertEqual(names[gameloop_settings.GAME_FPS_LEVEL].value, 90)
        self.assertEqual(names[gameloop_settings.MANUFACTURER].value, "New")
        self.assertEqual(names[gameloop_settings.MODEL].value, "NEW-1")

        opengl = gameloop_settings.build_changes(
            {"render_mode": "opengl"}, current,
        )
        names = {change.name: change for change in opengl}
        self.assertEqual(names["ForceDirectX"].value, 0)
        self.assertNotIn("EnableGLESv3", names)

    def test_gpu_priority_normalizes_both_game_loop_values(self):
        current = gameloop_settings.GameLoopState(
            gpu_priority=False,
            raw={
                "gpu_enabled": (True, 1, 4),
                "gpu_set": (True, 0, 4),
            },
        )
        off = {c.name: c.value for c in gameloop_settings.build_changes(
            {"gpu_priority": False}, current,
        )}
        self.assertEqual(off["GraphicsCardEnabled"], 0)
        self.assertNotIn("SetGraphicsCard", off)
        on = {c.name: c.value for c in gameloop_settings.build_changes(
            {"gpu_priority": True}, current,
        )}
        self.assertEqual(on["SetGraphicsCard"], 1)
        self.assertNotIn("GraphicsCardEnabled", on)
        absent = gameloop_settings.GameLoopState(
            gpu_priority=True, raw={},
        )
        self.assertFalse(gameloop_settings.build_changes(
            {"gpu_priority": True}, absent,
        ))

    def test_temp_hkcu_apply_and_restore_are_exact(self):
        desired = {
            "auto_start": True,
            "hide_watermark": True,
            "dpi_aware": False,
            "preorder_auto_download": True,
            "language": "en",
            "region": "US",
            "render_mode": "opengl",
            "anti_aliasing": 1,
            "shader_cache": False,
            "local_shader_cache": False,
            "gpu_priority": False,
            "render_optimize": False,
            "vsync": True,
            "memory_mb": 512,
            "cpu_count": 2,
            "vm_dpi": 240,
            "vm_width": 1600,
            "vm_height": 900,
            "audio_channel": 0,
            "audio_render_endpoint": "endpoint-render-1",
            "audio_capture_endpoint": "endpoint-capture-1",
            "manufacturer": "Test Brand",
            "model": "TEST-1",
            "game_definition": 1,
            "game_quality": -1,
            "game_fps": 60,
        }
        result = self._apply(desired)
        self.assertGreater(result.changed, 10)
        self.assertIn("Applied and verified", result.message)
        state = self._read()
        self.assertTrue(state.auto_start)
        self.assertTrue(state.hide_watermark)
        self.assertFalse(state.dpi_aware)
        self.assertEqual(state.render_mode, "opengl")
        self.assertEqual(state.anti_aliasing, 1)
        self.assertFalse(state.shader_cache)
        self.assertFalse(state.gpu_priority)
        self.assertEqual(state.memory_mb, 512)
        self.assertEqual(state.cpu_count, 2)
        self.assertEqual(state.vm_dpi, 240)
        self.assertEqual((state.vm_width, state.vm_height), (1600, 900))
        self.assertEqual(state.audio_channel, 0)
        self.assertEqual(state.audio_render_endpoint, "endpoint-render-1")
        self.assertEqual(state.audio_capture_endpoint, "endpoint-capture-1")
        self.assertEqual((state.manufacturer, state.model), ("Test Brand", "TEST-1"))
        self.assertEqual(state.game_definition, 1)
        self.assertEqual(state.game_quality, -1)
        self.assertEqual(state.game_fps, 60)

        last = gameloop_settings.last_backup(self.backup)
        self.assertIsNotNone(last)
        self.assertEqual(last["count"], result.changed)

        restored = gameloop_settings.restore_last(
            progress=lambda _text: None, backup_file=self.backup,
        )
        self.assertEqual(restored.restored, result.changed)
        state = self._read()
        self.assertFalse(state.auto_start)
        self.assertFalse(state.hide_watermark)
        self.assertTrue(state.dpi_aware)
        self.assertEqual(state.render_mode, "auto")
        self.assertEqual(state.audio_render_endpoint, "")
        self.assertEqual(state.audio_capture_endpoint, "")
        self.assertEqual((state.manufacturer, state.model), ("", ""))
        self.assertEqual(state.game_definition, 0)
        self.assertEqual(state.game_quality, -1)
        self.assertEqual(state.game_fps, 0)
        self.assertIsNone(gameloop_settings.last_backup(self.backup))

    def test_audio_endpoint_ids_are_real_mmdevice_ids(self):
        endpoints = gameloop_settings.enumerate_audio_endpoints("render")
        if endpoints:
            for endpoint in endpoints:
                self.assertTrue(endpoint.active)
                self.assertTrue(
                    endpoint.id.startswith("{0.0.0.00000000}.{"), endpoint.id
                )
                self.assertTrue(endpoint.name)
                self.assertTrue(endpoint.short_id)
        self.assertEqual(
            gameloop_settings.endpoint_label("{0.0.0.00000000}.{abcdef12-0000}"),
            "Endpoint abcdef12",
        )


class MouseSettingsTests(unittest.TestCase):
    ROOT = r"Software\MOEZGameBoosterSelfTest\MouseSettings"

    def setUp(self):
        self.mouse_path = self.ROOT + r"\Mouse"
        self.desktop_path = self.ROOT + r"\Desktop"
        self.backup = Path(tempfile.mkdtemp(prefix="moez-mouse-")) / "backups.json"
        self._write_initial()

    def tearDown(self):
        import winreg
        self._delete_tree(winreg.HKEY_CURRENT_USER, self.ROOT)
        for path in self.backup.parent.glob("*"):
            try:
                path.unlink()
            except OSError:
                pass
        try:
            self.backup.parent.rmdir()
        except OSError:
            pass

    @staticmethod
    def _delete_tree(hive, path):
        import winreg
        try:
            with winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS) as key:
                while True:
                    try:
                        child = winreg.EnumKey(key, 0)
                    except OSError:
                        break
                    MouseSettingsTests._delete_tree(hive, path + "\\" + child)
        except FileNotFoundError:
            return
        except OSError:
            return
        try:
            winreg.DeleteKey(hive, path)
        except OSError:
            pass

    def _write_initial(self):
        import winreg
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, self.mouse_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            for name, value in (
                ("MouseSensitivity", "8"),
                ("MouseSpeed", "0"),
                ("MouseThreshold1", "6"),
                ("MouseThreshold2", "10"),
                ("DoubleClickSpeed", "500"),
                ("SwapMouseButtons", "0"),
                ("SnapToDefaultButton", "0"),
            ):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, self.desktop_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, "WheelScrollLines", 0, winreg.REG_SZ, "3")

    def _read(self):
        return mouse_settings.read_state(self.mouse_path, self.desktop_path)

    def _apply(self, desired):
        return mouse_settings.apply_settings(
            desired,
            progress=lambda _text: None,
            backup_file=self.backup,
            mouse_path=self.mouse_path,
            desktop_path=self.desktop_path,
        )

    def test_value_names_and_spi_actions_are_real(self):
        names = {key: value[0] for key, value in mouse_settings.VALUE_SPECS.items()}
        self.assertEqual(names["pointer_speed"], "MouseSensitivity")
        self.assertEqual(names["acceleration"], "MouseSpeed")
        self.assertEqual(names["accel_threshold1"], "MouseThreshold1")
        self.assertEqual(names["accel_threshold2"], "MouseThreshold2")
        self.assertEqual(names["double_click_ms"], "DoubleClickSpeed")
        self.assertEqual(names["swap_buttons"], "SwapMouseButtons")
        self.assertEqual(names["snap_to_default"], "SnapToDefaultButton")
        self.assertEqual(names["wheel_lines"], "WheelScrollLines")
        self.assertEqual(mouse_settings.SPI_GETMOUSE, 0x0003)
        self.assertEqual(mouse_settings.SPI_SETMOUSE, 0x0004)
        self.assertEqual(mouse_settings.SPI_SETDOUBLECLICKTIME, 0x0020)
        self.assertEqual(mouse_settings.SPI_SETSNAPTODEFBUTTON, 0x0060)
        self.assertEqual(mouse_settings.SPI_GETMOUSESPEED, 0x0070)
        self.assertEqual(mouse_settings.SPI_SETMOUSESPEED, 0x0071)
        self.assertEqual(mouse_settings.SPI_SETWHEELSCROLLLINES, 0x0069)
        self.assertEqual(
            mouse_settings.SPIF_UPDATEINIFILE | mouse_settings.SPIF_SENDCHANGE, 3
        )

    def test_normalize_clamps_values_and_edpi_is_honest(self):
        state = mouse_settings.normalize({
            "pointer_speed": 999,
            "acceleration": "1",
            "accel_threshold1": -4,
            "accel_threshold2": 99,
            "double_click_ms": 99999,
            "swap_buttons": 1,
            "snap_to_default": 0,
            "wheel_lines": -5,
        })
        self.assertEqual(state.pointer_speed, 20)
        self.assertTrue(state.acceleration)
        self.assertEqual(state.accel_threshold1, 0)
        self.assertEqual(state.accel_threshold2, 20)
        self.assertEqual(state.double_click_ms, 1000)
        self.assertTrue(state.swap_buttons)
        self.assertFalse(state.snap_to_default)
        self.assertEqual(state.wheel_lines, 0)
        self.assertEqual(mouse_settings.effective_dpi(800, 1.25), 1000)
        self.assertEqual(mouse_settings.effective_dpi("bad", 1), 0)

    def test_build_changes_only_includes_changed_values(self):
        current = mouse_settings.MouseState(
            pointer_speed=8, acceleration=False, accel_threshold1=6,
            accel_threshold2=10, double_click_ms=500, swap_buttons=False,
            snap_to_default=False, wheel_lines=3,
        )
        changes = mouse_settings.build_changes({
            "pointer_speed": 8,
            "acceleration": False,
            "accel_threshold1": 6,
            "accel_threshold2": 10,
            "double_click_ms": 250,
            "swap_buttons": False,
            "snap_to_default": False,
            "wheel_lines": 3,
        }, current, self.mouse_path, self.desktop_path)
        self.assertEqual([change.name for change in changes], ["DoubleClickSpeed"])
        self.assertEqual(changes[0].value, "250")
        self.assertEqual(changes[0].kind, registry.winreg.REG_SZ)

    def test_temp_hkcu_apply_and_restore_are_exact(self):
        before = self._read()
        desired = {
            "pointer_speed": 14,
            "acceleration": True,
            "accel_threshold1": 4,
            "accel_threshold2": 12,
            "double_click_ms": 250,
            "swap_buttons": True,
            "snap_to_default": True,
            "wheel_lines": 6,
        }
        with mock.patch.object(mouse_settings, "apply_live") as live, \
                mock.patch.object(mouse_settings, "verify_live", return_value=[]):
            result = self._apply(desired)
            self.assertEqual(live.call_count, 1)
        self.assertEqual(result.changed, 8)
        self.assertIn("Applied and verified", result.message)
        after = self._read()
        self.assertEqual(after.pointer_speed, 14)
        self.assertTrue(after.acceleration)
        self.assertEqual((after.accel_threshold1, after.accel_threshold2), (4, 12))
        self.assertEqual(after.double_click_ms, 250)
        self.assertTrue(after.swap_buttons)
        self.assertTrue(after.snap_to_default)
        self.assertEqual(after.wheel_lines, 6)

        last = mouse_settings.last_backup(self.backup)
        self.assertIsNotNone(last)
        self.assertEqual(last["count"], 8)
        with mock.patch.object(mouse_settings, "apply_live") as live:
            restored = mouse_settings.restore_last(
                progress=lambda _text: None, backup_file=self.backup,
                mouse_path=self.mouse_path, desktop_path=self.desktop_path,
            )
            self.assertEqual(live.call_count, 1)
            restored_state = live.call_args.args[0]
            self.assertEqual(restored_state.pointer_speed, before.pointer_speed)
        self.assertEqual(restored.restored, 8)
        current = self._read()
        self.assertEqual(current.pointer_speed, before.pointer_speed)
        self.assertEqual(current.double_click_ms, before.double_click_ms)
        self.assertFalse(current.swap_buttons)
        self.assertIsNone(mouse_settings.last_backup(self.backup))

    def test_verification_failure_rolls_back_and_reports_honestly(self):
        before = self._read()
        desired = {
            "pointer_speed": 18, "acceleration": False,
            "accel_threshold1": 6, "accel_threshold2": 10,
            "double_click_ms": 700, "swap_buttons": True,
            "snap_to_default": False, "wheel_lines": 1,
        }
        with mock.patch.object(mouse_settings, "apply_live") as live, \
                mock.patch.object(
                    mouse_settings, "verify_live",
                    return_value=["Pointer speed: expected 18, Windows reports 10"],
                ):
            with self.assertRaises(mouse_settings.SettingsError) as caught:
                self._apply(desired)
            self.assertEqual(live.call_count, 2)
            self.assertEqual(
                live.call_args.args[0].pointer_speed, before.pointer_speed
            )
        self.assertIn("did not keep", str(caught.exception))
        self.assertIn("exact previous mouse values were restored", str(caught.exception))
        current = self._read()
        self.assertEqual(current.pointer_speed, before.pointer_speed)
        self.assertEqual(current.double_click_ms, before.double_click_ms)
        self.assertIsNone(mouse_settings.last_backup(self.backup))


class DisplayTests(unittest.TestCase):
    def test_resolution_and_monitor_support_are_real_checks(self):
        mode = display.DisplayMode(1920, 1080, 100, 32)
        monitor = display.MonitorInfo(
            device=r"\\.\DISPLAY1", description="Test", width=1920,
            height=1080, refresh=100, primary=True, modes=[mode],
        )
        self.assertEqual(display.Resolution(1920, 1080).text, "1920 \u00d7 1080")
        self.assertTrue(monitor.supports(1920, 1080))
        self.assertFalse(monitor.supports(1920, 1880))
        self.assertTrue(monitor.has_modes())
        self.assertEqual(monitor.max_refresh(1920, 1080), 100)

    def test_gpu_token_merge_preserves_other_tokens(self):
        merged = display._merge_tokens(
            "Foo=1;SwapEffectUpgradeEnable=0;Bar=2;", display.GPU_TOKENS,
        )
        self.assertIn("Foo=1", merged)
        self.assertIn("Bar=2", merged)
        self.assertIn("SwapEffectUpgradeEnable=1", merged)
        self.assertIn("VRROptimizeEnable=1", merged)
        self.assertNotIn("SwapEffectUpgradeEnable=0", merged)

    def test_bad_resolution_is_rejected_before_any_write(self):
        with self.assertRaises(display.DisplayError):
            display.write_gameloop_resolution(1, 1)

    def test_display_mode_validation_and_errors_are_honest(self):
        self.assertEqual(display._validate_display_mode(1920, 1080, 100),
                         (1920, 1080, 100))
        for width, height, refresh in ((1, 1, 60), (1920, 1080, 5),
                                       (9999, 1080, 60)):
            with self.assertRaises(display.DisplayError):
                display._validate_display_mode(width, height, refresh)
        self.assertIn("unsupported", display.display_change_error(
            display.DISP_CHANGE_BADMODE).lower())
        self.assertIn("driver", display.display_change_error(
            display.DISP_CHANGE_FAILED).lower())

    def test_apply_display_mode_same_mode_is_a_noop(self):
        mode = display.DisplayMode(1920, 1080, 100, 32)
        monitor = display.MonitorInfo(
            device=r"\\.\DISPLAY1", description="Test", width=1920,
            height=1080, refresh=100, primary=True, modes=[mode],
        )
        with mock.patch.object(display, "selected_monitor", return_value=monitor):
            result = display.apply_display_mode(
                monitor.device, 1920, 1080, 100,
            )
        self.assertFalse(result.changed)
        self.assertTrue(result.verified)
        self.assertEqual(result.current.text, "1920 \u00d7 1080 @ 100 Hz")

    def test_help_names_the_real_gpu_control_panels(self):
        text = display.gpu_scaling_help_text()
        self.assertIn("NVIDIA", text)
        self.assertIn("Intel", text)
        self.assertIn("AMD", text)
        self.assertIn("driver", text.lower())


class OptimizerTests(unittest.TestCase):
    def test_every_requested_option_has_real_registry_changes(self):
        self.assertEqual(len(optimizer.TWEAKS), 8)
        ids = [tweak.id for tweak in optimizer.TWEAKS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            set(ids),
            {
                "emulator_priority", "dedicated_gpu", "prefer_vtx",
                "render_boost", "mmcss_games", "system_responsiveness",
                "game_dvr", "delivery_p2p",
            },
        )
        with mock.patch.object(
            optimizer, "_game_loop_exes",
            return_value=[r"C:\Fake\AndroidEmulatorEn.exe"],
        ):
            for tweak in optimizer.TWEAKS:
                changes = optimizer.tweak_changes(tweak.id)
                self.assertTrue(changes, tweak.id)
                for change in changes:
                    self.assertIn(change.hive, ("HKCU", "HKLM"))
                    self.assertFalse(change.delete)

    def test_gpu_option_uses_documented_windows_preferences(self):
        with mock.patch.object(
            optimizer, "_game_loop_exes",
            return_value=[r"C:\Fake\AndroidEmulatorEn.exe"],
        ):
            changes = optimizer.tweak_changes("dedicated_gpu")
        self.assertTrue(any(change.name == "DirectXUserGlobalSettings"
                            for change in changes))
        self.assertTrue(any(change.name.lower().endswith("androidemulatoren.exe")
                            for change in changes))
        self.assertTrue(any(change.value == "GpuPreference=2;"
                            for change in changes))
        self.assertTrue(any("SwapEffectUpgradeEnable=1" in str(change.value)
                            for change in changes))

    def test_token_merge_is_idempotent(self):
        first = optimizer._merge_tokens("", optimizer.GPU_TOKENS)
        second = optimizer._merge_tokens(first, optimizer.GPU_TOKENS)
        self.assertEqual(first, second)


class AdbBoostTests(unittest.TestCase):
    class FakeSession:
        connected = True
        serial = "fake-device"

        def __init__(self, unsupported=(), fail=()):
            self.unsupported = set(unsupported)
            self.fail = set(fail)
            self.values = {}
            for boost in adb_boost.BOOSTS:
                for command in boost.commands:
                    if command.verify and command.expected:
                        self.values[command.verify] = command.expected

        def shell_result(self, cmd, timeout=25):
            if cmd in self.unsupported:
                return 0, "null", ""
            if cmd in self.values:
                return 0, self.values[cmd], ""
            if cmd in self.fail:
                return 1, "", "error: unsupported"
            return 0, "ok", ""

    def test_all_requested_boosts_are_present_and_use_safe_shell_commands(self):
        self.assertEqual(len(adb_boost.BOOSTS), 13)
        self.assertEqual(len(adb_boost.ALL_IDS), len(set(adb_boost.ALL_IDS)))
        for boost in adb_boost.BOOSTS:
            self.assertTrue(boost.commands, boost.id)
            for command in boost.commands:
                low = command.command.lower().strip()
                self.assertFalse(low.startswith("su "), command.command)
                self.assertNotIn(" root", low, command.command)
                self.assertNotIn("mount -o rw", low, command.command)

    def test_apply_boost_reads_back_every_settings_value(self):
        session = self.FakeSession()
        result = adb_boost.apply_boost(
            session, adb_boost.BOOST_MAP["zero_animations"],
        )
        self.assertTrue(result.ok)
        self.assertEqual(len(result.passed), 3)
        self.assertEqual(result.failed, [])

    def test_apply_boost_reports_a_failed_readback_honestly(self):
        boost = adb_boost.Boost(
            "test", "Test", "TEST", "Test",
            (adb_boost.BoostCommand(
                "settings put global test 1",
                verify="settings get global test",
                expected="2",
            ),),
        )
        session = self.FakeSession()
        session.values["settings get global test"] = "1"
        result = adb_boost.apply_boost(session, boost)
        self.assertFalse(result.ok)
        self.assertTrue(result.failed)

    def test_unsupported_preflight_is_not_reported_as_success(self):
        boost = adb_boost.Boost(
            "test", "Test", "TEST", "Test",
            (adb_boost.BoostCommand(
                "settings put system display_color_mode 1",
                verify="settings get system display_color_mode",
                expected="1",
                preflight="settings get system display_color_mode",
            ),),
        )
        session = self.FakeSession(
            unsupported={"settings get system display_color_mode"},
        )
        result = adb_boost.apply_boost(session, boost)
        self.assertFalse(result.ok)
        self.assertIn("not exposed", result.failed[0])

    def test_empty_selection_is_rejected(self):
        session = self.FakeSession()
        with self.assertRaises(adb_boost.BoostError):
            adb_boost.apply_selected(session, [])


class GameLoopKillerTests(unittest.TestCase):
    def test_kill_script_targets_gameloop_roots_and_service(self):
        script = gameloop._kill_script([r"C:\Program Files\TxGameAssistant\ui"])
        self.assertIn("QMEmulatorService", script)
        self.assertIn("Stop-Process", script)
        self.assertIn("TxGameAssistant", script)
        self.assertIn("$PID", script)

    def test_runtimebroker_is_not_in_the_kill_list(self):
        self.assertNotIn("runtimebroker.exe", gameloop.KILL_NAMES)
        self.assertIn("qmemulatorservice.exe", gameloop.KILL_NAMES)

    def test_install_root_includes_the_txgameassistant_helpers(self):
        exe = r"C:\Program Files\TxGameAssistant\ui\AndroidEmulatorEn.exe"
        with mock.patch.object(
            gameloop, "candidate_paths", return_value=[exe],
        ), mock.patch.object(gameloop.os.path, "isfile", return_value=True), \
                mock.patch.object(gameloop.os.path, "isdir", return_value=True):
            roots = gameloop.install_roots()
        self.assertIn(r"C:\Program Files\TxGameAssistant\ui", roots)
        self.assertIn(r"C:\Program Files\TxGameAssistant", roots)


class FakeInput:
    """Records synthetic input calls without touching the real Windows API."""

    def __init__(self, down_values=None):
        self.events: list[tuple] = []
        self._down = list(down_values or [])

    def is_down(self, key):
        return self._down.pop(0) if self._down else False

    def key_down(self, key):
        self.events.append(("down", str(key).upper()))
        return 1

    def key_up(self, key):
        self.events.append(("up", str(key).upper()))
        return 1

    def keys_down(self, *keys):
        for key in keys:
            self.events.append(("down", str(key).upper()))
        return len(keys)

    def keys_up(self, *keys):
        for key in keys:
            self.events.append(("up", str(key).upper()))
        return len(keys)

    def tap_key(self, key, hold_ms=20):
        self.events.append(("tap", str(key).upper()))
        return 2

    def mouse_button(self, button, down):
        self.events.append(("mouse", str(button).lower(), bool(down)))
        return 1

    def click(self, button="left", hold_ms=20):
        self.events.append(("click", str(button).lower()))
        return 2

    def move_relative(self, dx, dy):
        self.events.append(("move", int(dx), int(dy)))
        return 1

    def scroll(self, amount):
        self.events.append(("scroll", int(amount)))
        return 1

    def type_text(self, text, delay_ms=0):
        self.events.append(("text", str(text)))
        return len(str(text))


class FakeClock:
    def __init__(self, start=0.0):
        self.value = float(start)

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += float(seconds)


class SyntheticInputTests(unittest.TestCase):
    def test_key_parsing_covers_letters_mouse_and_arrows(self):
        self.assertEqual(input_sim.parse_key("C"), 0x43)
        self.assertEqual(input_sim.parse_key("g4"), input_sim.VK_XBUTTON1)
        self.assertEqual(input_sim.parse_key("Middle"), input_sim.VK_MBUTTON)
        self.assertEqual(input_sim.parse_key("up arrow"), input_sim.VK_UP)
        self.assertEqual(me.normalize_key("g5"), "G5")
        self.assertEqual(me.normalize_key("F1"), "F1")

    def test_input_structure_uses_keyboard_union(self):
        item = input_sim._key_input(0x41, False)
        self.assertEqual(item.type, input_sim.INPUT_KEYBOARD)
        self.assertEqual(item.ki.wVk, 0x41)
        # Emulators read the scan code, so key events carry one.
        self.assertEqual(item.ki.wScan, 0x1E)
        self.assertEqual(item.ki.dwFlags, input_sim.KEYEVENTF_SCANCODE)
        up = input_sim._key_input(0x41, True)
        self.assertEqual(
            up.ki.dwFlags, input_sim.KEYEVENTF_SCANCODE | input_sim.KEYEVENTF_KEYUP
        )
        arrow = input_sim._key_input(input_sim.VK_UP, False)
        self.assertTrue(arrow.ki.dwFlags & input_sim.KEYEVENTF_EXTENDEDKEY)
        self.assertTrue(input_sim.is_mouse("middle"))
        self.assertFalse(input_sim.is_mouse("A"))

    def test_parse_keys_reads_xmbc_style_letters(self):
        self.assertEqual(input_sim.parse_keys("kz"), [0x4B, 0x5A])
        self.assertEqual(input_sim.parse_keys("K Z"), [0x4B, 0x5A])
        self.assertEqual(input_sim.parse_keys("c,v"), [0x43, 0x56])
        self.assertEqual(input_sim.parse_keys("ctrl+z"), [input_sim.VK_CONTROL, 0x5A])
        self.assertEqual(input_sim.parse_keys("SPACE"), [input_sim.VK_SPACE])
        self.assertEqual(input_sim.parse_keys("{space} c"), [input_sim.VK_SPACE, 0x43])
        self.assertEqual(input_sim.parse_keys("F5"), [input_sim.VK_F1 + 4])
        self.assertEqual(input_sim.parse_keys("sp"), [0x53, 0x50])
        for bad in ("", "middle", "k-z", "a" * 13):
            with self.assertRaises(input_sim.InputError):
                input_sim.parse_keys(bad)

    def test_press_combo_modes_send_in_the_right_order(self):
        sent = []
        with mock.patch.object(input_sim, "_send",
                               side_effect=lambda items: sent.append(
                                   [(i.ki.wVk, bool(i.ki.dwFlags & input_sim.KEYEVENTF_KEYUP))
                                    for i in items]) or len(items)):
            count = input_sim.press_combo([0x4B, 0x5A], 20, "together", sleep=lambda _s: None)
        self.assertEqual(count, 4)
        # One SendInput call for both downs = same instant, then both ups.
        self.assertEqual(sent, [[(0x4B, False), (0x5A, False)],
                                [(0x5A, True), (0x4B, True)]])
        sent.clear()
        with mock.patch.object(input_sim, "_send",
                               side_effect=lambda items: sent.append(
                                   [(i.ki.wVk, bool(i.ki.dwFlags & input_sim.KEYEVENTF_KEYUP))
                                    for i in items]) or len(items)):
            input_sim.press_combo([0x4B, 0x5A], 5, "sequence", 3, sleep=lambda _s: None)
        self.assertEqual(sent, [[(0x4B, False)], [(0x4B, True)],
                                [(0x5A, False)], [(0x5A, True)]])


class ComboInput(FakeInput):
    """Fake input that records press_combo calls by key label."""

    def press_combo(self, codes, hold_ms, mode, gap_ms, sleep=None):
        labels = [input_sim.key_label(code) for code in codes]
        self.events.append(("combo", mode, tuple(labels), int(hold_ms)))
        return len(labels) * 2

    def keys_down(self, *keys):
        return super().keys_down(*[input_sim.key_label(k) for k in keys])

    def keys_up(self, *keys):
        return super().keys_up(*[input_sim.key_label(k) for k in keys])


class JumpProneTests(unittest.TestCase):
    @staticmethod
    def _config(**binding):
        values = dict(trigger="middle", keys="kz", hold_ms=10)
        values.update(binding)
        return jump_prone.JumpProneConfig(
            bindings=[jump_prone.KeyBinding(**values)], consent=True, enabled=True,
        )

    def test_config_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "jump.json"
            config = self._config(trigger="g5", keys="kz", hold_ms=35, mode="sequence")
            jump_prone.save_config(config, path)
            loaded = jump_prone.load_config(path)
            self.assertEqual(loaded.bindings[0].keys, "kz")
            self.assertEqual(loaded.bindings[0].mode, "sequence")
            self.assertEqual(loaded.trigger, "g5")
            jump_prone.validate(loaded)
            loaded.bindings[0].keys = ""
            with self.assertRaises(jump_prone.JumpProneError):
                jump_prone.validate(loaded)
            loaded.bindings[0].keys = "kz"
            loaded.bindings[0].trigger = "keyboard"
            with self.assertRaises(jump_prone.JumpProneError):
                jump_prone.validate(loaded)
            loaded.bindings[0].trigger = "g5"
            loaded.bindings.append(jump_prone.KeyBinding(trigger="g5", keys="c"))
            with self.assertRaises(jump_prone.JumpProneError):
                jump_prone.validate(loaded)

    def test_old_two_box_config_is_migrated(self):
        config = jump_prone.JumpProneConfig.from_dict({
            "prone_key": "C", "climb_key": "V", "trigger": "g4", "hold_ms": 40,
            "consent": True,
        })
        self.assertEqual(len(config.bindings), 1)
        self.assertEqual(config.bindings[0].trigger, "g4")
        self.assertEqual(config.bindings[0].codes(), [0x43, 0x56])
        self.assertEqual(config.bindings[0].hold_ms, 40)
        self.assertTrue(config.consent)

    def test_trigger_presses_all_keys_together(self):
        sim = ComboInput([False, True, True])
        runtime = jump_prone.JumpProneRuntime(self._config(), sim=sim, sleep=lambda _s: None)
        self.assertEqual(runtime.update(True), [])
        events = runtime.update(True)
        self.assertEqual(len(events), 1)
        self.assertIn("K + Z", events[0])
        self.assertEqual(sim.events, [("combo", "together", ("K", "Z"), 10)])
        self.assertEqual(runtime.update(True), [])  # still held: no repeat
        self.assertEqual(runtime.count, 1)

    def test_release_hold_and_repeat_modes(self):
        sim = ComboInput([True, False])
        runtime = jump_prone.JumpProneRuntime(self._config(when="release"), sim=sim,
                                              sleep=lambda _s: None)
        self.assertEqual(runtime.update(True), [])
        self.assertTrue(runtime.update(True))
        self.assertEqual(sim.events[0][0], "combo")

        sim = ComboInput([True, True, False])
        runtime = jump_prone.JumpProneRuntime(self._config(when="while_held"), sim=sim)
        runtime.update(True)
        runtime.update(True)
        runtime.update(True)
        self.assertEqual(sim.events, [("down", "K"), ("down", "Z"),
                                      ("up", "K"), ("up", "Z")])

        clock = FakeClock()
        sim = ComboInput([True, True, True])
        runtime = jump_prone.JumpProneRuntime(
            self._config(when="repeat", repeat_ms=100), sim=sim, clock=clock,
            sleep=lambda _s: None,
        )
        runtime.update(True)
        clock.advance(0.05)
        runtime.update(True)
        clock.advance(0.06)
        runtime.update(True)
        self.assertEqual(len([e for e in sim.events if e[0] == "combo"]), 2)

    def test_blocked_or_disabled_trigger_sends_nothing(self):
        config = self._config()
        sim = ComboInput([True])
        runtime = jump_prone.JumpProneRuntime(config, sim=sim)
        self.assertEqual(runtime.update(False), [])
        self.assertIn("GameLoop", runtime.status)
        self.assertEqual(sim.events, [])
        config.enabled = False
        self.assertEqual(runtime.update(True), [])
        self.assertEqual(sim.events, [])

    def test_background_thread_fires_and_stops(self):
        presses = iter([False, True] + [True] * 10000)
        sim = ComboInput([])
        sim.is_down = lambda _key: next(presses, True)
        runtime = jump_prone.JumpProneRuntime(self._config(), sim=sim, sleep=lambda _s: None)
        runtime.start(lambda: True)
        deadline = time.monotonic() + 2.0
        while runtime.count == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        runtime.stop()
        self.assertEqual(runtime.count, 1)
        self.assertFalse(runtime.running)
        self.assertTrue(runtime.drain_events())


class HotkeyParseTests(unittest.TestCase):
    def test_parse_and_normalize(self):
        from mzb.engine import hotkeys
        self.assertEqual(hotkeys.parse("Alt+F10"), (hotkeys.MOD_ALT, 0x79))
        self.assertEqual(hotkeys.parse("ctrl+shift+r"),
                         (hotkeys.MOD_CONTROL | hotkeys.MOD_SHIFT, 0x52))
        self.assertEqual(hotkeys.parse("F9"), (0, 0x78))
        self.assertEqual(hotkeys.normalize("shift+alt+f9"), "Alt+Shift+F9")
        self.assertEqual(hotkeys.normalize("Meta+P"), "Win+P")
        for bad in ("", "K", "Ctrl", "Ctrl+A+B", "Alt+Nope"):
            with self.assertRaises(hotkeys.HotkeyError):
                hotkeys.parse(bad)


class CrosshairConfigTests(unittest.TestCase):
    def test_roundtrip_clamps_and_presets(self):
        from mzb.engine import crosshair as ch
        config = ch.CrosshairConfig.from_dict({
            "shape": "nope", "size": 999, "thickness": 0, "color": "red",
            "opacity": 5, "offset_x": 9999,
        })
        self.assertEqual(config.shape, "cross_dot")
        self.assertEqual(config.size, 120)
        self.assertEqual(config.thickness, 1)
        self.assertEqual(config.color, "#00FF4C")
        self.assertEqual(config.opacity, 10)
        self.assertEqual(config.offset_x, 2000)
        config.apply_preset("Sniper")
        self.assertEqual(config.shape, "sniper")
        self.assertEqual(ch.CrosshairConfig.from_dict(config.to_dict()), config)
        for name in ch.PRESETS:
            probe = ch.CrosshairConfig()
            probe.apply_preset(name)
            self.assertIn(probe.shape, ch.SHAPES)
            self.assertGreater(probe.extent(), probe.size)


class RecorderEngineTests(unittest.TestCase):
    def test_config_validation(self):
        from mzb.engine import screen_recorder as sr
        config = sr.RecorderConfig.from_dict({
            "fps": 61, "quality": "insane", "resolution": "999", "replay_seconds": 7,
            "container": "avi", "encoder": "mystery",
        })
        self.assertEqual((config.fps, config.quality, config.resolution), (60, "high", "native"))
        self.assertEqual((config.replay_seconds, config.container, config.encoder),
                         (30, "mp4", "auto"))
        self.assertTrue(config.folder)

    def test_parsers(self):
        from mzb.engine import screen_recorder as sr
        encoders = (
            " V....D h264_nvenc           NVIDIA NVENC H.264 encoder\n"
            " V..... libx264              libx264 H.264\n"
            " A....D aac                  AAC\n"
            " V....D prores_ks            Apple ProRes\n"
        )
        self.assertEqual(sr.parse_encoders(encoders), ["h264_nvenc", "libx264"])
        devices = ('[dshow @ 0] "Cam" (video)\n'
                   '[dshow @ 0] "Microphone Array (Intel)" (audio)\n')
        self.assertEqual(sr.parse_audio_devices(devices), ["Microphone Array (Intel)"])
        info = ("  Stream #0:0: Video: wrapped_avframe, d3d11(pc, gbr/bt709), "
                "2560x1600 [SAR 1:1 DAR 8:5], q=2-31")
        self.assertEqual(sr.parse_output_size(info), (2560, 1600))

    def test_output_mapping_and_commands(self):
        from mzb.engine import screen_recorder as sr
        caps = sr.FfmpegCaps(path="ffmpeg.exe", ddagrab=True,
                             working=["h264_mf", "h264_nvenc", "h264_qsv"],
                             outputs=[(1920, 1080), (2560, 1600)])
        self.assertEqual(sr.output_index_for((2560, 1600), caps, 0), 1)
        self.assertEqual(sr.output_index_for((1920, 1080), caps, 1), 0)
        self.assertEqual(sr.output_index_for((800, 600), caps, 1), 1)
        config = sr.RecorderConfig(fps=60)
        self.assertEqual(sr.choose_encoder(config, caps), "h264_nvenc")
        native = sr.build_capture_args(caps, config, 1, (2560, 1600), "h264_nvenc")
        chain = native[native.index("-filter_complex") + 1]
        self.assertTrue(chain.startswith("ddagrab=output_idx=1:framerate=60"))
        self.assertNotIn("hwdownload", chain)  # stays on the GPU
        config.resolution = "720"
        scaled = sr.build_capture_args(caps, config, 1, (2560, 1600), "h264_nvenc")
        chain = scaled[scaled.index("-filter_complex") + 1]
        self.assertIn("hwdownload", chain)
        self.assertIn("scale=-2:720", chain)
        config.audio_device = "Mic"
        with_audio = sr.build_capture_args(caps, config, 0, (1920, 1080), "h264_qsv")
        self.assertIn("audio=Mic", with_audio)
        self.assertIn("0:a", with_audio)
        self.assertIn("format=nv12", with_audio[with_audio.index("-filter_complex") + 1])
        with self.assertRaises(sr.RecorderError):
            sr.choose_encoder(config, sr.FfmpegCaps())
        recorder = sr.Recorder(sr.FfmpegCaps())
        with self.assertRaises(sr.RecorderError):
            recorder.start_recording(config, 0, None)


class BenchmarkTests(unittest.TestCase):
    def test_summary_numbers(self):
        windows = [(0.1, 9)] * 98 + [(0.1, 3), (0.1, 1)]
        result = pm.summarize_benchmark(windows, [10.0, 20.0], [50.0], [])
        self.assertAlmostEqual(result["avg_fps"], (98 * 9 + 4) / 10.0)
        self.assertAlmostEqual(result["low_1"], 30.0)
        self.assertAlmostEqual(result["low_01"], 10.0)
        self.assertEqual(result["cpu_avg"], 15.0)
        self.assertEqual(result["gpu_avg"], 50.0)
        self.assertIsNone(result["ram_avg"])
        empty = pm.summarize_benchmark([], [], [], [])
        self.assertIsNone(empty["avg_fps"])

    def test_benchmark_runs_on_a_fake_frame_counter(self):
        frames = {"n": 1000}

        def source():
            frames["n"] += 6
            return frames["n"]

        bench = pm.Benchmark(1, frame_source=source)
        bench.WINDOW = 0.05
        bench.start("Game")
        deadline = time.monotonic() + 3
        while bench.running and time.monotonic() < deadline:
            time.sleep(0.02)
        result = bench.finish()
        self.assertFalse(bench.running)
        self.assertGreater(result["windows"], 5)
        self.assertGreater(result["avg_fps"], 0)
        self.assertEqual(result["title"], "Game")

    def test_monitor_config_new_fields(self):
        config = pm.MonitorConfig.from_dict({"style": "bar", "position": "top_center",
                                             "scale": 400, "color": "tier",
                                             "benchmark_seconds": 7})
        self.assertEqual((config.style, config.position, config.scale, config.color),
                         ("bar", "top_center", 250, "tier"))
        self.assertEqual(config.benchmark_seconds, 60)
        again = pm.MonitorConfig.from_dict(config.to_dict())
        self.assertEqual(again.to_dict(), config.to_dict())
        default = pm.MonitorConfig.from_dict({})
        self.assertEqual((default.style, default.position), ("osd", "top_right"))


class MacroEngineTests(unittest.TestCase):
    @staticmethod
    def _config(mode="once", actions=None, enabled=True):
        return me.MacroConfig(
            macros=[me.Macro(
                name="Test macro", mode=mode, trigger="F1",
                actions=actions or [me.Action("tap", "A")],
            )],
            active_name="Test macro", enabled=enabled, consent=True,
        )

    def test_config_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "macros.json"
            config = self._config()
            me.save_config(config, path)
            loaded = me.load_config(path)
            me.validate(loaded)
            self.assertEqual(loaded.macros[0].trigger, "F1")
            self.assertEqual(loaded.macros[0].actions[0].kind, "tap")
            loaded.macros[0].trigger = "not-a-key"
            with self.assertRaises(me.MacroError):
                me.validate(loaded)

    def test_ini_export_import_keeps_names_delays_and_profiles(self):
        with tempfile.TemporaryDirectory() as folder:
            config = self._config(actions=[
                me.Action("key_down", "RIGHT"), me.Action("delay", ms=80),
                me.Action("move", dy=-6), me.Action("key_up", "RIGHT"),
            ])
            config.standard_delay_ms = 75
            config.use_standard_delays = True
            config.recoil.left = True
            config.recoil.up = False
            config.rapidfire.weapon = "dmr"
            config.rapidfire.dmr_delay_ms = 333
            target = me.export_ini(config, Path(folder) / "profile.ini")
            loaded = me.import_ini(target)
            self.assertEqual(loaded.macros[0].name, "Test macro")
            self.assertEqual(len(loaded.macros[0].actions), 4)
            self.assertEqual(loaded.macros[0].actions[1].ms, 80)
            self.assertEqual(loaded.standard_delay_ms, 75)
            self.assertTrue(loaded.use_standard_delays)
            self.assertTrue(loaded.recoil.left)
            self.assertFalse(loaded.recoil.up)
            self.assertEqual(loaded.rapidfire.weapon, "dmr")
            self.assertEqual(loaded.rapidfire.dmr_delay_ms, 333)
            self.assertEqual(me.safe_ini_name('bad:name/file.ini'), "badnamefile.ini.ini")

    def test_once_mode_runs_each_action_and_stops(self):
        config = self._config(actions=[
            me.Action("tap", "A"), me.Action("delay", ms=50),
            me.Action("move", dy=-4),
        ])
        clock = FakeClock()
        sim = FakeInput()
        runtime = me.MacroRuntime(config, sim=sim, clock=clock)
        first = runtime.update({"F1"}, True)
        self.assertTrue(any("Started" in event for event in first))
        clock.advance(0.01)
        runtime.update(set(), True)
        clock.advance(0.05)
        last = runtime.update(set(), True)
        self.assertTrue(any("MOVE" in event for event in last))
        self.assertIn(("tap", "A"), sim.events)
        self.assertIn(("move", 0, -4), sim.events)
        self.assertFalse(runtime._playing)

    def test_toggle_mode_and_recoil_bindings(self):
        config = self._config(mode="toggle")
        runtime = me.MacroRuntime(config, sim=FakeInput(), clock=FakeClock())
        on = runtime.update({"F7"}, True)
        self.assertIn("Recoil ON", on)
        off = runtime.update({"F8"}, True)
        self.assertIn("Recoil OFF", off)
        start = runtime.update({"F1"}, True)
        self.assertTrue(any("Started" in event for event in start))
        runtime.update(set(), True)  # release before the next press
        stop = runtime.update({"F1"}, True)
        self.assertTrue(any("Macro stopped" in event for event in stop))

    def test_blocked_runtime_sends_nothing(self):
        config = self._config()
        sim = FakeInput()
        runtime = me.MacroRuntime(config, sim=sim, clock=FakeClock())
        self.assertEqual(runtime.update({"F1"}, False), [])
        self.assertIn("Blocked", runtime.status)
        self.assertEqual(sim.events, [])

    def test_rapidfire_recoil_and_auto_clicker_use_the_mocked_sink(self):
        config = self._config()
        config.macros = []
        config.rapidfire.enabled = True
        config.rapidfire.aim_key = "RIGHT"
        config.rapidfire.pistol_delay_ms = 50
        config.recoil.enabled = True
        config.recoil.aim_key = "RIGHT"
        config.recoil.delay_ms = 10
        config.recoil.strength = 6
        config.recoil.up = True
        config.autoclicker.enabled = True
        config.autoclicker.mode = "toggle"
        config.autoclicker.button = "LEFT"
        config.autoclicker.delay_ms = 50
        clock = FakeClock(1.0)
        sim = FakeInput()
        runtime = me.MacroRuntime(config, sim=sim, clock=clock)
        events = runtime.update({"F7", "RIGHT", "LEFT"}, True)
        self.assertTrue(any("RapidFire" in event for event in events))
        self.assertTrue(any("Recoil up" in event for event in events))
        self.assertTrue(any("Auto clicker ON" in event for event in events))
        self.assertIn(("move", 0, -6), sim.events)
        self.assertIn(("click", "left"), sim.events)


class MouseProfileTests(unittest.TestCase):
    def test_default_profile_has_five_stages_and_real_windows_speed(self):
        profile = mouse_profiles.MouseProfile()
        self.assertEqual(len(profile.dpi_stages), 5)
        self.assertEqual(len(profile.windows_speeds), 5)
        self.assertTrue(1 <= profile.active_windows_speed() <= 20)
        applied = mouse_profiles.apply_active_stage(profile)
        self.assertEqual(applied["windows_speed"], profile.active_windows_speed())
        self.assertEqual(applied["hardware_dpi"], profile.active_dpi())

    def test_profile_export_import_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile.json"
            profile = mouse_profiles.new_profile("Test mouse")
            profile.dpi_stages = [400, 800, 1600, 3200, 6400]
            profile.windows_speeds = [6, 8, 10, 12, 14]
            profile.button_map["g4"] = "Copy"
            profile.hits["actuation_mm"] = 1.25
            profile.game_profiles = [{"exe": "PUBG.exe", "profile": "Test mouse"}]
            profile.streaming = {
                "obs_host": "127.0.0.1:4455", "scene": "Live",
                "obs_password": "secret",
            }
            mouse_profiles.export_profile(profile, path)
            loaded = mouse_profiles.import_profile(path)
            self.assertEqual(loaded.name, "Test mouse")
            self.assertEqual(loaded.streaming.get("scene"), "Live")
            self.assertNotIn("obs_password", loaded.streaming)
            self.assertEqual(loaded.dpi_stages, [400, 800, 1600, 3200, 6400])
            self.assertEqual(loaded.button_map["g4"], "Copy")
            self.assertEqual(loaded.game_profiles[0]["exe"], "PUBG.exe")

    def test_invalid_store_falls_back_without_crashing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text('{"profiles": [{"name": ""}]}', encoding="utf-8")
            store = mouse_profiles.load_store(path)
            self.assertGreaterEqual(len(store.profiles), 1)
            self.assertTrue(store.profiles[0].name)

    def test_store_validates_unique_names_and_stage_count(self):
        store = mouse_profiles.default_store()
        store.profiles.append(mouse_profiles.MouseProfile(name="Default"))
        with self.assertRaises(mouse_profiles.MouseProfileError):
            mouse_profiles.validate_store(store)
        store = mouse_profiles.default_store()
        store.profiles[0].dpi_stages = [400]
        with self.assertRaises(mouse_profiles.MouseProfileError):
            mouse_profiles.validate_store(store)


class UmtMacroTests(unittest.TestCase):
    def test_import_and_export_umt_config(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "umt.ini"
            source.write_text(
                "[scope3]\nRight=0\nDown=2\nLeft=0\nUp=-1\nDelay=4\n"
                "[scope4]\nRight=1\nDown=0\nLeft=-2\nUp=0\nDelay=12\n",
                encoding="utf-8",
            )
            config = me.import_umt_ini(source)
            self.assertEqual(len(config.macros), 2)
            first = config.macros[0]
            self.assertEqual(first.name, "scope3")
            self.assertEqual(first.trigger, "F1")
            self.assertEqual(first.recoil_down, 2)
            self.assertEqual(first.recoil_up, -1)
            self.assertEqual(first.recoil_delay_ms, 4)
            self.assertEqual(config.macros[1].trigger, "F2")
            target = Path(folder) / "roundtrip.ini"
            me.export_umt_ini(config, target)
            loaded = me.import_umt_ini(target)
            self.assertEqual(loaded.macros[0].recoil_down, 2)
            self.assertEqual(loaded.macros[1].recoil_left, -2)
            self.assertEqual(loaded.macros[1].recoil_delay_ms, 12)

    def test_umt_values_are_used_by_the_runtime(self):
        macro = me.Macro(
            name="UMT", mode="hold", trigger="F1", recoil_up=-1,
            recoil_delay_ms=10,
        )
        config = me.MacroConfig(
            macros=[macro], active_name=macro.name, enabled=True, consent=True,
        )
        config.recoil.enabled = True
        config.recoil.aim_key = "RIGHT"
        config.recoil.strength = 8
        sim = FakeInput()
        runtime = me.MacroRuntime(config, sim=sim, clock=FakeClock(1.0))
        events = runtime.update({"F7", "RIGHT"}, True)
        self.assertTrue(any("Recoil pattern" in event for event in events), events)
        self.assertIn(("move", 0, -8), sim.events)


class RamCleanerTests(unittest.TestCase):
    def test_human_size_and_clean_result_are_honest(self):
        self.assertEqual(ram_cleaner.human_size(0), "0 B")
        self.assertEqual(ram_cleaner.human_size(1024), "1.0 KB")
        result = ram_cleaner.CleanResult(
            before=ram_cleaner.MemoryStatus(1000, 400, 60),
            after=ram_cleaner.MemoryStatus(1000, 550, 45),
        )
        self.assertEqual(result.freed, 150)
        self.assertIn("+150 B", result.freed_text)

    def test_protected_process_rules(self):
        self.assertTrue(ram_cleaner._is_protected(
            "AndroidEmulatorEn.exe", 100, True, 0
        ))
        self.assertFalse(ram_cleaner._is_protected(
            "notepad.exe", 100, True, 0
        ))
        self.assertTrue(ram_cleaner._is_protected(
            "notepad.exe", 100, True, 100
        ))
        self.assertTrue(ram_cleaner._is_protected(
            "svchost.exe", 100, False, 0
        ))

    @unittest.skipUnless(os.name == "nt", "Windows-only native memory API")
    def test_native_memory_status_and_process_enumeration(self):
        status = ram_cleaner.memory_status()
        self.assertGreater(status.total, 0)
        self.assertGreaterEqual(status.available, 0)
        self.assertTrue(0 <= status.percent <= 100)
        rows = ram_cleaner.top_processes(3)
        self.assertTrue(rows)
        self.assertTrue(all(row.pid > 0 and row.working_set > 0 for row in rows))

    def test_clean_memory_measures_before_and_after(self):
        before = ram_cleaner.MemoryStatus(1000, 300, 70)
        after = ram_cleaner.MemoryStatus(1000, 500, 50)
        with mock.patch.object(
            ram_cleaner, "memory_status", side_effect=[before, after]
        ), mock.patch.object(
            ram_cleaner, "_trim_working_sets", return_value=(4, 2, ["x.exe"])
        ):
            result = ram_cleaner.clean_memory(deep=False)
        self.assertEqual(result.freed, 200)
        self.assertEqual(result.trimmed, 4)
        self.assertEqual(result.protected, ["x.exe"])
        self.assertFalse(result.standby_purged)


class SystemTweakTests(unittest.TestCase):
    def test_catalog_ids_are_unique_and_have_safe_changes(self):
        ids = [tweak.id for tweak in system_tweaks.TWEAKS]
        self.assertEqual(len(ids), len(set(ids)))
        for tweak in system_tweaks.TWEAKS:
            self.assertTrue(tweak.changes)
            self.assertIn(tweak.risk, ("Safe", "Moderate"))
            self.assertEqual(
                tweak.needs_admin,
                any(change.hive.upper() == "HKLM" for change in tweak.changes),
            )

    def test_apply_stores_a_pre_change_snapshot(self):
        snapshot = registry.Snapshot(
            hive="HKCU", path=system_tweaks.THEMES,
            name="AppsUseLightTheme", existed=True, value=1,
        )
        with mock.patch.object(
            registry, "matches", return_value=False
        ), mock.patch.object(
            registry, "snapshot", return_value=snapshot
        ), mock.patch.object(
            registry, "save_backups"
        ) as save_backups, mock.patch.object(
            registry, "apply_changes"
        ) as apply_changes:
            message = system_tweaks.apply_tweaks(["dark_mode"])
        self.assertIn("Applied 1", message)
        self.assertTrue(save_backups.called)
        backups = save_backups.call_args[0][0]
        self.assertIn("system:dark_mode", backups)
        self.assertTrue(apply_changes.called)

    def test_revert_restores_saved_snapshot(self):
        snapshot = registry.Snapshot(
            hive="HKCU", path=system_tweaks.THEMES,
            name="AppsUseLightTheme", existed=True, value=1,
        )
        with mock.patch.object(
            registry, "load_backups",
            return_value={"system:dark_mode": [snapshot.to_dict()]},
        ), mock.patch.object(
            registry, "restore_snapshots"
        ) as restore, mock.patch.object(
            registry, "save_backups"
        ):
            message = system_tweaks.revert_tweaks(["dark_mode"])
        self.assertIn("Reverted 1", message)
        self.assertTrue(restore.called)

    def test_reapply_keeps_the_original_snapshot(self):
        original = registry.Snapshot(
            hive="HKCU", path=system_tweaks.THEMES,
            name="AppsUseLightTheme", existed=True, value=1,
        ).to_dict()
        def later(change):
            return registry.Snapshot(hive=change.hive, path=change.path,
                                     name=change.name, existed=True, value=0)

        stored = {"system:dark_mode": [original]}
        with mock.patch.object(registry, "load_backups", return_value=stored), \
                mock.patch.object(registry, "matches", return_value=False), \
                mock.patch.object(registry, "snapshot", side_effect=later), \
                mock.patch.object(registry, "save_backups") as save, \
                mock.patch.object(registry, "apply_changes"):
            system_tweaks.apply_tweaks(["dark_mode"])
        saved = save.call_args[0][0]["system:dark_mode"]
        light = [s for s in saved if s["name"] == "AppsUseLightTheme"]
        self.assertEqual(len(light), 1)
        self.assertEqual(light[0]["value"], 1)  # the real original survives
        names = sorted(s["name"] for s in saved)
        self.assertEqual(names, ["AppsUseLightTheme", "SystemUsesLightTheme"])

    def test_recommended_set_and_categories_are_valid(self):
        self.assertTrue(system_tweaks.RECOMMENDED)
        for tweak in system_tweaks.TWEAKS:
            self.assertIn(tweak.category, system_tweaks.CATEGORIES)
        for tweak_id in system_tweaks.RECOMMENDED:
            self.assertIn(tweak_id, system_tweaks.TWEAKS_BY_ID)

    def test_new_windows_tools_are_known(self):
        for key in ("graphics", "gaming", "resmon"):
            self.assertIn(key, system_tools.TOOL_TARGETS)


class MonitorSensorTests(unittest.TestCase):
    def test_ram_sensor_survives_the_ram_cleaner_prototypes(self):
        # Both modules declare GlobalMemoryStatusEx; neither may break the other.
        ram_cleaner._configure_win32()
        percent, used, total = pm.memory_status()
        self.assertIsNotNone(total)
        self.assertTrue(0 < percent <= 100)
        self.assertGreater(ram_cleaner.memory_status().total, 0)

    def test_network_counts_each_operational_adapter_once(self):
        mac = b"\x01\x02\x03\x04\x05\x06"
        rows = [
            (1, 24, 5, b"", 10, 10),            # loopback: ignored
            (12, 71, 5, mac, 1000, 200),        # Wi-Fi filter layers report
            (13, 71, 5, mac, 1000, 200),        # the same counters...
            (24, 71, 5, mac, 1000, 200),
            (30, 6, 1, b"\x09" * 6, 50, 50),    # unreachable: ignored
            (31, 6, 5, b"\x0a" * 6, 300, 40),   # Ethernet
        ]
        counters = pm.operational_counters(rows)
        self.assertEqual(counters, {12: (1000, 200), 31: (300, 40)})

    def test_live_network_counters_are_read(self):
        # Every PC running the tests has at least one operational adapter
        # unless it is fully offline; the call itself must never raise.
        self.assertIsInstance(pm.network_counters(), dict)


class _FakePowercfg:
    """Minimal powercfg stand-in: hides inactive custom plans like Modern Standby."""

    BAL = "381b4222-f694-41f0-9685-ff5bb260df2e"
    OTHER = "8ae61178-2c55-43f2-afb2-f83725823657"

    def __init__(self):
        self.names = {self.BAL: "Balanced", self.OTHER: "Other Plan"}
        self.active = self.OTHER
        self.values: dict[tuple[str, str], int] = {}
        self.counter = 0

    def __call__(self, args, timeout=20):
        cmd, rest = args[0].lower(), args[1:]
        out, rc = "", 0
        if cmd == "/list":
            shown = [g for g in self.names if g == self.BAL or g == self.active]
            out = "\n".join("Power Scheme GUID: %s  (%s)%s" % (
                g, self.names[g], " *" if g == self.active else "") for g in shown)
        elif cmd == "/getactivescheme":
            out = "Power Scheme GUID: %s  (%s)" % (self.active, self.names[self.active])
        elif cmd == "/duplicatescheme":
            self.counter += 1
            guid = "00000000-0000-0000-0000-%012d" % self.counter
            self.names[guid] = "Copy"
            out = "Power Scheme GUID: %s  (Copy)" % guid
        elif cmd == "/changename":
            self.names[rest[0]] = rest[1]
        elif cmd == "/setacvalueindex":
            self.values[(rest[0], rest[2])] = int(rest[3])
        elif cmd == "/qh":
            value = self.values.get((rest[0], rest[2]), 5)
            out = "Current AC Power Setting Index: 0x%08x\nCurrent DC Power Setting Index: 0x%08x" % (value, 5)
        elif cmd == "/query":
            rc = 0 if rest[0] in self.names else 1
            out = "Power Scheme GUID: %s" % rest[0] if rc == 0 else ""
        elif cmd == "/setactive":
            if rest[0] in self.names:
                self.active = rest[0]
            else:
                rc = 1
        elif cmd == "/delete":
            if rest[0] == self.active:
                rc = 1
            else:
                self.names.pop(rest[0], None)
        return SimpleNamespace(returncode=rc, stdout=out, stderr="")


class PowerPlanTests(unittest.TestCase):
    def setUp(self):
        from mzb.engine import power_plan
        self.pp = power_plan
        self.fake = _FakePowercfg()
        self.store: dict = {}
        self.patches = [
            mock.patch.object(power_plan, "_run", self.fake),
            mock.patch.object(power_plan, "_load_state", lambda: dict(self.store)),
            mock.patch.object(power_plan, "_save_state",
                              lambda data: (self.store.clear(), self.store.update(data))),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()

    def test_build_activates_and_verifies_every_setting(self):
        message = self.pp.build_and_activate()
        guid = self.pp.find_plan()
        self.assertTrue(guid)
        self.assertEqual(self.fake.active, guid)
        self.assertEqual(self.fake.names[guid], self.pp.PLAN_NAME)
        self.assertIn("%d of %d" % (len(self.pp.SETTINGS), len(self.pp.SETTINGS)), message)
        self.assertTrue(all(self.pp.verify(guid).values()))

    def test_switch_back_finds_a_plan_hidden_from_the_list(self):
        self.pp.build_and_activate()
        self.pp.restore_previous()
        self.assertEqual(self.fake.active, _FakePowercfg.OTHER)
        # The 7vx plan is now hidden from /list but must still be found.
        self.assertTrue(self.pp.find_plan())

    def test_rebuild_reuses_the_same_plan(self):
        self.pp.build_and_activate()
        first = self.pp.find_plan()
        self.pp.restore_previous()
        self.pp.build_and_activate()
        self.assertEqual(self.pp.find_plan(), first)
        self.assertEqual(self.fake.counter, 1)

    def test_remove_switches_back_then_deletes(self):
        self.pp.build_and_activate()
        guid = self.pp.find_plan()
        self.pp.remove_plan()
        self.assertNotIn(guid, self.fake.names)
        self.assertEqual(self.fake.active, _FakePowercfg.OTHER)
        self.assertEqual(self.pp.find_plan(), "")

    def test_only_plugged_in_values_are_changed(self):
        self.pp.build_and_activate()
        # Every write went through /setacvalueindex (no DC writes exist in the fake).
        self.assertEqual(len(self.fake.values), len(self.pp.SETTINGS))


class SystemToolsTests(unittest.TestCase):
    def test_reenabling_startup_uses_the_original_value_type(self):
        item = {
            "name": "Example", "command": "C:\\Example\\app.exe",
            "hive": "HKCU", "path": system_tools.RUN_PATHS[0][1],
            "kind": "registry", "enabled": True, "value_kind": 1,
        }
        disabled = [dict(item, enabled=False)]
        with mock.patch.object(
            system_tools, "_load_disabled", return_value=disabled
        ), mock.patch.object(
            system_tools, "_save_disabled"
        ) as save_disabled, mock.patch.object(
            registry, "apply_changes"
        ) as apply_changes:
            message = system_tools.set_startup_enabled(item, True)
        self.assertIn("Enabled", message)
        change = apply_changes.call_args[0][0][0]
        self.assertEqual(change.kind, 1)
        self.assertEqual(change.value, "C:\\Example\\app.exe")
        self.assertTrue(save_disabled.called)

    def test_disabling_startup_remembers_the_command_and_type(self):
        item = {
            "name": "Example", "command": "C:\\Example\\app.exe",
            "hive": "HKCU", "path": system_tools.RUN_PATHS[0][1],
            "kind": "registry", "enabled": True, "value_kind": 1,
        }
        with mock.patch.object(
            system_tools, "_load_disabled", return_value=[]
        ), mock.patch.object(
            system_tools, "_save_disabled"
        ) as save_disabled, mock.patch.object(
            registry, "apply_changes"
        ):
            message = system_tools.set_startup_enabled(item, False)
        self.assertIn("Disabled", message)
        saved = save_disabled.call_args[0][0]
        self.assertEqual(saved[0]["command"], "C:\\Example\\app.exe")
        self.assertEqual(saved[0]["value_kind"], 1)

    def test_unknown_windows_tool_is_rejected(self):
        with self.assertRaises(system_tools.SystemToolError):
            system_tools.open_tool("not-a-tool")


class PerformanceMonitorTests(unittest.TestCase):
    def test_config_defaults_and_clamps(self):
        config = pm.MonitorConfig.from_dict({
            "layout": "not-a-layout",
            "opacity": 999,
            "refresh_timing_ms": 1,
            "sensors": {"fps": True, "gpu_usage": True},
        })
        self.assertEqual(config.layout, "horizontal")
        self.assertEqual(config.opacity, 100)
        self.assertEqual(config.refresh_timing_ms, 250)
        self.assertTrue(config.sensors["fps"])
        self.assertTrue(config.sensors["gpu_usage"])
        self.assertFalse(config.sensors["motherboard_voltage"])
        restored = pm.MonitorConfig.from_dict(config.to_dict())
        self.assertEqual(restored.to_dict(), config.to_dict())

    def test_layout_rows_respect_layout_and_filters(self):
        sensors = {
            "fps": True, "frame_time": True, "cpu_usage": True,
            "gpu_usage": True, "ram_usage": True, "time": False,
        }
        self.assertEqual(
            pm.layout_rows("horizontal", sensors),
            [["fps", "frame_time", "cpu_usage", "gpu_usage", "ram_usage"]],
        )
        rows = pm.layout_rows("NARAKA Only", sensors)
        self.assertEqual(rows, [[
            "fps", "frame_time", "cpu_usage", "gpu_usage", "ram_usage",
        ]])
        self.assertEqual(pm.layout_rows("upright", sensors)[0], ["fps"])

    def test_fps_percentile_and_formatting(self):
        self.assertIsNone(pm.percentile_low([], 0.01))
        self.assertEqual(pm.percentile_low([60, 50, 40, 30], 0.0), 30)
        self.assertEqual(pm.percentile_low([60, 50, 40, 30], 1.0), 60)
        self.assertEqual(pm.format_bytes(1024 * 1024), "1.0 MB")
        self.assertEqual(pm.format_rate(1024 * 1024), "1.0 MB/s")
        self.assertEqual(pm.format_duration(3661), "1:01:01")

    def test_dwm_timing_struct_is_packed_to_292_bytes(self):
        # dwmapi.h packs DWM_TIMING_INFO; ctypes must match or DWM returns
        # MILERR_MISMATCHED_SIZE (0x88980090) and FPS stays N/A.
        import ctypes
        self.assertEqual(ctypes.sizeof(pm._DWM_TIMING_INFO), 292)

    def test_fps_from_frame_delta(self):
        self.assertIsNone(pm.fps_from_frame_delta(0, 1.0))
        self.assertIsNone(pm.fps_from_frame_delta(-5, 1.0))
        self.assertIsNone(pm.fps_from_frame_delta(60, 0.0))
        self.assertAlmostEqual(pm.fps_from_frame_delta(120, 1.0), 120.0)
        self.assertAlmostEqual(pm.fps_from_frame_delta(60, 0.5), 120.0)
        self.assertEqual(pm.fps_from_frame_delta(10 ** 9, 1.0), 1000.0)

    def test_network_rates_handle_interface_wrap(self):
        previous = {3: (2 ** 32 - 100, 50)}
        current = {3: (50, 60)}
        down, up = pm.network_rates(previous, current, 1.0)
        self.assertEqual(down, 150.0)
        self.assertEqual(up, 10.0)
        self.assertEqual(pm.network_rates({}, {}, 1.0), (0.0, 0.0))

    def test_snapshot_text_is_honest_about_missing_sensors(self):
        snapshot = pm.Snapshot(
            fps=60.0, frame_time_ms=1000 / 60.0, cpu_usage=25.0,
            ram_used=1024 ** 3, ram_total=8 * 1024 ** 3,
        )
        self.assertEqual(snapshot.text("fps"), "60.0")
        self.assertEqual(snapshot.text("cpu_usage"), "25%")
        self.assertEqual(snapshot.text("cpu_temp"), "N/A")
        self.assertEqual(snapshot.text("npu_clock"), "N/A")
        self.assertIn("N/A", snapshot.text("battery"))
        self.assertIn("DWM", snapshot.tooltip("fps"))


class VisualTuningTests(unittest.TestCase):
    def test_config_roundtrip_and_validation(self):
        config = vt.VisualConfig.from_dict({
            "preset": "missing", "channel": "Magenta", "brightness": 200,
            "tint_color": "not-a-color", "hue": -999,
        })
        self.assertEqual(config.preset, "Bright")
        self.assertEqual(config.channel, "All")
        self.assertEqual(config.brightness, 100)
        self.assertEqual(config.hue, -180)
        self.assertEqual(config.tint_color, "#FFF2DE")
        self.assertEqual(
            vt.VisualConfig.from_dict(config.to_dict()).to_dict(),
            config.to_dict(),
        )

    def test_presets_are_local_and_complete(self):
        self.assertGreaterEqual(len(vt.PRESETS), 10)
        for name, values in vt.PRESETS.items():
            self.assertIn("tint", values)
            self.assertIn("gamma", values)
            self.assertTrue(vt.parse_color(values["tint"]))
            config = vt.VisualConfig(preset=name, filter_enabled=True)
            red, green, blue, alpha = vt.preset_tint(config)
            self.assertTrue(0 <= red <= 255)
            self.assertTrue(0 <= green <= 255)
            self.assertTrue(0 <= blue <= 255)
            self.assertTrue(0 <= alpha <= 60)

    def test_gamma_ramp_is_neutral_at_defaults(self):
        ramp = vt.build_gamma_ramp(vt.VisualConfig())
        self.assertEqual(len(ramp), 3)
        self.assertTrue(all(len(table) == 256 for table in ramp))
        self.assertEqual(ramp[0][0], 0)
        self.assertEqual(ramp[0][255], 65535)
        self.assertEqual(ramp[0][128], ramp[1][128])

    def test_gamma_controls_change_the_requested_channel_only(self):
        config = vt.VisualConfig(channel="Red", brightness=90)
        ramp = vt.build_gamma_ramp(config)
        self.assertNotEqual(ramp[0][128], ramp[1][128])
        self.assertEqual(ramp[1][128], ramp[2][128])
        neutral = vt.neutral_ramp()
        self.assertEqual(neutral[0], neutral[1])

    def test_hue_and_filters_are_bounded(self):
        self.assertEqual(vt.hue_gains(0), (1.0, 1.0, 1.0))
        ramp = vt.build_gamma_ramp(vt.VisualConfig(
            filter_enabled=True, preset="High Brightness",
            digital_vibrance=True, dark_balance=True, hue=45,
        ))
        self.assertTrue(all(0 <= value <= 65535 for table in ramp for value in table))


class FrameCounterTests(unittest.TestCase):
    def test_progress_lines(self):
        from mzb.engine import frame_counter as fc
        self.assertEqual(fc.parse_progress_line("frame=42\n"), ("frame", 42))
        self.assertEqual(fc.parse_progress_line("out_time_us=2129000"), ("out_time_us", 2129000))
        self.assertIsNone(fc.parse_progress_line("fps=60.0"))
        self.assertIsNone(fc.parse_progress_line("frame=N/A"))
        args = fc.duplication_args("ffmpeg.exe", 1)
        self.assertIn("ddagrab=output_idx=1:framerate=1000:dup_frames=0:draw_mouse=0", args)
        self.assertEqual(args[args.index("-f") + 1], "null")

    def test_dwm_used_when_it_counts(self):
        from mzb.engine import frame_counter as fc
        values = iter([100, 160])
        source = fc.FrameSource(dwm_reader=lambda: next(values), caps_loader=lambda: None,
                                clock=lambda: 5.0)
        self.assertEqual(source.sample(), (100, 5.0))
        self.assertEqual(source.mode, "dwm")
        self.assertEqual(source.frames(), 160)

    def test_falls_back_when_dwm_stays_zero(self):
        from mzb.engine import frame_counter as fc
        source = fc.FrameSource(dwm_reader=lambda: 0, caps_loader=lambda: None)
        self.assertIsNone(source.sample())
        self.assertIsNone(source.sample())
        self.assertIsNone(source.sample())  # third zero: DWM marked broken
        self.assertTrue(source._dwm_broken)
        self.assertEqual(source.mode, "")
        self.assertIn("FFmpeg", source.label)

    def test_benchmark_uses_frame_timestamps(self):
        stamps = iter([(0, 10.0), (6, 10.1), (6, 10.1), (18, 10.3), (18, 10.3)] + [(18, 10.3)] * 50)
        clock_values = iter([0.0] + [0.05 * i for i in range(1, 200)])
        bench = pm.Benchmark(1, frame_source=lambda: next(stamps), clock=lambda: next(clock_values))
        bench.WINDOW = 0.0
        bench.start()
        bench._thread.join(2)
        self.assertEqual(bench.windows[:2], [(bench.windows[0][0], 6), (bench.windows[1][0], 12)])
        self.assertAlmostEqual(bench.windows[0][0], 0.1, places=6)
        self.assertAlmostEqual(bench.windows[1][0], 0.2, places=6)
        self.assertAlmostEqual(bench.result["avg_fps"], 60.0, places=3)

    def test_window_seconds_idle_guard(self):
        self.assertAlmostEqual(pm.window_seconds(0.98, 1.0), 0.98)
        # Two frames 1 ms apart in a 1 s window: use the wall clock, not 1000 FPS.
        self.assertAlmostEqual(pm.window_seconds(0.001, 1.0), 1.0)
        self.assertAlmostEqual(pm.window_seconds(0.2, 0.0), 0.2)


class RecorderErrorTests(unittest.TestCase):
    def test_busy_capture_explained(self):
        from mzb.engine import screen_recorder as sr
        log = ("[Parsed_ddagrab_0 @ 0] Too many open duplication sessions\n"
               "[fc#0 @ 0] Error configuring filter graph: Device or resource busy\n"
               "[vost#0:0/h264_nvenc @ 0] Task finished with error code: -22 (Invalid argument)\n")
        self.assertTrue(sr.capture_busy(log))
        self.assertIn("no free screen-capture slot", sr.friendly_error(log))
        self.assertNotIn("-22", sr.friendly_error(log))

    def test_other_errors_pick_cause(self):
        from mzb.engine import screen_recorder as sr
        log = "noise\n[h264_nvenc @ 0] OpenEncodeSessionEx failed: out of memory\nlast line\n"
        self.assertFalse(sr.capture_busy(log))
        self.assertIn("OpenEncodeSessionEx failed", sr.friendly_error(log))

    def test_child_jobs_adopt(self):
        import subprocess
        from mzb.core import child_jobs
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
        try:
            self.assertTrue(child_jobs.adopt(proc))
        finally:
            proc.kill()
            proc.wait()


class ElevationTests(unittest.TestCase):
    def test_input_blocked_logic(self):
        from mzb.core import elevation
        with mock.patch.object(elevation, "is_admin", return_value=False), \
                mock.patch.object(elevation, "gameloop_elevated", return_value=True):
            self.assertTrue(elevation.input_blocked())
        with mock.patch.object(elevation, "is_admin", return_value=True), \
                mock.patch.object(elevation, "gameloop_elevated", return_value=True):
            self.assertFalse(elevation.input_blocked())
        with mock.patch.object(elevation, "is_admin", return_value=False), \
                mock.patch.object(elevation, "gameloop_elevated", return_value=None):
            self.assertFalse(elevation.input_blocked())

    def test_gameloop_elevated_cached(self):
        from mzb.core import elevation
        elevation._cache.clear()
        with mock.patch.object(elevation, "gameloop_pids", return_value=[]) as pids:
            self.assertIsNone(elevation.gameloop_elevated())
            self.assertIsNone(elevation.gameloop_elevated())
            self.assertEqual(pids.call_count, 1)
        elevation._cache.clear()
        with mock.patch.object(elevation, "gameloop_pids", return_value=[11]), \
                mock.patch.object(elevation, "process_elevated", return_value=None):
            self.assertTrue(elevation.gameloop_elevated())
        elevation._cache.clear()


if __name__ == "__main__":
    unittest.main(verbosity=2)
