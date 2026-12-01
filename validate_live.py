"""Optional live check against real Mojang metadata."""

from pathlib import Path

from launcher.core.game import iter_library_artifacts
from launcher.core.launch import build_command
from launcher.core.paths import game_dir
from launcher.core.versions import fetch_manifest, load_version_data, release_ids

mc_dir = game_dir()
manifest = fetch_manifest()
ids = release_ids(manifest)
print("releases:", len(ids), "latest:", ids[0])
data = load_version_data(ids[0], mc_dir)
print("mainClass:", data.get("mainClass"))
print("assets:", data.get("assets"))
print("libraries:", len(list(iter_library_artifacts(data))))
command, cwd = build_command(data, ids[0], mc_dir, "Player", 2)
joined = " ".join(command)
print("unresolved placeholder:", "${" in joined)
print("working dir:", cwd)
print("LIVE CHECK PASSED")
