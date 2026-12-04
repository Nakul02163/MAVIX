"""Locations of the Minecraft files used by the launcher."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def game_dir() -> Path:
    """Return the .minecraft directory (override with MINICRAFT_DIR)."""
    custom = os.environ.get("MINICRAFT_DIR")
    if custom:
        return Path(custom).expanduser()

    if os.name == "nt":
        root = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(root) / ".minecraft"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "minecraft"
    return Path.home() / ".minecraft"


def config_dir() -> Path:
    """Stable directory for launcher settings (works for a frozen .exe too)."""
    if getattr(sys, "frozen", False):
        # Legacy folder name kept on purpose so existing user settings are
        # never orphaned by the Mavix rebrand. Do not rename this directory.
        base = Path(os.environ.get("APPDATA") or Path.home()) / "MiniLauncher"
    else:
        base = Path(__file__).resolve().parents[2]
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_path() -> Path:
    return config_dir() / "config.json"


def profiles_path() -> Path:
    return config_dir() / "profiles.json"


def versions_dir(mc_dir: Path) -> Path:
    return mc_dir / "versions"


def version_dir(mc_dir: Path, version_id: str) -> Path:
    return mc_dir / "versions" / version_id


def libraries_dir(mc_dir: Path) -> Path:
    return mc_dir / "libraries"


def assets_dir(mc_dir: Path) -> Path:
    return mc_dir / "assets"


def mods_dir(mc_dir: Path) -> Path:
    return mc_dir / "mods"


def bundle_asset(rel_path: str) -> Path:
    """Resolve a bundled asset path in both source checkout and PyInstaller frozen mode."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / rel_path
