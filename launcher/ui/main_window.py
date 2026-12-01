"""Main launcher window (profiles, loaders, mods, logs)."""

from __future__ import annotations

import html
import json
import os
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont, QFontMetrics, QIcon, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.mcvoice import (
    launch_args,
    mark_seen,
    parse_deep_link,
    register_protocol,
    save_public_key,
    unregister_protocol,
    verify_token,
)
from ..core.local_bridge import LocalBridge
from ..core.modloaders import LOADERS, loader_version_id
from ..core.ms_auth import MicrosoftAccount, load_refresh_token
from ..core.net import SESSION
from ..core.paths import bundle_asset, config_path, game_dir, profiles_path
from ..core.profiles import (
    DEFAULT_PROFILE_ID,
    active_profile,
    get_profile,
    load_profiles,
    make_profile,
    remove_profile,
    save_profiles,
    upsert_profile,
)
from ..core.versions import is_version_installed, local_versions
from .crest import CrestWidget
from .icons import svg_icon
from .mods_dialog import ModsDialog
from .pulse import PulseWidget
from .tools_dialogs import (
    BackupDialog,
    LaunchInviteDialog,
    ProfileSettingsDialog,
    SkinDialog,
)
from .voice_overlay import (
    HOTKEY_VK_MAP,
    GlobalHotkeyFilter,
    VoiceHudOverlay,
    register_global_hotkey,
    unregister_global_hotkey,
)
from .welcome import WelcomeDialog
from .workers import (
    InstallWorker,
    LaunchWorker,
    LoaderWorker,
    ManifestWorker,
    MsRefreshWorker,
)

