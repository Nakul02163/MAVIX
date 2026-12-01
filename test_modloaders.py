"""End-to-end checks for Fabric and Forge resolution and commands."""

from pathlib import Path

from launcher.core.launch import build_command, find_java
from launcher.core.modloaders import (
    LOADERS,
    fabric_loader_versions,
    forge_installer_url,
    forge_loader_versions,
    forge_version_id,
    loader_version_id,
)
from launcher.core.versions import is_version_installed, load_version_data

MC_VERSION = "26.3"

print("supported loaders:", LOADERS)
assert LOADERS == ("Vanilla", "Fabric", "Forge")
assert "NeoForge" not in LOADERS

java = find_java()
print("java:", java)

# ---------------------------------------------------------------- Fabric
fabric_versions = fabric_loader_versions(MC_VERSION, limit=5)
print("fabric versions:", fabric_versions[:3])
assert fabric_versions

# ---------------------------------------------------------------- Forge
forge_versions = forge_loader_versions(MC_VERSION)
print("forge versions:", forge_versions)
assert forge_versions
forge_latest = forge_versions[0]
forge_id = forge_version_id(MC_VERSION, forge_latest)
print("forge id:", forge_id)
print("forge installer:", forge_installer_url(MC_VERSION, forge_latest))

forge_mc = Path(r"C:\Users\intel\AppData\Local\Temp\opencode\mc-forge-test")
if is_version_installed(forge_id, forge_mc):
    data = load_version_data(forge_id, forge_mc)
    command, _ = build_command(data, forge_id, forge_mc, "Player", 2)
    joined = " ".join(command)
    print("forge mainClass:", data["mainClass"])
    print("forge patched client jar in classpath:", "-client.jar" in joined)
    print("forge unresolved placeholder:", "${" in joined)
    assert data["mainClass"] == "net.minecraftforge.bootstrap.ForgeBootstrap"
    assert "-client.jar" in joined
    assert "${" not in joined
else:
    print("forge test install not present; skipping command check")

assert loader_version_id("Forge", MC_VERSION, forge_latest) == forge_id
assert loader_version_id("Vanilla", MC_VERSION, "") == MC_VERSION

print("MODLOADER TESTS PASSED")
