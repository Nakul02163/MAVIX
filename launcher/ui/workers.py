"""Background threads so the UI never freezes during network/game work."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from ..core.install import install_version
from ..core.launch import build_command, ensure_installed, game_data
from ..core.modloaders import (
    fabric_profile,
    install_official_loader,
    loader_versions,
)
from ..core.versions import fetch_manifest, release_ids, save_version_data


class ManifestWorker(QThread):
    result = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self) -> None:
        try:
            self.result.emit(release_ids(fetch_manifest()))
        except Exception as error:  # noqa: BLE001 - surfaced in the UI
            self.error.emit(str(error))


class LoaderWorker(QThread):
    result = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, loader: str, minecraft_version: str, parent=None):
        super().__init__(parent)
        self.loader = loader
        self.minecraft_version = minecraft_version

    def run(self) -> None:
        try:
            self.result.emit(loader_versions(self.loader, self.minecraft_version))
        except Exception as error:  # noqa: BLE001 - surfaced in the UI
            self.error.emit(str(error))


class InstallWorker(QThread):
    progress = pyqtSignal(int, str)
    log = pyqtSignal(str)
    done = pyqtSignal(bool, str)

    def __init__(
        self,
        version_id: str,
        mc_dir: Path,
        loader: str = "Vanilla",
        minecraft_version: str = "",
        loader_version: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.version_id = version_id
        self.mc_dir = mc_dir
        self.loader = loader
        self.minecraft_version = minecraft_version
        self.loader_version = loader_version

    def run(self) -> None:
        try:
            if self.loader in ("Fabric", "Forge") and not self.loader_version:
                raise ValueError(
                    f"Please select a valid {self.loader} loader version before installing."
                )

            if self.loader == "Fabric":
                self.log.emit(
                    f"Fetching Fabric profile for {self.minecraft_version} ..."
                )
                profile = fabric_profile(self.minecraft_version, self.loader_version)
                save_version_data(self.version_id, profile, self.mc_dir)
                install_version(
                    self.version_id,
                    self.mc_dir,
                    on_progress=self.progress.emit,
                    on_log=self.log.emit,
                )
            elif self.loader == "Forge":
                self.log.emit(f"Installing base Minecraft {self.minecraft_version} ...")
                install_version(
                    self.minecraft_version,
                    self.mc_dir,
                    on_progress=self.progress.emit,
                    on_log=self.log.emit,
                )
                install_official_loader(
                    self.loader,
                    self.minecraft_version,
                    self.loader_version,
                    self.mc_dir,
                    on_log=self.log.emit,
                )
            else:
                install_version(
                    self.version_id,
                    self.mc_dir,
                    on_progress=self.progress.emit,
                    on_log=self.log.emit,
                )
            self.log.emit("Install complete.")
            self.done.emit(True, "Installed")
        except Exception as error:  # noqa: BLE001 - surfaced in the UI
            self.log.emit(f"Installation failed: {error}")
            self.done.emit(False, str(error))


class LaunchWorker(QThread):
    log = pyqtSignal(str)
    finished = pyqtSignal(int)

    def __init__(
        self,
        version_id: str,
        username: str,
        ram_gb: int,
        mc_dir: Path,
        java_path: str = "",
        jvm_args: str = "",
        extra_game_args: list[str] | None = None,
        auth_uuid: str = "",
        access_token: str = "",
        user_type: str = "mojang",
        parent=None,
    ):
        super().__init__(parent)
        self.version_id = version_id
        self.username = username
        self.ram_gb = ram_gb
        self.mc_dir = mc_dir
        self.java_path = java_path
        self.jvm_args = jvm_args
        self.extra_game_args = extra_game_args or []
        self.auth_uuid = auth_uuid
        self.access_token = access_token
        self.user_type = user_type
        self.process: subprocess.Popen | None = None

    def run(self) -> None:
        try:
            ensure_installed(self.version_id, self.mc_dir)
            data = game_data(self.version_id, self.mc_dir)
            command, cwd = build_command(
                data,
                self.version_id,
                self.mc_dir,
                self.username,
                self.ram_gb,
                java_path=self.java_path,
                jvm_args=self.jvm_args,
                extra_game_args=self.extra_game_args,
                auth_uuid=self.auth_uuid,
                access_token=self.access_token,
                user_type=self.user_type,
            )
            self.log.emit("Launch command:")
            self.log.emit("  " + " ".join(command))

            creation_flags = 0
            if sys.platform.startswith("win"):
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            self.process = subprocess.Popen(
                command,
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creation_flags,
            )
            assert self.process.stdout is not None
            for line in self.process.stdout:
                self.log.emit(line.rstrip())

            code = self.process.wait()
            self.finished.emit(code)
        except Exception as error:  # noqa: BLE001 - surfaced in the UI
            self.log.emit(f"Could not start the game: {error}")
            self.finished.emit(-1)

    def stop(self) -> None:
        process = self.process
        if process is not None and process.poll() is None:
            process.terminate()


class MsDeviceCodeWorker(QThread):
    """Run Microsoft OAuth 2.0 Device Code flow -> XBL -> XSTS -> Minecraft profile."""

    code_ready = pyqtSignal(str, str)
    authenticated = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        import time

        from ..core.ms_auth import (
            complete_minecraft_auth,
            poll_device_token,
            save_refresh_token,
            start_device_code,
        )

        try:
            flow = start_device_code()
            self.code_ready.emit(flow["user_code"], flow["verification_uri"])
            deadline = time.time() + flow["expires_in"]
            interval = max(2, flow["interval"])
            token_data = None
            while not self._cancelled and time.time() < deadline:
                time.sleep(interval)
                if self._cancelled:
                    return
                token_data = poll_device_token(flow["device_code"])
                if token_data is not None:
                    break
            if self._cancelled:
                return
            if token_data is None:
                raise RuntimeError("Microsoft login timed out.")
            refresh = str(token_data.get("refresh_token") or "")
            account = complete_minecraft_auth(token_data["access_token"], refresh_token=refresh)
            if refresh:
                save_refresh_token(refresh)
            self.authenticated.emit(account)
        except Exception as error:  # noqa: BLE001
            self.failed.emit(str(error))


class MsRefreshWorker(QThread):
    """Silently refresh stored Microsoft refresh token on launcher startup."""

    authenticated = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, refresh_token: str, parent=None) -> None:
        super().__init__(parent)
        self.refresh_token = refresh_token

    def run(self) -> None:
        from ..core.ms_auth import (
            complete_minecraft_auth,
            refresh_ms_token,
            save_refresh_token,
        )

        try:
            token_data = refresh_ms_token(self.refresh_token)
            new_refresh = str(token_data.get("refresh_token") or self.refresh_token)
            account = complete_minecraft_auth(token_data["access_token"], refresh_token=new_refresh)
            if new_refresh:
                save_refresh_token(new_refresh)
            self.authenticated.emit(account)
        except Exception as error:  # noqa: BLE001
            self.failed.emit(str(error))
