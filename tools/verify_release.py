"""Mavix build-readiness verification.

Lightweight, dependency-free checks that keep build_release.ps1, PyInstaller
inputs, assets, tests, UI imports and workflow YAML in sync. Used by
`test_build_readiness.py`, `verify.ps1`, the pre-push hook and CI.
"""
from __future__ import annotations

import ast
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Legacy identifiers kept on purpose (user settings / saved auth tokens).
STALE_ALLOWED = {
    "launcher/core/paths.py": "legacy APPDATA folder",
    "launcher/core/ms_auth.py": "legacy keyring service",
}

REQUIRED_ICON_SIZES = {(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}
EXPECTED_ICON_SIZES = REQUIRED_ICON_SIZES | {(24, 24)}


def _png_info(path: Path) -> tuple[int, int, set[tuple[int, int, int, int]]]:
    """Read PNG dimensions + distinct RGBA colors with the stdlib only."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature")
    pos, idat = 8, b""
    width = height = bitdepth = colortype = 0
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, bitdepth, colortype, _, _, _ = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
    if not width or not height or bitdepth != 8 or colortype not in (2, 6):
        raise ValueError("unsupported PNG format (need 8-bit RGB/RGBA)")
    raw = zlib.decompress(idat)
    channels = 3 if colortype == 2 else 4
    bpp, stride = channels, width * channels
    previous = bytearray(stride)
    colors: set[tuple[int, int, int, int]] = set()
    offset = 0
    for _ in range(height):
        filt = raw[offset]
        offset += 1
        line = bytearray(raw[offset : offset + stride])
        offset += stride
        for x in range(stride):
            left = line[x - bpp] if x >= bpp else 0
            up = previous[x]
            upleft = previous[x - bpp] if x >= bpp else 0
            if filt == 1:
                predictor = left
            elif filt == 2:
                predictor = up
            elif filt == 3:
                predictor = (left + up) // 2
            elif filt == 4:
                estimate = left + up - upleft
                pa, pb, pc = abs(estimate - left), abs(estimate - up), abs(estimate - upleft)
                predictor = left if pa <= pb and pa <= pc else (up if pb <= pc else upleft)
            else:
                predictor = 0
            line[x] = (line[x] + predictor) & 0xFF
        for x in range(0, stride, bpp):
            rgba = tuple(line[x : x + 3]) + ((line[x + 3],) if channels == 4 else (255,))
            colors.add(rgba)  # type: ignore[arg-type]
        previous = line
    return width, height, colors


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
        "assets/icon.png",
        "Mavix.spec",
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
            require(REQUIRED_ICON_SIZES.issubset(sizes),
                    f"assets/icon.ico: sizes {sorted(sizes)} missing required {sorted(REQUIRED_ICON_SIZES)}")

    # Matching 256x256 Toxic Lime Voxel PNG (transparent background).
    png = ROOT / "assets" / "icon.png"
    if png.is_file():
        try:
            width, height, colors = _png_info(png)
            require((width, height) == (256, 256),
                    f"assets/icon.png must be 256x256, got {width}x{height}")
            require((124, 255, 0, 255) in colors,
                    "assets/icon.png missing toxic lime #7CFF00")
            require((42, 46, 53, 255) in colors,
                    "assets/icon.png missing titanium grey #2A2E35")
        except Exception as exc:
            errors.append(f"assets/icon.png: {exc}")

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
            '--add-data "assets\\icon.ico;assets"',
            '--add-data "assets\\icon.png;assets"',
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

    # Running app + taskbar identity must use the same icon.
    window = ROOT / "launcher" / "ui" / "main_window.py"
    if window.is_file():
        wtext = window.read_text(encoding="utf-8", errors="replace")
        for needle in ("setWindowIcon", "AppUserModelID", "mavix.minecraft.launcher",
                       'bundle_asset("assets/icon.ico")'):
            require(needle in wtext, f"main_window.py missing icon wiring: {needle}")

    # PyInstaller spec must embed and bundle the new icon (and not a stale spec).
    require(not (ROOT / "MiniLauncher.spec").exists(),
            "stale MiniLauncher.spec should be removed")
    spec = ROOT / "Mavix.spec"
    if spec.is_file():
        stext = spec.read_text(encoding="utf-8", errors="replace")
        for needle in ("('assets/icon.ico', 'assets')", "('assets/icon.png', 'assets')",
                       "icon=['assets/icon.ico']"):
            require(needle in stext, f"Mavix.spec missing icon wiring: {needle}")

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
