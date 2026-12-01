"""Instantiate the full UI offscreen to catch runtime Qt errors."""

import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtWidgets import QApplication

from launcher.ui.main_window import MainWindow
from launcher.ui.mods_dialog import ModsDialog
from launcher.ui.tools_dialogs import BackupDialog, ProfileSettingsDialog, SkinDialog

app = QApplication(sys.argv)
window = MainWindow()
print("window title:", window.windowTitle())
print("loaders:", [window.loader_combo.itemText(i) for i in range(window.loader_combo.count())])
print("profile:", window.profile_combo.currentText())
print("target version:", window.target_version_id())
print("mods button:", window.mods_button.text())

dialog = ModsDialog(window.mc_dir, window)
print("mods dialog:", dialog.windowTitle(), "|", dialog.status.text())
dialog.search_edit.setText("does-not-exist")
print("mods search:", dialog.status.text())

settings = ProfileSettingsDialog("C:/fake/java.exe", "-XX:+UseG1GC", window)
print("profile settings:", settings.values())

skin_dialog = SkinDialog(window.mc_dir, "Player", window)
print("skin dialog:", skin_dialog.windowTitle())

backup_dialog = BackupDialog(window.mc_dir, window)
print("backup dialog:", backup_dialog.windowTitle(), "|", backup_dialog.status.text())

# Switching loaders must clear the old loader's version (Forge -> Fabric).
window.loader_combo.setCurrentText("Forge")
window.loader_version_combo.addItem("66.1.9")
window.on_loader_changed("Forge")
assert window.loader_version_combo.count() == 0, "stale loader version was kept"
print("loader switch clears stale version: OK")

# Voice tab, MCV status pill, mute/deafen, and mini HUD overlay checks
assert "voice" in window.nav_buttons
assert window.mcv_pill.text() == "● MCV: Idle"
window.switch_tab("voice")
window.vc_code_input.setText("SQUAD4")
window._join_vc_by_code()
assert window._vc_connected is True
assert window.mcv_pill.text() == "● MCV: Connected"
window._toggle_vc_mute()
assert window._vc_muted is True
window._toggle_vc_overlay(True)
assert window.voice_hud.isVisible() is True
window._leave_vc()
assert window._vc_connected is False
assert window.mcv_pill.text() == "● MCV: Idle"
print("voice sync, mute hotkey & mini overlay: OK")

window._stop_workers()
app.quit()
print("UI OFFSCREEN TEST PASSED")
