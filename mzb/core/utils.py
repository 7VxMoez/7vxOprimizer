"""Shared path, JSON, logging and app-data migration helpers.

7vxOptimizer stores settings and snapshots under
``%LOCALAPPDATA%\\7vxOptimizer`` so no visible backup folder is created next to
the executable. The original ``MoezGameBooster`` app-data folder is copied once
during the rename.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from ..version import APP_SHORT, LEGACY_APP_SHORT

CREATE_NO_WINDOW = 0x08000000


def base_dir() -> Path:
    """Per-user data folder used for settings, snapshots and exports.

    The old MOEZ GAME BOOSTER folder is copied once so existing macro, mouse
    and optimizer settings are not lost after the 7vxOptimizer rename.
    """
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    directory = Path(base) / APP_SHORT
    legacy = Path(base) / LEGACY_APP_SHORT
    if not directory.exists() and legacy.exists():
        try:
            shutil.copytree(legacy, directory)
        except OSError:
            # A partial copy is still safer than silently losing the old data.
            directory.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def data_dir() -> Path:
    return base_dir()


def snapshots_dir() -> Path:
    """Rollback snapshots live in app data, never next to the EXE."""
    directory = base_dir() / "snapshots"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resource_path(rel: str) -> str:
    """Resolve a bundled asset path in source runs and PyInstaller builds."""
    base = getattr(sys, "_MEIPASS", str(Path(__file__).resolve().parents[2]))
    return str(Path(base) / rel)


def logs_dir() -> Path:
    directory = base_dir() / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def settings_file() -> Path:
    return base_dir() / "settings.json"


def history_file() -> Path:
    return logs_dir() / "history.jsonl"


def load_json(path: Path, default):
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
    except (OSError, ValueError):
        pass
    return default


def save_json(path: Path, data) -> bool:
    try:
        tmp = path.with_suffix(path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        tmp.replace(path)
        return True
    except OSError:
        return False


def now_iso() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log_action(category: str, action: str, detail: str = "",
               status: str = "ok") -> None:
    try:
        entry = {
            "time": now_iso(),
            "category": category,
            "action": action,
            "detail": detail,
            "status": status,
        }
        with open(history_file(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
