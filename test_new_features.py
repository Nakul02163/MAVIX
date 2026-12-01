"""Offline tests for advanced profiles, skins, backups, JVM options and allowlist."""

import json
import tempfile
import zipfile
from pathlib import Path

import requests

from launcher.core.backup import backup_world, backups_dir, list_saves
from launcher.core.launch import build_command
from launcher.core.net import MojangOnlyAdapter, host_allowed, url_allowed
from launcher.core.profiles import load_profiles, make_profile, save_profiles
from launcher.core.skins import current_skin, set_skin, skins_dir

# ------------------------------------------------------- advanced profiles
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "profiles.json"
    profile = make_profile(
        "Modded",
        "26.3",
        "Forge",
        "66.1.9",
        8,
        java_path="C:/fake/java.exe",
        jvm_args='-XX:+UseG1GC -Dfoo="bar baz"',
    )
    data = {"profiles": [profile], "active_id": profile["id"]}
    save_profiles(data, path)
    loaded = load_profiles(path)["profiles"][0]
    assert loaded["java_path"] == "C:/fake/java.exe"
    assert loaded["jvm_args"] == '-XX:+UseG1GC -Dfoo="bar baz"'
    print("advanced profile roundtrip:", "OK")

# ------------------------------------------------------------ JVM options
with tempfile.TemporaryDirectory() as tmp:
    mc_dir = Path(tmp)
    version_data = {
        "id": "test",
        "mainClass": "net.minecraft.client.main.Main",
        "minecraftArguments": "--username ${auth_player_name} --version ${version_name}",
        "libraries": [],
    }
    command, cwd = build_command(
        version_data,
        "test",
        mc_dir,
        "Player",
        4,
        java_path="C:/fake/java.exe",
        jvm_args='-XX:+UseG1GC -Dfoo="bar baz"',
    )
    assert command[0] == "C:/fake/java.exe"
    assert "-XX:+UseG1GC" in command
    assert "-Dfoo=bar baz" in command
    assert command.index("-Xmx4G") < command.index("-XX:+UseG1GC")
    assert cwd == str(mc_dir)
    print("custom Java + JVM args:", "OK")

# ------------------------------------------------------------------- skins
with tempfile.TemporaryDirectory() as tmp:
    mc_dir = Path(tmp)
    source = mc_dir / "skin-source.png"
    source.write_bytes(b"fake png")
    second = mc_dir / "other.png"
    second.write_bytes(b"fake png 2")

    target = set_skin(mc_dir, "Player", source)
    assert target.exists()
    assert target.parent == skins_dir(mc_dir)
    assert current_skin(mc_dir, "Player") == target

    set_skin(mc_dir, "Player", second)
    backups = list((skins_dir(mc_dir) / "backup").glob("*.png"))
    assert len(backups) == 2, backups
    print("skin set + backup:", "OK")

# ------------------------------------------------------------ world backup
with tempfile.TemporaryDirectory() as tmp:
    mc_dir = Path(tmp)
    world = mc_dir / "saves" / "My World"
    world.mkdir(parents=True)
    (world / "level.dat").write_bytes(b"level")
    (world / "region").mkdir()
    (world / "region" / "r.0.0.mca").write_bytes(b"region")

    saves = list_saves(mc_dir)
    assert [save["name"] for save in saves] == ["My World"]

    archive = backup_world(mc_dir, "My World")
    assert archive.parent == backups_dir(mc_dir)
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
    assert "My World/level.dat" in names
    assert "My World/region/r.0.0.mca" in names
    assert (world / "level.dat").exists(), "original world must never be deleted"
    print("world backup (no delete):", "OK")

# ---------------------------------------------------------------- allowlist
for host in ("mojang.com", "piston-meta.mojang.com", "launchermeta.mojang.com",
             "minecraft.net", "fabricmc.net", "maven.minecraftforge.net"):
    assert host_allowed(host), host
for host in ("example.com", "evil-mojang.com", "mojang.com.evil.com", "neoforged.net"):
    assert not host_allowed(host), host

