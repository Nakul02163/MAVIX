"""Render a clean launcher screenshot for the README (no live desktop needed)."""

from pathlib import Path

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication

from launcher.ui.main_window import MainWindow
from launcher.ui.theme import DARK_STYLESHEET, stylesheet

app = QApplication([])
app.setStyleSheet(DARK_STYLESHEET)
window = MainWindow()
window.show()

# Use a neutral name for the published screenshot; this is not saved to config.
window.username.setText("Player")

# Give the version manifest a moment so the capture shows a ready window.
loop = QEventLoop()
QTimer.singleShot(3000, loop.quit)
loop.exec()
app.processEvents()

target = Path("docs/screenshots/launcher.png")
target.parent.mkdir(parents=True, exist_ok=True)
window.grab().save(str(target))

# Light theme variant for the docs / website.
window.theme = "light"
app.setStyleSheet(stylesheet("light"))
window.set_status(window._status_message, window._status_level)
window._refresh_summary()
app.processEvents()
window.grab().save(str(target.with_name("launcher-light.png")))

window._stop_workers()
app.quit()
print(f"saved {target}")
