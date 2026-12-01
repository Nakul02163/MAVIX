"""World backup helpers. Creates ZIP copies; never removes game data."""

from __future__ import annotations

import zipfile
from datetime import datetime
from pathlib import Path


def saves_dir(mc_dir: Path) -> Path:
    return mc_dir / "saves"


def backups_dir(mc_dir: Path) -> Path:
    return mc_dir / "backups"


def list_saves(mc_dir: Path) -> list[dict]:
    """Return save folders that contain a ``level.dat``."""
    folder = saves_dir(mc_dir)
    if not folder.exists():
        return []
    saves = []
    for path in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
        if path.is_dir() and (path / "level.dat").exists():
            saves.append({"name": path.name, "path": path})
    return saves


def backup_world(mc_dir: Path, world_name: str) -> Path:
    """ZIP one world into ``.minecraft/backups``. Never deletes the original."""
    saves = saves_dir(mc_dir)
    world = saves / world_name
    if not world.is_dir():
        raise FileNotFoundError(f"World not found: {world_name}")
    if not (world / "level.dat").exists():
        raise ValueError(f"Not a Minecraft world: {world_name}")
    if world_name in {"..", ".", ""} or "/" in world_name or "\\" in world_name:
        raise ValueError("Invalid world name")

    destination = backups_dir(mc_dir)
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = destination / f"{world_name}-{stamp}.zip"

    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for entry in sorted(world.rglob("*")):
            if entry.is_file():
                bundle.write(entry, entry.relative_to(saves))
    return archive
