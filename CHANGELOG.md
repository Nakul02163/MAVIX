# Changelog

All notable changes to MiniLauncher are documented here.

## [Unreleased]

### Added
- Per-profile custom Java path and JVM arguments (Profile settings dialog)
- Mod search/filter in the mods manager
- Offline skin changer with automatic backup of the previous skin
- World backup dialog that creates ZIP copies without touching originals
- First-run welcome wizard and a dark/light theme toggle
- Offline resilience: backup official manifest host, cached manifest, local-version fallback and friendly DNS error messages
- New launcher UI: Bloodline Red / Obsidian / Frost Ice palette, tabbed layout, painted crest, console drawer

## [1.0.0] - 2026-11-22

### Added
- Offline singleplayer launcher with local UUID generation (no Microsoft login)
- Version list from Mojang manifest, SHA1-verified client jar, libraries, natives and assets
- Fabric support via the official meta API and generated profile JSON
- Forge support via the official signed installer jar (SHA1 verified before execution)
- Multiple profiles with per-profile version, loader, loader version and RAM
- Mods manager with safe `.jar` ↔ `.jar.disabled` toggling (never deletes files)
- Dark, responsive-themed PyQt6 UI with launch summary, colored console and status indicator
- GitHub Actions workflow to build `MiniLauncher.exe` for free
- GitHub Pages website with features, quick start, FAQ and privacy policy
- Privacy-first network allowlist: Mojang, Minecraft, Fabric and Forge hosts only

### Safety
- Existing `.minecraft` folder is reused; saves, mods and resource packs are never deleted
- No telemetry, analytics or third-party SDKs
- Unsigned builds show a Windows SmartScreen warning by design; source is public and auditable

### Notes
- Official multiplayer, Realms and cracked authentication are intentionally out of scope
- Java is detected from the system or from `.minecraft/runtime`
