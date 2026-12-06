"""Where the app keeps its own files (settings.json, app.log, cache/, theme/, tmp/).

Portable: everything lives next to the .exe (or in the project folder when run from source). If that folder is
not writable (for example under Program Files) it falls back to the LOCALAPPDATA folder.
"""
from __future__ import annotations

import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / f".write-test-{os.getpid()}"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


def _legacy_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "XMageImageHelper"


def _migrate(old: Path, new: Path) -> None:
    """One-time copy of settings and the card-database cache from the old %LOCALAPPDATA% location."""
    if old == new or not old.is_dir() or (new / "settings.json").exists():
        return
    try:
        if (old / "settings.json").is_file():
            shutil.copy2(old / "settings.json", new / "settings.json")
        if (old / "cache").is_dir() and not (new / "cache").exists():
            shutil.copytree(old / "cache", new / "cache")
    except OSError:
        pass


@lru_cache(maxsize=1)
def app_data_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parents[2]
    if not _writable(base):
        base = _legacy_dir()
        base.mkdir(parents=True, exist_ok=True)
    else:
        _migrate(_legacy_dir(), base)
    return base
