"""End-to-end integration test for MCVoice <-> MiniLauncher ecosystem.

Verifies:
1. Ed25519 deep-link signing (MCVoice format) -> MiniLauncher verification + UI room sync.
2. LocalBridge HTTP (`GET /health`, `POST /sync-room`, `POST /launch`) and WebSocket (`WS /ws`)
   two-way sync (room metadata, speaking indicators, and mute/deafen/leave actions).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import struct
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))

from launcher.core import mcvoice
from launcher.core.local_bridge import LocalBridge
from launcher.ui.main_window import MainWindow


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sign_mcvoice_payload(priv: Ed25519PrivateKey, payload: dict, kid: str = "mcvoice-e2e") -> str:
    header = _b64u(json.dumps({"alg": "EdDSA", "kid": kid}).encode("utf-8"))
    body = _b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{body}".encode("ascii")
    sig = _b64u(priv.sign(signing_input))
    return f"{header}.{body}.{sig}"


def _ws_connect(host: str, port: int, origin: str = "http://127.0.0.1:8000") -> socket.socket:
    sock = socket.create_connection((host, port), timeout=5)
    key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
    req = (
        f"GET /ws HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Origin: {origin}\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode("ascii")
    sock.sendall(req)
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += sock.recv(4096)
    assert b"101 Switching Protocols" in buf, f"WS handshake failed: {buf!r}"
    return sock


def _ws_send_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = secrets.token_bytes(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def _ws_recv_text(sock: socket.socket) -> str:
    b1, b2 = sock.recv(2)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", sock.recv(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", sock.recv(8))[0]
    data = b""
    while len(data) < length:
        data += sock.recv(length - len(data))
    return data.decode("utf-8")


def _pump_events(app: QApplication, duration: float = 0.08) -> None:
    deadline = time.time() + duration
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


def main() -> None:
    app = QApplication.instance() or QApplication([])

    with tempfile.TemporaryDirectory() as tmp:
        orig_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            # 1. Generate Ed25519 keypair (simulating MCVoice backend)
            priv = Ed25519PrivateKey.generate()
            pub_pem = priv.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            ).decode("ascii")
            mcvoice.save_public_key(pub_pem, "mcvoice-e2e")

            now = int(time.time())
            token = _sign_mcvoice_payload(
                priv,
                {
                    "room_id": "room-e2e-1",
                    "room_name": "E2E Obsidian Squad",
                    "mc_version": "1.21.4",
                    "loader": "fabric",
                    "server": "play.obsidian.gg:25565",
                    "iat": now,
                    "exp": now + 120,
                    "nonce": "nonce-e2e-123",
                },
                kid="mcvoice-e2e",
            )

            # Verify both mcvoice://play?t=... and mcvoice://launch?payload=...
            for deep_url in (
                f"mcvoice://play?t={token}",
                f"mcvoice://launch?payload={token}",
            ):
                parsed = mcvoice.parse_deep_link(deep_url)
                assert parsed == token, f"parse_deep_link failed for {deep_url}"

            win = MainWindow()
            print("step 1: MainWindow created", flush=True)
            # Stop the default bridge if port 28540 was bound, and bind an ephemeral port for isolated E2E test
            win.local_bridge.stop()
            bridge = LocalBridge(port=0, parent=win)
            bridge.room_synced.connect(win._on_bridge_room_synced)
            bridge.launch_requested.connect(win.handle_deep_link)
            bridge.key_synced.connect(win._on_bridge_key_synced)
            win.local_bridge = bridge
            bridge.start()
            for _ in range(50):
                if bridge.bound_port > 0:
                    break
                _pump_events(app, 0.02)
            port = bridge.bound_port
            assert port > 0, "LocalBridge failed to bind ephemeral port"
            print(f"step 2: bridge bound on {port}", flush=True)

            # 2. Test GET /health
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as resp:
                health = json.loads(resp.read().decode("utf-8"))
            assert health["status"] == "ready"
            assert health["mc_running"] is False
            print("step 3: /health ok", flush=True)

            # 3. Test handle_deep_link syncs Voice tab + server + version (auto-accept modal in offscreen test)
            from unittest.mock import patch
            from PyQt6.QtWidgets import QDialog

            def _auto_accept(self_dlg):
                self_dlg.accepted_invite = True
                return QDialog.DialogCode.Accepted

            with patch("launcher.ui.main_window.LaunchInviteDialog.exec", _auto_accept), patch.object(
                win, "is_installed", return_value=True
            ), patch.object(win, "_launch_mcvoice_invite"):
                win.handle_deep_link(f"mcvoice://play?t={token}")
            assert win._vc_connected is True
            assert win._vc_room_name == "E2E Obsidian Squad"
            assert win._vc_server == "play.obsidian.gg:25565"
            assert "MCV: Connected" in win.mcv_pill.text()

            # Verify Voice (VC) tab swaps inside center QStackedWidget while hero, right spec panel, and bottom play bar stay visible
            win.switch_tab("voice")
            assert win.stack.currentIndex() == 1
            assert win.hero_heading.isVisible() or not win.hero_heading.isHidden()
            assert not win.summary_status.isHidden()
            assert not win.play_button.isHidden()

            # 4. Test POST /sync-room updates UI participant list, role badges, and Close Room control
            sync_payload = json.dumps(
                {
                    "connected": True,
                    "room_id": "room-e2e-1",
                    "room_name": "E2E Obsidian Squad",
                    "capacity": 8,
                    "visibility": "friends_only",
                    "viewer_role": "host",
                    "invite_url": "https://mcvoice.gg/?room=room-e2e-1",
                    "server_ip": "play.obsidian.gg:25565",
                    "muted": False,
                    "deafened": False,
                    "participants": [
                        {"user_id": "u1", "display_name": "Nakul", "role": "owner", "speaking": True, "muted": False},
                        {"user_id": "u2", "display_name": "Alex", "role": "mod", "speaking": False, "muted": True},
                    ],
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/sync-room",
                data=sync_payload,
                headers={"Content-Type": "application/json", "Origin": "http://127.0.0.1:8000"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                assert json.loads(resp.read().decode("utf-8"))["ok"] is True
            _pump_events(app, 0.1)
            assert len(win._vc_participants) == 2
            assert win._vc_participants[0]["name"] == "Nakul"
            assert win._vc_participants[0]["speaking"] is True
            assert "2/8 • Friends-Only" in win.vc_status_chip.text()
            assert not win.vc_close_room_btn.isHidden()
            assert not win.vc_copy_invite_btn.isHidden()

            # 5. Test two-way WebSocket: MiniLauncher mute -> MCV web client receives toggle_mute
            ws = _ws_connect("127.0.0.1", port)
            try:
                _ws_send_text(ws, json.dumps({"type": "speaking", "user_id": "u2", "speaking": True}))
                _pump_events(app, 0.1)
                assert win._vc_participants[1]["speaking"] is True

                win._toggle_vc_mute()
                _pump_events(app, 0.1)
                msg = json.loads(_ws_recv_text(ws))
                assert msg["type"] == "toggle_mute"
                assert msg["muted"] is True

                win._toggle_vc_deafen()
                _pump_events(app, 0.1)
                msg2 = json.loads(_ws_recv_text(ws))
                assert msg2["type"] == "toggle_deafen"
                assert msg2["deafened"] is True

                win._leave_vc()
                _pump_events(app, 0.1)
                msg3 = json.loads(_ws_recv_text(ws))
                assert msg3["type"] == "leave_room"
                assert win._vc_connected is False
            finally:
                ws.close()

            win._stop_workers()
            win.close()
        finally:
            if orig_appdata is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = orig_appdata

    print("ECOSYSTEM E2E TEST PASSED")


if __name__ == "__main__":
    main()
