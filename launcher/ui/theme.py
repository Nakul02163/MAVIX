"""MAVIX Cyberpunk Glassmorphism Stylesheet (#07070B / #11121A / #FF1744 / #D500F9 / #00D9FF)."""

BLOODLINE_STYLESHEET = """
QWidget {
    background: transparent;
    color: #F8FAFC;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QMainWindow { background: #0A0A0D; }
QLabel { background: transparent; color: #F8FAFC; }

/* ---- Custom Frameless Titlebar ---- */
QFrame#customTitlebar {
    background: #07070A;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
QLabel#titlebarText {
    color: #CBD5E1;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
}
QPushButton#titleBtn, QPushButton#titleCloseBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #94A3B8;
    font-size: 12px;
    font-weight: 700;
    min-width: 30px;
    min-height: 22px;
    padding: 0px;
}
QPushButton#titleBtn:hover {
    background: rgba(255, 255, 255, 0.09);
    color: #FFFFFF;
}
QPushButton#titleCloseBtn:hover {
    background: #E50914;
    color: #FFFFFF;
}

/* ---- Top Header ---- */
QFrame#topHeader {
    background: rgba(19, 19, 26, 215);
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
QLabel#appTitle { font-size: 18px; font-weight: 900; color: #FFFFFF; letter-spacing: 1.4px; }
QLabel#appSubtitle { font-size: 10px; font-weight: 700; color: #94A3B8; letter-spacing: 1.1px; }
QLineEdit#globalSearch {
    background: rgba(10, 11, 18, 220);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 17px;
    padding: 6px 14px;
    color: #F8FAFC;
    font-size: 12px;
}
QLineEdit#globalSearch:focus { border: 1px solid #00D9FF; }

QLabel#offlineBadge {
    background: rgba(255, 23, 68, 0.16);
    border: 1px solid #FF1744;
    border-radius: 12px;
    padding: 4px 11px;
    color: #FF4D6D;
    font-size: 11px;
    font-weight: 800;
}
QLabel#offlineBadge[online="true"] {
    background: rgba(0, 217, 255, 0.15);
    border: 1px solid #00D9FF;
    color: #00D9FF;
}
QLabel#mcvPill, QLabel#telemetryPill {
    background: rgba(17, 18, 26, 220);
    border: 1px solid rgba(192, 199, 214, 0.24);
    border-radius: 10px;
    padding: 4px 10px;
    color: #CBD5E1;
    font-size: 11px;
    font-weight: 700;
}
QLabel#mcvPill[connected="true"], QLabel#telemetryPill[ready="true"] {
    background: rgba(0, 217, 255, 0.14);
    border: 1px solid #00D9FF;
    color: #00D9FF;
}
QLabel#telemetryPill[alert="true"] {
    background: rgba(255, 23, 68, 0.16);
    border: 1px solid #FF1744;
    color: #FF4D6D;
}
QLabel#playerBadge {
    background: rgba(17, 18, 26, 220);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 14px;
    padding: 5px 12px;
    color: #F8FAFC;
    font-weight: 700;
}
QLabel#playerAvatar {
    background: #171824;
    border: 1px solid #FF1744;
    border-radius: 13px;
    color: #FFFFFF;
    font-weight: 900;
}
QFrame#divider { background: rgba(255, 255, 255, 0.08); border: none; }

/* ---- Sidebar (64px Toxic Lime Icon Rail) ---- */
QFrame#navRail {
    background: #0E1014;
    border: 1px solid #2A2E35;
    border-radius: 12px;
}
QPushButton#navTab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px;
    color: #94A3B8;
    font-weight: 700;
    text-align: center;
    min-height: 24px;
}
QPushButton#navTab:hover {
    background: rgba(124, 255, 0, 0.12);
    border: 1px solid rgba(124, 255, 0, 0.35);
    color: #FFFFFF;
}
QPushButton#navTab:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #7CFF00, stop:1 #65E800);
    border: 1px solid #B6FF66;
    color: #0A0B0D;
}
QFrame#discordPromo {
    background: rgba(18, 20, 24, 230);
    border: 1px solid #2A2E35;
    border-radius: 12px;
}

/* ---- Dark Titanium & Toxic Lime Cards ---- */
QFrame#heroCard {
    background: #121418;
    border: 2px solid #7CFF00;
    border-radius: 12px;
}
QFrame#launchGlowCard {
    background: #121418;
    border: 1px solid #7CFF00;
    border-radius: 12px;
}
QFrame#panelCard {
    background: #121418;
    border: 1px solid #2A2E35;
    border-radius: 12px;
}
QFrame#cyanCard {
    background: #121418;
    border: 1px solid #2A2E35;
    border-radius: 14px;
}
QFrame#subTile {
    background: rgba(10, 11, 18, 200);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
}
QPushButton#quickTileBtn {
    background: rgba(12, 13, 21, 220);
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 10px;
    padding: 8px 6px;
    color: #E2E8F0;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#quickTileBtn:hover {
    background: rgba(0, 217, 255, 0.12);
    border: 1px solid #00D9FF;
    color: #FFFFFF;
}

QLabel#sectionTitle {
    color: #E2E8F0;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.6px;
}
QLabel#kicker {
    color: #00D9FF;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.7px;
}
QLabel#fieldLabel { color: #94A3B8; font-size: 12px; }
QLabel#valueRed { color: #FF4D6D; font-weight: 700; }
QLabel#valueFrost { color: #00D9FF; font-weight: 700; }
QLabel#hintText { color: #94A3B8; font-size: 11px; }
QLabel#folderPath { color: #00D9FF; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; }
QLabel#ramBadge {
    background: #0A0B12;
    border: 1px solid #00D9FF;
    border-radius: 8px;
    color: #00D9FF;
    font-family: "JetBrains Mono", Consolas, monospace;
    font-weight: 800;
    padding: 4px 10px;
}
QLabel#statusText { color: #CBD5E1; font-size: 12px; }
QLabel#statusDot { font-size: 13px; color: #00D9FF; }
QLabel#summaryChip {
    background: rgba(10, 11, 18, 220);
    border: 1px solid rgba(0, 217, 255, 0.55);
    border-radius: 8px;
    padding: 4px 10px;
    color: #00D9FF;
    font-size: 11px;
    font-weight: 700;
}

QComboBox, QLineEdit, QSpinBox {
    background: rgba(10, 11, 18, 230);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 16px;
    selection-background-color: #FF1744;
    color: #F8FAFC;
}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover { border: 1px solid rgba(0, 217, 255, 0.65); }
QComboBox:focus, QLineEdit:focus, QSpinBox:focus { border: 1px solid #00D9FF; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #0D0E16;
    border: 1px solid #00D9FF;
    border-radius: 6px;
    selection-background-color: #FF1744;
    selection-color: #FFFFFF;
    padding: 4px;
}

QPushButton {
    background: rgba(24, 26, 38, 220);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    padding: 6px 12px;
    min-height: 16px;
    color: #F8FAFC;
    font-weight: 700;
}
QPushButton:hover { background: rgba(34, 38, 56, 235); border: 1px solid #00D9FF; }
QPushButton:pressed { background: #0A0B12; }
QPushButton:disabled { background: rgba(16, 17, 25, 180); color: #525B6C; border: 1px solid rgba(255, 255, 255, 0.05); }
QPushButton#iconButton { padding: 5px 10px; min-width: 24px; }
QPushButton#dangerBtn {
    background: rgba(255, 23, 68, 0.18);
    border: 1px solid #FF1744;
    color: #FF4D6D;
    font-weight: 800;
}
QPushButton#dangerBtn:hover { background: rgba(255, 23, 68, 0.32); color: #FFFFFF; }
QPushButton#loaderPill {
    background: rgba(10, 11, 18, 220);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    padding: 7px 10px;
    font-weight: 800;
    color: #94A3B8;
}
QPushButton#loaderPill:checked {
    background: rgba(124, 255, 0, 0.18);
    border: 1px solid #7CFF00;
    color: #7CFF00;
}
QPushButton#playButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7CFF00, stop:1 #65E800);
    border: 2px solid #B6FF66;
    border-bottom: 4px solid #3D8C00;
    border-radius: 10px;
    color: #0A0B0D;
    font-size: 20px;
    font-weight: 900;
    letter-spacing: 1.4px;
    padding: 8px 20px;
}
QPushButton#playButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #94FF33, stop:1 #7CFF00);
}
QPushButton#playButton:pressed { border-bottom: 2px solid #3D8C00; padding-top: 10px; }
QPushButton#playButton:disabled { background: #1A1E1A; color: #546250; border: 1px solid #2A3327; }

QPushButton#quickJoinBtn {
    background: #7CFF00;
    border: 1px solid #B6FF66;
    border-radius: 6px;
    color: #0A0B0D;
    font-size: 10px;
    font-weight: 900;
    letter-spacing: 0.5px;
    padding: 4px 10px;
}
QPushButton#quickJoinBtn:hover {
    background: #98FF33;
}

QPushButton#ramPill {
    background: #121418;
    border: 1px solid #2A2E35;
    border-radius: 7px;
    padding: 3px 9px;
    min-height: 14px;
    font-size: 11px;
    font-weight: 800;
    color: #94A3B8;
}
QPushButton#ramPill:checked {
    background: rgba(124, 255, 0, 0.16);
    border: 1px solid #7CFF00;
    color: #7CFF00;
}
QFrame#mcvPopover {
    background: #121418;
    border: 1px solid #7CFF00;
    border-radius: 12px;
}
QFrame#escOverlay {
    background: rgba(10, 11, 13, 240);
    border: 2px solid #7CFF00;
    border-radius: 14px;
}

QSlider::groove:horizontal { background: #1D2230; height: 7px; border-radius: 4px; }
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF1744, stop:1 #00D9FF);
    border-radius: 4px;
}
QSlider::handle:horizontal {
    background: #00D9FF;
    border: 2px solid #FFFFFF;
    width: 15px; height: 15px;
    margin: -5px 0; border-radius: 8px;
}

QProgressBar {
    background: rgba(10, 11, 18, 220);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 4px;
    height: 8px;
    text-align: center;
    font-size: 9px;
    color: #FFFFFF;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7CFF00, stop:1 #65E800);
    border-radius: 4px;
}
QFrame#bottomDock {
    background: rgba(13, 14, 22, 215);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
}

QPlainTextEdit {
    background: #090A10;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    font-family: "JetBrains Mono", Consolas, monospace;
    font-size: 12px;
    color: #CBD5E1;
}
QScrollBar:vertical { background: transparent; width: 10px; margin: 3px; }
QScrollBar::handle:vertical { background: #2B3242; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }

QListWidget {
    background: rgba(10, 11, 18, 220);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 4px;
}
QListWidget::item { padding: 7px; border-radius: 5px; border-bottom: 1px solid #161925; }
QListWidget::item:selected {
    background: rgba(255, 23, 68, 0.24);
    color: #FFFFFF;
    border: 1px solid #FF1744;
}

QWidget#pulseCard {
    background: rgba(10, 11, 18, 210);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px;
}
QFrame#consoleDrawer {
    background: #090A10;
    border-top: 2px solid #FF1744;
}
QLabel#consoleTitle { color: #FF1744; font-weight: 800; }

QToolTip {
    background: #11121A;
    border: 1px solid #00D9FF;
    border-radius: 6px;
    padding: 4px 7px;
    color: #F8FAFC;
}
QDialog { background: #07070B; }
"""

