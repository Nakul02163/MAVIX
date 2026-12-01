"""Download missing assets for the active Fabric version (offline preparation)."""

from __future__ import annotations

import json
import time

from launcher.core.net import RESOURCES_URL, download, get_json, sha1_of
from launcher.core.paths import assets_dir, game_dir
from launcher.core.versions import load_version_data

VERSION = "fabric-loader-0.20.1-26.3"


def main() -> None:
    mc_dir = game_dir()
    data = load_version_data(VERSION, mc_dir)
    adir = assets_dir(mc_dir)

    asset_id = data.get("assets") or "legacy"
    index_info = data.get("assetIndex") or {}
    index_path = adir / "indexes" / f"{asset_id}.json"
    if not index_path.exists():
        if not index_info.get("url"):
            raise RuntimeError("assetIndex URL missing in version data")
        download(index_info["url"], index_path, index_info.get("sha1"), timeout=90)
    objects = json.loads(index_path.read_text(encoding="utf-8")).get("objects", {})

    missing = []
    for name, info in objects.items():
        digest = info["hash"]
        path = adir / "objects" / digest[:2] / digest
        if path.exists() and sha1_of(path) == digest:
            continue
        missing.append((f"{RESOURCES_URL}/{digest[:2]}/{digest}", path, digest, name))

    print(f"asset objects: {len(objects)} | missing: {len(missing)}")
    failed = []
    for number, (url, path, digest, name) in enumerate(missing, 1):
        print(f"[{number}/{len(missing)}] {name}")
        for attempt in range(1, 4):
            try:
                download(url, path, digest, timeout=90)
                break
            except Exception as error:  # noqa: BLE001 - report at the end
                print(f"   attempt {attempt} failed: {error}")
                if attempt == 3:
                    failed.append(name)
                else:
                    time.sleep(1)
    print(f"failed: {len(failed)}")
    for name in failed:
        print("  ", name)


if __name__ == "__main__":
    main()
