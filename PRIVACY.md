# Privacy

MiniLauncher ko banaaya hi is liye gaya tha ki user ka data safe rahe.

## Launcher kya karta hai

- Mojang ke official servers se version list, game jar, libraries aur assets download karta hai.
- Files `%APPDATA%\.minecraft` me save karta hai.
- Apni settings `%APPDATA%\MiniLauncher\config.json` me save karta hai (username, RAM, version, game folder).
- Game ko locally `java` se start karta hai.

## Launcher kya NAHI karta hai

- Koi telemetry, analytics ya usage tracking nahi.
- Koi advertisement ya third-party SDK nahi.
- User ke documents, browser data, passwords ya kisi bhi doosre folder ko read nahi karta.
- Koi data allowlist se bahar kisi server par nahi bheja jata — ye code me enforce hai:
  `launcher/core/net.py` ka host adapter har request ka host check karta hai.

## Network allowlist

Sirf ye domains allow hain:

- `*.mojang.com` aur `*.minecraft.net` — vanilla game files
- `*.fabricmc.net` — Fabric loader metadata aur libraries (sirf tab jab aap Fabric chuno)
- `*.minecraftforge.net` — Forge installer aur libraries (sirf tab jab aap Forge chuno)

Jab aap Forge chunte hain to launcher official signed installer jar bhi chalata hai
(`forge-*-installer.jar`), jo upar wale official hosts se hi apni libraries download karta hai
aur modded client jar banata hai. Ye installer SHA1 verification ke baad chalaya jata hai.

Baaki sab requests block ho jati hain (test: `example.com` par request reject hoti hai).

## Offline mode

Login offline hota hai: username se locally UUID banaya jata hai. Koi Microsoft account,
token ya personal information Mojang ko bheji nahi jati. Isliye official multiplayer/Realms
available nahi hote — ye expected hai.
