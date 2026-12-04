# Mavix

[![Build Windows exe](https://github.com/Nakul02163/MAVIX/actions/workflows/build.yml/badge.svg)](https://github.com/Nakul02163/MAVIX/actions/workflows/build.yml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-0078d6.svg)](https://github.com/Nakul02163/MAVIX/releases/latest)

Chhota, khud ka Minecraft launcher — Python + PyQt6. Offline singleplayer ke saath Fabric aur Forge dono mod loaders support karta hai. Website source `website/` folder me hai (is repo par GitHub Pages enabled nahi hai).

> **Note:** Ye offline/singleplayer launcher hai. Cracked multiplayer ya account features nahi deta.

## Features

| Feature | Details |
| --- | --- |
| 🎮 Offline play | Microsoft login nahi — username se local UUID, direct singleplayer |
| 🧩 Fabric + Forge | Official metadata/installer, version dropdown se selection |
| 👤 Profiles | Alag-alag version, loader, loader version aur RAM save karo, ek click me switch |
| 📦 Mods manager | Checkbox se `.jar` ↔ `.jar.disabled`, **koi delete nahi** + search/filter |
| 🖼️ Skins & backups | Offline skin PNG apply (purana skin backup), worlds ka ZIP backup — koi delete nahi |
| ⚙️ Advanced profiles | Har profile ke liye custom Java path aur JVM arguments |
| 🎨 Themes & onboarding | **Bloodline Red / Obsidian / Frost Ice** theme + light variant, first-run wizard |
| 🛡️ Privacy first | Strict host allowlist, zero telemetry, zero analytics |
| 📶 Offline resilient | Backup Mojang host, cached version list, local versions + friendly DNS errors |
| 📁 Safe by design | Existing `.minecraft` reuse — saves/mods/resources kabhi nahi hataaye jaate |
| 🖥️ Dark UI | Colored logs, progress bar, RAM slider, Stop button, open-folder shortcuts |
| 🔄 Auto builds | GitHub Actions free me signed-seena exe build karta hai (unsigned, see below) |

## Quick start

**Option A — exe (easy):**

1. [Latest Release](https://github.com/Nakul02163/MAVIX/releases/latest) se `Mavix.exe` download karo.
2. Run karo → version list load hone do → **Install / Update** → **Play**.

**Option B — source (no warning):**

```bat
git clone https://github.com/Nakul02163/MAVIX.git
cd minecraft-launcher
pip install -r requirements.txt
python -m launcher
```

Ya sirf `run.bat` chalao. Pehli baar version list load hone do, phir upar wale steps.

## Screenshots / demo

![Mavix main window](docs/screenshots/launcher.png)

- Profiles + loader selection, RAM, game folder aur **Launch Summary** card
- Dark console with colored logs, progress aur Clear button
- Mods manager alag dialog me (checkbox se safe enable/disable + search)
- Tab layout: Play / Mods / Skins / Backups / Settings, animated crest, slide-up console drawer
- Skin changer, world backups, custom Java/JVM args, aur [light variant](docs/screenshots/launcher-light.png) bhi hai

Website preview: **[ghuduguu.github.io/minecraft-launcher](https://ghuduguu.github.io/minecraft-launcher/)**

## Privacy / safety

- Launcher sirf official hosts se baat karta hai: `mojang.com`, `minecraft.net`, `fabricmc.net`, `minecraftforge.net`.
  `launcher/core/net.py` ka allowlist adapter har request ka host check karta hai, baaki sab block.
- Koi telemetry, analytics ya user-data upload nahi.
- Mods sirf rename hote hain (enable/disable). Koi bhi game file delete nahi hoti.
- Details: [PRIVACY.md](PRIVACY.md) aur [website privacy page](https://ghuduguu.github.io/minecraft-launcher/privacy.html).

## Publish for free (no certificate needed)

1. Is folder ko public GitHub repo par push karo.
2. Source se chalane par Python script hai — SmartScreen warning nahi aati.
3. `.exe` ke liye `build_exe.bat` chalao, ya `v1.0` jaisa tag push karo → GitHub Actions automatically
   release me `Mavix.exe` attach karega.
4. Website `website/` folder static source hai; is repo par Pages enabled nahi hai, isliye koi Pages workflow nahi hai.
5. Unsigned exe par pehli baar *More info → Run anyway* aayega — ye normal hai. Source open aur
   har build GitHub Actions se banayi jaati hai, to users verify kar sakte hain. Certificate tab lena
   jab budget ho.

## Local verification (before push)

Source ya UI badalne ke baad ye chalao — yahi checks CI bhi chalaati hai:

```powershell
powershell -ExecutionPolicy Bypass -File verify.ps1
```

Ye `tools/verify_release.py` (icon, version file, build script, workflows, imports,
assets, branding sync) aur saare tests chalaata hai. Pre-push guardrail install karne ke liye:

```powershell
powershell -ExecutionPolicy Bypass -File install_hooks.ps1
```

Iske baad har `git push` se pehle verification automatically chalti hai; fail hone par push ruk jata hai.

## Limits

- Sirf **offline/singleplayer** — Realms/multiplayer available nahi (offline token `0` ki wajah se Realms error expected hai).
- Java system me hona chahiye; launcher `.minecraft\runtime` se bhi Java dhoondta hai.
- Mojang ToS ke hisaab se offline use unofficially hai — personal use rakhein.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for full release notes.

## Tests

```bat
python -m compileall -q launcher   :: syntax check
python smoke_test.py               :: offline logic checks
python validate_live.py            :: Mojang se real metadata check (internet chahiye)
python test_fabric.py              :: Fabric profile + command check (internet chahiye)
python test_modloaders.py          :: Fabric + Forge metadata/command check
python test_profiles_mods.py       :: profile storage + safe mod toggle
python test_ui_offscreen.py        :: full UI instantiate + all dialogs (no window)
python test_new_features.py        :: Java/JVM args, skins, backups, allowlist
python check_site.py               :: website links + assets check (offline)
```

## Structure

```
launcher/
  core/
    paths.py       - config/profiles/mods folder resolution
    net.py         - allowlist HTTP + verified downloads
    game.py        - version JSON rules, libraries, classpath
    modloaders.py  - Fabric + Forge metadata/install
    versions.py    - manifest + version JSON cache + inheritance merge
    install.py     - download/extract pipeline
    launch.py      - Java command construction
    profiles.py    - saved profiles storage
    mods.py        - safe mod enable/disable (rename only)
  ui/
    workers.py      - QThread workers
    main_window.py  - PyQt6 UI
    mods_dialog.py  - mods manager dialog
    theme.py        - dark stylesheet
website/            - static website source (no Pages deploy)
.github/workflows/  - build.yml + build-windows.yml
```
## Code Signing
Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).
