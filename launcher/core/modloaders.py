"""Mod-loader metadata and installation (Fabric and Forge)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

from .net import download, friendly_error, get_json, get_text
from .paths import config_dir

FABRIC_META = "https://meta.fabricmc.net/v2"
FABRIC_MAVEN = "https://maven.fabricmc.net/"

FORGE_PROMOS = (
    "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
)
FORGE_MAVEN = "https://maven.minecraftforge.net/"

LOADERS = ("Vanilla", "Fabric", "Forge")


def loader_cache_path(loader: str, minecraft_version: str) -> Path:
    return config_dir() / f"loader-{loader.lower()}-{minecraft_version}.json"


def _read_cached_versions(loader: str, minecraft_version: str) -> list[str]:
    path = loader_cache_path(loader, minecraft_version)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [str(item) for item in data.get("versions", [])]
    except (OSError, ValueError, AttributeError):
        return []


def _store_versions(loader: str, minecraft_version: str, versions: list[str]) -> None:
    path = loader_cache_path(loader, minecraft_version)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"versions": versions}), encoding="utf-8")


# ---------------------------------------------------------------------------
# Fabric
# ---------------------------------------------------------------------------
def fabric_loader_versions(minecraft_version: str, limit: int = 25) -> list[str]:
    """Return stable Fabric loader versions, newest first (cached fallback)."""
    try:
        data = get_json(f"{FABRIC_META}/versions/loader/{minecraft_version}")
    except Exception as error:  # noqa: BLE001 - offline fallback
        cached = _read_cached_versions("Fabric", minecraft_version)
        if cached:
            return cached
        raise RuntimeError(friendly_error(error)) from error
    versions: list[str] = []
    for entry in data:
        loader = entry.get("loader") or {}
        version = loader.get("version")
        if version and loader.get("stable", False):
            versions.append(version)
        if len(versions) >= limit:
            break
    if versions:
        _store_versions("Fabric", minecraft_version, versions)
    return versions


def fabric_profile_cache_path(minecraft_version: str, loader_version: str) -> Path:
    return config_dir() / f"fabric-profile-{minecraft_version}-{loader_version}.json"


def fabric_profile(minecraft_version: str, loader_version: str) -> dict:
    """Fetch the Fabric version JSON, falling back to a cached copy offline."""
    url = f"{FABRIC_META}/versions/loader/{minecraft_version}/{loader_version}/profile/json"
    cache = fabric_profile_cache_path(minecraft_version, loader_version)
    try:
        data = get_json(url)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data), encoding="utf-8")
        return data
    except Exception as error:  # noqa: BLE001 - offline fallback
        if cache.exists():
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        raise RuntimeError(friendly_error(error)) from error


def fabric_version_id(minecraft_version: str, loader_version: str) -> str:
    return f"fabric-loader-{loader_version}-{minecraft_version}"


# ---------------------------------------------------------------------------
# Forge
# ---------------------------------------------------------------------------
def forge_loader_versions(minecraft_version: str) -> list[str]:
    """Return recommended/latest Forge versions (cached fallback)."""
    try:
        promos = get_json(FORGE_PROMOS).get("promos") or {}
    except Exception as error:  # noqa: BLE001 - offline fallback
        cached = _read_cached_versions("Forge", minecraft_version)
        if cached:
            return cached
        raise RuntimeError(friendly_error(error)) from error
    versions: list[str] = []
    for suffix in ("recommended", "latest"):
        version = promos.get(f"{minecraft_version}-{suffix}")
        if version and version not in versions:
            versions.append(version)
    if versions:
        _store_versions("Forge", minecraft_version, versions)
    return versions


def forge_version_id(minecraft_version: str, loader_version: str) -> str:
    return f"{minecraft_version}-forge-{loader_version}"


def forge_installer_url(minecraft_version: str, loader_version: str) -> str:
    base = f"{minecraft_version}-{loader_version}"
    return f"{FORGE_MAVEN}net/minecraftforge/forge/{base}/forge-{base}-installer.jar"


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def loader_version_id(
    loader: str, minecraft_version: str, loader_version: str
) -> str:
    if loader == "Fabric":
        return fabric_version_id(minecraft_version, loader_version)
    if loader == "Forge":
        return forge_version_id(minecraft_version, loader_version)
    return minecraft_version


def loader_versions(loader: str, minecraft_version: str) -> list[str]:
    if loader == "Fabric":
        return fabric_loader_versions(minecraft_version)
    if loader == "Forge":
        return forge_loader_versions(minecraft_version)
    return []


def _installer_url(loader: str, minecraft_version: str, loader_version: str) -> str:
    if loader == "Forge":
        return forge_installer_url(minecraft_version, loader_version)
    raise ValueError(f"{loader} has no installer")


def install_official_loader(
    loader: str,
    minecraft_version: str,
    loader_version: str,
    mc_dir: Path,
    on_log: Callable[[str], None] | None = None,
) -> str:
    """Run the official Forge installer and return the version id.

    The installer downloads its own libraries and runs the Java binary-patch
    processors that turn the vanilla client jar into the modded client jar.
    Reimplementing those processors in Python is fragile across versions, so
    we let the official (SHA1-verified) installer do that work.
    """
    from .launch import find_java  # lazy: keeps the import graph simple

    def log(message: str) -> None:
        if on_log:
            on_log(message)

    # The installer refuses to run without a launcher profile file.
    profile_file = mc_dir / "launcher_profiles.json"
    if not profile_file.exists():
        profile_file.write_text("{}", encoding="utf-8")

    url = _installer_url(loader, minecraft_version, loader_version)
    filename = url.rsplit("/", 1)[-1]
    cache_dir = Path(tempfile.gettempdir()) / "minilauncher-installers"
    cache_dir.mkdir(parents=True, exist_ok=True)
    installer = cache_dir / filename

    log(f"Fetching official {loader} installer checksum ...")
    checksum = get_text(url + ".sha1", timeout=60).strip().split()[0]
    log(f"Downloading official {loader} installer ...")
    download(url, installer, checksum, timeout=120)

    java = find_java()
    log(f"Running official {loader} installer with {java} ...")
    command = [java, "-jar", str(installer), "--installClient", str(mc_dir)]

    creation_flags = 0
    if sys.platform.startswith("win"):
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=creation_flags,
    )
    assert process.stdout is not None
    for line in process.stdout:
        log(line.rstrip())
    code = process.wait()
    if code != 0:
        raise RuntimeError(f"Official {loader} installer failed (exit {code})")

    version_id = loader_version_id(loader, minecraft_version, loader_version)
    installed_json = mc_dir / "versions" / version_id / f"{version_id}.json"
    if not installed_json.exists():
        raise RuntimeError(f"{loader} installer did not create {installed_json.name}")
    log(f"{loader} installed as {version_id}.")
    return version_id