CONFIG_PATH = config_path()
PROFILES_PATH = profiles_path()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.config = self._load_config()
        saved_dir = str(self.config.get("game_dir") or "")
        self.mc_dir = Path(saved_dir) if saved_dir and Path(saved_dir).is_dir() else game_dir()

        self.profile_data = load_profiles(PROFILES_PATH)
        if not self.profile_data["profiles"]:
            self.profile_data["profiles"].append(
                make_profile(
                    "Default",
                    str(self.config.get("version") or ""),
                    str(self.config.get("loader") or "Vanilla"),
                    str(self.config.get("loader_version") or ""),
                    int(self.config.get("ram") or 2),
                    DEFAULT_PROFILE_ID,
                )
            )
            self.profile_data["active_id"] = DEFAULT_PROFILE_ID
        if get_profile(self.profile_data, str(self.profile_data["active_id"])) is None:
            self.profile_data["active_id"] = self.profile_data["profiles"][0]["id"]
        save_profiles(self.profile_data, PROFILES_PATH)

        self.theme = str(self.config.get("theme") or "dark")
        self._status_message = "Ready"
        self._status_level = "info"
        self._applying_profile = False
        self._vc_connected = False
        self._vc_room_name = "Not connected"
        self._vc_server = "—"
        self._vc_capacity = 8
        self._vc_visibility = "Public"
        self._vc_invite_url = ""
        self._vc_is_host_or_mod = False
        self._vc_muted = False
        self._vc_deafened = False
        self._vc_participants: list[dict] = []
        self._vc_hotkey = str(self.config.get("vc_hotkey") or "F8")
        self._vc_overlay_enabled = bool(self.config.get("vc_overlay_enabled", False))
        self._hotkey_id = 0x4D43
        self._hotkey_filter: GlobalHotkeyFilter | None = None
        self.voice_hud = VoiceHudOverlay()
        self._ms_account: MicrosoftAccount | None = None
        self.auth_refresh_worker: MsRefreshWorker | None = None
        self.manifest_worker: ManifestWorker | None = None
        self.local_bridge = LocalBridge(parent=self)
        self.local_bridge.room_synced.connect(self._on_bridge_room_synced)
        self.local_bridge.launch_requested.connect(self.handle_deep_link)
        self.local_bridge.key_synced.connect(self._on_bridge_key_synced)
        self.loader_worker: LoaderWorker | None = None
        self.install_worker: InstallWorker | None = None
        self.launch_worker: LaunchWorker | None = None

        self._build_ui_v2()
        self._connect_signals()
        self._install_global_hotkey()
        self._sync_vc_ui()
        self.setWindowTitle("MiniLauncher - Minecraft (offline)")
        icon_file = bundle_asset("assets/icon.ico")
        if not icon_file.is_file():
            icon_file = bundle_asset("static/brand/m_shield_logo.png")
        if icon_file.is_file():
            self.setWindowIcon(QIcon(str(icon_file)))
        self.setMinimumSize(940, 650)
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(1060, screen.width() - 80)
        height = min(700, screen.height() - 80)
        self.resize(width, height)
        self.move((screen.width() - width) // 2, (screen.height() - height) // 2)
        self.log("Using game directory: " + str(self.mc_dir))
        self._populate_profiles()
        self._apply_profile(self.profile_data["active_id"], fetch_loaders=False)
        self.refresh_versions()
        self._start_silent_ms_refresh()
        self.local_bridge.start()
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if self.config.get("mcvoice_protocol", True):
                self._apply_mcvoice_protocol(True, silent=True)
        if not CONFIG_PATH.exists():
            self._show_welcome()

    # ------------------------------------------------------------------ UI
    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionLabel")
        return label

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    # ------------------------------------------------- Bloodline UI (v2)
    def _build_ui_v2(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        # ---------------- header ----------------
        header = QHBoxLayout()
        header.setSpacing(12)
        mark = CrestWidget(self, size=38)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("MiniLauncher")
        title.setObjectName("appTitle")
        subtitle = QLabel("Offline singleplayer  •  Fabric & Forge")
        subtitle.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addWidget(mark)
        header.addLayout(title_box)

        header.addStretch(1)

        self.avatar = QLabel("P")
        self.avatar.setObjectName("playerAvatar")
        self.avatar.setFixedSize(26, 26)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.player_badge = QLabel("Player")
        self.player_badge.setObjectName("playerBadge")
        self.player_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.player_badge.setToolTip("Switch Microsoft Official / Offline account")
        self.player_badge.mousePressEvent = lambda _e: self.open_account_modal()
        badge_row = QHBoxLayout()
        badge_row.setSpacing(6)
        badge_row.addWidget(self.avatar)
        badge_row.addWidget(self.player_badge)
        header.addLayout(badge_row)

        self.theme_button = QPushButton()
        self.theme_button.setIcon(svg_icon("sun", "#FB7185", 16))
        self.theme_button.setIconSize(QSize(16, 16))
        self.theme_button.setObjectName("iconButton")
        self.theme_button.setToolTip("Switch to light theme")
        header.addWidget(self.theme_button)
        self.mcv_pill = QLabel("● MCV: Idle")
        self.mcv_pill.setObjectName("mcvPill")
        self.mcv_pill.setProperty("connected", "false")
        header.addWidget(self.mcv_pill)
        self.offline_badge = QLabel("● OFFLINE")
        self.offline_badge.setObjectName("offlineBadge")
        self.offline_badge.setProperty("online", "false")
        self.offline_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.offline_badge.setToolTip("Click to sign in with Microsoft or switch account")
        self.offline_badge.mousePressEvent = lambda _e: self.open_account_modal()
        header.addWidget(self.offline_badge)
        root.addLayout(header)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        # Left vertical navigation rail (150px width, #0E1117).
        nav_rail = QFrame()
        nav_rail.setObjectName("navRail")
        nav_rail.setFixedWidth(150)
        rail_layout = QVBoxLayout(nav_rail)
        rail_layout.setContentsMargins(8, 10, 8, 10)
        rail_layout.setSpacing(6)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, label, ico_name in (
            ("play", "Play", "play"),
            ("voice", "Voice (VC)", "voice"),
            ("mods", "Mods", "mods"),
            ("skins", "Skins", "skins"),
            ("backups", "Backups", "backups"),
            ("settings", "Settings", "settings"),
        ):
            button = QPushButton(f"  {label}")
            button.setIcon(svg_icon(ico_name, "#FB7185", 16))
            button.setIconSize(QSize(16, 16))
            button.setObjectName("navTab")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(lambda _checked, tab=key: self.switch_tab(tab))
            rail_layout.addWidget(button)
            self.nav_buttons[key] = button
        self.nav_buttons["play"].setChecked(True)
        rail_layout.addStretch(1)
        rail_foot = QLabel("v1.0\nOFFLINE")
        rail_foot.setObjectName("hintText")
        rail_foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail_layout.addWidget(rail_foot)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._play_page())
        self.stack.addWidget(self._voice_page())
        self.stack.addWidget(self._mods_page())
        self.stack.addWidget(self._skins_page())
        self.stack.addWidget(self._backups_page())
        self.stack.addWidget(self._settings_page())

        center_area = QVBoxLayout()
        center_area.setSpacing(10)
        center_area.addWidget(self._hero_card())

        cards = QHBoxLayout()
        cards.setSpacing(10)
        cards.addWidget(self.stack, 7)
        cards.addWidget(self._right_spec_card(), 5)
        center_area.addLayout(cards, 1)

        body = QHBoxLayout()
        body.setSpacing(10)
        body.addWidget(nav_rail)
        body.addLayout(center_area, 1)
        root.addLayout(body, 1)

        # ---------------- bottom action bar ----------------
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        self.play_button = QPushButton("▶  PLAY")
        self.play_button.setObjectName("playButton")
        self.play_button.setFixedHeight(44)
        self.play_button.setMinimumWidth(140)
        bottom.addWidget(self.play_button)

        mid_col = QVBoxLayout()
        mid_col.setSpacing(4)
        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        self.player_line = QLabel("Player")
        self.player_line.setObjectName("valueRed")
        self.version_line = QLabel("Minecraft")
        self.version_line.setObjectName("valueFrost")
        self.memory_line = QLabel("4 GB Memory")
        self.memory_line.setObjectName("hintText")
        self.status_dot = QLabel("●")
        self.status_dot.setObjectName("statusDot")
        self.status = QLabel("Ready")
        self.status.setObjectName("statusText")
        status_row.addWidget(self.player_line)
        status_row.addWidget(QLabel("•"))
        status_row.addWidget(self.version_line)
        status_row.addWidget(QLabel("•"))
        status_row.addWidget(self.memory_line)
        status_row.addStretch(1)
        status_row.addWidget(self.status_dot)
        status_row.addWidget(self.status)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        mid_col.addLayout(status_row)
        mid_col.addWidget(self.progress)
        bottom.addLayout(mid_col, 1)

        self.open_folder_bar_btn = QPushButton("Open Folder")
        self.open_folder_bar_btn.setObjectName("iconButton")
        self.open_folder_bar_btn.clicked.connect(self.open_folder)
        bottom.addWidget(self.open_folder_bar_btn)

        self.console_button = QPushButton("Console")
        self.console_button.setObjectName("iconButton")
        self.console_button.clicked.connect(self.toggle_console)
        bottom.addWidget(self.console_button)
        root.addLayout(bottom)

        # ---------------- console drawer (overlay) ----------------
        self.console_drawer = QFrame(central)
        self.console_drawer.setObjectName("consoleDrawer")
        self.console_drawer.hide()
        drawer_layout = QVBoxLayout(self.console_drawer)
        drawer_layout.setContentsMargins(14, 10, 14, 10)
        drawer_layout.setSpacing(8)

        drawer_head = QHBoxLayout()
        console_title = QLabel("Diagnostic Console")
        console_title.setObjectName("consoleTitle")
        clear_button = QPushButton("Clear")
        clear_button.setObjectName("iconButton")
        close_button = QPushButton("Close ✕")
        close_button.setObjectName("iconButton")
        close_button.clicked.connect(self.toggle_console)
        drawer_head.addWidget(console_title)
        drawer_head.addStretch(1)
        drawer_head.addWidget(clear_button)
        drawer_head.addWidget(close_button)
        drawer_layout.addLayout(drawer_head)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 12))
        drawer_layout.addWidget(self.log_view, 1)
        clear_button.clicked.connect(self.log_view.clear)

    def _hero_card(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_row = QHBoxLayout(hero)
        hero_row.setContentsMargins(18, 12, 18, 12)
        hero_row.setSpacing(16)

        crest = CrestWidget(self, size=88)
        hero_row.addWidget(crest, alignment=Qt.AlignmentFlag.AlignCenter)

        hero_right = QVBoxLayout()
        hero_right.setSpacing(6)
        kicker = QLabel("BLOODLINE OBSIDIAN EDITION  •  v1.0")
        kicker.setObjectName("kicker")
        self.hero_heading = QLabel("Minecraft Java • Ready")
        self.hero_heading.setStyleSheet("font-size: 20px; font-weight: 800; color: #ffffff;")
        self.hero_heading.setWordWrap(True)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        self.chip_loader = QLabel("Fabric Loader")
        self.chip_loader.setObjectName("summaryChip")
        self.chip_ram = QLabel("4 GB RAM")
        self.chip_ram.setObjectName("summaryChip")
        self.chip_mode = QLabel("Offline Mode")
        self.chip_mode.setObjectName("summaryChip")
        chips_row.addWidget(self.chip_loader)
        chips_row.addWidget(self.chip_ram)
        chips_row.addWidget(self.chip_mode)
        chips_row.addStretch(1)

        hero_right.addWidget(kicker)
        hero_right.addWidget(self.hero_heading)
        hero_right.addLayout(chips_row)
        hero_row.addLayout(hero_right, 1)
        return hero

    def _play_page(self) -> QWidget:
        left_card = QFrame()
        left_card.setObjectName("panelCard")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(16, 12, 16, 12)
        left_layout.setSpacing(8)

        section_head = QHBoxLayout()
        section = QLabel("⚡  ENGINE & PROFILE SETUP")
        section.setObjectName("sectionTitle")
        section_head.addWidget(section)
        section_head.addStretch(1)
        self.new_profile = QPushButton("+")
        self.new_profile.setObjectName("iconButton")
        self.new_profile.setToolTip("New profile")
        self.rename_profile = QPushButton("✎")
        self.rename_profile.setObjectName("iconButton")
        self.rename_profile.setToolTip("Rename profile")
        self.delete_profile = QPushButton("✕")
        self.delete_profile.setObjectName("iconButton")
        self.delete_profile.setToolTip("Delete profile")
        for button in (self.new_profile, self.rename_profile, self.delete_profile):
            section_head.addWidget(button)
        left_layout.addLayout(section_head)

        form = QGridLayout()
        form.setVerticalSpacing(7)
        form.setHorizontalSpacing(8)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)

        form.addWidget(self._field_label("Profile preset"), 0, 0)
        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("profileCombo")
        form.addWidget(self.profile_combo, 0, 1, 1, 3)

        form.addWidget(self._field_label("Username"), 1, 0)
        self.username = QLineEdit(str(self.config.get("username", "Player")))
        self.username.setMaxLength(16)
        form.addWidget(self.username, 1, 1)

        form.addWidget(self._field_label("Version"), 1, 2)
        version_cell = QHBoxLayout()
        version_cell.setSpacing(6)
        self.version_combo = QComboBox()
        self.refresh_button = QPushButton("↻")
        self.refresh_button.setObjectName("iconButton")
        self.refresh_button.setToolTip("Refresh version list")
        self.refresh_button.setFixedWidth(34)
        version_cell.addWidget(self.version_combo, 1)
        version_cell.addWidget(self.refresh_button)
        form.addLayout(version_cell, 1, 3)

        form.addWidget(self._field_label("Loader"), 2, 0)
        pills = QHBoxLayout()
        pills.setSpacing(6)
        self.loader_combo = QComboBox()
        self.loader_combo.addItems(list(LOADERS))
        self.loader_combo.hide()
        # Kept (hidden) because profile logic still stores a preferred loader version.
        self.loader_version_combo = QComboBox(left_card)
        self.loader_version_combo.hide()
        self.loader_pills: dict[str, QPushButton] = {}
        for name in LOADERS:
            pill = QPushButton(name)
            pill.setObjectName("loaderPill")
            pill.setCheckable(True)
            pill.setAutoExclusive(True)
            pill.clicked.connect(lambda _checked, loader=name: self._select_loader_pill(loader))
            pills.addWidget(pill)
            self.loader_pills[name] = pill
        self.loader_pills["Fabric"].setChecked(True)
        form.addLayout(pills, 2, 1, 1, 3)

        form.addWidget(self._field_label("RAM"), 3, 0)
        ram_row = QHBoxLayout()
        ram_row.setSpacing(8)
        self.ram_slider = QSlider(Qt.Orientation.Horizontal)
        self.ram_slider.setRange(1, 16)
        self.ram_label = QLabel("2 GB")
        self.ram_label.setObjectName("ramBadge")
        self.ram_label.setFixedSize(56, 28)
        self.ram_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ram_row.addWidget(self.ram_slider, 1)
        ram_row.addWidget(self.ram_label)
        form.addLayout(ram_row, 3, 1, 1, 3)

        form.addWidget(self._field_label("Folder"), 4, 0)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        self.folder_label = QLabel(str(self.mc_dir))
        self.folder_label.setObjectName("folderPath")
        self.folder_label.setMinimumWidth(180)
        self.choose_folder = QPushButton("Change")
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(self.choose_folder)
        form.addLayout(folder_row, 4, 1, 1, 3)
        left_layout.addLayout(form)
        self._update_folder_label()

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.install_button = QPushButton("Install / Update")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        action_row.addWidget(self.install_button)
        action_row.addWidget(self.stop_button)
        action_row.addStretch(1)
        left_layout.addLayout(action_row)

        return left_card

    def _right_spec_card(self) -> QFrame:
        right_card = QFrame()
        right_card.setObjectName("panelCard")
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(16, 12, 16, 12)
        right_layout.setSpacing(8)

        spec_head = QHBoxLayout()
        spec_title = QLabel("LAUNCH SPEC")
        spec_title.setObjectName("sectionTitle")
        self.summary_status = QLabel("Install required")
        self.summary_status.setObjectName("summaryChip")
        spec_head.addWidget(spec_title)
        spec_head.addStretch(1)
        spec_head.addWidget(self.summary_status)
        right_layout.addLayout(spec_head)

        def stat_row(key: str, color: str) -> QLabel:
            row = QHBoxLayout()
            key_label = QLabel(key)
            key_label.setObjectName("fieldLabel")
            value = QLabel("—")
            value.setObjectName(color)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(key_label)
            row.addStretch(1)
            row.addWidget(value)
            right_layout.addLayout(row)
            return value

        self.summary_version = stat_row("Release version", "valueRed")
        self.summary_loader = stat_row("Engine / loader", "valueFrost")
        self.summary_ram = stat_row("Memory heap", "valueRed")

        quick = QGridLayout()
        quick.setSpacing(6)
        self.mods_button = QPushButton(" Mods")
        self.mods_button.setIcon(svg_icon("mods", "#FB7185", 15))
        self.skin_button = QPushButton(" Skin")
        self.skin_button.setIcon(svg_icon("skins", "#38BDF8", 15))
        self.backup_button = QPushButton(" Backups")
        self.backup_button.setIcon(svg_icon("backups", "#FB7185", 15))
        self.open_button = QPushButton(" Open folder")
        self.open_button.setIcon(svg_icon("folder", "#38BDF8", 15))
        for btn in (self.mods_button, self.skin_button, self.backup_button, self.open_button):
            btn.setIconSize(QSize(15, 15))
            btn.setFixedHeight(30)
        quick.addWidget(self.mods_button, 0, 0)
        quick.addWidget(self.skin_button, 0, 1)
        quick.addWidget(self.backup_button, 1, 0)
        quick.addWidget(self.open_button, 1, 1)
        right_layout.addLayout(quick)
        right_layout.addSpacing(4)

        activity_title = QLabel("SESSION ACTIVITY")
        activity_title.setObjectName("sectionTitle")
        right_layout.addWidget(activity_title)
        right_layout.addWidget(PulseWidget(self))
        right_layout.addSpacing(10)

        right_layout.addStretch(1)

        shield = QLabel(
            "<b>Zero Telemetry Verified</b><br/>"
            "Strict official Mojang / Fabric / Forge hosts only."
        )
        shield.setObjectName("valueFrost")
        shield.setWordWrap(True)
        right_layout.addWidget(shield)
        return right_card

    def _voice_page(self) -> QWidget:
        card = QFrame()
        card.setObjectName("panelCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("MCVoice Squad Voice Room")
        title.setObjectName("sectionTitle")
        self.vc_room_label = QLabel("Not connected")
        self.vc_room_label.setStyleSheet("color: #F8FAFC; font-weight: 800; font-size: 14px;")
        self.vc_status_chip = QLabel("● 0/8 • Public")
        self.vc_status_chip.setObjectName("summaryChip")
        head.addWidget(title)
        head.addWidget(self.vc_room_label)
        head.addStretch(1)
        head.addWidget(self.vc_status_chip)
        cl.addLayout(head)

        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        self.vc_server_label = QLabel("Server: —")
        self.vc_server_label.setObjectName("valueFrost")
        self.vc_code_input = QLineEdit()
        self.vc_code_input.setPlaceholderText("Paste mcvoice:// link or Room PIN / Code")
        self.vc_join_btn = QPushButton("Join VC")
        self.vc_join_btn.setIcon(svg_icon("link", "#38BDF8", 14))
        self.vc_join_btn.clicked.connect(self._join_vc_by_code)
        info_row.addWidget(self.vc_server_label)
        info_row.addSpacing(8)
        info_row.addWidget(self.vc_code_input, 1)
        info_row.addWidget(self.vc_join_btn)
        cl.addLayout(info_row)

        self.vc_tiles_frame = QFrame()
        self.vc_tiles_frame.setStyleSheet(
            "QFrame { background: #0B0D11; border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; }"
        )
        self.vc_tiles_grid = QGridLayout(self.vc_tiles_frame)
        self.vc_tiles_grid.setContentsMargins(12, 12, 12, 12)
        self.vc_tiles_grid.setSpacing(10)
        cl.addWidget(self.vc_tiles_frame, 1)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)
        self.vc_mute_btn = QPushButton(f"Mute Mic ({self._vc_hotkey})")
        self.vc_mute_btn.setIcon(svg_icon("mic", "#38BDF8", 15))
        self.vc_mute_btn.clicked.connect(self._toggle_vc_mute)

        self.vc_deaf_btn = QPushButton("Deafen")
        self.vc_deaf_btn.setIcon(svg_icon("voice", "#FB7185", 15))
        self.vc_deaf_btn.clicked.connect(self._toggle_vc_deafen)

        self.vc_copy_invite_btn = QPushButton("Copy Invite Link")
        self.vc_copy_invite_btn.setIcon(svg_icon("link", "#38BDF8", 15))
        self.vc_copy_invite_btn.clicked.connect(self._copy_vc_invite)

        self.vc_leave_btn = QPushButton("Leave VC")
        self.vc_leave_btn.setIcon(svg_icon("phone-off", "#FB7185", 15))
        self.vc_leave_btn.clicked.connect(self._leave_vc)

        self.vc_close_room_btn = QPushButton("Close Room")
        self.vc_close_room_btn.setIcon(svg_icon("x-circle", "#F43F5E", 15))
        self.vc_close_room_btn.setStyleSheet(
            "QPushButton { background: rgba(244,63,94,0.16); color: #FB7185; "
            "border: 1px solid rgba(244,63,94,0.45); border-radius: 8px; padding: 6px 10px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(244,63,94,0.28); }"
        )
        self.vc_close_room_btn.clicked.connect(self._close_vc_room)
        self.vc_close_room_btn.setVisible(False)

        self.vc_overlay_chk = QCheckBox("Mini HUD")
        self.vc_overlay_chk.setChecked(self._vc_overlay_enabled)
        self.vc_overlay_chk.toggled.connect(self._toggle_vc_overlay)

        ctrl_row.addWidget(self.vc_mute_btn)
        ctrl_row.addWidget(self.vc_deaf_btn)
        ctrl_row.addWidget(self.vc_copy_invite_btn)
        ctrl_row.addWidget(self.vc_leave_btn)
        ctrl_row.addWidget(self.vc_close_room_btn)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self.vc_overlay_chk)
        cl.addLayout(ctrl_row)

        return card

    def _mods_page(self) -> QWidget:
        from .mods_dialog import ModsPanel

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)
        title = QLabel("<h2 style='margin:0;'>Mods Manager</h2>")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        self.mods_panel = ModsPanel(self.mc_dir, self)
        layout.addWidget(self.mods_panel, 1)
        return page

    def _skins_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(10)
        title = QLabel("<h2 style='margin:0;'>Offline Skin Studio</h2>")
        title.setObjectName("sectionTitle")
        note = QLabel(
            "Apply a local PNG skin for your offline player. The previous skin is "
            "copied into <code>skins/backup/</code> — nothing is deleted."
        )
        note.setWordWrap(True)
        note.setObjectName("hintText")
        button = QPushButton("Apply offline skin (.PNG)")
        button.setObjectName("loaderPill")
        button.setCheckable(False)
        button.clicked.connect(self.open_skin_dialog)
        card_layout.addWidget(title)
        card_layout.addWidget(note)
        card_layout.addWidget(button)
        card_layout.addStretch(1)
        layout.addWidget(card)
        return page

    def _backups_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(10)
        title = QLabel("<h2 style='margin:0;'>World Backups</h2>")
        title.setObjectName("sectionTitle")
        note = QLabel(
            "Create timestamped ZIP snapshots of your worlds in "
            "<code>.minecraft/backups/</code>. Original worlds are never modified."
        )
        note.setWordWrap(True)
        note.setObjectName("hintText")
        button = QPushButton("Create ZIP backup")
        button.setObjectName("loaderPill")
        button.setCheckable(False)
        button.clicked.connect(self.open_backup_dialog)
        card_layout.addWidget(title)
        card_layout.addWidget(note)
        card_layout.addWidget(button)
        card_layout.addStretch(1)
        layout.addWidget(card)
        return page

    def _settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(10)
        title = QLabel("<h2 style='margin:0;'>Settings & Flags</h2>")
        title.setObjectName("sectionTitle")
        self.settings_button = QPushButton("Profile settings — Java path & JVM args")
        self.settings_button.clicked.connect(self.open_profile_settings)
        theme_toggle = QPushButton("Switch dark / light theme")
        theme_toggle.clicked.connect(self.toggle_theme)
        protocol_button = QPushButton("Allow MCVoice links (register mcvoice://)")
        protocol_button.clicked.connect(lambda: self.toggle_mcvoice_protocol(True))
        unregister_button = QPushButton("Remove MCVoice link registration")
        unregister_button.clicked.connect(lambda: self.toggle_mcvoice_protocol(False))
        self.public_key_edit = QLineEdit()
        self.public_key_edit.setPlaceholderText("Paste MCVoice public key (PEM) for offline token verify")
        save_key = QPushButton("Save public key")
        save_key.clicked.connect(self._save_public_key_from_ui)

        hk_row = QHBoxLayout()
        hk_label = QLabel("Global Mute Hotkey (Fullscreen):")
        hk_label.setObjectName("fieldLabel")
        self.hotkey_combo = QComboBox()
        self.hotkey_combo.addItems(list(HOTKEY_VK_MAP.keys()))
        self.hotkey_combo.setCurrentText(self._vc_hotkey)
        self.hotkey_combo.currentTextChanged.connect(self._on_hotkey_changed)
        hk_row.addWidget(hk_label)
        hk_row.addWidget(self.hotkey_combo)

        self.settings_overlay_chk = QCheckBox("Enable In-Game Mini Voice Overlay (Always-On-Top)")
        self.settings_overlay_chk.setChecked(self._vc_overlay_enabled)
        self.settings_overlay_chk.toggled.connect(self._toggle_vc_overlay)

        note = QLabel(
            "Each profile can keep its own Java executable and JVM arguments. "
            "Theme, hotkey, and overlay preferences are saved in config.json."
        )
        note.setWordWrap(True)
        note.setObjectName("hintText")
        card_layout.addWidget(title)
        card_layout.addWidget(self.settings_button)
        card_layout.addWidget(theme_toggle)
        card_layout.addWidget(protocol_button)
        card_layout.addWidget(unregister_button)
        card_layout.addLayout(hk_row)
        card_layout.addWidget(self.settings_overlay_chk)
        card_layout.addWidget(self.public_key_edit)
        card_layout.addWidget(save_key)
        card_layout.addWidget(note)
        card_layout.addStretch(1)
        layout.addWidget(card)
        return page

    def switch_tab(self, key: str) -> None:
        order = ("play", "voice", "mods", "skins", "backups", "settings")
        if key not in order:
            return
        self.stack.setCurrentIndex(order.index(key))
        button = self.nav_buttons.get(key)
        if button is not None:
            button.setChecked(True)

    def toggle_console(self) -> None:
        visible = not self.console_drawer.isVisible()
        self.console_drawer.setVisible(visible)
        if visible:
            self._position_console()
            self.console_drawer.raise_()

    def _position_console(self) -> None:
        central = self.centralWidget()
        if central is None:
            return
        height = 250
        self.console_drawer.setGeometry(0, central.height() - height, central.width(), height)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt callback
        super().resizeEvent(event)
        if self.console_drawer.isVisible():
            self._position_console()

    def _select_loader_pill(self, loader: str) -> None:
        if self.loader_combo.currentText() != loader:
            self.loader_combo.setCurrentText(loader)
        self._sync_loader_pills()

    def _sync_loader_pills(self) -> None:
        current = self.loader_combo.currentText()
        for name, button in self.loader_pills.items():
            button.setChecked(name == current)

    def _update_folder_label(self) -> None:
        text = str(self.mc_dir)
        metrics = QFontMetrics(self.folder_label.font())
        self.folder_label.setText(
            metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, 300)
        )
        self.folder_label.setToolTip(text)

    def set_status(self, message: str, level: str = "auto") -> None:
        self.status.setText(message)
        self._status_message = message
        if level == "auto":
            lowered = message.lower()
            if any(word in lowered for word in ("error", "failed", "could not")):
                level = "error"
            elif any(
                word in lowered
                for word in ("ready", "loaded", "installed", "complete", "passed", "code 0")
            ):
                level = "success"
            elif any(
                word in lowered
                for word in ("stopping", "exited", "fetching", "installing", "running", "verifying")
            ):
                level = "warning"
            else:
                level = "info"
        colors = (
            {
                "info": "#2563eb",
                "success": "#059669",
                "warning": "#b45309",
                "error": "#dc2626",
            }
            if self.theme == "light"
            else {
                "info": "#5b9bf7",
                "success": "#6fd39b",
                "warning": "#e5c46b",
                "error": "#f48771",
            }
        )
        self._status_level = level
        self.status_dot.setStyleSheet(f"color: {colors.get(level, colors['info'])};")

    def handle_deep_link(self, url: str) -> None:
        """Verify an MCVoice link offline, show consent card, then launch."""
        try:
            invite = verify_token(parse_deep_link(url))
        except Exception as error:  # noqa: BLE001 - surfaced in log/toast
            self.log(f"[!] MCVoice link rejected: {error}", "error")
            self.show_error(f"MCVoice link rejected: {error}")
            return

        dialog = LaunchInviteDialog(invite, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.accepted_invite:
            self.log("MCVoice invite dismissed.")
            return
        mark_seen(invite.jti)

        profile_name = f"MCVoice: {invite.room_name}"
        profile = next(
            (item for item in self.profile_data["profiles"] if item["name"] == profile_name),
            None,
        )
        if profile is None:
            profile = make_profile(
                profile_name,
                invite.mc_version,
                invite.loader,
                invite.loader_version,
                self.ram_slider.value(),
            )
            upsert_profile(self.profile_data, profile)
        self.profile_data["active_id"] = profile["id"]
        self._save_profiles()
        self._populate_profiles()
        self._apply_profile(profile["id"], fetch_loaders=False)
        self.offline_badge.setText("● MCVOICE LINKED")
        if hasattr(self, "chip_mode"):
            self.chip_mode.setText("MCVoice Linked")
        self._vc_connected = True
        self._vc_room_name = invite.room_name
        self._vc_server = f"{invite.server}:{invite.port}"
        self._vc_participants = [
            {"name": self.username.text().strip() or "Player", "speaking": True, "muted": self._vc_muted},
        ]
        self._sync_vc_ui()
        self.log(f"MCVoice profile ready: {profile_name}", "success")

        version_id = (
            invite.mc_version
            if invite.loader == "Vanilla"
            else loader_version_id(invite.loader, invite.mc_version, invite.loader_version)
        )
        if self.is_installed(version_id):
            self._launch_mcvoice_invite(version_id, invite)
            return

        self.set_busy(True)
        self.progress.setValue(0)
        self.set_status(f"Installing {version_id} for {invite.room_name} ...")
        worker = InstallWorker(
            version_id,
            self.mc_dir,
            loader=invite.loader,
            minecraft_version=invite.mc_version,
            loader_version=invite.loader_version,
            parent=self,
        )
        worker.progress.connect(
            lambda value, label: (
                self.progress.setValue(value),
                self.set_status(label),
            )
        )
        worker.log.connect(self.log)
        worker.done.connect(
            lambda ok, msg: self._on_mcvoice_install_done(ok, msg, version_id, invite)
        )
        self.install_worker = worker
        worker.start()

    def _on_mcvoice_install_done(self, ok: bool, message: str, version_id: str, invite) -> None:
        self._on_install_done(ok, message)
        if ok:
            self._launch_mcvoice_invite(version_id, invite)
        else:
            self.show_error(f"Install failed: {message}")

    def _launch_mcvoice_invite(self, version_id: str, invite) -> None:
        name = self.username.text().strip() or "Player"
        self.set_busy(True)
        self.stop_button.setEnabled(True)
        self.set_status(f"Running {version_id} for {invite.room_name} ...")
        worker = LaunchWorker(
            version_id,
            self._ms_account.ign if self._ms_account else name,
            self.ram_slider.value(),
            self.mc_dir,
            extra_game_args=launch_args(invite),
            auth_uuid=self._ms_account.uuid if self._ms_account else "",
            access_token=self._ms_account.access_token if self._ms_account else "",
            user_type="msa" if self._ms_account else "mojang",
            parent=self,
        )
        worker.log.connect(self.log)
        worker.finished.connect(self._on_game_finished)
        self.launch_worker = worker
        self.local_bridge.mc_running = True
        self.local_bridge.send_action({"type": "game_started", "version": version_id})
        worker.start()

    def _save_public_key_from_ui(self) -> None:
        pem = self.public_key_edit.text().strip()
        if not pem or "BEGIN PUBLIC KEY" not in pem:
            self.show_error("PEM public key daalein (BEGIN PUBLIC KEY ... END PUBLIC KEY).")
            return
        try:
            save_public_key(pem, "mcvoice-dev-1")
            self.log("MCVoice public key saved for offline verification.", "success")
        except OSError as error:
            self.show_error(f"Could not save public key: {error}")

    def _apply_mcvoice_protocol(self, enabled: bool, silent: bool = False) -> None:
        if not enabled:
            ok, message = unregister_protocol()
        elif getattr(sys, "frozen", False):
            ok, message = register_protocol(Path(sys.executable), True)
        else:
            exe = Path(sys.executable)
            pythonw = exe.with_name("pythonw.exe")
            main_py = Path(__file__).resolve().parents[2] / "main.py"
            ok, message = register_protocol(
                pythonw if pythonw.exists() else exe,
                True,
                script_path=main_py if main_py.exists() else None,
            )
        if not silent:
            self.log(f"MCVoice protocol: {message}", "success" if ok else "error")

    def toggle_mcvoice_protocol(self, enabled: bool) -> None:
        self._apply_mcvoice_protocol(enabled, silent=False)

    def _connect_signals(self) -> None:
        self.refresh_button.clicked.connect(self.refresh_versions)
        self.install_button.clicked.connect(self.install)
        self.play_button.clicked.connect(self.play)
        self.stop_button.clicked.connect(self.stop_game)
        self.mods_button.clicked.connect(lambda: self.switch_tab("mods"))
        self.open_button.clicked.connect(self.open_folder)
        self.choose_folder.clicked.connect(self.change_folder)
        self.new_profile.clicked.connect(self.create_profile)
        self.rename_profile.clicked.connect(self.rename_current_profile)
        self.delete_profile.clicked.connect(self.delete_current_profile)
        self.profile_combo.currentIndexChanged.connect(self.on_profile_changed)
        self.version_combo.currentTextChanged.connect(self.on_version_changed)
        self.loader_combo.currentTextChanged.connect(self.on_loader_changed)
        self.loader_combo.currentTextChanged.connect(self._sync_loader_pills)
        self.loader_version_combo.currentTextChanged.connect(self._on_field_changed)
        self.ram_slider.valueChanged.connect(self._on_ram_changed)
        self.theme_button.clicked.connect(self.toggle_theme)
        self.skin_button.clicked.connect(self.open_skin_dialog)
        self.backup_button.clicked.connect(self.open_backup_dialog)

    # --------------------------------------------------------------- config
    def _load_config(self) -> dict:
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_config(self) -> None:
        data = {
            "username": self.username.text().strip() or "Player",
            "ram": self.ram_slider.value(),
            "version": self.current_version(),
            "loader": self.selected_loader(),
            "loader_version": self.loader_version_combo.currentText(),
            "game_dir": str(self.mc_dir),
            "theme": self.theme,
            "vc_hotkey": self._vc_hotkey,
            "vc_overlay_enabled": self._vc_overlay_enabled,
        }
        try:
            CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as error:
            self.log(f"Could not save config: {error}", "error")

    def _save_profiles(self) -> None:
        try:
            save_profiles(self.profile_data, PROFILES_PATH)
        except OSError as error:
            self.log(f"Could not save profiles: {error}", "error")

    # --------------------------------------------------------------- logger
    def log(self, message: str, level: str = "auto") -> None:
        if level == "auto":
            lowered = message.lower()
            if any(marker in lowered for marker in ("exception", "failed", "error", "[!]")):
                level = "error"
            elif any(marker in lowered for marker in ("complete", "installed", "passed", "ready")):
                level = "success"
            elif "warn" in lowered:
                level = "warning"
            else:
                level = "info"
        colors = (
            {
                "info": "#334155",
                "success": "#047857",
                "warning": "#b45309",
                "error": "#b91c1c",
            }
            if self.theme == "light"
            else {
                "info": "#d7dae0",
                "success": "#6fd39b",
                "warning": "#e5c46b",
                "error": "#f48771",
            }
        )
        color = colors.get(level, colors["info"])
        safe = html.escape(message).replace("\n", "<br>")
        self.log_view.appendHtml(f'<span style="color:{color}">{safe}</span>')
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    # -------------------------------------------------------------- helpers
    def current_version(self) -> str:
        return self.version_combo.currentText()

    def selected_loader(self) -> str:
        return self.loader_combo.currentText()

    def loader_params(self) -> tuple[str, str] | None:
        if self.selected_loader() == "Vanilla":
            return None
        minecraft_version = self.current_version()
        loader_version = self.loader_version_combo.currentText()
        if not minecraft_version or not loader_version:
            return None
        return minecraft_version, loader_version

    def target_version_id(self) -> str:
        params = self.loader_params()
        if params:
            return loader_version_id(self.selected_loader(), *params)
        return self.current_version()

    def is_installed(self, version_id: str) -> bool:
        return bool(version_id) and is_version_installed(version_id, self.mc_dir)

    def update_play_button(self) -> None:
        needs_version = self.selected_loader() != "Vanilla"
        ready = bool(self.loader_version_combo.currentText()) if needs_version else True
        installed = ready and self.is_installed(self.target_version_id())
        self.play_button.setEnabled(installed)
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        if not hasattr(self, "summary_version"):
            return
        self.summary_version.setText(self.current_version() or "—")
        loader = self.selected_loader()
        if loader != "Vanilla" and self.loader_version_combo.currentText():
            loader = f"{loader} {self.loader_version_combo.currentText()}"
        self.summary_loader.setText(loader)
        ram_text = f"{self.ram_slider.value()} GB"
        self.summary_ram.setText(ram_text)
        self.ram_label.setText(ram_text)
        self.memory_line.setText(f"{ram_text} Memory")

        player = self.username.text().strip() or "Player"
        self.player_line.setText(player)
        self.player_badge.setText(player)
        self.avatar.setText(player[:1].upper())
        self.version_line.setText(f"Minecraft {self.current_version() or '—'} ({loader})")
        if hasattr(self, "hero_heading"):
            self.hero_heading.setText(f"Minecraft Java {self.current_version() or '—'} • {loader}")
        if hasattr(self, "chip_loader"):
            self.chip_loader.setText(f"{self.selected_loader()} Loader")
        if hasattr(self, "chip_ram"):
            self.chip_ram.setText(f"{ram_text} RAM")
        self._sync_loader_pills()

        installed = self.is_installed(self.target_version_id())
        self.summary_status.setText("Ready to play" if installed else "Install required")
        if self.theme == "light":
            palette = (
                ("#ffe4e6", "#E11D48", "#9f1239"),
                ("#f0f9ff", "#38BDF8", "#0369a1"),
            )
        else:
            palette = (
                ("#261117", "#E11D48", "#FB7185"),
                ("#0D0E13", "#38BDF8", "#E0F2FE"),
            )
        background, border, foreground = palette[0 if installed else 1]
        self.summary_status.setStyleSheet(
            f"QLabel#summaryChip {{ background: {background}; "
            f"border: 1px solid {border}; color: {foreground}; }}"
        )

    def set_busy(self, busy: bool) -> None:
        enabled = not busy
        self.install_button.setEnabled(enabled)
        self.play_button.setEnabled(enabled and self.is_installed(self.target_version_id()))
        self.refresh_button.setEnabled(enabled)
        self.version_combo.setEnabled(enabled)
        self.loader_combo.setEnabled(enabled)
        self.loader_version_combo.setEnabled(enabled)
        self.profile_combo.setEnabled(enabled)
        for button in (self.new_profile, self.rename_profile, self.delete_profile):
            button.setEnabled(enabled)

    def show_error(self, message: str) -> None:
        self.set_status("Error")
        QMessageBox.critical(self, "MiniLauncher", message)

    # ------------------------------------------------------------- profiles
    def _populate_profiles(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for profile in self.profile_data["profiles"]:
            self.profile_combo.addItem(profile["name"], profile["id"])
        active_id = str(self.profile_data["active_id"])
        index = self.profile_combo.findData(active_id)
        if index >= 0:
            self.profile_combo.setCurrentIndex(index)
        self.profile_combo.blockSignals(False)

    def _apply_profile(self, profile_id: str, fetch_loaders: bool = True) -> None:
        profile = get_profile(self.profile_data, profile_id)
        if profile is None:
            return
        self._applying_profile = True
        self.profile_data["active_id"] = profile_id
        for widget in (self.version_combo, self.loader_combo, self.loader_version_combo):
            widget.blockSignals(True)
        self.ram_slider.blockSignals(True)

        if self.version_combo.count():
            version = str(profile.get("minecraft_version") or "")
            index = self.version_combo.findText(version)
            if index >= 0:
                self.version_combo.setCurrentIndex(index)
            else:
                self.version_combo.setCurrentIndex(0)

        loader = str(profile.get("loader") or "Vanilla")
        if loader in LOADERS:
            self.loader_combo.setCurrentText(loader)
        self.loader_version_combo.clear()
        preferred = str(profile.get("loader_version") or "")
        if preferred:
            self.loader_version_combo.addItem(preferred)

        ram = max(1, min(16, int(profile.get("ram") or 2)))
        self.ram_slider.setValue(ram)
        self.ram_label.setText(f"{ram} GB")

        for widget in (self.version_combo, self.loader_combo, self.loader_version_combo):
            widget.blockSignals(False)
        self.ram_slider.blockSignals(False)
        self._applying_profile = False
        self._save_profiles()
        self.update_play_button()
        if fetch_loaders and loader != "Vanilla":
            self.refresh_loader_versions()

    def _save_current_profile(self) -> None:
        if self._applying_profile:
            return
        profile = active_profile(self.profile_data)
        if profile is None:
            return
        profile["minecraft_version"] = self.current_version()
        profile["loader"] = self.selected_loader()
        profile["loader_version"] = self.loader_version_combo.currentText()
        profile["ram"] = self.ram_slider.value()
        upsert_profile(self.profile_data, profile)
        self._save_profiles()

    def on_profile_changed(self, index: int) -> None:
        profile_id = str(self.profile_combo.itemData(index) or "")
        if profile_id:
            self._apply_profile(profile_id)

    def create_profile(self) -> None:
        from PyQt6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "New profile", "Profile name:")
        if not ok or not name.strip():
            return
        profile = make_profile(
            name.strip(),
            self.current_version(),
            self.selected_loader(),
            self.loader_version_combo.currentText(),
            self.ram_slider.value(),
        )
        upsert_profile(self.profile_data, profile)
        self.profile_data["active_id"] = profile["id"]
        self._save_profiles()
        self._populate_profiles()
        self.log(f"Created profile: {profile['name']}", "success")

    def rename_current_profile(self) -> None:
        from PyQt6.QtWidgets import QInputDialog

        profile = active_profile(self.profile_data)
        if profile is None:
            return
        name, ok = QInputDialog.getText(
            self, "Rename profile", "New name:", text=profile["name"]
        )
        if not ok or not name.strip():
            return
        profile["name"] = name.strip()
        upsert_profile(self.profile_data, profile)
        self._save_profiles()
        self._populate_profiles()

    def delete_current_profile(self) -> None:
        profile = active_profile(self.profile_data)
        if profile is None:
            return
        if len(self.profile_data["profiles"]) == 1:
            self.show_error("At least one profile must remain.")
            return
        answer = QMessageBox.question(
            self,
            "Delete profile",
            f"Delete profile '{profile['name']}'? Game files are not touched.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        remove_profile(self.profile_data, profile["id"])
        self._save_profiles()
        self._populate_profiles()
        self._apply_profile(str(self.profile_data["active_id"]))

    def _on_ram_changed(self, value: int) -> None:
        self.ram_label.setText(f"{value} GB")
        self._save_current_profile()

    def _on_field_changed(self, _text: str) -> None:
        self._save_current_profile()
        self.update_play_button()

    # ------------------------------------------------------------- versions
    def refresh_versions(self) -> None:
        self.set_busy(True)
        self.set_status("Fetching version list...")
        self.log("Fetching release list from Mojang ...")
        worker = ManifestWorker(self)
        worker.result.connect(self._on_manifest)
        worker.error.connect(self._on_manifest_error)
        self.manifest_worker = worker
        worker.start()

    def _on_manifest(self, versions: list[str]) -> None:
        self.version_combo.blockSignals(True)
        self.version_combo.clear()
        self.version_combo.addItems(versions)
        self.version_combo.blockSignals(False)

        profile = active_profile(self.profile_data)
        preferred = str(profile.get("minecraft_version") or "") if profile else ""
        if preferred in versions:
            self.version_combo.setCurrentText(preferred)
        self.set_busy(False)
        self.update_play_button()
        self.set_status("Ready")
        self.log(f"Loaded {len(versions)} releases.", "success")
        self._populate_profiles()
        self.refresh_loader_versions()

    def on_version_changed(self, _text: str) -> None:
        if self._applying_profile or not self.version_combo.count():
            return
        self._save_current_profile()
        self.refresh_loader_versions()
        self.update_play_button()

    def on_loader_changed(self, _text: str) -> None:
        if self._applying_profile:
            return
        # Never keep a version from the previous loader (e.g. Forge 66.1.9
        # must not be reused as a Fabric loader version).
        self.loader_version_combo.clear()
        self._save_current_profile()
        self.refresh_loader_versions()
        self.update_play_button()

    def refresh_loader_versions(self) -> None:
        loader = self.selected_loader()
        if loader == "Vanilla":
            self.loader_version_combo.clear()
            return
        minecraft_version = self.current_version()
        if not minecraft_version:
            return
        self.set_status(f"Fetching {loader} loader versions ...")
        worker = LoaderWorker(loader, minecraft_version, self)
        worker.result.connect(self._on_loader_versions)
        worker.error.connect(self._on_loader_error)
        self.loader_worker = worker
        worker.start()

    def _on_loader_versions(self, versions: list[str]) -> None:
        self.loader_version_combo.blockSignals(True)
        self.loader_version_combo.clear()
        self.loader_version_combo.addItems(versions)
        profile = active_profile(self.profile_data)
        preferred = str(profile.get("loader_version") or "") if profile else ""
        if preferred in versions:
            self.loader_version_combo.setCurrentText(preferred)
        self.loader_version_combo.blockSignals(False)
        self.set_status("Ready")
        self._save_current_profile()
        self.update_play_button()

    def _on_loader_error(self, message: str) -> None:
        self.set_status(f"Could not load {self.selected_loader()} versions")
        self.log(f"[!] {self.selected_loader()} loader list: {message}", "error")
        self.loader_version_combo.clear()
        self._save_current_profile()
        self.update_play_button()

    def _on_manifest_error(self, message: str) -> None:
        self.set_busy(False)
        installed = local_versions(self.mc_dir)
        if installed:
            self.version_combo.blockSignals(True)
            self.version_combo.clear()
            self.version_combo.addItems(installed)
            profile = active_profile(self.profile_data)
            preferred = str(profile.get("minecraft_version") or "") if profile else ""
            if preferred in installed:
                self.version_combo.setCurrentText(preferred)
            self.version_combo.blockSignals(False)
            self.log(
                f"Offline: showing {len(installed)} locally installed version(s).",
                "warning",
            )
            self.set_status("Offline mode — local versions only", "warning")
            self._populate_profiles()
            self.refresh_loader_versions()
        else:
            self.show_error(f"Could not load versions: {message}")
            self.log(f"[!] {message}", "error")

    # -------------------------------------------------------------- actions
    def install(self) -> None:
        if not self.current_version():
            self.show_error("Select a Minecraft version first.")
            return
        if self.selected_loader() != "Vanilla" and not self.loader_version_combo.currentText():
            self.show_error(f"Select a {self.selected_loader()} loader version first.")
            return
        version_id = self.target_version_id()
        if not version_id:
            self.show_error("Select a version and loader first.")
            return
        params = self.loader_params()
        self.set_busy(True)
        self.progress.setValue(0)
        self.set_status(f"Installing {version_id} ...")
        worker = InstallWorker(
            version_id,
            self.mc_dir,
            loader=self.selected_loader(),
            minecraft_version=params[0] if params else self.current_version(),
            loader_version=params[1] if params else "",
            parent=self,
        )
        worker.progress.connect(
            lambda value, label: (
                self.progress.setValue(value),
                self.set_status(label),
            )
        )
        worker.log.connect(self.log)
        worker.done.connect(self._on_install_done)
        self.install_worker = worker
        worker.start()

    def _on_install_done(self, success: bool, message: str) -> None:
        self.set_busy(False)
        self.progress.setValue(100 if success else 0)
        self.set_status("Ready" if success else "Install failed")
        self.log(message, "success" if success else "error")
        self.update_play_button()

    def play(self) -> None:
        version_id = self.target_version_id()
        name = self.username.text().strip() or "Player"
        if not version_id:
            self.show_error("Select a version first.")
            return
        if len(name) < 3:
            self.show_error("Username must be at least 3 characters.")
            return
        if not self.is_installed(version_id):
            self.show_error("Install this version before playing.")
            return

        profile = active_profile(self.profile_data) or {}
        java_path = str(profile.get("java_path") or "")
        jvm_args = str(profile.get("jvm_args") or "")
        if java_path and not Path(java_path).exists():
            self.show_error(f"Java not found: {java_path}\nUpdate it in Profile settings.")
            return

        self._save_config()
        self.set_busy(True)
        self.stop_button.setEnabled(True)
        self.set_status(f"Running {version_id} as {name} ...")
        if java_path:
            self.log(f"Using profile Java: {java_path}")
        worker = LaunchWorker(
            version_id,
            self._ms_account.ign if self._ms_account else name,
            self.ram_slider.value(),
            self.mc_dir,
            java_path=java_path,
            jvm_args=jvm_args,
            auth_uuid=self._ms_account.uuid if self._ms_account else "",
            access_token=self._ms_account.access_token if self._ms_account else "",
            user_type="msa" if self._ms_account else "mojang",
            parent=self,
        )
        worker.log.connect(self.log)
        worker.finished.connect(self._on_game_finished)
        self.launch_worker = worker
        self.local_bridge.mc_running = True
        self.local_bridge.send_action({"type": "game_started", "version": version_id})
        worker.start()

    def _on_game_finished(self, code: int) -> None:
        self.local_bridge.mc_running = False
        self.local_bridge.send_action({"type": "game_exited", "code": code})
        self.set_busy(False)
        self.stop_button.setEnabled(False)
        self.set_status(f"Game exited (code {code})")
        self.log(f"Game process exited with code {code}.", "success" if code == 0 else "warning")

    def stop_game(self) -> None:
        if self.launch_worker is not None:
            self.stop_button.setEnabled(False)
            self.set_status("Stopping game ...")
            self.launch_worker.stop()

    def open_mods(self) -> None:
        dialog = ModsDialog(self.mc_dir, self)
        dialog.exec()

    def toggle_theme(self) -> None:
        from .theme import stylesheet

        self.theme = "light" if self.theme != "light" else "dark"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet(self.theme))
        self.theme_button.setIcon(svg_icon("sun", "#FB7185" if self.theme == "dark" else "#E11D48", 16))
        self.theme_button.setToolTip(
            "Switch to light theme" if self.theme == "dark" else "Switch to dark theme"
        )
        self.set_status(self._status_message, self._status_level)
        self._refresh_summary()
        self._save_config()
        self.log(f"Switched to {self.theme} theme.", "success")

    def _show_welcome(self) -> None:
        dialog = WelcomeDialog(self, str(self.config.get("username") or "Player"))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.username.setText(dialog.username)
            self._save_config()
            self.log(f"Welcome, {dialog.username}!", "success")

    def open_profile_settings(self) -> None:
        profile = active_profile(self.profile_data)
        if profile is None:
            return
        dialog = ProfileSettingsDialog(
            str(profile.get("java_path") or ""),
            str(profile.get("jvm_args") or ""),
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        java_path, jvm_args = dialog.values()
        if java_path and not Path(java_path).exists():
            self.show_error(f"Java not found: {java_path}")
            return
        profile["java_path"] = java_path
        profile["jvm_args"] = jvm_args
        upsert_profile(self.profile_data, profile)
        self._save_profiles()
        self.log("Profile settings saved.", "success")

    def open_skin_dialog(self) -> None:
        dialog = SkinDialog(self.mc_dir, self.username.text().strip() or "Player", self)
        dialog.exec()

    def open_backup_dialog(self) -> None:
        dialog = BackupDialog(self.mc_dir, self)
        dialog.exec()

    def change_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self, "Choose .minecraft folder", str(self.mc_dir)
        )
        if not selected:
            return
        self.mc_dir = Path(selected)
        if hasattr(self, "mods_panel"):
            self.mods_panel.mc_dir = self.mc_dir
            self.mods_panel.refresh()
        self._update_folder_label()
        self.log(f"Game folder changed to: {self.mc_dir}")
        self._save_config()
        self.refresh_versions()

    def open_folder(self) -> None:
        self.mc_dir.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", str(self.mc_dir)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(self.mc_dir)])
            else:
                subprocess.Popen(["xdg-open", str(self.mc_dir)])
        except OSError as error:
            self.log(f"Could not open folder: {error}", "error")

    def _install_global_hotkey(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        if self._hotkey_filter is None:
            self._hotkey_filter = GlobalHotkeyFilter(self._hotkey_id, self._toggle_vc_mute)
            app.installNativeEventFilter(self._hotkey_filter)
        unregister_global_hotkey(int(self.winId()), self._hotkey_id)
        register_global_hotkey(int(self.winId()), self._hotkey_id, self._vc_hotkey)

    def _on_hotkey_changed(self, key_name: str) -> None:
        self._vc_hotkey = key_name or "F8"
        if hasattr(self, "vc_mute_btn"):
            self.vc_mute_btn.setText(f"Unmute Mic ({self._vc_hotkey})" if self._vc_muted else f"Mute Mic ({self._vc_hotkey})")
        self._install_global_hotkey()
        self._save_config()

    def _toggle_vc_overlay(self, enabled: bool) -> None:
        self._vc_overlay_enabled = bool(enabled)
        if hasattr(self, "vc_overlay_chk") and self.vc_overlay_chk.isChecked() != self._vc_overlay_enabled:
            self.vc_overlay_chk.setChecked(self._vc_overlay_enabled)
        if hasattr(self, "settings_overlay_chk") and self.settings_overlay_chk.isChecked() != self._vc_overlay_enabled:
            self.settings_overlay_chk.setChecked(self._vc_overlay_enabled)
        self._sync_vc_ui()
        self._save_config()

    def _sync_vc_ui(self) -> None:
        if hasattr(self, "mcv_pill"):
            self.mcv_pill.setText("● MCV: Connected" if self._vc_connected else "● MCV: Idle")
            self.mcv_pill.setProperty("connected", "true" if self._vc_connected else "false")
            self.mcv_pill.style().unpolish(self.mcv_pill)
            self.mcv_pill.style().polish(self.mcv_pill)
        if hasattr(self, "vc_status_chip"):
            occ = (
                f"{len(self._vc_participants)}/{self._vc_capacity} • {self._vc_visibility}"
                if self._vc_connected
                else "IDLE"
            )
            self.vc_status_chip.setText(f"● {occ}")
        if hasattr(self, "vc_room_label"):
            self.vc_room_label.setText(self._vc_room_name if self._vc_connected else "Not connected")
        if hasattr(self, "vc_server_label"):
            self.vc_server_label.setText(f"Server: {self._vc_server}")
        if hasattr(self, "vc_close_room_btn"):
            self.vc_close_room_btn.setVisible(self._vc_connected and self._vc_is_host_or_mod)
        if hasattr(self, "vc_mute_btn"):
            self.vc_mute_btn.setText(f"Unmute Mic ({self._vc_hotkey})" if self._vc_muted else f"Mute Mic ({self._vc_hotkey})")
            self.vc_mute_btn.setIcon(svg_icon("mic-off" if self._vc_muted else "mic", "#FB7185" if self._vc_muted else "#38BDF8", 15))
        if hasattr(self, "vc_deaf_btn"):
            self.vc_deaf_btn.setText("Undeafen" if self._vc_deafened else "Deafen")
            self.vc_deaf_btn.setIcon(svg_icon("volume-x" if self._vc_deafened else "voice", "#FB7185" if self._vc_deafened else "#38BDF8", 15))
        if hasattr(self, "vc_tiles_grid"):
            while self.vc_tiles_grid.count():
                item = self.vc_tiles_grid.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
            if not self._vc_participants:
                empty = QLabel("No active voice participants — join a room above or click Launch & Play in MCVoice.")
                empty.setObjectName("hintText")
                empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
                empty.setWordWrap(True)
                self.vc_tiles_grid.addWidget(empty, 0, 0)
            else:
                for idx, p in enumerate(self._vc_participants[:8]):
                    name = str(p.get("name") or "Player")
                    speaking = bool(p.get("speaking")) and not bool(p.get("muted"))
                    p_muted = bool(p.get("muted"))
                    role = str(p.get("role") or "").lower()
                    ring_color = (
                        "#F43F5E"
                        if p_muted
                        else ("#10B981" if speaking and idx % 2 == 1 else ("#38BDF8" if speaking else "rgba(255,255,255,0.12)"))
                    )
                    tile = QFrame()
                    tile.setStyleSheet(
                        f"QFrame {{ background: #12141B; border: 2px solid {ring_color}; border-radius: 12px; }}"
                    )
                    tl = QVBoxLayout(tile)
                    tl.setContentsMargins(10, 10, 10, 10)
                    tl.setSpacing(5)
                    av = QLabel(name[:1].upper())
                    av.setFixedSize(42, 42)
                    av.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    av.setStyleSheet(
                        f"background: #1A1D28; border: 2px solid {ring_color}; border-radius: 21px; "
                        "color: #F8FAFC; font-weight: 800; font-size: 16px;"
                    )
                    nm = QLabel(name)
                    nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    nm.setStyleSheet("color: #F8FAFC; font-weight: 700; font-size: 12px; border: none;")
                    tl.addWidget(av, alignment=Qt.AlignmentFlag.AlignCenter)
                    tl.addWidget(nm)
                    if role in ("owner", "host", "mod", "moderator"):
                        badge_txt = "OWNER" if role in ("owner", "host") else "MOD"
                        badge_col = "#F43F5E" if badge_txt == "OWNER" else "#38BDF8"
                        rb = QLabel(badge_txt)
                        rb.setAlignment(Qt.AlignmentFlag.AlignCenter)
                        rb.setStyleSheet(
                            f"color: {badge_col}; background: rgba(255,255,255,0.06); "
                            f"border: 1px solid {badge_col}; border-radius: 6px; "
                            "padding: 1px 6px; font-size: 9px; font-weight: 800;"
                        )
                        tl.addWidget(rb, alignment=Qt.AlignmentFlag.AlignCenter)
                    st = QLabel("Muted" if p_muted else ("Speaking" if speaking else "Connected"))
                    st.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    st.setStyleSheet(
                        f"color: {'#FB7185' if p_muted else (ring_color if speaking else '#94A3B8')}; "
                        "font-size: 10px; font-weight: 700; border: none;"
                    )
                    tl.addWidget(st)
                    self.vc_tiles_grid.addWidget(tile, idx // 4, idx % 4)
        self.voice_hud.update_state(
            self._vc_room_name,
            self._vc_connected,
            self._vc_muted,
            self._vc_deafened,
            self._vc_participants,
        )
        if self._vc_overlay_enabled and self._vc_connected:
            self.voice_hud.show()
        else:
            self.voice_hud.hide()

    def _on_bridge_key_synced(self, pem: str, kid: str) -> None:
        if pem and "BEGIN PUBLIC KEY" in pem:
            try:
                save_public_key(pem, kid or "mcvoice-dev-1")
                self.log(f"Synced MCVoice Ed25519 key ({kid or 'default'}).", "success")
            except OSError:
                pass

    def _on_bridge_room_synced(self, data: dict) -> None:
        if data.get("type") == "speaking":
            uid = str(data.get("user_id") or "")
            name = str(data.get("username") or data.get("display_name") or "")
            speaking = bool(data.get("speaking", False))
            for p in self._vc_participants:
                if (uid and str(p.get("user_id") or "") == uid) or (name and p.get("name") == name):
                    p["speaking"] = speaking
            self._sync_vc_ui()
            return

        connected = bool(data.get("connected", bool(data.get("room_name") or data.get("room_id"))))
        if not connected:
            self._vc_connected = False
            self._vc_room_name = "Not connected"
            self._vc_server = "—"
            self._vc_capacity = 8
            self._vc_visibility = "Public"
            self._vc_invite_url = ""
            self._vc_is_host_or_mod = False
            self._vc_participants = []
            self._vc_muted = False
            self._vc_deafened = False
            self._sync_vc_ui()
            return

        self._vc_connected = True
        self._vc_room_name = str(data.get("room_name") or data.get("name") or "MCVoice Room")
        self._vc_server = str(data.get("server_ip") or data.get("server_address") or "—")
        try:
            self._vc_capacity = max(1, int(data.get("capacity") or 8))
        except (TypeError, ValueError):
            self._vc_capacity = 8
        vis = str(data.get("visibility") or "Public").strip()
        vis_map = {"public": "Public", "friends_only": "Friends-Only", "link_only": "PIN"}
        self._vc_visibility = vis_map.get(vis.lower(), vis)
        self._vc_invite_url = str(data.get("invite_url") or "")
        viewer_role = str(data.get("viewer_role") or "").lower()
        self._vc_is_host_or_mod = bool(data.get("is_host_or_mod")) or viewer_role in ("host", "owner", "mod", "moderator")
        if "muted" in data:
            self._vc_muted = bool(data.get("muted"))
        if "deafened" in data:
            self._vc_deafened = bool(data.get("deafened"))
        raw_parts = data.get("participants")
        if isinstance(raw_parts, list):
            self._vc_participants = [
                {
                    "user_id": str(p.get("user_id") or p.get("id") or ""),
                    "name": str(p.get("display_name") or p.get("username") or p.get("name") or "Player"),
                    "speaking": bool(p.get("speaking", False)),
                    "muted": bool(p.get("muted", False)),
                    "role": str(p.get("role") or ""),
                }
                for p in raw_parts
                if isinstance(p, dict)
            ]
        self._sync_vc_ui()

    def _toggle_vc_mute(self) -> None:
        self._vc_muted = not self._vc_muted
        if self._vc_participants:
            self._vc_participants[0]["muted"] = self._vc_muted
        self._sync_vc_ui()
        self.local_bridge.send_action({"type": "toggle_mute", "muted": self._vc_muted})
        self.log(f"MCVoice Mic {'Muted' if self._vc_muted else 'Unmuted'} ({self._vc_hotkey})")

    def _toggle_vc_deafen(self) -> None:
        self._vc_deafened = not self._vc_deafened
        if self._vc_deafened:
            self._vc_muted = True
        self._sync_vc_ui()
        self.local_bridge.send_action({"type": "toggle_deafen", "deafened": self._vc_deafened})
        self.log(f"MCVoice {'Deafened' if self._vc_deafened else 'Undeafened'}")

    def _leave_vc(self) -> None:
        self._vc_connected = False
        self._vc_room_name = "Not connected"
        self._vc_server = "—"
        self._vc_invite_url = ""
        self._vc_is_host_or_mod = False
        self._vc_participants = []
        self.local_bridge.send_action({"type": "leave_room"})
        self.offline_badge.setText("● OFFLINE")
        self._sync_vc_ui()
        self.log("Disconnected from MCVoice room.")

    def _copy_vc_invite(self) -> None:
        text = self._vc_invite_url or (f"Room: {self._vc_room_name} ({self._vc_server})" if self._vc_connected else "")
        if not text:
            self.log("No active room invite link to copy.", "warning")
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)
        self.log("Copied MCVoice invite link to clipboard.", "success")

    def _close_vc_room(self) -> None:
        if not self._vc_connected:
            return
        self.local_bridge.send_action({"type": "close_room"})
        self._vc_connected = False
        self._vc_room_name = "Not connected"
        self._vc_server = "—"
        self._vc_invite_url = ""
        self._vc_is_host_or_mod = False
        self._vc_participants = []
        self._sync_vc_ui()
        self.log("Requested MCVoice room close.", "warning")

    def _join_vc_by_code(self) -> None:
        raw = self.vc_code_input.text().strip()
        if not raw:
            return
        if raw.lower().startswith("mcvoice://"):
            self.vc_code_input.clear()
            self.handle_deep_link(raw)
            return
        self._vc_connected = True
        self._vc_room_name = f"Room #{raw}"
        self._vc_server = "Synced via MCVoice"
        self._vc_participants = [
            {"name": self.username.text().strip() or "Player", "speaking": True, "muted": self._vc_muted},
        ]
        self.vc_code_input.clear()
        self._sync_vc_ui()
        self.log(f"Synced MCVoice session: {self._vc_room_name}", "success")

    def _start_silent_ms_refresh(self) -> None:
        token = load_refresh_token()
        if not token:
            return
        self.auth_refresh_worker = MsRefreshWorker(token, self)
        self.auth_refresh_worker.authenticated.connect(lambda acc: self._apply_ms_account(acc))
        self.auth_refresh_worker.failed.connect(lambda err: self.log(f"Microsoft session refresh skipped: {err}", "warning"))
        self.auth_refresh_worker.start()

    def open_account_modal(self) -> None:
        from .account_modal import AccountModal

        dialog = AccountModal(
            self,
            ms_account=self._ms_account,
            offline_username=self.username.text().strip() or "Player",
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.selected_mode == "microsoft" and dialog.ms_account is not None:
                self._apply_ms_account(dialog.ms_account)
                self.log(f"Signed in with Microsoft as {dialog.ms_account.ign}", "success")
            elif dialog.selected_mode == "offline":
                self._apply_ms_account(None, offline_name=dialog.offline_username)
                self.log(f"Switched to Offline Mode ({dialog.offline_username})")

    def _apply_ms_account(
        self, account: MicrosoftAccount | None, offline_name: str | None = None
    ) -> None:
        self._ms_account = account
        if account is not None:
            self.username.setText(account.ign)
            self.username.setReadOnly(True)
            self.player_badge.setText(account.ign)
            self.offline_badge.setText("● ONLINE")
            self.offline_badge.setProperty("online", "true")
            self.offline_badge.style().unpolish(self.offline_badge)
            self.offline_badge.style().polish(self.offline_badge)
            self.avatar.setText(account.ign[:1].upper())
            if account.skin_url:
                try:
                    resp = SESSION.get(account.skin_url, timeout=8)
                    if resp.ok:
                        pm = QPixmap()
                        if pm.loadFromData(resp.content):
                            head = pm.copy(8, 8, 8, 8).scaled(26, 26, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
                            self.avatar.setPixmap(head)
                except Exception:
                    pass
        else:
            name = (offline_name or self.username.text().strip() or "Player")
            self.username.setReadOnly(False)
            self.username.setText(name)
            self.player_badge.setText(name)
            self.offline_badge.setText("● OFFLINE")
            self.offline_badge.setProperty("online", "false")
            self.offline_badge.style().unpolish(self.offline_badge)
            self.offline_badge.style().polish(self.offline_badge)
            self.avatar.setPixmap(QPixmap())
            self.avatar.setText(name[:1].upper())
        self._refresh_summary()

    def _stop_workers(self) -> None:
        unregister_global_hotkey(int(self.winId()), self._hotkey_id)
        if hasattr(self, "local_bridge"):
            self.local_bridge.stop()
        if hasattr(self, "voice_hud"):
            self.voice_hud.hide()
            self.voice_hud.close()
        if self.launch_worker is not None and self.launch_worker.isRunning():
            self.launch_worker.stop()
        for worker in (
            self.manifest_worker,
            self.loader_worker,
            self.install_worker,
            self.launch_worker,
            self.auth_refresh_worker,
        ):
            if worker is None or not worker.isRunning():
                continue
            worker.wait(3000)
            if worker.isRunning():
                worker.terminate()
                worker.wait()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt callback name
        self._save_config()
        self._save_profiles()
        self._stop_workers()
        super().closeEvent(event)


def main() -> None:
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket

    from .theme import stylesheet

    app = QApplication(sys.argv)
    try:
        saved_theme = str(json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("theme") or "dark")
    except (OSError, ValueError):
        saved_theme = "dark"
    app.setStyleSheet(stylesheet(saved_theme))

    deep_link = next((arg for arg in sys.argv if arg.startswith("mcvoice://")), "")
    socket_name = "minilauncher-single"

    server = QLocalServer()
    QLocalServer.removeServer(socket_name)
    if not server.listen(socket_name):
        # Another instance owns the socket — forward the link and exit.
        if deep_link:
            socket = QLocalSocket()
            socket.connectToServer(socket_name)
            if socket.waitForConnected(1500):
                socket.write(deep_link.encode("utf-8"))
                socket.flush()
                socket.waitForBytesWritten(1500)
                socket.disconnectFromServer()
        sys.exit(0)

    window = MainWindow()
    window.show()

    def on_new_connection() -> None:
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            if socket is None:
                continue
            socket.waitForReadyRead(1500)
            url = bytes(socket.readAll()).decode("utf-8", errors="replace").strip()
            if url:
                window.handle_deep_link(url)
            window.showNormal()
            window.raise_()
            window.activateWindow()
            socket.disconnectFromServer()

    server.newConnection.connect(on_new_connection)
    if deep_link:
        window.handle_deep_link(deep_link)

    sys.exit(app.exec())
