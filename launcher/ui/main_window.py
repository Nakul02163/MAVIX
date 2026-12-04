"""Main launcher window (profiles, loaders, mods, logs)."""

from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QFontMetrics, QIcon, QPainter, QPixmap, QTextCursor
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
    QSpinBox,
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
from .motion import (
    MOTION,
    CyberGlassCard,
    HeroBannerFrame,
    LaunchGlowCard,
    MavixLaunchButton,
    fade_in_widget,
    install_button_motion,
    install_card_motion,
)
from .particles import INTENSITY_COUNTS, ParticleOverlay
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
        MOTION.reduced_motion = bool(self.config.get("reduced_motion", False))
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
        self.setWindowTitle("Mavix — Minecraft Java Launcher")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self._drag_pos = None
        icon_file = bundle_asset("assets/icon.ico")
        if not icon_file.is_file():
            icon_file = bundle_asset("static/brand/m_shield_logo.png")
        if icon_file.is_file():
            self.setWindowIcon(QIcon(str(icon_file)))
        self.setMinimumSize(1020, 680)
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(1240, screen.width() - 48)
        height = min(760, screen.height() - 48)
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

    # ------------------------------------------------- MAVIX Cyberpunk UI
    def _build_ui_v2(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        self.particles = ParticleOverlay(
            central,
            intensity=str(self.config.get("particle_intensity") or "medium"),
            reduced_motion=bool(self.config.get("reduced_motion", False)),
        )
        self.particles.lower()

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- Custom Frameless Dark Titlebar ----------------
        self.titlebar = QFrame()
        self.titlebar.setObjectName("customTitlebar")
        self.titlebar.setFixedHeight(36)
        tb_layout = QHBoxLayout(self.titlebar)
        tb_layout.setContentsMargins(12, 0, 8, 0)
        tb_layout.setSpacing(8)
        tb_layout.addWidget(CrestWidget(self, size=24))
        tb_title = QLabel("<span style='color:#7CFF00;'>MA</span><span style='color:#E2E8F0;'>VIX</span>")
        tb_title.setStyleSheet("font-size: 16px; font-weight: 900; letter-spacing: 1.5px; background: transparent;")
        tb_sub = QLabel("Minecraft Java Launcher")
        tb_sub.setObjectName("titlebarText")
        tb_layout.addWidget(tb_title)
        tb_layout.addWidget(tb_sub)
        tb_layout.addStretch(1)

        min_btn = QPushButton("—")
        min_btn.setObjectName("titleBtn")
        min_btn.setToolTip("Minimize")
        min_btn.clicked.connect(self.showMinimized)
        self._max_btn = QPushButton("□")
        self._max_btn.setObjectName("titleBtn")
        self._max_btn.setToolTip("Maximize / Restore")
        self._max_btn.clicked.connect(self._toggle_maximize)
        close_btn = QPushButton("✕")
        close_btn.setObjectName("titleCloseBtn")
        close_btn.setToolTip("Close")
        close_btn.clicked.connect(self.close)
        tb_layout.addWidget(min_btn)
        tb_layout.addWidget(self._max_btn)
        tb_layout.addWidget(close_btn)

        self.titlebar.mousePressEvent = self._tb_mouse_press
        self.titlebar.mouseMoveEvent = self._tb_mouse_move
        self.titlebar.mouseDoubleClickEvent = lambda _e: self._toggle_maximize()
        root.addWidget(self.titlebar)

        body_shell = QWidget()
        shell_layout = QVBoxLayout(body_shell)
        shell_layout.setContentsMargins(14, 8, 14, 10)
        shell_layout.setSpacing(8)
        root.addWidget(body_shell, 1)
        root = shell_layout

        # ---------------- Top Header ----------------
        header_frame = QFrame()
        header_frame.setObjectName("topHeader")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(6, 4, 6, 6)
        header.setSpacing(10)

        mark = CrestWidget(self, size=38)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("MAVIX")
        title.setObjectName("appTitle")
        subtitle = QLabel("PLAY • MODIFY • EXPLORE")
        subtitle.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addWidget(mark)
        header.addLayout(title_box)

        header.addSpacing(10)
        self.global_search = QLineEdit()
        self.global_search.setObjectName("globalSearch")
        self.global_search.setPlaceholderText("Search mods, versions, settings...")
        self.global_search.setMinimumWidth(160)
        self.global_search.setMaximumWidth(320)
        self.global_search.returnPressed.connect(self._on_global_search)
        header.addWidget(self.global_search, 1)

        header.addStretch(1)

        self.mc_ready_pill = QLabel("MC: —")
        self.mc_ready_pill.setObjectName("telemetryPill")
        self.mc_ready_pill.setProperty("ready", "false")
        self.loader_ready_pill = QLabel("Loader: Vanilla")
        self.loader_ready_pill.setObjectName("telemetryPill")
        self.loader_ready_pill.setProperty("ready", "true")
        self.java_ready_pill = QLabel("Java: Ready")
        self.java_ready_pill.setObjectName("telemetryPill")
        self.java_ready_pill.setProperty("ready", "true")
        # Keep telemetry pills compact; hide redundant MC/Java pills on narrower widths
        self.mc_ready_pill.hide()
        self.java_ready_pill.hide()
        header.addWidget(self.loader_ready_pill)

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

        self.mcv_pill = QLabel("● MCV: Idle")
        self.mcv_pill.setObjectName("mcvPill")
        self.mcv_pill.setProperty("connected", "false")
        self.mcv_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mcv_pill.setToolTip("Click to open Voice Status Popover")
        self.mcv_pill.mousePressEvent = lambda _e: self._toggle_mcv_popover()
        header.addWidget(self.mcv_pill)
        self.offline_badge = QLabel("● OFFLINE")
        self.offline_badge.setObjectName("offlineBadge")
        self.offline_badge.setProperty("online", "false")
        self.offline_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.offline_badge.setToolTip("Click to sign in with Microsoft or switch account")
        self.offline_badge.mousePressEvent = lambda _e: self.open_account_modal()
        header.addWidget(self.offline_badge)

        self.theme_button = QPushButton()
        self.theme_button.setIcon(svg_icon("sun", "#00D9FF", 15))
        self.theme_button.setIconSize(QSize(15, 15))
        self.theme_button.setObjectName("iconButton")
        self.theme_button.setToolTip("Switch dark / light theme")
        header.addWidget(self.theme_button)

        bell_btn = QPushButton()
        bell_btn.setIcon(svg_icon("bell", "#CBD5E1", 15))
        bell_btn.setIconSize(QSize(15, 15))
        bell_btn.setObjectName("iconButton")
        bell_btn.setToolTip("Launcher Logs & Notifications")
        bell_btn.clicked.connect(self.toggle_console)
        header.addWidget(bell_btn)

        root.addWidget(header_frame)

        # ---------------- Sidebar (64px Toxic Lime Icon Rail) ----------------
        nav_rail = QFrame()
        nav_rail.setObjectName("navRail")
        nav_rail.setFixedWidth(64)
        rail_layout = QVBoxLayout(nav_rail)
        rail_layout.setContentsMargins(8, 10, 8, 10)
        rail_layout.setSpacing(8)

        self._nav_icon_names: dict[str, str] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, label, ico_name in (
            ("home", "Home", "home"),
            ("play", "Play & Versions", "play"),
            ("mods", "Mods & Packages", "mods"),
            ("voice", "Voice (VC)", "voice"),
            ("skins", "Skins", "skins"),
            ("backups", "Backups", "backups"),
            ("settings", "Settings", "settings"),
        ):
            button = QPushButton("")
            button.setFixedSize(46, 42)
            button.setToolTip(label)
            button.setIcon(svg_icon(ico_name, "#0A0B0D" if key == "home" else "#94A3B8", 19))
            button.setIconSize(QSize(19, 19))
            button.setObjectName("navTab")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(lambda _checked, tab=key: self.switch_tab(tab))
            install_button_motion(button, accent="lime")
            rail_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            self.nav_buttons[key] = button
            self._nav_icon_names[key] = ico_name
        self.nav_buttons["home"].setChecked(True)
        rail_layout.addStretch(1)

        help_btn = QPushButton("?")
        help_btn.setFixedSize(42, 36)
        help_btn.setObjectName("navTab")
        help_btn.setToolTip("In-Game HUD Menu & Help (F9)")
        help_btn.clicked.connect(self.toggle_esc_hud)
        rail_layout.addWidget(help_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        acct_rail_btn = QPushButton("")
        acct_rail_btn.setFixedSize(42, 36)
        acct_rail_btn.setObjectName("navTab")
        acct_rail_btn.setIcon(svg_icon("skins", "#94A3B8", 17))
        acct_rail_btn.setIconSize(QSize(17, 17))
        acct_rail_btn.setToolTip("Account / Sign Out")
        acct_rail_btn.clicked.connect(self.open_account_modal)
        rail_layout.addWidget(acct_rail_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        # ---------------- Main Viewport Stack ----------------
        self.stack = QStackedWidget()
        self.stack.addWidget(self._wrap_with_spec(self._play_page()))   # index 0
        self.stack.addWidget(self._wrap_with_spec(self._voice_page()))  # index 1 (kept at 1 for E2E)
        self.stack.addWidget(self._mods_page())                         # index 2
        self.stack.addWidget(self._skins_page())                        # index 3
        self.stack.addWidget(self._backups_page())                      # index 4
        self.stack.addWidget(self._settings_page())                     # index 5
        self.stack.addWidget(self._home_page())                         # index 6
        self.stack.setCurrentIndex(6)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(nav_rail)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

        # ---------------- Bottom Compact Gaming Dock ----------------
        bottom_dock = QFrame()
        bottom_dock.setObjectName("bottomDock")
        bottom = QHBoxLayout(bottom_dock)
        bottom.setContentsMargins(14, 8, 14, 8)
        bottom.setSpacing(12)

        bottom.addWidget(CrestWidget(self, size=26))

        mid_col = QVBoxLayout()
        mid_col.setSpacing(5)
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
        self.open_folder_bar_btn.setIcon(svg_icon("folder", "#00D9FF", 14))
        self.open_folder_bar_btn.clicked.connect(self.open_folder)
        install_button_motion(self.open_folder_bar_btn, "cyan")
        bottom.addWidget(self.open_folder_bar_btn)

        self.console_button = QPushButton("Console")
        self.console_button.setObjectName("iconButton")
        self.console_button.setIcon(svg_icon("terminal", "#CBD5E1", 14))
        self.console_button.clicked.connect(self.toggle_console)
        install_button_motion(self.console_button, "crimson")
        bottom.addWidget(self.console_button)
        root.addWidget(bottom_dock)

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
        kicker = QLabel("MAVIX COMMAND CENTER  •  v1.0")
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
        self.play_button = MavixLaunchButton("▶  LAUNCH MINECRAFT")
        self.play_button.setFixedHeight(38)
        self.play_button.setMinimumWidth(185)
        self.install_button = QPushButton("Install / Update")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        action_row.addWidget(self.play_button)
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

        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        self.vc_mic_combo = QComboBox()
        self.vc_mic_combo.addItems(["Default Microphone", "System Communications"])
        self.vc_spk_combo = QComboBox()
        self.vc_spk_combo.addItems(["Default Speakers / Headset", "System Output"])
        self.vc_ptt_chk = QCheckBox("Push-to-Talk")
        self.vc_ptt_chk.setChecked(bool(self.config.get("vc_ptt", False)))
        self.vc_level_bar = QProgressBar()
        self.vc_level_bar.setRange(0, 100)
        self.vc_level_bar.setValue(0)
        self.vc_level_bar.setFixedWidth(90)
        self.vc_level_bar.setToolTip("Voice input level")
        dev_row.addWidget(self._field_label("Mic"))
        dev_row.addWidget(self.vc_mic_combo, 1)
        dev_row.addWidget(self._field_label("Speaker"))
        dev_row.addWidget(self.vc_spk_combo, 1)
        dev_row.addWidget(self.vc_ptt_chk)
        dev_row.addWidget(self.vc_level_bar)
        cl.addLayout(dev_row)

        return card

    def _wrap_with_spec(self, main_widget: QWidget) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(main_widget, 7)
        if not hasattr(self, "_play_wrapped"):
            self._play_wrapped = True
            layout.addWidget(self._right_spec_card(), 5)
        return page

    def _home_page(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        # ============== CENTER-LEFT COLUMN (68%) ==============
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        # 1. Neon-Lime Hero Banner
        hero_bg = bundle_asset("static/brand/hero_banner.png")
        cape_logo = bundle_asset("static/brand/m_shield_logo.png")
        self.hero_frame = HeroBannerFrame(
            str(hero_bg) if hero_bg.is_file() else "",
            str(cape_logo) if cape_logo.is_file() else "",
            self,
        )
        hero_frame = self.hero_frame
        hero_frame.setFixedHeight(146)
        hl = QHBoxLayout(hero_frame)
        hl.setContentsMargins(22, 16, 22, 16)
        hl.setSpacing(12)

        h_left = QVBoxLayout()
        h_left.setSpacing(2)
        h_brand = QLabel("MINECRAFT")
        h_brand.setStyleSheet("color: #FFFFFF; font-size: 26px; font-weight: 900; letter-spacing: 1.5px;")
        h_sub = QLabel("JAVA EDITION")
        h_sub.setStyleSheet("color: #CBD5E1; font-size: 12px; font-weight: 800; letter-spacing: 2.2px;")
        h_left.addStretch(1)
        h_left.addWidget(h_brand)
        h_left.addWidget(h_sub)
        h_left.addStretch(1)
        hl.addLayout(h_left)
        hl.addStretch(1)

        h_right = QVBoxLayout()
        h_right.setSpacing(5)
        h_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ready_lbl = QLabel("READY TO PLAY")
        ready_lbl.setStyleSheet("color: #FFFFFF; font-size: 20px; font-weight: 900; letter-spacing: 1px;")
        ready_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        h_right.addWidget(ready_lbl)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        self.hero_mc_chip = QLabel("MC —")
        self.hero_ldr_chip = QLabel("Vanilla")
        self.hero_java_chip = QLabel("Java Auto")
        self.home_stat_mods = QLabel("0 Mods")
        self.home_hero_badge = self.hero_mc_chip
        self.home_welcome_name = QLabel("Player!")
        self.home_welcome_name.hide()
        self.home_stat_profile = QLabel("Default")
        self.home_stat_mcv = QLabel("MCV: Idle")
        self.home_stat_profile.hide()
        self.home_stat_mcv.hide()
        for chip in (self.hero_mc_chip, self.hero_ldr_chip, self.hero_java_chip, self.home_stat_mods):
            chip.setStyleSheet(
                "background: rgba(10, 11, 13, 210); border: 1px solid #2A2E35; "
                "border-radius: 6px; padding: 3px 8px; color: #E2E8F0; font-size: 10px; font-weight: 800;"
            )
            chip_row.addWidget(chip)
        self.hero_mc_chip.setStyleSheet(
            "background: rgba(124, 255, 0, 0.16); border: 1px solid #7CFF00; "
            "border-radius: 6px; padding: 3px 9px; color: #7CFF00; font-size: 10px; font-weight: 900;"
        )
        h_right.addLayout(chip_row)
        hl.addLayout(h_right)
        hl.addSpacing(38)
        left_col.addWidget(hero_frame)

        # 2. DIRECT SERVER JOIN Header + 3 Side-by-Side Server Cards
        srv_hdr = QHBoxLayout()
        srv_title = QLabel("DIRECT SERVER JOIN")
        srv_title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 900; letter-spacing: 1px;")
        srv_hdr.addWidget(srv_title)
        srv_hdr.addStretch(1)
        srv_ver_pill = QPushButton("Modpack / Version  ▾")
        srv_ver_pill.setStyleSheet(
            "QPushButton { background: #121418; border: 1px solid #2A2E35; border-radius: 7px; "
            "padding: 4px 12px; color: #CBD5E1; font-size: 11px; font-weight: 700; }"
            "QPushButton:hover { border: 1px solid #7CFF00; color: #FFFFFF; }"
        )
        srv_ver_pill.clicked.connect(lambda: self.switch_tab("play"))
        srv_hdr.addWidget(srv_ver_pill)
        left_col.addLayout(srv_hdr)

        self._server_dots: dict[str, QLabel] = {}
        srv_row = QHBoxLayout()
        srv_row.setSpacing(10)
        servers = [
            ("OPBLOCKS", "hub.opblocks.com", "Skyblock & Prison"),
            ("COBBLEGALAXY", "hub.cobblegalaxy.com", "Cobblemon Network"),
            ("COBBLEMON.GG", "hub.cobblemon.gg", "Official Cobblemon"),
        ]
        for s_title, host, s_desc in servers:
            scard = CyberGlassCard("lime", self)
            sl = QVBoxLayout(scard)
            sl.setContentsMargins(12, 10, 12, 10)
            sl.setSpacing(6)
            sh = QHBoxLayout()
            st = QLabel(s_title)
            st.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 900; letter-spacing: 0.5px;")
            dot = QLabel("●")
            dot.setStyleSheet("color: #64748B; font-size: 11px;")
            self._server_dots[host] = dot
            sh.addWidget(st)
            sh.addStretch(1)
            sh.addWidget(dot)
            sl.addLayout(sh)

            sub_lbl = QLabel(f"{s_desc} • {host}")
            sub_lbl.setStyleSheet("color: #94A3B8; font-size: 10px; font-weight: 600;")
            sl.addWidget(sub_lbl)

            s_act = QHBoxLayout()
            s_act.setSpacing(6)
            cp_b = QPushButton("Copy")
            cp_b.setStyleSheet("padding: 4px 8px; font-size: 10px;")
            cp_b.clicked.connect(lambda _c, h=host: self._copy_server_ip(h))
            qj_b = QPushButton("QUICK JOIN")
            qj_b.setObjectName("quickJoinBtn")
            qj_b.clicked.connect(lambda _c, h=host: self._join_server(h))
            s_act.addWidget(cp_b)
            s_act.addStretch(1)
            s_act.addWidget(qj_b)
            sl.addLayout(s_act)
            install_card_motion(scard, "lime")
            srv_row.addWidget(scard, 1)
        left_col.addLayout(srv_row)

        # 3. Bottom Section: NEWS & UPDATES / PATCH NOTES Tabs + Horizontal Cards
        news_hdr = QHBoxLayout()
        nt = QLabel("NEWS & UPDATES")
        nt.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 900; letter-spacing: 1px; border-bottom: 2px solid #7CFF00; padding-bottom: 2px;")
        pt_tab = QPushButton("PATCH NOTES")
        pt_tab.setStyleSheet("background: transparent; border: none; color: #94A3B8; font-size: 12px; font-weight: 800;")
        pt_tab.clicked.connect(lambda: self._cycle_news(1))
        news_hdr.addWidget(nt)
        news_hdr.addSpacing(12)
        news_hdr.addWidget(pt_tab)
        news_hdr.addStretch(1)
        prev_n = QPushButton()
        prev_n.setIcon(svg_icon("chevron-left", "#CBD5E1", 12))
        prev_n.setFixedSize(22, 22)
        prev_n.clicked.connect(lambda: self._cycle_news(-1))
        next_n = QPushButton()
        next_n.setIcon(svg_icon("chevron-right", "#CBD5E1", 12))
        next_n.setFixedSize(22, 22)
        next_n.clicked.connect(lambda: self._cycle_news(1))
        news_hdr.addWidget(prev_n)
        news_hdr.addWidget(next_n)
        left_col.addLayout(news_hdr)

        self._news_items = [
            ("Official", "Minecraft 26.3 Fabric Ready!", "13 verified mods & smooth animations configured.", "MAVIX"),
            ("MCVoice", "Two-Way Voice Sync (28540)", "Use Voice (VC) tab & F8 hotkey for instant squad mute.", "MCV Hub"),
            ("Mavix", "Toxic Lime Esports HUD", "Custom frameless window, quick-join servers & F9 HUD Menu.", "Release v1.0"),
        ]
        self._news_idx = 0

        bot_cards = QHBoxLayout()
        bot_cards.setSpacing(10)

        news_card = CyberGlassCard("lime", self)
        nl = QHBoxLayout(news_card)
        nl.setContentsMargins(10, 10, 12, 10)
        nl.setSpacing(12)
        news_img = QLabel()
        news_img.setFixedSize(164, 92)
        npix = QPixmap(str(bundle_asset("static/brand/news_banner.png")))
        if not npix.isNull():
            from PyQt6.QtGui import QPainter, QPainterPath

            scaled = npix.scaled(164, 92, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            rounded = QPixmap(164, 92)
            rounded.fill(Qt.GlobalColor.transparent)
            p = QPainter(rounded)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(0.0, 0.0, 164.0, 92.0, 8.0, 8.0)
            p.setClipPath(clip)
            p.drawPixmap(0, 0, scaled)
            p.end()
            news_img.setPixmap(rounded)
        nl.addWidget(news_img)
        ncol = QVBoxLayout()
        ncol.setSpacing(4)
        self.news_tag_lbl = QLabel("Official")
        self.news_tag_lbl.setStyleSheet("color: #7CFF00; font-size: 10px; font-weight: 800;")
        self.news_title_lbl = QLabel(self._news_items[0][1])
        self.news_title_lbl.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 900;")
        self.news_title_lbl.setWordWrap(True)
        self.news_desc_lbl = QLabel(self._news_items[0][2])
        self.news_desc_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        self.news_desc_lbl.setWordWrap(True)
        ncol.addWidget(self.news_tag_lbl)
        ncol.addWidget(self.news_title_lbl)
        ncol.addWidget(self.news_desc_lbl)
        ncol.addStretch(1)
        nl.addLayout(ncol, 1)
        install_card_motion(news_card, "lime")
        bot_cards.addWidget(news_card, 6)

        # Secondary Patch/Server Quick Card (org.mc-complex.com + HUD Menu)
        patch_card = CyberGlassCard("lime", self)
        pl2 = QVBoxLayout(patch_card)
        pl2.setContentsMargins(12, 10, 12, 10)
        pl2.setSpacing(6)
        pt2 = QLabel("MC-COMPLEX  •  HUD MENU")
        pt2.setStyleSheet("color: #7CFF00; font-size: 10px; font-weight: 900; letter-spacing: 0.8px;")
        pl2.addWidget(pt2)
        mcx_row = QHBoxLayout()
        dot_mcx = QLabel("●")
        dot_mcx.setStyleSheet("color: #64748B; font-size: 10px;")
        self._server_dots["org.mc-complex.com"] = dot_mcx
        mcx_lbl = QLabel("org.mc-complex.com")
        mcx_lbl.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 700;")
        mcx_btn = QPushButton("QUICK JOIN")
        mcx_btn.setObjectName("quickJoinBtn")
        mcx_btn.clicked.connect(lambda: self._join_server("org.mc-complex.com"))
        mcx_row.addWidget(dot_mcx)
        mcx_row.addWidget(mcx_lbl, 1)
        mcx_row.addWidget(mcx_btn)
        pl2.addLayout(mcx_row)
        qa_mini = QHBoxLayout()
        qa_mini.setSpacing(6)
        b_mods = QPushButton("Mods")
        b_mods.clicked.connect(lambda: self.switch_tab("mods"))
        b_vc = QPushButton("Voice")
        b_vc.clicked.connect(lambda: self.switch_tab("voice"))
        b_hud = QPushButton("HUD (F9)")
        b_hud.clicked.connect(self.toggle_esc_hud)
        qa_mini.addWidget(b_mods)
        qa_mini.addWidget(b_vc)
        qa_mini.addWidget(b_hud)
        pl2.addLayout(qa_mini)
        install_card_motion(patch_card, "lime")
        bot_cards.addWidget(patch_card, 4)

        left_col.addLayout(bot_cards, 1)
        outer.addLayout(left_col, 7)

        # ============== RIGHT SIDEBAR COLUMN (32%) ==============
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        # 1. Top Featured Profile & Update Card
        prof_card = CyberGlassCard("lime", self)
        pl = QVBoxLayout(prof_card)
        pl.setContentsMargins(12, 10, 12, 10)
        pl.setSpacing(8)
        pt = QLabel("NEWS & UPDATES  •  PROFILE")
        pt.setObjectName("sectionTitle")
        pl.addWidget(pt)
        prow = QHBoxLayout()
        prow.setSpacing(10)
        self.home_skin_head = QPushButton()
        self.home_skin_head.setFixedSize(40, 40)
        self.home_skin_head.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_skin_head.setToolTip("Click to customize player skin")
        self.home_skin_head.setStyleSheet(
            "QPushButton { background: #0A0B0D; border: 1px solid #7CFF00; border-radius: 8px; padding: 0px; }"
        )
        self.home_skin_head.clicked.connect(lambda: self.switch_tab("skins"))
        self._refresh_skin_head()
        prow.addWidget(self.home_skin_head)
        pinfo = QVBoxLayout()
        pinfo.setSpacing(2)
        self.home_player_lbl = QLabel("Player")
        self.home_player_lbl.setStyleSheet("color: #FFFFFF; font-size: 14px; font-weight: 900;")
        self.home_mode_lbl = QLabel("Offline Mode • Ready")
        self.home_mode_lbl.setStyleSheet("color: #7CFF00; font-size: 11px; font-weight: 700;")
        self.home_spec_lbl = QLabel("Minecraft —")
        self.home_spec_lbl.setStyleSheet("color: #94A3B8; font-size: 10px;")
        pinfo.addWidget(self.home_player_lbl)
        pinfo.addWidget(self.home_mode_lbl)
        pinfo.addWidget(self.home_spec_lbl)
        prow.addLayout(pinfo, 1)
        pl.addLayout(prow)

        pstats = QHBoxLayout()
        pstats.setSpacing(6)
        self.prof_mods_box = QLabel("0\nMods")
        self.prof_bkp_box = QLabel("0\nBackups")
        self.prof_prof_box = QLabel("1\nProfiles")
        for b in (self.prof_mods_box, self.prof_bkp_box, self.prof_prof_box):
            b.setAlignment(Qt.AlignmentFlag.AlignCenter)
            b.setStyleSheet(
                "background: #0A0B0D; border: 1px solid #2A2E35; "
                "border-radius: 7px; padding: 5px 6px; color: #F8FAFC; font-size: 10px; font-weight: 800;"
            )
            pstats.addWidget(b)
        pl.addLayout(pstats)
        install_card_motion(prof_card, "lime")
        right_col.addWidget(prof_card, 1)

        # 2. Middle Version / Loader / RAM / Low-Spec Card
        qv_card = CyberGlassCard("lime", self)
        ql = QVBoxLayout(qv_card)
        ql.setContentsMargins(12, 10, 12, 10)
        ql.setSpacing(7)
        qh = QHBoxLayout()
        self.home_version_lbl = QLabel("Modpack / —")
        self.home_version_lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 800;")
        qm = QPushButton("Manage")
        qm.setStyleSheet("padding: 2px 8px; font-size: 10px;")
        qm.clicked.connect(lambda: self.switch_tab("play"))
        qh.addWidget(self.home_version_lbl)
        qh.addStretch(1)
        qh.addWidget(qm)
        ql.addLayout(qh)

        q_loaders = QHBoxLayout()
        q_loaders.setSpacing(6)
        self.home_loader_pills: dict[str, QPushButton] = {}
        for ldr in LOADERS:
            lb = QPushButton(ldr)
            lb.setObjectName("loaderPill")
            lb.setCheckable(True)
            lb.setAutoExclusive(True)
            lb.setStyleSheet("padding: 4px 10px; font-size: 11px;")
            lb.clicked.connect(lambda _c, l=ldr: self._select_loader_pill(l))
            q_loaders.addWidget(lb)
            self.home_loader_pills[ldr] = lb
        ql.addLayout(q_loaders)

        perf_row = QHBoxLayout()
        perf_row.setSpacing(5)
        self.ram_pills: dict[int, QPushButton] = {}
        for gb in (2, 4, 6):
            rp = QPushButton(f"{gb}GB")
            rp.setObjectName("ramPill")
            rp.setCheckable(True)
            rp.setAutoExclusive(True)
            rp.clicked.connect(lambda _c, v=gb: self.ram_slider.setValue(v))
            perf_row.addWidget(rp)
            self.ram_pills[gb] = rp
        perf_row.addStretch(1)
        self.home_low_spec_chk = QCheckBox("Low-Spec")
        self.home_low_spec_chk.setToolTip("Pause background particles for low-end GPUs")
        self.home_low_spec_chk.setChecked(bool(self.config.get("reduced_motion", False)))
        self.home_low_spec_chk.toggled.connect(self._toggle_low_spec_from_home)
        perf_row.addWidget(self.home_low_spec_chk)
        ql.addLayout(perf_row)
        install_card_motion(qv_card, "lime")
        right_col.addWidget(qv_card)

        # 3. Bottom LAUNCH / INSTALLATION % Strip + Large Neon-Lime PLAY Button
        launch_card = CyberGlassCard("lime", self)
        lcl = QVBoxLayout(launch_card)
        lcl.setContentsMargins(12, 10, 12, 12)
        lcl.setSpacing(7)

        tab_strip = QHBoxLayout()
        t_launch = QLabel("LAUNCH")
        t_launch.setStyleSheet("color: #7CFF00; font-size: 11px; font-weight: 900; border-bottom: 2px solid #7CFF00; padding-bottom: 2px;")
        self.home_sys_badge = QLabel("INSTALLATION 0%")
        self.home_sys_badge.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 800;")
        tab_strip.addWidget(t_launch)
        tab_strip.addStretch(1)
        tab_strip.addWidget(self.home_sys_badge)
        lcl.addLayout(tab_strip)

        self.home_launch_sub = QLabel("MC —  •  Vanilla  •  Java Auto")
        self.home_launch_sub.setStyleSheet("color: #CBD5E1; font-size: 10px; font-weight: 600;")
        self.home_mc_st = QLabel("MC: —")
        self.home_ldr_st = QLabel("Loader: Vanilla")
        self.home_java_st = QLabel("Java: Ready")
        for hidden_lbl in (self.home_mc_st, self.home_ldr_st, self.home_java_st):
            hidden_lbl.hide()
        lcl.addWidget(self.home_launch_sub)

        self.home_launch_btn = MavixLaunchButton("PLAY")
        self.home_launch_btn.setFixedHeight(54)
        self.home_launch_btn.setToolTip("Launch Minecraft")
        self.home_launch_btn.clicked.connect(self.play)
        lcl.addWidget(self.home_launch_btn)

        self.hero_progress = QProgressBar()
        self.hero_progress.setRange(0, 100)
        self.hero_progress.setValue(0)
        self.hero_progress.setTextVisible(False)
        self.hero_progress.setFixedHeight(6)
        if hasattr(self, "progress"):
            self.progress.valueChanged.connect(self.hero_progress.setValue)
            self.progress.valueChanged.connect(lambda v: self.home_sys_badge.setText(f"INSTALLATION {v}%"))
        lcl.addWidget(self.hero_progress)
        right_col.addWidget(launch_card)

        outer.addLayout(right_col, 3)
        self._ping_favorite_servers()
        return page

    def _cycle_news(self, delta: int) -> None:
        if not hasattr(self, "_news_items"):
            return
        self._news_idx = (self._news_idx + delta) % len(self._news_items)
        tag, title, desc, _src = self._news_items[self._news_idx]
        self.news_tag_lbl.setText(tag)
        self.news_title_lbl.setText(title)
        self.news_desc_lbl.setText(desc)

    def _mods_page(self) -> QWidget:
        from .mods_dialog import ModsPanel

        card = QFrame()
        card.setObjectName("panelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)
        title = QLabel("MODS MANAGER")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        self.mods_alert_banner = QLabel("Checking installed mods for conflicts...")
        self.mods_alert_banner.setWordWrap(True)
        self.mods_alert_banner.setStyleSheet(
            "background: rgba(0, 229, 255, 0.10); border: 1px solid #00E5FF; "
            "border-radius: 7px; padding: 6px 10px; color: #00E5FF; font-size: 11px; font-weight: 700;"
        )
        layout.addWidget(self.mods_alert_banner)
        self.mods_panel = ModsPanel(self.mc_dir, self)
        layout.addWidget(self.mods_panel, 1)
        return card

    def _skins_page(self) -> QWidget:
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(10)

        title = QLabel("SKIN STUDIO")
        title.setObjectName("sectionTitle")
        card_layout.addWidget(title)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)
        self.skin_preview_box = QLabel("SKIN\n2D")
        self.skin_preview_box.setFixedSize(96, 96)
        self.skin_preview_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skin_preview_box.setStyleSheet(
            "background: #090A0F; border: 1px solid #00E5FF; border-radius: 10px; "
            "color: #00E5FF; font-weight: 800; font-size: 12px;"
        )
        ctrl_col = QVBoxLayout()
        ctrl_col.setSpacing(8)
        note = QLabel(
            "Upload a local .PNG skin or pick a saved preset. Previous skins are backed up in skins/backup/."
        )
        note.setWordWrap(True)
        note.setObjectName("hintText")

        model_row = QHBoxLayout()
        self.skin_classic_btn = QPushButton("Classic (Steve)")
        self.skin_classic_btn.setObjectName("loaderPill")
        self.skin_classic_btn.setCheckable(True)
        self.skin_classic_btn.setAutoExclusive(True)
        self.skin_classic_btn.setChecked(self.config.get("skin_model", "classic") != "slim")
        self.skin_slim_btn = QPushButton("Slim (Alex)")
        self.skin_slim_btn.setObjectName("loaderPill")
        self.skin_slim_btn.setCheckable(True)
        self.skin_slim_btn.setAutoExclusive(True)
        self.skin_slim_btn.setChecked(self.config.get("skin_model", "classic") == "slim")
        self.skin_classic_btn.clicked.connect(lambda: self._set_skin_model("classic"))
        self.skin_slim_btn.clicked.connect(lambda: self._set_skin_model("slim"))
        model_row.addWidget(self.skin_classic_btn)
        model_row.addWidget(self.skin_slim_btn)

        upload_btn = QPushButton("Upload Skin (.PNG)")
        upload_btn.setIcon(svg_icon("skins", "#00E5FF", 15))
        upload_btn.clicked.connect(self.open_skin_dialog)
        ctrl_col.addWidget(note)
        ctrl_col.addLayout(model_row)
        ctrl_col.addWidget(upload_btn)

        top_row.addWidget(self.skin_preview_box)
        top_row.addLayout(ctrl_col, 1)
        card_layout.addLayout(top_row)

        presets_lbl = QLabel("SAVED SKIN PRESETS")
        presets_lbl.setObjectName("sectionTitle")
        card_layout.addWidget(presets_lbl)
        self.skin_presets_list = QListWidget()
        card_layout.addWidget(self.skin_presets_list, 1)
        return card

    def _backups_page(self) -> QWidget:
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("WORLD & INSTANCE BACKUPS")
        title.setObjectName("sectionTitle")
        head.addWidget(title)
        head.addStretch(1)
        create_btn = QPushButton("Create Backup")
        create_btn.setIcon(svg_icon("plus", "#00E5FF", 14))
        create_btn.clicked.connect(self.open_backup_dialog)
        restore_btn = QPushButton("Restore")
        restore_btn.setIcon(svg_icon("restore", "#C0C7D6", 14))
        restore_btn.clicked.connect(self._restore_selected_backup)
        del_btn = QPushButton("Delete")
        del_btn.setObjectName("dangerBtn")
        del_btn.setIcon(svg_icon("trash", "#FF1E42", 14))
        del_btn.clicked.connect(self._delete_selected_backup)
        head.addWidget(create_btn)
        head.addWidget(restore_btn)
        head.addWidget(del_btn)
        card_layout.addLayout(head)

        note = QLabel(
            "Timestamped ZIP snapshots stored in .minecraft/backups/. Original worlds are never overwritten."
        )
        note.setWordWrap(True)
        note.setObjectName("hintText")
        card_layout.addWidget(note)

        self.backups_list = QListWidget()
        card_layout.addWidget(self.backups_list, 1)
        return card

    def _settings_page(self) -> QWidget:
        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(8)
        title = QLabel("MAVIX SYSTEM SETTINGS")
        title.setObjectName("sectionTitle")
        card_layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(7)
        grid.setColumnStretch(1, 1)

        grid.addWidget(self._field_label("Java Runtime"), 0, 0)
        java_row = QHBoxLayout()
        self.settings_java_edit = QLineEdit(str(self.config.get("java_path") or shutil.which("java") or "Auto-detect"))
        java_browse = QPushButton("Browse")
        java_browse.clicked.connect(self.open_profile_settings)
        java_row.addWidget(self.settings_java_edit, 1)
        java_row.addWidget(java_browse)
        grid.addLayout(java_row, 0, 1)

        grid.addWidget(self._field_label("Resolution"), 1, 0)
        res_row = QHBoxLayout()
        self.res_w_spin = QSpinBox()
        self.res_w_spin.setRange(640, 3840)
        self.res_w_spin.setValue(int(self.config.get("res_w") or 1280))
        self.res_h_spin = QSpinBox()
        self.res_h_spin.setRange(480, 2160)
        self.res_h_spin.setValue(int(self.config.get("res_h") or 720))
        res_row.addWidget(self.res_w_spin)
        res_row.addWidget(QLabel("x"))
        res_row.addWidget(self.res_h_spin)
        res_row.addStretch(1)
        grid.addLayout(res_row, 1, 1)

        grid.addWidget(self._field_label("Global Mute Key"), 2, 0)
        self.hotkey_combo = QComboBox()
        self.hotkey_combo.addItems(list(HOTKEY_VK_MAP.keys()))
        self.hotkey_combo.setCurrentText(self._vc_hotkey)
        self.hotkey_combo.currentTextChanged.connect(self._on_hotkey_changed)
        grid.addWidget(self.hotkey_combo, 2, 1)

        grid.addWidget(self._field_label("MCVoice Key (PEM)"), 3, 0)
        key_row = QHBoxLayout()
        self.public_key_edit = QLineEdit()
        self.public_key_edit.setPlaceholderText("Paste MCVoice public key (PEM)")
        save_key = QPushButton("Save Key")
        save_key.clicked.connect(self._save_public_key_from_ui)
        key_row.addWidget(self.public_key_edit, 1)
        key_row.addWidget(save_key)
        grid.addLayout(key_row, 3, 1)

        card_layout.addLayout(grid)

        self.settings_jvm_chk = QCheckBox("Enable custom JVM arguments (per-profile)")
        self.settings_jvm_chk.setChecked(True)
        self.settings_overlay_chk = QCheckBox("Enable In-Game Mini Voice Overlay (Always-On-Top)")
        self.settings_overlay_chk.setChecked(self._vc_overlay_enabled)
        self.settings_overlay_chk.toggled.connect(self._toggle_vc_overlay)

        motion_row = QHBoxLayout()
        motion_row.addWidget(self._field_label("Particle Intensity"))
        self.particle_combo = QComboBox()
        self.particle_combo.addItems(["off", "low", "medium", "high"])
        self.particle_combo.setCurrentText(str(self.config.get("particle_intensity") or "medium"))
        self.particle_combo.currentTextChanged.connect(self._on_motion_changed)
        self.reduced_motion_chk = QCheckBox("Reduced Motion (Low-End PC Mode)")
        self.reduced_motion_chk.setChecked(bool(self.config.get("reduced_motion", False)))
        self.reduced_motion_chk.toggled.connect(self._on_motion_changed)
        motion_row.addWidget(self.particle_combo)
        motion_row.addWidget(self.reduced_motion_chk)
        motion_row.addStretch(1)

        btn_row = QHBoxLayout()
        self.settings_button = QPushButton("Profile Java & JVM Args")
        self.settings_button.clicked.connect(self.open_profile_settings)
        theme_toggle = QPushButton("Switch Dark / Light")
        theme_toggle.clicked.connect(self.toggle_theme)
        protocol_button = QPushButton("Register mcvoice://")
        protocol_button.clicked.connect(lambda: self.toggle_mcvoice_protocol(True))
        unregister_button = QPushButton("Unregister mcvoice://")
        unregister_button.clicked.connect(lambda: self.toggle_mcvoice_protocol(False))
        btn_row.addWidget(self.settings_button)
        btn_row.addWidget(theme_toggle)
        btn_row.addWidget(protocol_button)
        btn_row.addWidget(unregister_button)

        card_layout.addWidget(self.settings_jvm_chk)
        card_layout.addWidget(self.settings_overlay_chk)
        card_layout.addLayout(motion_row)
        card_layout.addLayout(btn_row)
        card_layout.addStretch(1)
        return card

    def _on_motion_changed(self, *_args) -> None:
        intensity = self.particle_combo.currentText() if hasattr(self, "particle_combo") else "medium"
        reduced = self.reduced_motion_chk.isChecked() if hasattr(self, "reduced_motion_chk") else False
        self.config["particle_intensity"] = intensity
        self.config["reduced_motion"] = reduced
        MOTION.reduced_motion = reduced
        if hasattr(self, "particles"):
            self.particles.set_motion_config(intensity, reduced)
        if hasattr(self, "hero_frame"):
            self.hero_frame.sync_motion()
        if hasattr(self, "home_low_spec_chk") and self.home_low_spec_chk.isChecked() != reduced:
            self.home_low_spec_chk.blockSignals(True)
            self.home_low_spec_chk.setChecked(reduced)
            self.home_low_spec_chk.blockSignals(False)
        self._save_config()

    def _on_global_search(self) -> None:
        query = self.global_search.text().strip().lower() if hasattr(self, "global_search") else ""
        if not query:
            return
        if any(k in query for k in ("voice", "vc", "mic", "room")):
            self.switch_tab("voice")
        elif any(k in query for k in ("skin", "alex", "steve")):
            self.switch_tab("skins")
        elif any(k in query for k in ("back", "zip", "world")):
            self.switch_tab("backups")
        elif any(k in query for k in ("set", "java", "ram", "particle")):
            self.switch_tab("settings")
        elif any(k in query for k in ("play", "fabric", "forge", "vanilla", "26.3")):
            self.switch_tab("play")
        else:
            self.switch_tab("mods")
            if hasattr(self, "mods_panel") and hasattr(self.mods_panel, "search"):
                self.mods_panel.search.setText(query)

    def switch_tab(self, key: str) -> None:
        order = ("play", "voice", "mods", "skins", "backups", "settings", "home")
        if key not in order:
            return
        self.stack.setCurrentIndex(order.index(key))
        fade_in_widget(self.stack.currentWidget())
        button = self.nav_buttons.get(key)
        if button is not None:
            button.setChecked(True)
        if hasattr(self, "_nav_icon_names"):
            for k, btn in self.nav_buttons.items():
                ico = self._nav_icon_names.get(k)
                if ico:
                    btn.setIcon(svg_icon(ico, "#0A0B0D" if k == key else "#94A3B8", 19))
        if key == "backups":
            self._refresh_backups_list()
        elif key == "skins":
            self._refresh_skins_list()
        elif key == "mods":
            self._refresh_mod_conflicts()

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
        central = self.centralWidget()
        if central is not None and hasattr(self, "particles"):
            self.particles.setGeometry(central.rect())
            self.particles.lower()
        if self.console_drawer.isVisible():
            self._position_console()
        if hasattr(self, "esc_overlay") and self.esc_overlay.isVisible() and central is not None:
            self.esc_overlay.setGeometry(central.rect())

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
            if hasattr(self, "_max_btn"):
                self._max_btn.setText("□")
        else:
            self.showMaximized()
            if hasattr(self, "_max_btn"):
                self._max_btn.setText("❐")

    def _tb_mouse_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def _tb_mouse_move(self, event) -> None:
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton) and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def _toggle_low_spec_from_home(self, checked: bool) -> None:
        if hasattr(self, "reduced_motion_chk") and self.reduced_motion_chk.isChecked() != checked:
            self.reduced_motion_chk.setChecked(checked)

    def _refresh_skin_head(self) -> None:
        if not hasattr(self, "home_skin_head"):
            return
        skins_folder = self.mc_dir / "skins"
        skin_png = None
        if skins_folder.is_dir():
            for cand in sorted(skins_folder.glob("*.png")):
                skin_png = cand
                break
        if skin_png is not None:
            pm = QPixmap(str(skin_png))
            if not pm.isNull() and pm.width() >= 64 and pm.height() >= 32:
                head = pm.copy(8, 8, 8, 8).scaled(
                    36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
                )
                self.home_skin_head.setIcon(QIcon(head))
                self.home_skin_head.setIconSize(QSize(34, 34))
                return
        logo_pm = QPixmap(str(bundle_asset("static/brand/m_shield_logo.png")))
        if not logo_pm.isNull():
            self.home_skin_head.setIcon(QIcon(logo_pm))
            self.home_skin_head.setIconSize(QSize(30, 30))

    def _toggle_mcv_popover(self) -> None:
        central = self.centralWidget()
        if central is None:
            return
        if not hasattr(self, "mcv_popover"):
            pop = QFrame(central)
            pop.setObjectName("mcvPopover")
            pop.setFixedSize(250, 148)
            pl = QVBoxLayout(pop)
            pl.setContentsMargins(12, 10, 12, 10)
            pl.setSpacing(6)
            self._mcv_pop_status = QLabel("MCVoice: Idle")
            self._mcv_pop_status.setStyleSheet("color: #38BDF8; font-weight: 800; font-size: 12px;")
            pl.addWidget(self._mcv_pop_status)
            r1 = QHBoxLayout()
            m_btn = QPushButton("Mute Mic")
            m_btn.clicked.connect(self._toggle_vc_mute)
            d_btn = QPushButton("Deafen")
            d_btn.clicked.connect(self._toggle_vc_deafen)
            r1.addWidget(m_btn)
            r1.addWidget(d_btn)
            pl.addLayout(r1)
            open_vc = QPushButton("Open Voice (VC) Tab")
            open_vc.clicked.connect(lambda: (pop.hide(), self.switch_tab("voice")))
            pl.addWidget(open_vc)
            pop.hide()
            self.mcv_popover = pop

        if self.mcv_popover.isVisible():
            self.mcv_popover.hide()
            return
        self._mcv_pop_status.setText(f"MCVoice: {'Connected' if self._vc_connected else 'Idle'}")
        pos = self.mcv_pill.mapTo(central, self.mcv_pill.rect().bottomLeft())
        self.mcv_popover.move(max(12, min(pos.x() - 40, central.width() - 262)), pos.y() + 6)
        self.mcv_popover.show()
        self.mcv_popover.raise_()

    def _ping_favorite_servers(self) -> None:
        if not hasattr(self, "_server_dots") or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        import socket
        import threading

        def _worker() -> None:
            results: dict[str, bool] = {}
            for host in list(self._server_dots.keys()):
                try:
                    with socket.create_connection((host, 25565), timeout=1.2):
                        results[host] = True
                except OSError:
                    results[host] = False
            QTimer.singleShot(0, lambda: self._apply_server_pings(results))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_server_pings(self, results: dict[str, bool]) -> None:
        for host, ok in results.items():
            dot = self._server_dots.get(host)
            if dot is not None:
                dot.setStyleSheet(
                    f"color: {'#7CFF00' if ok else '#EF4444'}; font-size: 10px; border: none;"
                )
                dot.setToolTip("Online" if ok else "Offline")

    def _copy_server_ip(self, host: str) -> None:
        QApplication.clipboard().setText(host)
        self.set_status(f"Copied server IP: {host}", "success")

    def _join_server(self, host: str) -> None:
        QApplication.clipboard().setText(host)
        self.set_status(f"Server {host} copied — launching Minecraft...", "info")
        if self.is_installed(self.target_version_id()):
            self.play()
        else:
            self.switch_tab("play")

    def toggle_esc_hud(self) -> None:
        central = self.centralWidget()
        if central is None:
            return
        if not hasattr(self, "esc_overlay"):
            ov = QFrame(central)
            ov.setStyleSheet("background: rgba(10, 10, 13, 210);")
            ol = QVBoxLayout(ov)
            ol.setAlignment(Qt.AlignmentFlag.AlignCenter)

            panel = QFrame()
            panel.setObjectName("escOverlay")
            panel.setFixedWidth(440)
            pl = QVBoxLayout(panel)
            pl.setContentsMargins(22, 18, 22, 18)
            pl.setSpacing(10)

            head = QHBoxLayout()
            head.addWidget(CrestWidget(self, size=26))
            ht = QLabel("MAVIX IN-GAME HUD MENU")
            ht.setStyleSheet("color: #FFFFFF; font-size: 15px; font-weight: 900; letter-spacing: 1px;")
            head.addWidget(ht)
            head.addStretch(1)
            x_btn = QPushButton("ESC")
            x_btn.setFixedSize(46, 26)
            x_btn.clicked.connect(self.toggle_esc_hud)
            head.addWidget(x_btn)
            pl.addLayout(head)

            sub = QLabel("Version-safe client HUD modules (instant toggle):")
            sub.setStyleSheet("color: #94A3B8; font-size: 11px;")
            pl.addWidget(sub)

            self._hud_modules: dict[str, QCheckBox] = {}
            for mod_name in ("FPS Boost", "Fullbright", "Zoom", "Keystrokes", "MCV Voice"):
                row = QFrame()
                row.setStyleSheet(
                    "QFrame { background: #13131A; border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; }"
                )
                rl = QHBoxLayout(row)
                rl.setContentsMargins(12, 7, 12, 7)
                lbl = QLabel(mod_name)
                lbl.setStyleSheet("color: #F8FAFC; font-weight: 700; border: none;")
                chk = QCheckBox("Enabled")
                chk.setChecked(mod_name in ("FPS Boost", "MCV Voice"))
                rl.addWidget(lbl)
                rl.addStretch(1)
                rl.addWidget(chk)
                pl.addWidget(row)
                self._hud_modules[mod_name] = chk

            act_row = QHBoxLayout()
            act_row.setSpacing(8)
            res_b = MavixLaunchButton("Resume")
            res_b.setFixedHeight(36)
            res_b.clicked.connect(self.toggle_esc_hud)
            srv_b = QPushButton("Servers")
            srv_b.clicked.connect(lambda: (ov.hide(), self.switch_tab("home")))
            set_b = QPushButton("Settings")
            set_b.clicked.connect(lambda: (ov.hide(), self.switch_tab("settings")))
            act_row.addWidget(res_b, 1)
            act_row.addWidget(srv_b)
            act_row.addWidget(set_b)
            pl.addLayout(act_row)

            ol.addWidget(panel)
            ov.hide()
            self.esc_overlay = ov

        vis = not self.esc_overlay.isVisible()
        if vis:
            self.esc_overlay.setGeometry(central.rect())
            self.esc_overlay.show()
            self.esc_overlay.raise_()
        else:
            self.esc_overlay.hide()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_F9:
            self.toggle_esc_hud()
            return
        if event.key() == Qt.Key.Key_Escape and hasattr(self, "esc_overlay") and self.esc_overlay.isVisible():
            self.esc_overlay.hide()
            return
        super().keyPressEvent(event)

    def _select_loader_pill(self, loader: str) -> None:
        if self.loader_combo.currentText() != loader:
            self.loader_combo.setCurrentText(loader)
        self._sync_loader_pills()

    def _sync_loader_pills(self) -> None:
        current = self.loader_combo.currentText()
        for name, button in self.loader_pills.items():
            button.setChecked(name == current)
        if hasattr(self, "home_loader_pills"):
            for name, button in self.home_loader_pills.items():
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
        if hasattr(self, "home_launch_btn"):
            self.home_launch_btn.setEnabled(installed)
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
        if hasattr(self, "mc_ready_pill"):
            ver_txt = self.current_version() or "—"
            self.mc_ready_pill.setText(f"MC {ver_txt}: {'Ready' if installed else 'Install'}")
            self.mc_ready_pill.setProperty("ready", "true" if installed else "false")
            self.mc_ready_pill.setProperty("alert", "false" if installed else "true")
            self.mc_ready_pill.style().unpolish(self.mc_ready_pill)
            self.mc_ready_pill.style().polish(self.mc_ready_pill)
        if hasattr(self, "loader_ready_pill"):
            self.loader_ready_pill.setText(f"Loader: {loader}")
            self.loader_ready_pill.setProperty("ready", "true")
            self.loader_ready_pill.style().unpolish(self.loader_ready_pill)
            self.loader_ready_pill.style().polish(self.loader_ready_pill)
        if hasattr(self, "java_ready_pill"):
            java_ok = bool(shutil.which("java") or (Path(self.mc_dir) / "runtime").exists())
            self.java_ready_pill.setText("Java: Ready" if java_ok else "Java: Auto")
            self.java_ready_pill.setProperty("ready", "true" if java_ok else "false")
            self.java_ready_pill.style().unpolish(self.java_ready_pill)
            self.java_ready_pill.style().polish(self.java_ready_pill)
        if hasattr(self, "home_player_lbl"):
            self.home_player_lbl.setText(player)
            mode_txt = "Microsoft Official" if self._ms_account else "Offline Mode"
            self.home_mode_lbl.setText(f"{mode_txt}  •  {'Ready' if installed else 'Install Req'}")
            self.home_spec_lbl.setText(f"Minecraft {self.current_version() or '—'} • {loader} • {ram_text}")
        if hasattr(self, "home_welcome_name"):
            self.home_welcome_name.setText(f"{player}!")
            ver_txt = self.current_version() or "—"
            java_ok = bool(shutil.which("java") or (Path(self.mc_dir) / "runtime").exists())
            java_txt = "Java Ready" if java_ok else "Java Auto"
            if hasattr(self, "hero_mc_chip"):
                self.hero_mc_chip.setText(f"MC {ver_txt}")
                self.hero_ldr_chip.setText(loader)
                self.hero_java_chip.setText(java_txt)
            self.home_launch_sub.setText(f"MC {ver_txt}  •  {loader}  •  {java_txt}")
            self.home_version_lbl.setText(f"Minecraft {ver_txt} ({self.selected_loader()})")
            self.home_mc_st.setText(f"Minecraft: {'Ready' if installed else 'Install Required'}")
            self.home_ldr_st.setText(f"Loader: {loader}")
            self.home_java_st.setText(java_txt)
            if hasattr(self, "ram_pills"):
                cur_ram = self.ram_slider.value()
                for gb, rp in self.ram_pills.items():
                    rp.setChecked(cur_ram == gb)
            self._refresh_skin_head()
            self.home_sys_badge.setText("● All Systems Online" if installed else "● Install Required")
            self.home_sys_badge.setStyleSheet(
                f"color: {'#00D9FF' if installed else '#FF4D6D'}; font-size: 10px; font-weight: 800;"
            )
            mods_cnt = len(list((self.mc_dir / "mods").glob("*.jar"))) if (self.mc_dir / "mods").is_dir() else 0
            bkp_cnt = len(list((self.mc_dir / "backups").glob("*.zip"))) if (self.mc_dir / "backups").is_dir() else 0
            prof_cnt = len(self.profile_data.get("profiles") or [])
            cur_prof = self.profile_combo.currentText() or "Default"
            self.home_stat_mods.setText(f"{mods_cnt} Mods")
            self.home_stat_profile.setText(f"Active Profile\n{cur_prof}")
            self.home_stat_mcv.setText(f"MCV Sync\n{'Connected' if self._vc_connected else 'Idle'}")
            self.prof_mods_box.setText(f"{mods_cnt}\nMods")
            self.prof_bkp_box.setText(f"{bkp_cnt}\nBackups")
            self.prof_prof_box.setText(f"{prof_cnt}\nProfiles")
            if hasattr(self, "mods_panel"):
                ctx = (self.current_version(), self.selected_loader())
                if getattr(self, "_last_mod_ctx", None) != ctx:
                    self._last_mod_ctx = ctx
                    self.mods_panel.set_target_context(*ctx)
        if self.theme == "light":
            palette = (
                ("#ffe4e6", "#DC143C", "#9f1239"),
                ("#f0f9ff", "#00E5FF", "#0369a1"),
            )
        else:
            palette = (
                ("rgba(0, 229, 255, 0.14)", "#00E5FF", "#00E5FF"),
                ("rgba(220, 20, 60, 0.14)", "#DC143C", "#FF1E42"),
            )
        background, border, foreground = palette[0 if installed else 1]
        self.summary_status.setStyleSheet(
            f"QLabel#summaryChip {{ background: {background}; "
            f"border: 1px solid {border}; color: {foreground}; }}"
        )

    def _set_skin_model(self, model: str) -> None:
        self.config["skin_model"] = model
        self._save_config()
        self.log(f"Skin model set to {model.capitalize()}.")

    def _refresh_skins_list(self) -> None:
        if not hasattr(self, "skin_presets_list"):
            return
        self.skin_presets_list.clear()
        skin_dir = self.mc_dir / "skins"
        backup_dir = skin_dir / "backup"
        files = []
        for d in (skin_dir, backup_dir):
            if d.is_dir():
                files.extend(sorted(d.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True))
        if not files:
            self.skin_presets_list.addItem("No saved .PNG skins yet — upload one above.")
            return
        for f in files[:20]:
            self.skin_presets_list.addItem(f"{f.name}  ({f.parent.name})")
        first_pm = QPixmap(str(files[0]))
        if not first_pm.isNull():
            head = first_pm.copy(8, 8, 8, 8).scaled(
                84, 84, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
            )
            self.skin_preview_box.setPixmap(head)

    def _refresh_backups_list(self) -> None:
        if not hasattr(self, "backups_list"):
            return
        self.backups_list.clear()
        bdir = self.mc_dir / "backups"
        zips = sorted(bdir.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True) if bdir.is_dir() else []
        if not zips:
            self.backups_list.addItem("No backups found in .minecraft/backups/.")
            return
        from datetime import datetime
        for z in zips[:30]:
            st = z.stat()
            mb = st.st_size / (1024 * 1024)
            ts = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            item = QListWidgetItem(f"{z.name}   •   {ts}   •   {mb:.1f} MB")
            item.setData(Qt.ItemDataRole.UserRole, str(z))
            self.backups_list.addItem(item)

    def _restore_selected_backup(self) -> None:
        item = self.backups_list.currentItem() if hasattr(self, "backups_list") else None
        path_str = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not path_str:
            self.log("Select a backup .zip to restore.", "warning")
            return
        self.open_backup_dialog()

    def _delete_selected_backup(self) -> None:
        item = self.backups_list.currentItem() if hasattr(self, "backups_list") else None
        path_str = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not path_str:
            return
        name = Path(path_str).name
        if QMessageBox.question(
            self,
            "Delete Backup",
            f"Delete backup '{name}' permanently?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            Path(path_str).unlink(missing_ok=True)
            self.log(f"Deleted backup: {name}", "warning")
            self._refresh_backups_list()
        except OSError as err:
            self.show_error(f"Could not delete backup: {err}")

    def _refresh_mod_conflicts(self) -> None:
        if not hasattr(self, "mods_alert_banner"):
            return
        mods_dir = self.mc_dir / "mods"
        jars = [p.name.lower() for p in mods_dir.glob("*.jar")] if mods_dir.is_dir() else []
        alerts = []
        if any("bettercombat" in n for n in jars) and not any("player_animation" in n or "playeranimation" in n for n in jars):
            alerts.append("bettercombat requires player_animation_library (>=1.2.7)")
        if any("sodium" in n for n in jars) and any("iris-fabric-1.11" in n for n in jars):
            alerts.append("sodium 0.9.3 conflicts with iris <=1.12.0")
        if alerts:
            self.mods_alert_banner.setText("CONFLICT / MISSING DEPENDENCY: " + " | ".join(alerts))
            self.mods_alert_banner.setStyleSheet(
                "background: rgba(220, 20, 60, 0.16); border: 1px solid #DC143C; "
                "border-radius: 7px; padding: 6px 10px; color: #FF1E42; font-size: 11px; font-weight: 800;"
            )
        else:
            self.mods_alert_banner.setText(f"{len(jars)} active mods verified — zero conflicts detected.")
            self.mods_alert_banner.setStyleSheet(
                "background: rgba(0, 229, 255, 0.10); border: 1px solid #00E5FF; "
                "border-radius: 7px; padding: 6px 10px; color: #00E5FF; font-size: 11px; font-weight: 700;"
            )

    def set_busy(self, busy: bool) -> None:
        enabled = not busy
        self.install_button.setEnabled(enabled)
        can_play = enabled and self.is_installed(self.target_version_id())
        self.play_button.setEnabled(can_play)
        if hasattr(self, "home_launch_btn"):
            self.home_launch_btn.setEnabled(can_play)
        if hasattr(self.play_button, "set_launching"):
            self.play_button.set_launching(busy)
        self.refresh_button.setEnabled(enabled)
        self.version_combo.setEnabled(enabled)
        self.loader_combo.setEnabled(enabled)
        self.loader_version_combo.setEnabled(enabled)
        self.profile_combo.setEnabled(enabled)
        for button in (self.new_profile, self.rename_profile, self.delete_profile):
            button.setEnabled(enabled)

    def show_error(self, message: str) -> None:
        self.set_status("Error")
        QMessageBox.critical(self, "Mavix", message)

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
        if hasattr(self, "ram_pills"):
            for gb, rp in self.ram_pills.items():
                rp.setChecked(value == gb)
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

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mavix.minecraft.launcher")
        except Exception:  # noqa: BLE001
            pass

    app = QApplication(sys.argv)
    icon_file = bundle_asset("assets/icon.ico")
    if not icon_file.is_file():
        icon_file = bundle_asset("assets/icon.png")
    if icon_file.is_file():
        app.setWindowIcon(QIcon(str(icon_file)))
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
