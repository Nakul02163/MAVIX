"""Shared helpers for interpreting Mojang version metadata."""

from __future__ import annotations

import os
import platform
import re
import sys
from typing import Iterator

from .paths import libraries_dir

LIBRARIES_BASE = "https://libraries.minecraft.net/"


def os_name() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "osx"
    return "linux"


def arch() -> str:
    return "64" if sys.maxsize > 2**32 else "32"


def _os_version() -> str:
    if sys.platform.startswith("win"):
        return platform.version()
    if sys.platform == "darwin":
        return platform.mac_ver()[0] or ""
    return platform.release()


def _rule_matches(rule: dict, features: dict) -> bool:
    spec = rule.get("os")
    if spec:
        if spec.get("name") and spec["name"] != os_name():
            return False
        pattern = spec.get("version")
        if pattern:
            try:
                if not re.search(pattern, _os_version()):
                    return False
            except re.error:
                pass

    required = rule.get("features")
    if required:
        for key, expected in required.items():
            if bool(features.get(key, False)) != bool(expected):
                return False
    return True


def rules_allow(rules: list | None, features: dict | None = None) -> bool:
    """Evaluate Mojang ``rules`` (later rules win)."""
    if not rules:
        return True
    features = features or {}
    has_allow = any(rule.get("action") == "allow" for rule in rules)
    allowed = not has_allow
    for rule in rules:
        if not _rule_matches(rule, features):
            continue
        action = rule.get("action")
        if action == "allow":
            allowed = True
        elif action == "disallow":
            allowed = False
    return allowed


def path_from_name(name: str, classifier: str | None = None) -> str:
    """Convert ``group:artifact:version[:classifier]`` to a library path."""
    parts = name.split(":")
    while len(parts) < 3:
        parts.append("")
    group, artifact, version = parts[0], parts[1], parts[2]
    result = f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}"
    extra = classifier or (parts[3] if len(parts) > 3 else None)
    if extra:
        result += f"-{extra}"
    return result + ".jar"


def native_classifier(lib: dict) -> str | None:
    """Pick the natives classifier for the current OS/architecture."""
    natives = lib.get("natives")
    if not natives:
        return None

    current = os_name()
    bits = arch()
    if current == "windows":
        key = (
            f"natives-windows-{bits}"
            if f"natives-windows-{bits}" in natives
            else "natives-windows"
        )
    elif current == "osx":
        key = (
            f"natives-osx-{bits}"
            if f"natives-osx-{bits}" in natives
            else "natives-osx"
        )
    else:
        key = (
            f"natives-linux-{bits}"
            if f"natives-linux-{bits}" in natives
            else "natives-linux"
        )

    classifier = natives.get(key)
    if not classifier:
        return None
    return classifier.replace("${arch}", bits)


def iter_library_artifacts(
    version_data: dict, features: dict | None = None
) -> Iterator[tuple[str, dict, dict]]:
    """Yield ``("library"|"native", library_entry, artifact)`` tuples."""
    features = features or {}
    for lib in version_data.get("libraries", []):
        if not rules_allow(lib.get("rules"), features):
            continue

        base = lib.get("url") or LIBRARIES_BASE
        if not base.endswith("/"):
            base += "/"

        downloads = lib.get("downloads") or {}
        artifact = downloads.get("artifact")
        if artifact and artifact.get("url") and artifact.get("path"):
            yield "library", lib, artifact
        elif lib.get("name"):
            path = path_from_name(lib["name"])
            yield "library", lib, {
                "path": path,
                "url": base + path,
                "sha1": lib.get("sha1") or lib.get("checksum"),
            }

        classifier = native_classifier(lib)
        if not classifier:
            continue

        native = (downloads.get("classifiers") or {}).get(classifier)
        if native and native.get("url") and native.get("path"):
            yield "native", lib, native
        elif lib.get("name"):
            path = path_from_name(lib["name"], classifier)
            yield "native", lib, {
                "path": path,
                "url": base + path,
                "sha1": lib.get("sha1") or lib.get("checksum"),
            }


def build_classpath(
    version_data: dict,
    mc_dir,
    version_id: str,
    features: dict | None = None,
) -> str:
    """Build the Java classpath (regular libraries + game jar)."""
    libraries = libraries_dir(mc_dir)
    entries = [
        str(libraries / artifact["path"])
        for kind, _lib, artifact in iter_library_artifacts(version_data, features)
        if kind == "library"
    ]
    root_id = version_data.get("_root_id") or version_id
    entries.append(str(mc_dir / "versions" / root_id / f"{root_id}.jar"))
    return os.pathsep.join(entries)
