"""Theme stylesheets — Bloodline Obsidian (#0A0B0F / #12141B / #E11D48 -> #FB7185 / #38BDF8)."""

BLOODLINE_STYLESHEET = """
QWidget {
    background: #0A0B0F;
    color: #F8FAFC;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QMainWindow { background: #0A0B0F; }
QLabel { background: transparent; color: #F8FAFC; }

/* ---- header ---- */
QLabel#appMark {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #E11D48, stop:1 #FB7185);
    border: 1px solid #FB7185;
    border-radius: 10px;
    color: #ffffff;
    font-size: 18px;
    font-weight: 800;
}
QLabel#appTitle { font-size: 17px; font-weight: 800; color: #ffffff; }
QLabel#appSubtitle { font-size: 11px; color: #94A3B8; }
QLabel#offlineBadge {
    background: #261117;
    border: 1px solid rgba(225, 29, 72, 0.65);
    border-radius: 11px;
    padding: 4px 11px;
    color: #FB7185;
    font-size: 11px;
    font-weight: 800;
}
QLabel#offlineBadge[online="true"] {
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.55);
    color: #38BDF8;
}
QLabel#mcvPill {
    background: #12141B;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 11px;
    padding: 4px 11px;
    color: #94A3B8;
    font-size: 11px;
    font-weight: 800;
}
QLabel#mcvPill[connected="true"] {
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.55);
    color: #38BDF8;
}
QLabel#playerBadge {
    background: #12141B;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    padding: 5px 11px;
    color: #F8FAFC;
    font-weight: 700;
}
QLabel#playerAvatar {
    background: #261117;
    border: 1px solid #E11D48;
    border-radius: 8px;
    color: #FB7185;
    font-weight: 800;
}
QFrame#divider { background: rgba(255, 255, 255, 0.07); border: none; }

/* ---- navigation rail ---- */
QPushButton#navTab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 12px;
    color: #94A3B8;
    font-weight: 700;
}
QPushButton#navTab:hover { background: #161922; color: #F8FAFC; }
QPushButton#navTab:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #E11D48, stop:1 #FB7185);
    border: 1px solid #FB7185;
    color: #ffffff;
}
QFrame#navRail {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 12px;
}
QFrame#navRail QPushButton#navTab {
    text-align: left;
    padding: 10px 12px;
    min-height: 20px;
}

/* ---- cards ---- */
QFrame#heroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #12141B, stop:0.65 #1A1116, stop:1 #241016);
    border: 1px solid rgba(225, 29, 72, 0.35);
    border-radius: 12px;
}
QFrame#panelCard {
    background: #12141B;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
}
QLabel#sectionTitle {
    color: #CBD5E1;
    font-size: 11px;
    font-weight: 800;
}
QLabel#kicker {
    color: #FB7185;
    font-size: 11px;
    font-weight: 800;
}
QLabel#fieldLabel { color: #94A3B8; font-size: 12px; }
QLabel#valueRed { color: #FB7185; font-weight: 700; }
QLabel#valueFrost { color: #38BDF8; font-weight: 700; }
QLabel#hintText { color: #64748B; font-size: 11px; }
QLabel#folderPath { color: #38BDF8; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; }
QLabel#ramBadge {
    background: #0D0E13;
    border: 1px solid #38BDF8;
    border-radius: 8px;
    color: #38BDF8;
    font-family: "JetBrains Mono", Consolas, monospace;
    font-weight: 800;
    padding: 4px 10px;
}
QLabel#statusText { color: #94A3B8; font-size: 12px; }
QLabel#statusDot { font-size: 13px; }
QLabel#summaryChip {
    background: #0D0E13;
    border: 1px solid rgba(56, 189, 248, 0.65);
    border-radius: 9px;
    padding: 4px 10px;
    color: #E0F2FE;
    font-size: 11px;
    font-weight: 700;
}

QComboBox, QLineEdit {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 16px;
    selection-background-color: #E11D48;
    color: #F8FAFC;
}
QComboBox:hover, QLineEdit:hover { border: 1px solid rgba(255, 255, 255, 0.20); }
QComboBox:focus, QLineEdit:focus { border: 1px solid #E11D48; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 6px;
    selection-background-color: #E11D48;
    padding: 4px;
}

QPushButton {
    background: #161922;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 8px;
    padding: 6px 12px;
    min-height: 16px;
    color: #F8FAFC;
}
QPushButton:hover { background: #1D212D; border: 1px solid rgba(225, 29, 72, 0.45); }
QPushButton:pressed { background: #0D0E13; }
QPushButton:disabled { background: #101218; color: #525B6C; border: 1px solid rgba(255, 255, 255, 0.04); }
QPushButton#iconButton { padding: 5px 10px; min-width: 24px; }
QPushButton#loaderPill {
    background: #161922;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
    padding: 7px 12px;
    font-weight: 800;
    color: #94A3B8;
}
QPushButton#loaderPill:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #E11D48, stop:1 #FB7185);
    border: 1px solid #FB7185;
    color: #ffffff;
}
QPushButton#playButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #E11D48, stop:1 #FB7185);
    border: 1px solid #FB7185;
    border-bottom: 3px solid #9F1239;
    border-radius: 10px;
    color: #ffffff;
    font-size: 15px;
    font-weight: 900;
    padding: 10px 26px;
}
QPushButton#playButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #F43F5E, stop:1 #FDA4AF);
}
QPushButton#playButton:pressed { border-bottom: 1px solid #9F1239; padding-top: 12px; }
QPushButton#playButton:disabled { background: #261318; color: #7C5C63; border: 1px solid #3F1722; }

QSlider::groove:horizontal { background: #1D222D; height: 7px; border-radius: 4px; }
QSlider::sub-page:horizontal {
    background: #38BDF8;
    border-radius: 4px;
}
QSlider::handle:horizontal {
    background: #38BDF8;
    border: 2px solid #E0F2FE;
    width: 15px; height: 15px;
    margin: -5px 0; border-radius: 8px;
}

QProgressBar {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    height: 10px;
    text-align: center;
    font-size: 10px;
    color: #FB7185;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #E11D48, stop:1 #FB7185);
    border-radius: 5px;
}

QPlainTextEdit {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 9px;
    font-family: "JetBrains Mono", Consolas, monospace;
    font-size: 12px;
    color: #CBD5E1;
}
QScrollBar:vertical { background: transparent; width: 10px; margin: 3px; }
QScrollBar::handle:vertical { background: #2B3242; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }

QListWidget {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 8px;
    padding: 4px;
}
QListWidget::item { padding: 7px; border-radius: 5px; border-bottom: 1px solid #161922; }
QListWidget::item:selected { background: #E11D48; color: #ffffff; }

QWidget#pulseCard {
    background: #0D0E13;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 9px;
}
QFrame#consoleDrawer {
    background: #0A0B0F;
    border-top: 2px solid #E11D48;
}
QLabel#consoleTitle { color: #FB7185; font-weight: 800; }

QToolTip {
    background: #12141B;
    border: 1px solid rgba(225, 29, 72, 0.55);
    border-radius: 6px;
    padding: 4px 7px;
    color: #F8FAFC;
}
QDialog { background: #0A0B0F; }
"""

