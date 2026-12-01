"""Fetch, cache and merge Mojang / mod-loader version metadata."""

from __future__ import annotations

import json
from pathlib import Path

from .net import MANIFEST_URLS, friendly_error, get_json
from .paths import config_dir, version_dir, versions_dir


def manifest_cache_path() -> Path:
    return config_dir() / "version_manifest_v2.json"


def fetch_manifest() -> dict:
    """Fetch the manifest from official hosts, falling back to a saved copy."""
    errors: list[str] = []
    for url in MANIFEST_URLS:
        try:
            manifest = get_json(url)
            cache = manifest_cache_path()
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(manifest), encoding="utf-8")
            return manifest
        except Exception as error:  # noqa: BLE001 - try the next official host
            errors.append(friendly_error(error))

    cache = manifest_cache_path()
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    raise RuntimeError("; ".join(errors))


def local_versions(mc_dir: Path) -> list[str]:
    """Version IDs already installed locally (usable fully offline)."""
    folder = versions_dir(mc_dir)
    if not folder.exists():
        return []
    ids = {
        entry.name
        for entry in folder.iterdir()
        if entry.is_dir()
        and (entry / f"{entry.name}.json").exists()
        and (entry / f"{entry.name}.jar").exists()
    }
    return sorted(ids, reverse=True)


def release_ids(manifest: dict) -> list[str]:
    """Newest first, snapshots omitted."""
    return [entry["id"] for entry in manifest["versions"] if entry["type"] == "release"]


def cache_path(version_id: str, mc_dir: Path) -> Path:
    return version_dir(mc_dir, version_id) / f"{version_id}.json"


def save_version_data(version_id: str, data: dict, mc_dir: Path) -> Path:
    path = cache_path(version_id, mc_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def load_raw_version_data(version_id: str, mc_dir: Path) -> dict:
    """Read a cached version JSON, or download a vanilla one from Mojang."""
    cache = cache_path(version_id, mc_dir)
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    manifest = fetch_manifest()
    entry = next((v for v in manifest["versions"] if v["id"] == version_id), None)
    if entry is None:
        raise ValueError(
            f"Version {version_id!r} is not cached and was not found in the manifest"
        )

    data = get_json(entry["url"])
    save_version_data(version_id, data, mc_dir)
    return data


def resolve_inheritance(data: dict, mc_dir: Path, depth: int = 0) -> dict:
    """Merge a mod-loader version JSON with its parent vanilla version."""
    if depth > 5:
        raise ValueError("Too many inherited version JSON levels")

    parent_id = data.get("inheritsFrom")
    if not parent_id:
        result = dict(data)
        result["_root_id"] = data["id"]
        return result

    parent = resolve_inheritance(load_raw_version_data(parent_id, mc_dir), mc_dir, depth + 1)
    result = dict(parent)
    result["id"] = data["id"]
    result["_root_id"] = parent["_root_id"]
    result["mainClass"] = data.get("mainClass") or parent.get("mainClass")

    result["libraries"] = list(parent.get("libraries", [])) + list(data.get("libraries", []))

    parent_args = parent.get("arguments") or {"game": [], "jvm": []}
    child_args = data.get("arguments") or {}
    result["arguments"] = {
        "game": list(parent_args.get("game", [])) + list(child_args.get("game", [])),
        # Loader JVM flags must be placed before the classpath/launch flags.
        "jvm": list(child_args.get("jvm", [])) + list(parent_args.get("jvm", [])),
    }
    if data.get("minecraftArguments"):
        result["minecraftArguments"] = data["minecraftArguments"]
    return result


def load_version_data(version_id: str, mc_dir: Path) -> dict:
    """Fully resolved version data (vanilla or mod loader)."""
    return resolve_inheritance(load_raw_version_data(version_id, mc_dir), mc_dir)


def root_version_id(version_id: str, mc_dir: Path) -> str:
    data = load_raw_version_data(version_id, mc_dir)
    seen: set[str] = set()
    while data.get("inheritsFrom") and data["id"] not in seen:
        seen.add(data["id"])
        data = load_raw_version_data(data["inheritsFrom"], mc_dir)
    return data["id"]


def is_version_installed(version_id: str, mc_dir: Path) -> bool:
    """Installed means: version JSON present and the base client jar present."""
    if not cache_path(version_id, mc_dir).exists():
        return False
    try:
        root = root_version_id(version_id, mc_dir)
    except (ValueError, KeyError, OSError):
        return False
    return (version_dir(mc_dir, root) / f"{root}.jar").exists()
