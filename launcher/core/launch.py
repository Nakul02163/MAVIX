"""Build the Java command and start the game."""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

from .game import build_classpath, rules_allow
from .paths import assets_dir, game_dir, libraries_dir
from .versions import load_version_data, root_version_id


def find_java() -> str:
    """Locate a java.exe / java binary."""
    candidates: list[str] = []
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        exe = "java.exe" if os.name == "nt" else "java"
        candidates.append(str(Path(java_home) / "bin" / exe))

    on_path = shutil.which("java")
    if on_path:
        candidates.append(on_path)

    # Launchers like SKLauncher/TLauncher ship a private runtime inside .minecraft
    runtime_root = game_dir() / "runtime"
    if runtime_root.exists():
        executables = list(runtime_root.rglob("bin/java.exe")) + list(
            runtime_root.rglob("bin/java")
        )
        executables.sort(
            key=lambda path: ("windows-x64" not in str(path).lower(), str(path))
        )
        candidates.extend(str(path) for path in executables)

    if os.name == "nt":
        roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
        vendors = [
            "Eclipse Adoptium",
            "Microsoft",
            "Oracle",
            "Zulu",
            "Amazon Corretto",
            "BellSoft",
            "Java",
        ]
        for root in roots:
            if not root:
                continue
            for vendor in vendors:
                vendor_root = Path(root) / vendor
                if not vendor_root.exists():
                    continue
                for install in sorted(vendor_root.iterdir(), reverse=True):
                    exe = install / "bin" / "java.exe"
                    if exe.exists():
                        candidates.append(str(exe))

    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return on_path or "java"


def offline_uuid(username: str) -> str:
    """Same UUID algorithm Java uses for OfflinePlayer:<name>."""
    import hashlib
    import uuid

    raw = bytearray(hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest())
    raw[6] = (raw[6] & 0x0F) | 0x30
    raw[8] = (raw[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(raw)))


def _substitute(template: str, values: dict) -> str:
    for key, value in values.items():
        template = template.replace("${" + key + "}", str(value))
    return template


def _expand(items, values: dict) -> list[str]:
    result: list[str] = []
    for item in items or []:
        if isinstance(item, str):
            result.append(_substitute(item, values))
        elif rules_allow(item.get("rules")):
            value = item.get("value")
            if isinstance(value, list):
                result.extend(_substitute(str(part), values) for part in value)
            elif value is not None:
                result.append(_substitute(str(value), values))
    return result


def build_command(
    version_data: dict,
    version_id: str,
    mc_dir: Path,
    username: str,
    ram_gb: int,
    version_type: str = "release",
    java_path: str = "",
    jvm_args: str = "",
    extra_game_args: list[str] | None = None,
    auth_uuid: str = "",
    access_token: str = "",
    user_type: str = "mojang",
) -> tuple[list[str], str]:
    """Return ``(command, working_directory)`` for the game process."""
    custom_jvm = shlex.split(jvm_args) if jvm_args.strip() else []
    root_id = version_data.get("_root_id") or version_id
    natives_dir = mc_dir / "versions" / root_id / f"{root_id}-natives"
    asset_id = version_data.get("assets") or "legacy"

    values = {
        "classpath": build_classpath(version_data, mc_dir, version_id),
        "classpath_separator": os.pathsep,
        "natives_directory": str(natives_dir),
        "library_directory": str(libraries_dir(mc_dir)),
        "launcher_name": "MiniLauncher",
        "launcher_version": "0.1",
        "auth_player_name": username,
        "auth_uuid": auth_uuid.strip() or offline_uuid(username),
        "auth_access_token": access_token.strip() or "0",
        "auth_xuid": "0",
        "clientid": "00000000-0000-0000-0000-000000000000",
        "user_type": user_type.strip() or "mojang",
        "version_name": version_id,
        "version_type": version_type,
        "game_directory": str(mc_dir),
        "assets_root": str(assets_dir(mc_dir)),
        "assets_index_name": asset_id,
        "game_assets": str(assets_dir(mc_dir) / "virtual" / "legacy"),
        "resolution_width": "1280",
        "resolution_height": "720",
    }

    arguments = version_data.get("arguments") or {}
    if arguments.get("jvm"):
        jvm_args = _expand(arguments["jvm"], values)
    else:
        jvm_args = [
            _substitute(item, values)
            for item in ("-Djava.library.path=${natives_directory}", "-cp", "${classpath}")
        ]

    jvm_args = [f"-Xmx{ram_gb}G", "-Dfile.encoding=UTF-8", *custom_jvm, *jvm_args]
    if sys.platform == "darwin":
        jvm_args.insert(1, "-XstartOnFirstThread")

    if arguments.get("game"):
        game_args = _expand(arguments["game"], values)
    else:
        game_args = [
            _substitute(part, values)
            for part in (version_data.get("minecraftArguments") or "").split()
        ]

    game_args = [*game_args, *(extra_game_args or [])]
    main_class = version_data.get("mainClass") or "net.minecraft.client.main.Main"
    command = [java_path.strip() or find_java(), *jvm_args, main_class, *game_args]
    return command, str(mc_dir)


def ensure_installed(version_id: str, mc_dir: Path) -> Path:
    root = root_version_id(version_id, mc_dir)
    jar = mc_dir / "versions" / root / f"{root}.jar"
    if not jar.exists():
        raise FileNotFoundError(
            f"{version_id} is not installed yet - click 'Install / Update' first"
        )
    return jar


def game_data(version_id: str, mc_dir: Path) -> dict:
    return load_version_data(version_id, mc_dir)
