"""Saved game profiles (version + loader + settings per profile)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from .paths import profiles_path

DEFAULT_PROFILE_ID = "default"


def _blank() -> dict:
    return {"profiles": [], "active_id": DEFAULT_PROFILE_ID}


def load_profiles(path: Path | None = None) -> dict:
    target = path or profiles_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _blank()
    if not isinstance(data.get("profiles"), list):
        return _blank()
    return {
        "profiles": [p for p in data["profiles"] if isinstance(p, dict)],
        "active_id": str(data.get("active_id") or DEFAULT_PROFILE_ID),
    }


def save_profiles(data: dict, path: Path | None = None) -> None:
    target = path or profiles_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")


def new_profile_id() -> str:
    return uuid.uuid4().hex[:8]


def make_profile(
    name: str,
    minecraft_version: str,
    loader: str = "Vanilla",
    loader_version: str = "",
    ram: int = 2,
    profile_id: str | None = None,
    java_path: str = "",
    jvm_args: str = "",
) -> dict:
    return {
        "id": profile_id or new_profile_id(),
        "name": name.strip() or "New profile",
        "minecraft_version": minecraft_version,
        "loader": loader,
        "loader_version": loader_version,
        "ram": int(ram),
        "java_path": java_path,
        "jvm_args": jvm_args,
    }


def get_profile(data: dict, profile_id: str) -> dict | None:
    return next((p for p in data["profiles"] if p.get("id") == profile_id), None)


def active_profile(data: dict) -> dict | None:
    profile = get_profile(data, str(data.get("active_id") or ""))
    if profile is None and data["profiles"]:
        return data["profiles"][0]
    return profile


def upsert_profile(data: dict, profile: dict) -> None:
    for index, existing in enumerate(data["profiles"]):
        if existing.get("id") == profile.get("id"):
            data["profiles"][index] = profile
            return
    data["profiles"].append(profile)


def remove_profile(data: dict, profile_id: str) -> None:
    data["profiles"] = [p for p in data["profiles"] if p.get("id") != profile_id]
    if data.get("active_id") == profile_id:
        data["active_id"] = (
            data["profiles"][0]["id"] if data["profiles"] else DEFAULT_PROFILE_ID
        )
