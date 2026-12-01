"""First-run welcome wizard."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class WelcomeDialog(QDialog):
    def __init__(self, parent=None, username: str = "Player"):
        super().__init__(parent)
        self.setWindowTitle("Welcome to MiniLauncher")
        self.resize(540, 360)
        self.username = username.strip() or "Player"

        self.stack = QStackedWidget()
        self.stack.addWidget(self._intro_page())
        self.stack.addWidget(self._name_page())
        self.stack.addWidget(self._ready_page())

        root = QVBoxLayout(self)
        root.addWidget(self.stack, 1)

        buttons = QHBoxLayout()
        self.back = QPushButton("Back")
        self.back.setEnabled(False)
        self.next = QPushButton("Continue")
        self.back.clicked.connect(self._previous)
        self.next.clicked.connect(self._next)
        buttons.addStretch(1)
        buttons.addWidget(self.back)
        buttons.addWidget(self.next)
        root.addLayout(buttons)

    @staticmethod
    def _page(text: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label, 1)
        return page

    def _intro_page(self) -> QWidget:
        return self._page(
            "<h2>Welcome 👋</h2>"
            "<p>MiniLauncher is a small, private launcher for offline Minecraft "
            "singleplayer, with Fabric and Forge support.</p>"
            "<p>It uses your existing <b>.minecraft</b> folder. Your saves, mods and "
            "resource packs are never deleted.</p>"
            "<p>Let's set up your offline name — that's the only thing we need.</p>"
        )

    def _name_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("<h2>Your player name</h2>"))
        layout.addWidget(QLabel("3–16 characters. No account or password needed."))
        self.name_edit = QLineEdit(self.username)
        self.name_edit.setMaxLength(16)
        self.name_edit.textChanged.connect(self._validate)
        layout.addWidget(self.name_edit)
        self.hint = QLabel("")
        layout.addWidget(self.hint)
        layout.addStretch(1)
        return page

    def _ready_page(self) -> QWidget:
        return self._page(
            "<h2>You're ready ✅</h2>"
            "<p>Pick a version and loader in the main window, press "
            "<b>Install / Update</b> once, then hit <b>Play</b>.</p>"
            "<p>Everything stays on your machine. No telemetry, ever.</p>"
        )

    def _validate(self) -> None:
        name = self.name_edit.text().strip()
        valid = 3 <= len(name) <= 16
        self.next.setEnabled(valid)
        self.hint.setText("" if valid else "Use at least 3 characters.")

    def _previous(self) -> None:
        index = self.stack.currentIndex()
        if index > 0:
            self.stack.setCurrentIndex(index - 1)
            self.back.setEnabled(index - 1 > 0)
            self.next.setText("Continue")

    def _next(self) -> None:
        index = self.stack.currentIndex()
        if index < self.stack.count() - 1:
            if index == 1:
                self.username = self.name_edit.text().strip() or "Player"
            self.stack.setCurrentIndex(index + 1)
            self.back.setEnabled(True)
            if self.stack.currentIndex() == self.stack.count() - 1:
                self.next.setText("Start playing")
            else:
                self._validate()
        else:
            self.username = self.name_edit.text().strip() or "Player"
            self.accept()
