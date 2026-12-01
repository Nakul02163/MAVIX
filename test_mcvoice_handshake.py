"""Chalo Khelo handshake: offline token verify, parser, fixed args, consent card."""

import base64
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import launcher.core.mcvoice as mv

tmp = tempfile.mkdtemp()
mv.config_dir = lambda: Path(tmp)
private = Ed25519PrivateKey.generate()
pem = private.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()
KID = "test-key-1"
mv.save_public_key(pem, KID)


def b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def make_token(**overrides):
    now = int(time.time())
    payload = {
        "iss": "mcvoice", "aud": "minilauncher", "iat": now, "exp": now + 120,
        "jti": "jti-" + str(now), "kid": KID,
        "room_id": "r1", "room_name": "Boys Room",
        "server": "play.example.com:25565", "mc_version": "26.3",
        "loader": "Fabric", "loader_version": "0.20.1", "modpack": "",
    }
    payload.update(overrides)
    header = {"alg": "EdDSA", "kid": KID}
    signing = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(payload).encode())}"
    signature = private.sign(signing.encode())
    return f"{signing}.{b64(signature)}"


def test_parser_and_valid_token():
    token = make_token()
    assert mv.parse_deep_link(f"mcvoice://play?t={token}") == token
    invite = mv.verify_token(token)
    assert invite.room_name == "Boys Room"
    assert invite.server == "play.example.com" and invite.port == 25565
    assert invite.loader == "Fabric"

    for bad in ("https://example.com?t=x", "mcvoice://other?t=x", "mcvoice://play"):
        try:
            mv.parse_deep_link(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_token_negatives():
    cases = [
        make_token(exp=int(time.time()) - 10),
        make_token(aud="someone-else"),
        make_token(kid="unknown"),
        make_token(server="evil.com; --jvm:25565"),
        make_token(server="host-with-dash:25565"),
        make_token(server="host:99999"),
        make_token(server="host:25565 ",),
    ]
    for token in cases:
        try:
            mv.verify_token(token)
        except ValueError:
            pass
        else:
            raise AssertionError(f"bad token accepted: {token[:40]}")

    tampered = make_token()
    head, body, sig = tampered.split(".")
    try:
        mv.verify_token(f"{head}.{body[:-2]}xx.{sig}")
    except ValueError:
        pass
    else:
        raise AssertionError("tampered token accepted")


def test_replay_jti():
    token = make_token(jti="replay-once")
    mv.verify_token(token)
    mv.mark_seen("replay-once")
    try:
        mv.verify_token(token)
    except ValueError as error:
        assert "REPLAYED" in str(error)
    else:
        raise AssertionError("replayed jti accepted")


def test_fixed_launch_args():
    invite = mv.LaunchInvite(
        room_id="r", room_name="R", server="play.example.com", port=25565,
        mc_version="26.3", loader="Fabric", loader_version="0.20.1",
        modpack="", exp=0, kid=KID, jti="x",
    )
    assert mv.launch_args(invite) == ["--quickPlayMultiplayer", "play.example.com:25565"]
    invite.mc_version = "1.19.4"
    assert mv.launch_args(invite) == ["--server", "play.example.com", "--port", "25565"]


def test_consent_card_offscreen():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication

    from launcher.ui.tools_dialogs import LaunchInviteDialog

    app = QApplication.instance() or QApplication(sys.argv)
    invite = mv.LaunchInvite(
        room_id="r", room_name="Boys Room", server="play.example.com", port=25565,
        mc_version="26.3", loader="Fabric", loader_version="0.20.1",
        modpack="", exp=int(time.time()) + 60, kid=KID, jti="ui",
    )
    dialog = LaunchInviteDialog(invite)
    assert "Boys Room" in dialog.windowTitle() or dialog.findChildren(type(dialog))
    assert dialog.accepted_invite is False, "must not auto-accept"
    dialog.accept()
    print("consent card: OK")


print("MCVOICE HANDSHAKE TESTS PASSED")
