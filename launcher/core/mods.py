"""Safe enable/disable helpers for the shared .minecraft/mods folder."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .paths import mods_dir

ENABLED_SUFFIX = ".jar"
DISABLED_SUFFIX = ".jar.disabled"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_mod_manifest(mc_dir: Path, minecraft_version: str = "", loader: str = "") -> dict:
    """Export enabled mods metadata (name, size, sha256) for room sharing."""
    mods = [
        {
            "name": m["name"],
            "size": m["size"],
            "sha256": _sha256(m["path"]),
        }
        for m in list_mods(mc_dir)
        if m["enabled"]
    ]
    return {
        "schema": "minilauncher-modsync-v1",
        "minecraft_version": minecraft_version,
        "loader": loader,
        "mods": mods,
    }


def compare_mod_manifest(mc_dir: Path, manifest: dict) -> dict[str, list[str]]:
    """Compare local enabled mods against a shared manifest without modifying files."""
    local = {m["name"]: _sha256(m["path"]) for m in list_mods(mc_dir) if m["enabled"]}
    remote = {item["name"]: item.get("sha256", "") for item in manifest.get("mods", []) if "name" in item}
    missing = [name for name in remote if name not in local]
    extra = [name for name in local if name not in remote]
    mismatched = [name for name in remote if name in local and remote[name] and local[name] != remote[name]]
    return {"missing": missing, "extra": extra, "mismatched": mismatched}


def list_mods(mc_dir: Path) -> list[dict]:
    """Return mods in *mc_dir*, newest names first-independent (A-Z)."""
    folder = mods_dir(mc_dir)
    if not folder.exists():
        return []

    entries: list[dict] = []
    for path in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name.endswith(DISABLED_SUFFIX):
            enabled = False
        elif name.endswith(ENABLED_SUFFIX):
            enabled = True
        else:
            continue
        entries.append(
            {
                "name": path.name,
                "path": path,
                "enabled": enabled,
                "size": path.stat().st_size,
            }
        )
    return entries


def toggle_mod(path: Path) -> Path:
    """Rename a mod between ``.jar`` and ``.jar.disabled`` (never deletes)."""
    name = path.name.lower()
    if name.endswith(DISABLED_SUFFIX):
        new_name = path.name[: -len(".disabled")]
    elif name.endswith(ENABLED_SUFFIX):
        new_name = path.name + ".disabled"
    else:
        raise ValueError(f"Not a mod file: {path.name}")

    target = path.with_name(new_name)
    if target.exists():
        raise FileExistsError(f"{target.name} already exists")
    path.rename(target)
    return target
