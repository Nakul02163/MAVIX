"""Unit tests for Microsoft OAuth Device Code Flow, allowlist, DPAPI token store, and MSA launch."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtWidgets import QApplication

from launcher.core.launch import build_command
from launcher.core.ms_auth import (
    MicrosoftAccount,
    clear_refresh_token,
    complete_minecraft_auth,
    load_refresh_token,
    poll_device_token,
    refresh_ms_token,
    save_refresh_token,
    start_device_code,
)
from launcher.core.net import url_allowed
from launcher.ui.account_modal import AccountModal
from launcher.ui.main_window import MainWindow


def _resp(status: int, payload: dict):
    r = MagicMock()
    r.status_code = status
    r.ok = 200 <= status < 300
    r.json.return_value = payload
    r.raise_for_status = MagicMock()
    return r


def test_allowlist():
    for url in (
        "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode",
        "https://user.auth.xboxlive.com/user/authenticate",
        "https://xsts.auth.xboxlive.com/xsts/authorize",
        "https://api.minecraftservices.com/minecraft/profile",
        "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
        "https://meta.fabricmc.net/v2/versions/loader",
        "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json",
    ):
        assert url_allowed(url), f"Expected allowed: {url}"

    for bad in (
        "http://login.microsoftonline.com/consumers/oauth2/v2.0/token",
        "https://evil.example.com/steal",
        "https://127.0.0.1/test",
    ):
        assert not url_allowed(bad), f"Expected blocked: {bad}"
    print("allowlist security: OK")


def test_mocked_ms_auth_chain():
    sess = MagicMock()
    sess.post.side_effect = [
        _resp(200, {"device_code": "dc-1", "user_code": "ABCD-1234", "verification_uri": "https://www.microsoft.com/link", "expires_in": 900, "interval": 5}),
        _resp(400, {"error": "authorization_pending"}),
        _resp(200, {"access_token": "ms-tok", "refresh_token": "ms-ref"}),
        _resp(200, {"Token": "xbl-tok", "DisplayClaims": {"xui": [{"uhs": "uhs-1"}]}}),
        _resp(200, {"Token": "xsts-tok"}),
        _resp(200, {"access_token": "mc-jwt-token", "expires_in": 86400}),
        _resp(200, {"access_token": "ms-tok-2", "refresh_token": "ms-ref-2"}),
    ]
    sess.get.return_value = _resp(
        200,
        {
            "id": "11112222333344445555666677778888",
            "name": "NakulOfficial",
            "skins": [{"state": "ACTIVE", "url": ""}],
        },
    )

    flow = start_device_code("test-cid", session=sess)
    assert flow["user_code"] == "ABCD-1234"
    assert poll_device_token("dc-1", "test-cid", session=sess) is None
    tok = poll_device_token("dc-1", "test-cid", session=sess)
    assert tok["access_token"] == "ms-tok"

    acc = complete_minecraft_auth(tok["access_token"], refresh_token=tok["refresh_token"], session=sess)
    assert acc.ign == "NakulOfficial"
    assert acc.uuid == "11112222333344445555666677778888"
    assert acc.access_token == "mc-jwt-token"

    ref = refresh_ms_token("ms-ref", "test-cid", session=sess)
    assert ref["access_token"] == "ms-tok-2"
    print("mocked Microsoft -> XBL -> XSTS -> MC chain: OK")


def test_token_storage_and_launch_args():
    save_refresh_token("super-secret-refresh-token")
    assert load_refresh_token() == "super-secret-refresh-token"
    clear_refresh_token()
    assert load_refresh_token() == ""

    vdata = {
        "mainClass": "net.minecraft.client.main.Main",
        "libraries": [],
        "minecraftArguments": "--username ${auth_player_name} --uuid ${auth_uuid} --accessToken ${auth_access_token} --userType ${user_type}",
    }
    cmd, _ = build_command(
        vdata,
        "1.21.4",
        Path("C:/mc-test"),
        "NakulOfficial",
        4,
        auth_uuid="11112222333344445555666677778888",
        access_token="mc-jwt-token",
        user_type="msa",
    )
    joined = " ".join(cmd)
    assert "--uuid 11112222333344445555666677778888" in joined
    assert "--accessToken mc-jwt-token" in joined
    assert "--userType msa" in joined
    print("token storage & MSA launch args: OK")


def test_ui_account_modal():
    app = QApplication(sys.argv)
    win = MainWindow()
    acc = MicrosoftAccount(ign="NakulOfficial", uuid="11112222333344445555666677778888", access_token="mc-jwt")
    win._apply_ms_account(acc)
    assert win.offline_badge.text() == "● ONLINE"
    assert win.player_badge.text() == "NakulOfficial"
    modal = AccountModal(win, ms_account=acc)
    assert modal.windowTitle().startswith("Account Switcher")
    win._apply_ms_account(None, offline_name="Player")
    assert win.offline_badge.text() == "● OFFLINE"
    win._stop_workers()
    app.quit()
    print("UI account modal & ONLINE badge: OK")


if __name__ == "__main__":
    test_allowlist()
    test_mocked_ms_auth_chain()
    test_token_storage_and_launch_args()
    test_ui_account_modal()
    print("MICROSOFT AUTH TESTS PASSED")