LIGHT_STYLESHEET = """
QWidget {
    background: #f5f7fb;
    color: #1b2436;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QMainWindow { background: #eef2f8; }
QLabel { background: transparent; color: #1b2436; }
QLabel#appMark {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #E11D48, stop:1 #FB7185);
    border: 1px solid #FB7185;
    border-radius: 10px; color: #fff; font-size: 18px; font-weight: 800;
}
QLabel#appTitle { font-size: 17px; font-weight: 800; color: #111827; }
QLabel#appSubtitle { font-size: 11px; color: #64748b; }
QLabel#offlineBadge {
    background: #fff1f2; border: 1px solid #E11D48; border-radius: 11px;
    padding: 4px 11px; color: #be123c; font-size: 11px; font-weight: 800;
}
QLabel#playerBadge { background: #fff; border: 1px solid #dbe2ec; border-radius: 10px; padding: 5px 11px; }
QLabel#playerAvatar { background: #ffe4e6; border: 1px solid #E11D48; border-radius: 8px; color: #be123c; font-weight: 800; }
QFrame#divider { background: #d8dfe9; border: none; }
QPushButton#navTab { background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 9px 12px; color: #64748b; font-weight: 700; }
QPushButton#navTab:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E11D48, stop:1 #FB7185); color: #fff; }
QFrame#navRail { background: #ffffff; border: 1px solid #dbe2ec; border-radius: 12px; }
QFrame#navRail QPushButton#navTab { text-align: left; padding: 10px 12px; }
QFrame#heroCard { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ffffff, stop:1 #fff1f2); border: 1px solid #fda4af; border-radius: 12px; }
QFrame#panelCard { background: #ffffff; border: 1px solid #dbe2ec; border-radius: 12px; }
QLabel#sectionTitle { color: #334155; font-size: 11px; font-weight: 800; }
QLabel#kicker { color: #e11d48; font-size: 11px; font-weight: 800; }
QLabel#fieldLabel { color: #64748b; font-size: 12px; }
QLabel#valueRed { color: #e11d48; font-weight: 700; }
QLabel#valueFrost { color: #0284c7; font-weight: 700; }
QLabel#hintText { color: #7b8ba3; font-size: 11px; }
QLabel#folderPath { color: #0284c7; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; }
QLabel#ramBadge { background: #f0f9ff; border: 1px solid #38BDF8; border-radius: 8px; color: #0369a1; font-weight: 800; padding: 4px 10px; }
QLabel#statusText { color: #52617a; font-size: 12px; }
QLabel#statusDot { font-size: 13px; }
QLabel#summaryChip { background: #f0f9ff; border: 1px solid #38BDF8; border-radius: 9px; padding: 4px 10px; color: #0369a1; font-size: 11px; font-weight: 700; }
QComboBox, QLineEdit { background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; min-height: 16px; color: #1b2436; }
QComboBox:focus, QLineEdit:focus { border: 1px solid #E11D48; }
QPushButton { background: #eef2f8; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 12px; min-height: 16px; }
QPushButton#loaderPill { background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 7px 12px; font-weight: 800; color: #64748b; }
QPushButton#loaderPill:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #E11D48, stop:1 #FB7185); border: 1px solid #FB7185; color: #fff; }
QPushButton#playButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #E11D48, stop:1 #FB7185); border: 1px solid #FB7185; border-bottom: 3px solid #9F1239; border-radius: 10px; color: #fff; font-size: 15px; font-weight: 900; padding: 10px 26px; }
QPushButton#playButton:disabled { background: #fecdd3; color: #9f1239; }
QSlider::groove:horizontal { background: #dbe3ef; height: 7px; border-radius: 4px; }
QSlider::sub-page:horizontal { background: #38BDF8; border-radius: 4px; }
QSlider::handle:horizontal { background: #fff; border: 2px solid #38BDF8; width: 15px; height: 15px; margin: -5px 0; border-radius: 8px; }
QProgressBar { background: #e7ecf4; border: 1px solid #cbd5e1; border-radius: 6px; height: 10px; text-align: center; }
QProgressBar::chunk { background: #E11D48; border-radius: 5px; }
QPlainTextEdit { background: #f8fafc; border: 1px solid #d8dfe9; border-radius: 9px; font-family: "JetBrains Mono", Consolas, monospace; font-size: 12px; color: #24304a; }
QListWidget { background: #fff; border: 1px solid #dbe2ec; border-radius: 8px; padding: 4px; }
QListWidget::item:selected { background: #E11D48; color: #fff; }
QWidget#pulseCard { background: #f8fafc; border: 1px solid #dbe2ec; border-radius: 9px; }
QFrame#consoleDrawer { background: #fff; border-top: 2px solid #E11D48; }
QLabel#consoleTitle { color: #e11d48; font-weight: 800; }
QDialog { background: #f5f7fb; }
"""


def stylesheet(name: str) -> str:
    """Return a stylesheet by name (defaults to Bloodline Obsidian dark theme)."""
    return LIGHT_STYLESHEET if name == "light" else BLOODLINE_STYLESHEET


SOLARIS_STYLESHEET = BLOODLINE_STYLESHEET
DARK_STYLESHEET = BLOODLINE_STYLESHEET
