"""Mavix build-readiness verification.

Lightweight, dependency-free checks that keep build_release.ps1, PyInstaller
inputs, assets, tests, UI imports and workflow YAML in sync. Used by
`test_build_readiness.py`, `verify.ps1`, the pre-push hook and CI.
"""
from __future__ import annotations

import ast
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Legacy identifiers kept on purpose (user settings / saved auth tokens).
STALE_ALLOWED = {
    "launcher/core/paths.py": "legacy APPDATA folder",
    "launcher/core/ms_auth.py": "legacy keyring service",
}

EXPECTED_ICON_SIZES = {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}


def run_checks() -> list[str]:
    errors: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    # ---------- 1. Required build inputs ----------
    required = [
        "main.py",
        "requirements.txt",
        "assets/icon.ico",
        "version_info_mavix.txt",
        "build_release.ps1",
        "build_exe.bat",
        "launcher/ui/motion.py",
        "launcher/ui/particles.py",
        "static/brand/mavix_logo.png",
        "static/brand/hero_banner.png",
    ]
    for rel in required:
        require((ROOT / rel).is_file(), f"missing required file: {rel}")

    # ---------- 2. Multi-size Windows icon ----------
    icon = ROOT / "assets" / "icon.ico"
    if icon.is_file():
        data = icon.read_bytes()
        require(len(data) >= 6 and data[:4] == b"\x00\x00\x01\x00", "assets/icon.ico: invalid ICO header")
        if len(data) >= 6:
            count = struct.unpack("<H", data[4:6])[0]
            require(count >= 5, f"assets/icon.ico: only {count} images, expected multi-size")
            sizes: set[tuple[int, int]] = set()
            for i in range(min(count, 32)):
                off = 6 + i * 16
                if off + 8 > len(data):
                    break
                w, h = data[off] or 256, data[off + 1] or 256
                sizes.add((w, h))
            require(EXPECTED_ICON_SIZES.issubset(sizes),
                    f"assets/icon.ico: sizes {sorted(sizes)} missing expected {sorted(EXPECTED_ICON_SIZES)}")

    # ---------- 3. Version info + build script sync ----------
    version_info = ROOT / "version_info_mavix.txt"
    if version_info.is_file():
        vtext = version_info.read_text(encoding="utf-8", errors="replace")
        for needle in ("Mavix", "OriginalFilename', u'Mavix.exe", "ProductName', u'Mavix"):
            require(needle in vtext, f"version_info_mavix.txt missing: {needle}")
        require("MiniLauncher" not in vtext, "version_info_mavix.txt still has MiniLauncher")

    build = ROOT / "build_release.ps1"
    if build.is_file():
        btext = build.read_text(encoding="utf-8", errors="replace")
        for needle in (
            "--name Mavix",
            "--icon=assets\\icon.ico",
            "--version-file=version_info_mavix.txt",
            "dist\\Mavix\\Mavix.exe",
            "Mavix-Win64.zip",
        ):
            require(needle in btext, f"build_release.ps1 out of sync, missing: {needle}")
        require("MiniLauncher" not in btext, "build_release.ps1 still has MiniLauncher")

    bat = ROOT / "build_exe.bat"
    if bat.is_file():
        require("build_release.ps1" in bat.read_text(encoding="utf-8", errors="replace"),
                "build_exe.bat must delegate to build_release.ps1")

    # ---------- 4. Workflow YAML sync (Pages intentionally removed) ----------
    wf_dir = ROOT / ".github" / "workflows"
    require(wf_dir.is_dir(), "missing .github/workflows directory")
    require(not (wf_dir / "deploy-pages.yml").exists(),
            "deploy-pages.yml must stay removed: Pages is disabled on this repository")
    workflows = sorted(wf_dir.glob("*.yml")) + sorted(wf_dir.glob("*.yaml"))
    require(bool(workflows), "no workflow YAML files found")
    for wf in workflows:
        text = wf.read_text(encoding="utf-8", errors="replace")
        require("\t" not in text, f"{wf.name}: tabs are invalid in YAML")
        require("permissions:" in text, f"{wf.name}: missing explicit permissions block")
        require("MiniLauncher" not in text, f"{wf.name}: stale MiniLauncher reference")
        require("name:" in text and "jobs:" in text and "steps:" in text,
                f"{wf.name}: invalid workflow structure")
        if wf.name in ("build.yml", "build-windows.yml"):
            for needle in ("Mavix", "build_release.ps1", "test_build_readiness.py",
                           "dist/Mavix-Win64.zip", "dist/SHA256SUMS.txt", "if-no-files-found: error"):
                require(needle in text, f"{wf.name}: missing '{needle}'")
        try:
            import yaml  # optional; CI does not require PyYAML
            yaml.safe_load(text)
        except ImportError:
            pass
        except Exception as exc:  # pragma: no cover - only when PyYAML installed
            errors.append(f"{wf.name}: invalid YAML: {exc}")

    # ---------- 5. Python syntax + local imports ----------
    py_files = [ROOT / "main.py"]
    py_files += sorted((ROOT / "launcher").rglob("*.py"))
    py_files += sorted((ROOT / "tools").rglob("*.py"))
    py_files += [ROOT / "test_build_readiness.py"]
    for path in py_files:
        if not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as exc:
            errors.append(f"{path.relative_to(ROOT)}: syntax error: {exc}")
            continue
        rel = path.relative_to(ROOT)
        package = rel.with_suffix("").parts[:-1]
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.level:
                continue
            base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
            module_parts = node.module.split(".") if node.module else []
            target = ROOT.joinpath(*base, *module_parts)
            candidates = [target.with_suffix(".py"), target / "__init__.py"]
            if not any(c.is_file() for c in candidates):
                errors.append(
                    f"{rel}: unresolved local import '{'.' * node.level}{node.module or ''}'"
                )

    # ---------- 6. Asset paths used by the UI exist ----------
    for path in [ROOT / "main.py"] + sorted((ROOT / "launcher").rglob("*.py")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in set(
            part for part in text.replace('"', " ").replace("'", " ").split()
            if (part.startswith("static/") or part.startswith("assets/"))
            and part.lower().endswith((".png", ".svg", ".ico", ".jpg"))
        ):
            candidate = ROOT / token
            if not candidate.is_file():
                errors.append(f"{path.relative_to(ROOT)}: missing asset {token}")

    # ---------- 7. Brand consistency ----------
    scan_paths = [ROOT / "main.py", ROOT / "README.md", ROOT / "build_release.ps1",
                  ROOT / "build_exe.bat", ROOT / "version_info_mavix.txt"]
    for folder in ("launcher", "website", "docs", ".github"):
        scan_paths += [p for p in (ROOT / folder).rglob("*") if p.is_file()]
    suffixes = {".py", ".md", ".html", ".js", ".css", ".yml", ".yaml", ".json",
                ".txt", ".ps1", ".bat"}
    for path in scan_paths:
        if path.suffix.lower() not in suffixes:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel in STALE_ALLOWED:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "MiniLauncher" in text:
            errors.append(f"{rel}: stale 'MiniLauncher' reference")

    return errors


def main() -> int:
    errors = run_checks()
    if errors:
        print("VERIFY FAILED:")
        for err in errors:
            print("  -", err)
        return 1
    print("VERIFY OK: icon, build inputs, workflows, imports, assets and branding are in sync.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
