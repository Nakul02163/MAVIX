"""MCVoice deep-link handshake: offline token verify, protocol, safe launch args."""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .paths import config_dir

PUBLIC_KEY_FILE = "mcvoice_public.pem"
SEEN_FILE = "mcvoice_seen_jtis.json"
AUDIENCE = "minilauncher"
ISSUER = "mcvoice"
SERVER_RE = re.compile(r"^([A-Za-z0-9._]+):(\d{1,5})$")


@dataclass
class LaunchInvite:
    room_id: str
    room_name: str
    server: str
    port: int
    mc_version: str
    loader: str
    loader_version: str
    modpack: str
    exp: int
    kid: str
    jti: str


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def public_key_path() -> Path:
    return config_dir() / PUBLIC_KEY_FILE


def save_public_key(pem: str, kid: str) -> None:
    path = public_key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(pem.strip() + "\n", encoding="utf-8")
    (config_dir() / "mcvoice_kid.txt").write_text(kid.strip(), encoding="utf-8")


def _load_public_key():
    pem = os.environ.get("MCVOICE_PUBLIC_KEY", "").replace("\\n", "\n").strip()
    if not pem and public_key_path().exists():
        pem = public_key_path().read_text(encoding="utf-8").strip()
    if not pem:
        raise ValueError("MCVOICE_PUBLIC_KEY_NOT_CONFIGURED")
    from cryptography.hazmat.primitives import serialization

    return serialization.load_pem_public_key(pem.encode("utf-8"))


def _expected_kid() -> str:
    env = os.environ.get("MCVOICE_KID", "").strip()
    if env:
        return env
    kid_file = config_dir() / "mcvoice_kid.txt"
    return kid_file.read_text(encoding="utf-8").strip() if kid_file.exists() else ""


def is_seen(jti: str) -> bool:
    path = config_dir() / SEEN_FILE
    if not path.exists():
        return False
    try:
        return jti in json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False


def mark_seen(jti: str) -> None:
    path = config_dir() / SEEN_FILE
    try:
        seen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except (OSError, ValueError):
        seen = []
    seen = [item for item in seen if item != jti][-199:]
    seen.append(jti)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(seen), encoding="utf-8")


def parse_deep_link(url: str) -> str:
    parts = urlsplit(url.strip())
    action = (parts.netloc or parts.path.lstrip("/")).lower()
    if parts.scheme.lower() != "mcvoice" or action not in ("play", "launch"):
        raise ValueError("BAD_DEEP_LINK")
    qs = parse_qs(parts.query)
    token = qs.get("t", [""])[0] or qs.get("payload", [""])[0]
    if not token:
        raise ValueError("MISSING_TOKEN")
    return token


def verify_token(token: str) -> LaunchInvite:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("BAD_TOKEN")
    header = json.loads(_b64decode(parts[0]))
    payload = json.loads(_b64decode(parts[1]))
    signature = _b64decode(parts[2])

    if header.get("alg") != "EdDSA":
        raise ValueError("BAD_ALG")
    if header.get("kid") and header["kid"] != _expected_kid():
        raise ValueError("BAD_KID")
    if payload.get("kid") != _expected_kid():
        raise ValueError("BAD_KID")
    if payload.get("aud") != AUDIENCE or payload.get("iss") != ISSUER:
        raise ValueError("BAD_AUDIENCE")
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise ValueError("EXPIRED_TOKEN")

    public = _load_public_key()
    from cryptography.exceptions import InvalidSignature

    try:
        public.verify(signature, f"{parts[0]}.{parts[1]}".encode("utf-8"))
    except (InvalidSignature, ValueError) as exc:
        raise ValueError("BAD_SIGNATURE") from exc

    jti = str(payload.get("jti", ""))
    if not jti:
        raise ValueError("MISSING_JTI")
    if is_seen(jti):
        raise ValueError("REPLAYED_JTI")

    server = str(payload.get("server", ""))
    match = SERVER_RE.match(server)
    if not match:
        raise ValueError("BAD_SERVER")
    host, raw_port = match.group(1), match.group(2)
    if any(char in host for char in (" ", ";", "-")):
        raise ValueError("BAD_SERVER")
    port = int(raw_port)
    if not 1 <= port <= 65535:
        raise ValueError("BAD_PORT")

    loader = str(payload.get("loader", "Vanilla"))
    if loader not in ("Vanilla", "Fabric", "Forge"):
        raise ValueError("BAD_LOADER")

    return LaunchInvite(
        room_id=str(payload.get("room_id", "")),
        room_name=str(payload.get("room_name", "MCVoice room"))[:80],
        server=host,
        port=port,
        mc_version=str(payload.get("mc_version", ""))[:32],
        loader=loader,
        loader_version=str(payload.get("loader_version", ""))[:32],
        modpack=str(payload.get("modpack", ""))[:512],
        exp=int(payload["exp"]),
        kid=str(payload.get("kid", "")),
        jti=jti,
    )


def launch_args(invite: LaunchInvite) -> list[str]:
    """Only fixed, validated arguments — never any arbitrary URL value."""
    try:
        version = tuple(int(part) for part in invite.mc_version.split(".")[:2])
    except ValueError:
        version = (0, 0)
    address = f"{invite.server}:{invite.port}"
    if version >= (1, 20):
        return ["--quickPlayMultiplayer", address]
    return ["--server", invite.server, "--port", str(invite.port)]


def register_protocol(
    exe_path: Path, enabled: bool = True, script_path: Path | None = None
) -> tuple[bool, str]:
    """Per-user HKCU protocol registration — no admin rights required."""
    if sys.platform != "win32":
        return False, "unsupported-platform"
    if not enabled:
        return unregister_protocol()
    try:
        import winreg

        key = winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, r"Software\Classes\mcvoice"
        )
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "URL:MCVoice Protocol")
        winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
        command = winreg.CreateKey(key, r"shell\open\command")
        cmd_str = (
            f'"{exe_path}" "{script_path}" "%1"'
            if script_path is not None
            else f'"{exe_path}" "%1"'
        )
        winreg.SetValueEx(command, "", 0, winreg.REG_SZ, cmd_str)
        winreg.CloseKey(command)
        winreg.CloseKey(key)
        return True, "registered"
    except Exception as error:  # noqa: BLE001 - surfaced in settings UI
        return False, str(error)


def unregister_protocol() -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "unsupported-platform"
    try:
        import winreg

        def delete_tree(root, path: str) -> None:
            try:
                key = winreg.OpenKey(root, path)
            except OSError:
                return
            index = 0
            while True:
                try:
                    child = winreg.EnumKey(key, index)
                except OSError:
                    break
                delete_tree(root, path + "\\" + child)
                index += 1
            winreg.CloseKey(key)
            winreg.DeleteKey(root, path)

        delete_tree(winreg.HKEY_CURRENT_USER, r"Software\Classes\mcvoice")
        return True, "unregistered"
    except Exception as error:  # noqa: BLE001
        return False, str(error)
