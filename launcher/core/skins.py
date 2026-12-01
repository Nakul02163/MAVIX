"""Offline skin helpers. Copies PNG files only; never deletes a skin."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .launch import offline_uuid


def skins_dir(mc_dir: Path) -> Path:
    return mc_dir / "skins"


def _backup_existing(path: Path) -> None:
    if not path.exists():
        return
    backup_root = skins_dir(path.parent.parent) / "backup"
    backup_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(path, backup_root / f"{path.stem}-{stamp}{path.suffix}")


def current_skin(mc_dir: Path, username: str) -> Path | None:
    """Return the active offline skin file, if one has been set."""
    folder = skins_dir(mc_dir)
    for name in (f"{offline_uuid(username)}.png", f"{username}.png"):
        candidate = folder / name
        if candidate.exists():
            return candidate
    return None


def set_skin(mc_dir: Path, username: str, source: Path) -> Path:
    """Copy *source* as the offline skin for *username*.

    The previous skin is copied into ``skins/backup`` first. Nothing is deleted.
    """
    source = Path(source).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Skin file not found: {source}")
    if source.suffix.lower() != ".png":
        raise ValueError("Skin must be a .png file")

    folder = skins_dir(mc_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{offline_uuid(username)}.png"
    _backup_existing(target)
    shutil.copy2(source, target)

    # Legacy filename as well, for older offline launchers that look for it.
    legacy = folder / f"{username}.png"
    if legacy != target:
        _backup_existing(legacy)
        shutil.copy2(source, legacy)
    return target
