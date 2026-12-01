"""End-to-end check of Fabric metadata resolution and command building."""

from pathlib import Path

from launcher.core.launch import build_command
from launcher.core.modloaders import (
    fabric_loader_versions,
    fabric_profile,
    fabric_version_id,
)
from launcher.core.versions import load_version_data, save_version_data

MC_VERSION = "26.3"
mc_dir = Path(r"C:\Users\intel\AppData\Local\Temp\opencode\mc-fabric-test")

loaders = fabric_loader_versions(MC_VERSION)
print("loader versions:", len(loaders), "latest:", loaders[0])

loader_version = loaders[0]
version_id = fabric_version_id(MC_VERSION, loader_version)
profile = fabric_profile(MC_VERSION, loader_version)
save_version_data(version_id, profile, mc_dir)

data = load_version_data(version_id, mc_dir)
print("resolved id:", data["id"])
print("root id:", data["_root_id"])
print("mainClass:", data["mainClass"])
print("libraries:", len(data["libraries"]))

command, cwd = build_command(data, version_id, mc_dir, "Player", 2)
joined = " ".join(command)
print("fabric jar in classpath:", "fabric-loader" in joined)
print("fabric jvm flag present:", "FabricMcEmu" in joined)
print("unresolved placeholder:", "${" in joined)
assert data["mainClass"] == "net.fabricmc.loader.impl.launch.knot.KnotClient"
assert "fabric-loader" in joined
assert "${" not in joined
print("FABRIC TEST PASSED")
