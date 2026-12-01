"""Quick offline checks for the launcher core (no game download needed)."""

from pathlib import Path

from launcher.core.game import build_classpath, path_from_name, rules_allow
from launcher.core.launch import build_command, offline_uuid
from launcher.core.paths import game_dir

FAKE_VERSION = {
    "id": "1.21.1",
    "assets": "17",
    "mainClass": "net.minecraft.client.main.Main",
    "arguments": {
        "jvm": [
            "-Djava.library.path=${natives_directory}",
            "-cp",
            "${classpath}",
        ],
        "game": [
            "--username",
            "${auth_player_name}",
            "--version",
            "${version_name}",
            "--gameDir",
            "${game_directory}",
            "--assetsDir",
            "${assets_root}",
            "--assetIndex",
            "${assets_index_name}",
            "--uuid",
            "${auth_uuid}",
            "--accessToken",
            "${auth_access_token}",
            "--userType",
            "${user_type}",
        ],
    },
    "libraries": [
        {
            "name": "org.lwjgl:lwjgl:3.3.3",
            "downloads": {
                "artifact": {
                    "path": "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3.jar",
                    "url": "https://example.invalid/lwjgl.jar",
                }
            },
            "rules": [{"action": "allow", "os": {"name": "windows"}}],
        },
        {
            "name": "com.example:osxonly:1.0",
            "downloads": {
                "artifact": {
                    "path": "com/example/osxonly/1.0/osxonly-1.0.jar",
                    "url": "https://example.invalid/osxonly.jar",
                }
            },
            "rules": [{"action": "allow", "os": {"name": "osx"}}],
        },
    ],
}


def main() -> None:
    assert path_from_name("org.lwjgl:lwjgl:3.3.3") == (
        "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3.jar"
    )
    assert rules_allow(None) is True
    assert rules_allow([{"action": "allow", "os": {"name": "windows"}}]) is True
    assert rules_allow([{"action": "disallow", "os": {"name": "windows"}}]) is False

    mc_dir = Path("C:/minecraft-test")
    classpath = build_classpath(FAKE_VERSION, mc_dir, "1.21.1")
    assert "lwjgl-3.3.3.jar" in classpath
    assert "osxonly-1.0.jar" not in classpath
    assert "1.21.1.jar" in classpath

    uid = offline_uuid("Player")
    assert uid.count("-") == 4 and uid[14] == "3" and uid[19] in "89ab", uid

    command, cwd = build_command(
        FAKE_VERSION, "1.21.1", mc_dir, "Player", 4, "release"
    )
    joined = " ".join(command)
    assert "${" not in joined, joined
    assert "-Xmx4G" in command
    assert cwd == str(mc_dir)

    print("game directory:", game_dir())
    print("offline uuid:", uid)
    print("command:", joined)
    print("SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
