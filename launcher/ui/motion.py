"""MAVIX Visual Quality & Motion System (PyQt6).

Provides:
- HeroBannerFrame: immersive floating artwork + fog + embers + light sweep
- LaunchGlowCard: dramatic Crimson-to-Magenta launch container with breathing glow & sweep
- CyberGlassCard: layered glassmorphism container with top inner highlight & corner accents
- MavixLaunchButton: animated signature launch button with gradient sweep & launch pulse
- install_card_motion / install_button_motion / fade_in_widget
"""

from __future__ import annotations

import math
import os
import random

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QLabel,
    QPushButton,
    QWidget,
)


class _MotionState:
    reduced_motion: bool = False


MOTION = _MotionState()


def _animations_allowed() -> bool:
    return (not MOTION.reduced_motion) and os.environ.get("QT_QPA_PLATFORM") != "offscreen"


class HeroBannerFrame(QFrame):
    """Immersive floating Minecraft hero banner with fog, embers & light sweep."""

    def __init__(self, image_path: str, cape_logo_path: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("heroCard")
        self._pixmap = QPixmap(image_path) if image_path else QPixmap()
        self._cape_logo = QPixmap(cape_logo_path) if cape_logo_path else QPixmap()
        self._phase = 0.0
        self._sweep = -0.4
        rng = random.Random(99)
        self._embers = [
            [rng.uniform(0.05, 0.96), rng.uniform(0.08, 0.92), rng.uniform(1.2, 2.8), rng.uniform(0.0, math.tau)]
            for _ in range(18)
        ]

        self._bg_label = QLabel(self)
        self._bg_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._bg_label.setScaledContents(True)
        if not self._pixmap.isNull():
            self._bg_label.setPixmap(self._pixmap)
        else:
            self._bg_label.setStyleSheet("background-color: #11121A;")

        self._scrim_label = QLabel(self)
        self._scrim_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._scrim_label.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(10, 11, 13, 210), stop:0.45 rgba(12, 14, 18, 125), "
            "stop:0.8 rgba(18, 24, 16, 45), stop:1 rgba(10, 11, 13, 95)); "
            "border-radius: 12px; "
            "border: 2px solid #7CFF00;"
        )

        self._crest_overlay = QLabel(self)
        self._crest_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if not self._cape_logo.isNull():
            self._crest_overlay.setPixmap(
                self._cape_logo.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
            self._crest_overlay.setStyleSheet("background: transparent; opacity: 0.85;")
        else:
            self._crest_overlay.hide()

        self._bg_label.lower()
        self._scrim_label.raise_()
        self._crest_overlay.raise_()

    def _update_bg_geometry(self) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        self._bg_label.setGeometry(0, 0, w, h)
        self._scrim_label.setGeometry(0, 0, w, h)
        self._crest_overlay.setGeometry(w - 46, 14, 32, 32)
        self._scrim_label.lower()
        self._bg_label.stackUnder(self._scrim_label)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_bg_geometry()

    def sync_motion(self) -> None:
        self._update_bg_geometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        # Background pixmap and readability scrim are rendered by child QLabels
        # so software/offscreen rasterizers preserve exact artwork colors.
        super().paintEvent(event)


class LaunchGlowCard(QFrame):
    """Dramatic Crimson-to-Magenta Launch Panel with breathing glow & light sweep."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("launchGlowCard")
        self._sweep = -0.3
        self._pulse = 0.0
        self._hovered = False
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        if _animations_allowed():
            self._timer.start()

    def _tick(self) -> None:
        win = self.window()
        if win is not None and (win.isMinimized() or not win.isVisible()):
            return
        self._pulse = (self._pulse + 0.08) % math.tau
        self._sweep += 0.015
        if self._sweep > 2.0:
            self._sweep = -0.4
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        painter.setClipPath(clip)

        bg = QLinearGradient(0, 0, rect.width(), rect.height())
        bg.setColorAt(0.0, QColor(74, 10, 34, 242))
        bg.setColorAt(0.5, QColor(24, 10, 28, 238))
        bg.setColorAt(1.0, QColor(58, 12, 48, 242))
        painter.fillRect(rect, bg)

        # Breathing radial crimson highlight
        glow_alpha = int((62 if self._hovered else 40) + 18 * math.sin(self._pulse))
        rg = QRadialGradient(QPointF(rect.width() * 0.25, rect.height() * 0.5), rect.width() * 0.58)
        rg.setColorAt(0.0, QColor(255, 23, 68, glow_alpha))
        rg.setColorAt(1.0, QColor(255, 23, 68, 0))
        painter.fillRect(rect, rg)

        # Top glass highlight
        painter.setPen(QPen(QColor(255, 255, 255, 42 if self._hovered else 24), 1.0))
        painter.drawLine(QPointF(16, 1), QPointF(rect.width() - 16, 1))

        if _animations_allowed() and 0.0 <= self._sweep <= 1.2:
            cx = rect.width() * self._sweep
            sg = QLinearGradient(cx - 75, 0, cx + 75, rect.height())
            sg.setColorAt(0.0, QColor(255, 255, 255, 0))
            sg.setColorAt(0.5, QColor(255, 255, 255, 40 if self._hovered else 24))
            sg.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(rect, sg)

        painter.setClipping(False)
        b_alpha = int(190 + 55 * math.sin(self._pulse)) if _animations_allowed() else 210
        bgrad = QLinearGradient(0, 0, rect.width(), 0)
        bgrad.setColorAt(0.0, QColor(255, 23, 68, b_alpha))
        bgrad.setColorAt(1.0, QColor(213, 0, 249, b_alpha))
        painter.setPen(QPen(bgrad, 1.8 if self._hovered else 1.4))
        painter.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), 14, 14)
        painter.end()


class CyberGlassCard(QFrame):
    """Layered glassmorphism card with inner top highlight & angular neon accent."""

    def __init__(self, accent: str = "cyan", parent=None) -> None:
        super().__init__(parent)
        self._accent = accent
        self.setObjectName("cyanCard" if accent == "cyan" else "panelCard")
        self._hovered = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        painter.setClipPath(clip)

        bg = QLinearGradient(0, 0, 0, rect.height())
        bg.setColorAt(0.0, QColor(20, 23, 28, 236 if self._hovered else 224))
        bg.setColorAt(1.0, QColor(12, 14, 18, 242))
        painter.fillRect(rect, bg)

        # Subtle inner ambient accent glow (soft at rest, toxic lime on hover)
        acol = QColor(124, 255, 0, 26 if self._hovered else 6)
        bcol = QColor(124, 255, 0, 195 if self._hovered else 42)

        ag = QRadialGradient(QPointF(rect.width() * 0.82, rect.height() * 0.15), rect.width() * 0.58)
        ag.setColorAt(0.0, acol)
        ag.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, ag)

        # Crisp top glass rim reflection
        painter.setPen(QPen(QColor(255, 255, 255, 30 if self._hovered else 14), 1.0))
        painter.drawLine(QPointF(14, 1), QPointF(rect.width() - 14, 1))

        painter.setClipping(False)
        if not self._hovered:
            bcol = QColor(42, 46, 53, 220)
        painter.setPen(QPen(bcol, 1.4 if self._hovered else 1.0))
        painter.drawRoundedRect(rect.adjusted(0.6, 0.6, -0.6, -0.6), 12, 12)
        painter.end()


class MavixLaunchButton(QPushButton):
    """Signature MAVIX launch button with animated gradient sweep & launch pulse."""

    def __init__(self, text: str = "▶  LAUNCH MINECRAFT", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("playButton")
        self._sweep = -0.3
        self._hovered = False
        self._launching = False
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        if _animations_allowed():
            self._timer.start()

    def set_launching(self, launching: bool) -> None:
        self._launching = bool(launching)
        self.update()

    def _tick(self) -> None:
        if not _animations_allowed():
            return
        win = self.window()
        if win is not None and (win.isMinimized() or not win.isVisible()):
            return
        prev_sweep = self._sweep
        self._sweep = (self._sweep + (0.032 if self._launching else 0.018))
        if self._sweep > 2.2:
            self._sweep = -0.4
        self._pulse = (self._pulse + 0.14) % math.tau
        if self._launching or (0.0 <= self._sweep <= 1.25) or (0.0 <= prev_sweep <= 1.25):
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        # Subtle pixel/voxel corner accents matching Toxic Lime Voxel Esports style
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 11, 13, 140))
        for px, py in ((6, 6), (rect.width() - 10, 6), (6, rect.height() - 12), (rect.width() - 10, rect.height() - 12)):
            painter.drawRect(QRectF(px, py, 4, 4))

        if _animations_allowed() and self.isEnabled() and 0.0 <= self._sweep <= 1.2:
            clip = QPainterPath()
            clip.addRoundedRect(rect, 10, 10)
            painter.setClipPath(clip)
            cx = rect.width() * self._sweep
            sweep_grad = QLinearGradient(cx - 45, 0, cx + 45, rect.height())
            sweep_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep_grad.setColorAt(0.5, QColor(255, 255, 255, 85 if self._hovered else 48))
            sweep_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(rect, sweep_grad)
        painter.end()


class _HoverGlowFilter(QObject):
    """Smoothly animates neon drop-shadow glow on hover for cards and buttons."""

    def __init__(self, target: QWidget, color: QColor, base_blur: float = 0.0, hover_blur: float = 24.0) -> None:
        super().__init__(target)
        self._target = target
        self._base_blur = base_blur
        self._hover_blur = hover_blur
        self._effect = QGraphicsDropShadowEffect(target)
        self._effect.setOffset(0, 0)
        self._effect.setBlurRadius(base_blur)
        self._effect.setColor(color)
        target.setGraphicsEffect(self._effect)

        self._anim = QPropertyAnimation(self._effect, b"blurRadius", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._target and _animations_allowed():
            et = event.type()
            if et == QEvent.Type.Enter:
                self._anim.stop()
                self._anim.setStartValue(self._effect.blurRadius())
                self._anim.setEndValue(self._hover_blur)
                self._anim.start()
            elif et == QEvent.Type.Leave:
                self._anim.stop()
                self._anim.setStartValue(self._effect.blurRadius())
                self._anim.setEndValue(self._base_blur)
                self._anim.start()
        return False


def install_card_motion(card: QWidget, accent: str = "cyan") -> None:
    """Lightweight hover cursor & native CyberGlassCard rim glow (zero CPU shadow blur)."""
    card.setAttribute(Qt.WidgetAttribute.WA_Hover, True)


def install_button_motion(btn: QWidget, accent: str = "cyan") -> None:
    """Lightweight pointing-hand cursor & QSS hover transition (zero CPU shadow blur)."""
    btn.setCursor(Qt.CursorShape.PointingHandCursor)


def fade_in_widget(widget: QWidget | None, duration_ms: int = 210) -> None:
    """Smooth opacity fade-in when switching pages (skipped in offscreen/reduced motion)."""
    if widget is None or not _animations_allowed():
        return
    eff = widget.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.35)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._fade_anim = anim
    anim.start()