for url in (
    "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
    "https://PISTON-META.MOJANG.COM.",
):
    assert url_allowed(url), url
for url in (
    "https://evil-mojang.com",
    "https://mojang.com.evil.com",
    "https://mojang.com@evil.com",
    "http://piston-meta.mojang.com",
    "https://127.0.0.1",
    "https://neoforged.net",
    "https://modrinth.com",
):
    assert not url_allowed(url), url
assert not host_allowed("127.0.0.1")
assert not host_allowed("xn--mnjng-jya.com")

session = requests.Session()
session.mount("https://", MojangOnlyAdapter())
session.mount("http://", MojangOnlyAdapter())
for blocked in ("https://example.com/blocked", "http://piston-meta.mojang.com", "https://evil-mojang.com"):
    try:
        session.get(blocked, timeout=1)
    except requests.exceptions.InvalidURL:
        pass
    else:
        raise AssertionError(f"blocked URL was not blocked: {blocked}")
print("network allowlist (negative):", "OK")

# ------------------------------------------------ offline manifest fallback
import launcher.core.versions as versions  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    fake_manifest = {"versions": [{"id": "26.3", "type": "release", "url": "x"}]}
    versions.config_dir = lambda: root  # type: ignore[assignment]
    versions.get_json = lambda url: (_ for _ in ()).throw(  # type: ignore[assignment]
        OSError("getaddrinfo failed")
    )

    cached = versions.manifest_cache_path()
    cached.write_text(json.dumps(fake_manifest), encoding="utf-8")
    assert versions.fetch_manifest() == fake_manifest

    cached.unlink()
    try:
        versions.fetch_manifest()
    except RuntimeError as error:
        assert "DNS / network unavailable" in str(error)
    else:
        raise AssertionError("expected a friendly offline error")

    saves = root / "versions" / "26.3"
    saves.mkdir(parents=True)
    (saves / "26.3.json").write_text("{}", encoding="utf-8")
    (saves / "26.3.jar").write_bytes(b"jar")
    assert versions.local_versions(root) == ["26.3"]
    print("offline manifest + local versions:", "OK")

# ------------------------------------------------ offline loader version cache
import launcher.core.modloaders as modloaders  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    modloaders.config_dir = lambda: root  # type: ignore[assignment]
    modloaders.get_json = lambda url: (_ for _ in ()).throw(  # type: ignore[assignment]
        OSError("getaddrinfo failed")
    )
    cache = modloaders.loader_cache_path("Forge", "26.3")
    cache.write_text(json.dumps({"versions": ["66.1.9"]}), encoding="utf-8")
    assert modloaders.forge_loader_versions("26.3") == ["66.1.9"]

    cache.unlink()
    try:
        modloaders.forge_loader_versions("26.3")
    except RuntimeError as error:
        assert "DNS / network unavailable" in str(error)
    else:
        raise AssertionError("expected a friendly offline loader error")
    print("offline loader versions:", "OK")

# ------------------------------------------- offline Fabric profile cache
import launcher.core.modloaders as fabric_mod  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    fabric_mod.config_dir = lambda: root  # type: ignore[assignment]
    fabric_mod.get_json = lambda url: (_ for _ in ()).throw(  # type: ignore[assignment]
        OSError("getaddrinfo failed")
    )
    cache = fabric_mod.fabric_profile_cache_path("26.3", "0.20.1")
    cache.write_text('{"id":"cached","inheritsFrom":"26.3"}', encoding="utf-8")
    assert fabric_mod.fabric_profile("26.3", "0.20.1")["id"] == "cached"

    cache.unlink()
    try:
        fabric_mod.fabric_profile("26.3", "0.20.1")
    except RuntimeError as error:
        assert "DNS / network unavailable" in str(error)
    else:
        raise AssertionError("expected a friendly offline profile error")
    print("offline Fabric profile:", "OK")

print("NEW FEATURE TESTS PASSED")
