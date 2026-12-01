"""Lightweight Bloodline Obsidian in-game mini voice HUD & Windows global hotkey."""

from __future__ import annotations

import os
import sys

from PyQt6.QtCore import QAbstractNativeEventFilter, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

HOTKEY_VK_MAP: dict[str, int] = {
    "F7": 0x76,
    "F8": 0x77,
    "F9": 0x78,
    "F10": 0x79,
    "F11": 0x7A,
}


class GlobalHotkeyFilter(QAbstractNativeEventFilter):
    """Listen for WM_HOTKEY on Windows so F8 works even when Minecraft is fullscreen."""

    def __init__(self, hotkey_id: int, callback) -> None:
        super().__init__()
        self._hotkey_id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, event_type: bytes, message):  # noqa: N802 - Qt callback
        if os.name == "nt" and event_type == b"windows_generic_MSG":
            import ctypes
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == self._hotkey_id:
                self._callback()
                return True, 0
        return False, 0


def register_global_hotkey(win_id: int, hotkey_id: int, key_name: str) -> bool:
    """Register a Windows global hotkey (no-op on non-Windows)."""
    if os.name != "nt":
        return False
    vk = HOTKEY_VK_MAP.get(key_name.upper(), HOTKEY_VK_MAP["F8"])
    try:
        import ctypes

        return bool(ctypes.windll.user32.RegisterHotKey(int(win_id), hotkey_id, 0, vk))
    except Exception:
        return False


def unregister_global_hotkey(win_id: int, hotkey_id: int) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.user32.UnregisterHotKey(int(win_id), hotkey_id)
    except Exception:
        pass


class VoiceHudOverlay(QWidget):
    """Frameless, always-on-top Bloodline Obsidian corner HUD for active VC speakers."""

    toggle_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(232)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: rgba(11, 13, 17, 232); "
            "border: 1px solid rgba(244, 63, 94, 0.55); border-radius: 12px; }"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(6)

        head = QHBoxLayout()
        self.room_label = QLabel("MCV: Idle")
        self.room_label.setStyleSheet("color: #F8FAFC; font-weight: 800; font-size: 12px; border: none;")
        self.mic_pill = QLabel("LIVE")
        self.mic_pill.setStyleSheet(
            "background: rgba(56, 189, 248, 0.16); color: #38BDF8; "
            "border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 7px; "
            "padding: 2px 7px; font-size: 10px; font-weight: 800;"
        )
        head.addWidget(self.room_label, 1)
        head.addWidget(self.mic_pill)
        layout.addLayout(head)

        self.speakers_label = QLabel("No active voice room")
        self.speakers_label.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        self.speakers_label.setWordWrap(True)
        layout.addWidget(self.speakers_label)

        outer.addWidget(card)
        self.move(18, 18)

    def update_state(
        self,
        room_name: str,
        connected: bool,
        muted: bool,
        deafened: bool,
        participants: list[dict] | None = None,
    ) -> None:
        self.room_label.setText(room_name if connected else "MCV: Idle")
        if not connected:
            self.mic_pill.setText("IDLE")
            self.mic_pill.setStyleSheet(
                "background: #161922; color: #94A3B8; border: 1px solid rgba(255,255,255,0.1); "
                "border-radius: 7px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
            )
            self.speakers_label.setText("Join a voice room to see speakers.")
            return

        if deafened:
            self.mic_pill.setText("DEAF")
            self.mic_pill.setStyleSheet(
                "background: rgba(244, 63, 94, 0.22); color: #FB7185; border: 1px solid #F43F5E; "
                "border-radius: 7px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
            )
        elif muted:
            self.mic_pill.setText("MUTED")
            self.mic_pill.setStyleSheet(
                "background: rgba(244, 63, 94, 0.22); color: #FB7185; border: 1px solid #F43F5E; "
                "border-radius: 7px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
            )
        else:
            self.mic_pill.setText("LIVE")
            self.mic_pill.setStyleSheet(
                "background: rgba(56, 189, 248, 0.16); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.45); "
                "border-radius: 7px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
            )

        rows = participants or []
        if not rows:
            self.speakers_label.setText("Connected — waiting for squad…")
        else:
            lines = []
            for p in rows[:5]:
                name = str(p.get("name") or "Player")
                speaking = bool(p.get("speaking"))
                p_muted = bool(p.get("muted"))
                dot = "●" if speaking else "○"
                tag = " (muted)" if p_muted else ""
                lines.append(f"{dot} {name}{tag}")
            self.speakers_label.setText("\n".join(lines))
