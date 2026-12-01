"""Bloodline Obsidian Account Switcher Modal (Microsoft Official vs Offline Mode)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.ms_auth import MicrosoftAccount, clear_refresh_token
from .workers import MsDeviceCodeWorker


class AccountModal(QDialog):
    """Modal to switch between Official Microsoft Account and Offline Mode."""

    def __init__(
        self,
        parent=None,
        ms_account: MicrosoftAccount | None = None,
        offline_username: str = "Player",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Account Switcher — MiniLauncher")
        self.setMinimumWidth(440)
        self.ms_account = ms_account
        self.offline_username = offline_username
        self.selected_mode: str | None = None
        self.worker: MsDeviceCodeWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        tabs = QTabWidget()
        tabs.addTab(self._build_ms_tab(), "Microsoft Official")
        tabs.addTab(self._build_offline_tab(), "Offline Mode")
        if ms_account is None:
            tabs.setCurrentIndex(0)
        layout.addWidget(tabs)

    def _build_ms_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        if self.ms_account is not None:
            card = QFrame()
            card.setObjectName("panelCard")
            cl = QVBoxLayout(card)
            badge = QLabel("● ONLINE (MICROSOFT)")
            badge.setStyleSheet("color: #38BDF8; font-weight: 800; font-size: 11px;")
            ign = QLabel(f"IGN: <b>{self.ms_account.ign}</b>")
            uuid_lbl = QLabel(f"UUID: <code>{self.ms_account.uuid}</code>")
            uuid_lbl.setObjectName("hintText")
            sign_out = QPushButton("Sign Out (Switch to Offline)")
            sign_out.clicked.connect(self._sign_out)
            cl.addWidget(badge)
            cl.addWidget(ign)
            cl.addWidget(uuid_lbl)
            cl.addWidget(sign_out)
            layout.addWidget(card)
            layout.addStretch(1)
            return tab

        info = QLabel(
            "Sign in securely with your official Microsoft / Xbox Live account "
            "using OAuth 2.0 Device Code flow."
        )
        info.setWordWrap(True)
        info.setObjectName("hintText")
        layout.addWidget(info)

        self.ms_start_btn = QPushButton("Sign in with Microsoft")
        self.ms_start_btn.setObjectName("playButton")
        self.ms_start_btn.clicked.connect(self._start_device_flow)
        layout.addWidget(self.ms_start_btn)

        self.code_card = QFrame()
        self.code_card.setObjectName("panelCard")
        self.code_card.setVisible(False)
        cl = QVBoxLayout(self.code_card)
        cl.setSpacing(8)
        self.code_label = QLabel("--------")
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_label.setStyleSheet(
            "color: #38BDF8; font-family: Consolas, monospace; font-size: 24px; font-weight: 800; letter-spacing: 4px;"
        )
        self.copy_open_btn = QPushButton("Copy Code & Open Browser (microsoft.com/link)")
        self.copy_open_btn.clicked.connect(self._copy_and_open)
        self.poll_bar = QProgressBar()
        self.poll_bar.setRange(0, 0)
        self.poll_status = QLabel("Waiting for browser confirmation…")
        self.poll_status.setObjectName("hintText")
        cl.addWidget(self.code_label)
        cl.addWidget(self.copy_open_btn)
        cl.addWidget(self.poll_bar)
        cl.addWidget(self.poll_status)
        layout.addWidget(self.code_card)

        self.ms_error = QLabel("")
        self.ms_error.setStyleSheet("color: #FB7185; font-size: 12px;")
        self.ms_error.setWordWrap(True)
        layout.addWidget(self.ms_error)
        layout.addStretch(1)
        return tab

    def _build_offline_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)
        note = QLabel("Play offline singleplayer or LAN using a local player name (no Microsoft account).")
        note.setWordWrap(True)
        note.setObjectName("hintText")
        self.offline_edit = QLineEdit(self.offline_username)
        self.offline_edit.setPlaceholderText("Offline player username")
        apply_btn = QPushButton("Use Offline Mode")
        apply_btn.clicked.connect(self._use_offline)
        layout.addWidget(note)
        layout.addWidget(self.offline_edit)
        layout.addWidget(apply_btn)
        layout.addStretch(1)
        return tab

    def _start_device_flow(self) -> None:
        self.ms_error.setText("")
        self.ms_start_btn.setEnabled(False)
        self._verification_uri = "https://www.microsoft.com/link"
        self._user_code = ""
        self.worker = MsDeviceCodeWorker(self)
        self.worker.code_ready.connect(self._on_code_ready)
        self.worker.authenticated.connect(self._on_authenticated)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_code_ready(self, user_code: str, uri: str) -> None:
        self._user_code = user_code
        self._verification_uri = uri or "https://www.microsoft.com/link"
        self.code_label.setText(user_code)
        self.code_card.setVisible(True)

    def _copy_and_open(self) -> None:
        if getattr(self, "_user_code", ""):
            QApplication.clipboard().setText(self._user_code)
        QDesktopServices.openUrl(QUrl(getattr(self, "_verification_uri", "https://www.microsoft.com/link")))

    def _on_authenticated(self, account: MicrosoftAccount) -> None:
        self.ms_account = account
        self.selected_mode = "microsoft"
        self.accept()

    def _on_failed(self, err: str) -> None:
        self.ms_start_btn.setEnabled(True)
        self.code_card.setVisible(False)
        self.ms_error.setText(err)

    def _sign_out(self) -> None:
        clear_refresh_token()
        self.ms_account = None
        self.selected_mode = "offline"
        self.accept()

    def _use_offline(self) -> None:
        self.offline_username = self.offline_edit.text().strip() or "Player"
        self.selected_mode = "offline"
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt callback
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(1500)
        super().closeEvent(event)
