"""Download any missing libraries for the active version (offline preparation)."""

from __future__ import annotations

import time

from launcher.core.game import iter_library_artifacts
from launcher.core.net import download, sha1_of
from launcher.core.paths import game_dir, libraries_dir
from launcher.core.versions import load_version_data

VERSION = "fabric-loader-0.20.1-26.3"


def main() -> None:
    mc_dir = game_dir()
    data = load_version_data(VERSION, mc_dir)
    root = libraries_dir(mc_dir)
    missing = []
    for kind, _lib, artifact in iter_library_artifacts(data, {}):
        path = root / artifact["path"]
        sha1 = artifact.get("sha1")
        if path.exists() and (not sha1 or sha1_of(path) == sha1):
            continue
        missing.append((artifact.get("url") or "", path, sha1))

    print(f"missing libraries: {len(missing)}")
    failed = []
    for index, (url, path, sha1) in enumerate(missing, 1):
        print(f"[{index}/{len(missing)}] {path.name}")
        for attempt in range(1, 4):
            try:
                download(url, path, sha1, timeout=60)
                break
            except Exception as error:  # noqa: BLE001 - report at the end
                print(f"   attempt {attempt} failed: {error}")
                if attempt == 3:
                    failed.append(str(path))
                else:
                    time.sleep(1)
    print(f"failed: {len(failed)}")
    for item in failed:
        print("  ", item)


if __name__ == "__main__":
    main()
