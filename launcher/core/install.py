"""Download client, libraries, natives and assets for one version."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Callable

from .game import iter_library_artifacts
from .net import RESOURCES_URL, download
from .paths import assets_dir, libraries_dir, version_dir
from .versions import load_raw_version_data, load_version_data

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, str], None]


def install_version(
    version_id: str,
    mc_dir: Path,
    on_progress: ProgressFn | None = None,
    on_log: LogFn | None = None,
) -> None:
    def log(message: str) -> None:
        if on_log:
            on_log(message)

    def progress(percent: int, message: str) -> None:
        if on_progress:
            on_progress(percent, message)

    log(f"Preparing {version_id} ...")
    raw = load_raw_version_data(version_id, mc_dir)
    data = load_version_data(version_id, mc_dir)
    vdir = version_dir(mc_dir, version_id)
    libdir = libraries_dir(mc_dir)
    adir = assets_dir(mc_dir)
    tmp_natives = vdir / f"{version_id}-natives-download"

    tasks: list[tuple[str, Path, str | None, str]] = []

    if raw.get("inheritsFrom"):
        parent_id = raw["inheritsFrom"]
        log(f"Mod loader detected - installing base version {parent_id} first")
        install_version(parent_id, mc_dir, on_progress=on_progress, on_log=on_log)
        library_source = {"libraries": raw.get("libraries", [])}
        client = None
        asset_index = None
    else:
        library_source = raw
        client = (raw.get("downloads") or {}).get("client")
        asset_index = raw.get("assetIndex")

    if client and client.get("url"):
        tasks.append(
            (
                client["url"],
                vdir / f"{version_id}.jar",
                client.get("sha1"),
                f"client {version_id}.jar",
            )
        )
    elif not raw.get("inheritsFrom"):
        log("[!] No client download entry in version JSON")

    native_entries: list[tuple[Path, dict, dict]] = []
    for kind, lib, artifact in iter_library_artifacts(library_source):
        if kind == "library":
            dest = libdir / artifact["path"]
        else:
            dest = tmp_natives / Path(artifact["path"]).name
            native_entries.append((dest, lib, artifact))
        tasks.append((artifact["url"], dest, artifact.get("sha1"), artifact["path"]))

    asset_id = data.get("assets") or "legacy"
    index_info = asset_index
    objects: dict[str, dict] = {}
    if index_info and index_info.get("url"):
        index_path = adir / "indexes" / f"{asset_id}.json"
        log(f"Fetching asset index {asset_id} ...")
        download(index_info["url"], index_path, index_info.get("sha1"))
        objects = json.loads(index_path.read_text(encoding="utf-8")).get("objects", {})
        for name, info in objects.items():
            digest = info["hash"]
            tasks.append(
                (
                    f"{RESOURCES_URL}/{digest[:2]}/{digest}",
                    adir / "objects" / digest[:2] / digest,
                    digest,
                    name,
                )
            )

    total = max(len(tasks), 1)
    log(f"Downloading {total} file(s) ...")
    skipped_assets = 0
    for number, (url, dest, sha1, label) in enumerate(tasks, start=1):
        try:

            def file_progress(done: int, size: int, num: int = number) -> None:
                fraction = done / size if size else 0.5
                progress(int(((num - 1) + fraction) / total * 100), label)

            download(url, dest, sha1, file_progress)
        except Exception as error:
            # Assets are non-critical media/audio; don't abort entire game download if one asset fails
            is_asset = str(dest).startswith(str(adir))
            if is_asset:
                skipped_assets += 1
                log(f"[!] Warning: Skipped asset {label} ({error})")
            else:
                log(f"[!] Failed: {label} - {error}")
                raise
        progress(int(number / total * 100), label)

    if skipped_assets:
        log(f"Downloaded with {skipped_assets} non-critical asset(s) skipped.")

    if native_entries:
        log(f"Extracting {len(native_entries)} native librar(y/ies) ...")
        root_id = data.get("_root_id") or version_id
        natives_dir = version_dir(mc_dir, root_id) / f"{root_id}-natives"
        natives_dir.mkdir(parents=True, exist_ok=True)
        for archive, lib, artifact in native_entries:
            if not archive.exists():
                continue
            exclude = (lib.get("extract") or artifact.get("extract") or {}).get(
                "exclude", []
            )
            try:
                with zipfile.ZipFile(archive) as bundle:
                    for member in bundle.namelist():
                        if member.endswith("/"):
                            continue
                        if any(member.startswith(item) for item in exclude):
                            continue
                        target = natives_dir / member
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with bundle.open(member) as source, target.open("wb") as output:
                            shutil.copyfileobj(source, output)
            except zipfile.BadZipFile as err:
                log(f"[!] Warning: Bad native zip {archive.name}: {err}")

    if asset_id == "legacy" and objects:
        legacy = adir / "virtual" / "legacy"
        for name, info in objects.items():
            digest = info["hash"]
            source = adir / "objects" / digest[:2] / digest
            destination = legacy / name
            if source.exists() and not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)

    if tmp_natives.exists():
        shutil.rmtree(tmp_natives, ignore_errors=True)

    progress(100, "Done")
    log(f"Installed {version_id} into {mc_dir}")
