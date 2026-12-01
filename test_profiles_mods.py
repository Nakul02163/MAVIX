"""Offline tests for profile storage and safe mod toggling."""

import json
import tempfile
from pathlib import Path

from launcher.core.mods import list_mods, toggle_mod
from launcher.core.profiles import (
    active_profile,
    load_profiles,
    make_profile,
    remove_profile,
    save_profiles,
    upsert_profile,
)

# ---------------------------------------------------------------- profiles
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "profiles.json"
    data = load_profiles(path)
    assert data["profiles"] == []

    first = make_profile("Default", "26.3", "Fabric", "0.20.1", 4, "default")
    second = make_profile("Forge testing", "26.3", "Forge", "66.1.9", 6)
    upsert_profile(data, first)
    upsert_profile(data, second)
    data["active_id"] = second["id"]
    save_profiles(data, path)

    reloaded = load_profiles(path)
    assert len(reloaded["profiles"]) == 2
    assert active_profile(reloaded)["name"] == "Forge testing"

    reloaded["profiles"][1]["ram"] = 8
    upsert_profile(reloaded, reloaded["profiles"][1])
    save_profiles(reloaded, path)
    updated = load_profiles(path)
    assert active_profile(updated)["ram"] == 8

    remove_profile(updated, second["id"])
    save_profiles(updated, path)
    final = load_profiles(path)
    assert len(final["profiles"]) == 1
    assert final["active_id"] == "default"
    print("profiles storage:", "OK")

# -------------------------------------------------------------------- mods
with tempfile.TemporaryDirectory() as tmp:
    mc_dir = Path(tmp)
    mods = mc_dir / "mods"
    mods.mkdir()
    enabled = mods / "jei.jar"
    disabled = mods / "old-mod.jar.disabled"
    enabled.write_bytes(b"jar")
    disabled.write_bytes(b"jar")
    (mods / "notes.txt").write_text("ignore me", encoding="utf-8")

    entries = list_mods(mc_dir)
    assert len(entries) == 2
    assert next(m for m in entries if m["name"] == "jei.jar")["enabled"] is True
    assert next(m for m in entries if m["name"] == "old-mod.jar.disabled")["enabled"] is False

    target = toggle_mod(enabled)
    assert target.name == "jei.jar.disabled"
    assert not enabled.exists()
    assert target.exists()

    target = toggle_mod(target)
    assert target.name == "jei.jar"
    assert target.exists()

    entries = list_mods(mc_dir)
    assert next(m for m in entries if m["name"] == "jei.jar")["enabled"] is True
    assert next(m for m in entries if m["name"] == "old-mod.jar.disabled")["enabled"] is False
    print("mods toggle:", "OK")

print("PROFILES + MODS TESTS PASSED")