LIGHT_STYLESHEET = """
QWidget { background: #f5f7fb; color: #1b2436; font-family: "Inter", "Segoe UI", sans-serif; font-size: 13px; }
QMainWindow { background: #eef2f8; }
QLabel { background: transparent; color: #1b2436; }
QLabel#appTitle { font-size: 18px; font-weight: 900; color: #111827; }
QLabel#appSubtitle { font-size: 10px; color: #64748b; }
QLabel#offlineBadge { background: #fff1f2; border: 1px solid #FF1744; border-radius: 11px; padding: 4px 11px; color: #be123c; font-size: 11px; font-weight: 800; }
QLabel#offlineBadge[online="true"] { background: #ecfeff; border: 1px solid #0284c7; color: #0284c7; }
QLabel#playerBadge { background: #fff; border: 1px solid #dbe2ec; border-radius: 10px; padding: 5px 11px; }
QLabel#playerAvatar { background: #ffe4e6; border: 1px solid #FF1744; border-radius: 8px; color: #be123c; font-weight: 800; }
QFrame#divider { background: #d8dfe9; border: none; }
QPushButton#navTab { background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 9px 12px; color: #64748b; font-weight: 700; text-align: left; }
QPushButton#navTab:checked { background: #FF1744; color: #fff; }
QFrame#navRail { background: #ffffff; border: 1px solid #dbe2ec; border-radius: 12px; }
QFrame#heroCard, QFrame#panelCard, QFrame#cyanCard, QFrame#launchGlowCard { background: #ffffff; border: 1px solid #dbe2ec; border-radius: 12px; }
QLabel#sectionTitle { color: #334155; font-size: 11px; font-weight: 800; }
QLabel#kicker { color: #FF1744; font-size: 11px; font-weight: 800; }
QLabel#fieldLabel { color: #64748b; font-size: 12px; }
QLabel#valueRed { color: #FF1744; font-weight: 700; }
QLabel#valueFrost { color: #0284c7; font-weight: 700; }
QLabel#hintText { color: #7b8ba3; font-size: 11px; }
QLabel#folderPath { color: #0284c7; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; }
QLabel#ramBadge { background: #f0f9ff; border: 1px solid #0284c7; border-radius: 8px; color: #0369a1; font-weight: 800; padding: 4px 10px; }
QLabel#summaryChip { background: #f0f9ff; border: 1px solid #0284c7; border-radius: 9px; padding: 4px 10px; color: #0369a1; font-size: 11px; font-weight: 700; }
QComboBox, QLineEdit, QSpinBox { background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; min-height: 16px; color: #1b2436; }
QPushButton { background: #eef2f8; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 12px; min-height: 16px; }
QPushButton#loaderPill { background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 7px 12px; font-weight: 800; color: #64748b; }
QPushButton#loaderPill:checked { background: #FF1744; border: 1px solid #FF1744; color: #fff; }
QPushButton#playButton { background: #FF1744; border: 1px solid #FF1744; border-bottom: 3px solid #9F1239; border-radius: 10px; color: #fff; font-size: 15px; font-weight: 900; padding: 10px 26px; }
QProgressBar { background: #e7ecf4; border: 1px solid #cbd5e1; border-radius: 6px; height: 10px; text-align: center; }
QProgressBar::chunk { background: #FF1744; border-radius: 5px; }
QPlainTextEdit { background: #f8fafc; border: 1px solid #d8dfe9; border-radius: 9px; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; color: #24304a; }
QListWidget { background: #fff; border: 1px solid #dbe2ec; border-radius: 8px; padding: 4px; }
QListWidget::item:selected { background: #FF1744; color: #fff; }
QFrame#consoleDrawer { background: #fff; border-top: 2px solid #FF1744; }
QDialog { background: #f5f7fb; }
"""


def stylesheet(name: str) -> str:
    """Return a stylesheet by name (defaults to MAVIX cyberpunk dark theme)."""
    return LIGHT_STYLESHEET if name == "light" else BLOODLINE_STYLESHEET


SOLARIS_STYLESHEET = BLOODLINE_STYLESHEET
DARK_STYLESHEET = BLOODLINE_STYLESHEET
