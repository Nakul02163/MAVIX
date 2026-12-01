"""Optional tool dialogs: profile settings, skins and world backups."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from ..core.backup import backups_dir, backup_world, list_saves
from ..core.skins import current_skin, set_skin


class ProfileSettingsDialog(QDialog):
    def __init__(self, java_path: str, jvm_args: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Profile settings")
        self.resize(520, 230)

        root = QVBoxLayout(self)
        root.addWidget(
            QLabel(
                "Custom Java and JVM options for this profile.\n"
                "Leave blank to use the auto-detected Java and default arguments."
            )
        )

        java_row = QHBoxLayout()
        self.java_edit = QLineEdit(java_path)
        self.java_edit.setPlaceholderText("Auto-detect (leave blank)")
        browse = QPushButton("Browse")
        browse.clicked.connect(self.pick_java)
        java_row.addWidget(self.java_edit, 1)
        java_row.addWidget(browse)
        root.addLayout(java_row)

        root.addWidget(QLabel("JVM arguments (space separated, quotes supported):"))
        self.jvm_edit = QLineEdit(jvm_args)
        self.jvm_edit.setPlaceholderText("e.g. -XX:+UseG1GC -Dmy.flag=1")
        root.addWidget(self.jvm_edit)

        buttons = QHBoxLayout()
        cancel = QPushButton("Cancel")
        save = QPushButton("Save")
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def pick_java(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Java executable",
            str(Path(self.java_edit.text()).parent) if self.java_edit.text() else "",
            "Java executable (java.exe);;All files (*)",
        )
        if selected:
            self.java_edit.setText(selected)

    def values(self) -> tuple[str, str]:
        return self.java_edit.text().strip(), self.jvm_edit.text().strip()


class SkinDialog(QDialog):
    def __init__(self, mc_dir: Path, username: str, parent=None):
        super().__init__(parent)
        self.mc_dir = mc_dir
        self.username = username
        self.setWindowTitle("Skin changer")
        self.resize(520, 250)

        root = QVBoxLayout(self)
        root.addWidget(QLabel(f"Offline skin for: {username}"))
        active = current_skin(mc_dir, username)
        self.current_label = QLabel(
            f"Current skin: {active}" if active else "Current skin: none (default Steve/Alex)"
        )
        root.addWidget(self.current_label)

        file_row = QHBoxLayout()
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Choose a .png skin file")
        choose = QPushButton("Choose PNG")
        choose.clicked.connect(self.pick_skin)
        file_row.addWidget(self.file_edit, 1)
        file_row.addWidget(choose)
        root.addLayout(file_row)

        root.addWidget(
            QLabel(
                "The old skin is copied into skins/backup before replacing.\n"
                "Skins are cosmetic; some game versions ignore them in offline mode."
            )
        )
        self.status = QLabel("")
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        close = QPushButton("Done")
        apply = QPushButton("Apply skin")
        apply.setDefault(True)
        apply.clicked.connect(self.apply)
        close.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addWidget(apply)
        root.addLayout(buttons)

    def pick_skin(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "Choose skin PNG", "", "PNG skin (*.png);;All files (*)"
        )
        if selected:
            self.file_edit.setText(selected)

    def apply(self) -> None:
        text = self.file_edit.text().strip()
        if not text:
            self.status.setText("Choose a PNG file first.")
            return
        try:
            target = set_skin(self.mc_dir, self.username, Path(text))
            self.status.setText(f"Skin applied: {target.name}")
            self.current_label.setText(f"Current skin: {target}")
        except Exception as error:  # noqa: BLE001 - surfaced in the dialog
            self.status.setText(f"Could not apply skin: {error}")


class BackupDialog(QDialog):
    def __init__(self, mc_dir: Path, parent=None):
        super().__init__(parent)
        self.mc_dir = mc_dir
        self.setWindowTitle("World backups")
        self.resize(560, 440)

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Select a world to back up. The original is never modified."))

        self.list_widget = QListWidget()
        root.addWidget(self.list_widget, 1)

        self.status = QLabel("")
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        backup = QPushButton("Back up selected")
        backup.clicked.connect(self.backup_selected)
        open_folder = QPushButton("Open backups")
        open_folder.clicked.connect(self.open_backups)
        close = QPushButton("Done")
        close.clicked.connect(self.accept)
        for button in (refresh, backup, open_folder, close):
            buttons.addWidget(button)
        root.addLayout(buttons)

        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        saves = list_saves(self.mc_dir)
        for save in saves:
            self.list_widget.addItem(QListWidgetItem(save["name"]))
        self.status.setText(f"{len(saves)} world(s) found")

    def backup_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            self.status.setText("Select a world first.")
            return
        try:
            archive = backup_world(self.mc_dir, str(item.text()))
            self.status.setText(f"Backup created: {archive.name}")
        except Exception as error:  # noqa: BLE001 - surfaced in the dialog
            self.status.setText(f"Could not back up: {error}")

    def open_backups(self) -> None:
        folder = backups_dir(self.mc_dir)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", str(folder)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except OSError as error:
            self.status.setText(f"Could not open folder: {error}")


class LaunchInviteDialog(QDialog):
    """Explicit consent card for an MCVoice deep link (never auto-launches)."""

    def __init__(self, invite, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MCVoice — Join request")
        self.resize(440, 310)
        self.accepted_invite = False

        import time

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(10)

        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(8)

        card_layout.addWidget(QLabel(f"<h2 style='margin:0;'>{invite.room_name} invited you to play</h2>"))
        chip = QLabel("✓ Signed by MCVoice")
        chip.setObjectName("summaryChip")
        card_layout.addWidget(chip, alignment=Qt.AlignmentFlag.AlignLeft)

        details = (
            f"<b>Minecraft:</b> {invite.mc_version}<br/>"
            f"<b>Loader:</b> {invite.loader} {invite.loader_version}<br/>"
            f"<b>Server:</b> <span style='color:#38BDF8;'>{invite.server}:{invite.port}</span><br/>"
            f"<b>Expires in:</b> {max(0, invite.exp - int(time.time()))}s"
        )
        label = QLabel(details)
        label.setWordWrap(True)
        card_layout.addWidget(label)
        root.addWidget(card, 1)

        buttons = QHBoxLayout()
        dismiss = QPushButton("Dismiss")
        accept = QPushButton("Join and launch")
        accept.setObjectName("playButton")
        dismiss.clicked.connect(self.reject)
        accept.clicked.connect(self._accept)
        buttons.addStretch(1)
        buttons.addWidget(dismiss)
        buttons.addWidget(accept)
        root.addLayout(buttons)

    def _accept(self) -> None:
        self.accepted_invite = True
        self.accept()
