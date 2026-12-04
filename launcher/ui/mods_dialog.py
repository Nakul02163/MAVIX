"""Safe mods manager panel and dialog (rename only, never delete)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.mods import compare_mod_manifest, export_mod_manifest, list_mods, toggle_mod
from ..core.paths import mods_dir


class ModsPanel(QWidget):
    def __init__(self, mc_dir: Path, parent=None):
        super().__init__(parent)
        self.mc_dir = mc_dir
        self._updating = False
        self._mods_cache: list[dict] = []
        self._target_mc_version: str = ""
        self._target_loader: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        root.addWidget(
            QLabel(f"Mods folder: {mods_dir(self.mc_dir)}\nCheck = enabled, uncheck = disabled.")
        )

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search mods…")
        self.search_edit.textChanged.connect(self._apply_filter)
        root.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.list_widget, 1)

        self.status = QLabel("")
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("↻ Refresh")
        self.open_button = QPushButton("Open folder")
        self.export_sync_button = QPushButton("Export Mod-Sync JSON")
        self.compare_sync_button = QPushButton("Compare Manifest")
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.export_sync_button)
        buttons.addWidget(self.compare_sync_button)
        buttons.addStretch(1)
        root.addLayout(buttons)

        self.refresh_button.clicked.connect(self.refresh)
        self.open_button.clicked.connect(self.open_folder)
        self.export_sync_button.clicked.connect(self.export_manifest)
        self.compare_sync_button.clicked.connect(self.compare_manifest)
        self.refresh()

    def set_target_context(self, mc_version: str, loader: str) -> None:
        self._target_mc_version = (mc_version or "").strip()
        self._target_loader = (loader or "").strip()
        self._apply_filter()

    @staticmethod
    def _inspect_mod_compat(path: Path, target_ver: str, target_loader: str) -> tuple[str, str]:
        """Return (badge_text, warning_reason_or_empty)."""
        mod_loader = ""
        mc_req = ""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = set(zf.namelist())
                if "fabric.mod.json" in names:
                    mod_loader = "Fabric"
                    data = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="replace"))
                    dep = (data.get("depends") or {}).get("minecraft")
                    if isinstance(dep, list):
                        mc_req = " ".join(str(x) for x in dep)
                    elif dep:
                        mc_req = str(dep)
                elif "META-INF/mods.toml" in names or "META-INF/neoforge.mods.toml" in names:
                    mod_loader = "Forge"
        except Exception:  # noqa: BLE001
            return "Compatible", ""

        if target_loader and target_loader != "Vanilla" and mod_loader and mod_loader.lower() != target_loader.lower():
            return "Loader Mismatch", f"Built for {mod_loader}, current loader is {target_loader}."
        if target_ver and mc_req and not re.search(re.escape(target_ver), mc_req):
            # Also allow major.minor prefix match (e.g. 1.21 matches 1.21.x or ~1.21)
            major_minor = ".".join(target_ver.split(".")[:2])
            if major_minor not in mc_req and "*" not in mc_req:
                return "Version Mismatch", f"Requires MC {mc_req}, current version is {target_ver}."
        return "Compatible", ""

    def refresh(self) -> None:
        self._mods_cache = list_mods(self.mc_dir)
        self._apply_filter()

    def _apply_filter(self) -> None:
        query = self.search_edit.text().strip().lower()
        mods = [mod for mod in self._mods_cache if query in mod["name"].lower()]
        self._updating = True
        self.list_widget.clear()
        for mod in mods:
            badge, reason = self._inspect_mod_compat(
                Path(mod["path"]), self._target_mc_version, self._target_loader
            )
            item = QListWidgetItem(
                f"{mod['name']}  ({mod['size'] / 1024 / 1024:.1f} MB)   [{badge}]"
            )
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if mod["enabled"] else Qt.CheckState.Unchecked
            )
            item.setData(Qt.ItemDataRole.UserRole, str(mod["path"]))
            item.setData(Qt.ItemDataRole.UserRole + 1, badge)
            item.setData(Qt.ItemDataRole.UserRole + 2, reason)
            if badge == "Compatible":
                item.setForeground(QColor("#E2E8F0"))
                item.setToolTip("Compatible with current profile")
            else:
                item.setForeground(QColor("#FF6B74"))
                item.setToolTip(f"{badge}: {reason}")
            self.list_widget.addItem(item)
        self._updating = False
        enabled = sum(1 for mod in self._mods_cache if mod["enabled"])
        self.status.setText(
            f"{len(self._mods_cache)} mod(s) found - {enabled} enabled"
            + (f" - {len(mods)} shown" if query else "")
        )

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating:
            return
        path = Path(str(item.data(Qt.ItemDataRole.UserRole)))
        badge = str(item.data(Qt.ItemDataRole.UserRole + 1) or "Compatible")
        reason = str(item.data(Qt.ItemDataRole.UserRole + 2) or "")
        wanted = item.checkState() == Qt.CheckState.Checked
        if wanted and badge != "Compatible":
            self._updating = True
            item.setCheckState(Qt.CheckState.Unchecked)
            self._updating = False
            self.status.setText(f"Blocked {path.name}: {badge} — {reason}")
            return
        try:
            current = list_mods(self.mc_dir)
            is_enabled = next(
                (m["enabled"] for m in current if m["path"] == path), None
            )
            if is_enabled is None:
                raise FileNotFoundError(f"{path.name} no longer exists")
            if is_enabled != wanted:
                new_path = toggle_mod(path)
                item.setData(Qt.ItemDataRole.UserRole, str(new_path))
                for entry in self._mods_cache:
                    if entry["path"] == path:
                        entry["path"] = new_path
                        entry["name"] = new_path.name
                        entry["enabled"] = wanted
                        break
            self.status.setText(f"{'Enabled' if wanted else 'Disabled'} {path.name}")
        except Exception as error:  # noqa: BLE001 - surfaced in the UI
            self.status.setText(f"Could not toggle: {error}")
            self._updating = True
            item.setCheckState(
                Qt.CheckState.Unchecked
                if item.checkState() == Qt.CheckState.Checked
                else Qt.CheckState.Checked
            )
            self._updating = False

    def open_folder(self) -> None:
        folder = mods_dir(self.mc_dir)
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

    def export_manifest(self) -> None:
        target, _ = QFileDialog.getSaveFileName(
            self, "Save Mod-Sync Manifest", str(self.mc_dir / "modsync.json"), "JSON (*.json)"
        )
        if not target:
            return
        try:
            payload = export_mod_manifest(self.mc_dir)
            Path(target).write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.status.setText(f"Exported {len(payload['mods'])} mod(s) to {Path(target).name}")
        except OSError as error:
            self.status.setText(f"Export failed: {error}")

    def compare_manifest(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self, "Open Mod-Sync Manifest", str(self.mc_dir), "JSON (*.json)"
        )
        if not source:
            return
        try:
            manifest = json.loads(Path(source).read_text(encoding="utf-8"))
            diff = compare_mod_manifest(self.mc_dir, manifest)
            QMessageBox.information(
                self,
                "Mod-Sync Comparison",
                f"Missing: {len(diff['missing'])} ({', '.join(diff['missing'][:6]) or 'none'})\n"
                f"Extra: {len(diff['extra'])} ({', '.join(diff['extra'][:6]) or 'none'})\n"
                f"Hash mismatch: {len(diff['mismatched'])}",
            )
        except (OSError, ValueError) as error:
            self.status.setText(f"Compare failed: {error}")


class ModsDialog(QDialog):
    def __init__(self, mc_dir: Path, parent=None):
        super().__init__(parent)
        self.mc_dir = mc_dir
        self.setWindowTitle("Mods manager")
        self.resize(560, 500)

        self.panel = ModsPanel(mc_dir, self)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.addWidget(self.panel, 1)

        buttons = QHBoxLayout()
        done = QPushButton("Done")
        done.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(done)
        root.addLayout(buttons)

        self.search_edit = self.panel.search_edit
        self.list_widget = self.panel.list_widget
        self.status = self.panel.status
        self.refresh_button = self.panel.refresh_button
        self.open_button = self.panel.open_button
