"""MAVIX Advanced Motion & Interaction System (PyQt6).

Provides:
- MotionState: global reduced-motion flag respected by all animations
- HeroBannerFrame: 5s vertical float + parallax + soft diagonal light sweep
- MavixLaunchButton: animated red->magenta gradient, light sweep, hover glow & launch pulse
- install_card_motion / install_button_motion / install_nav_motion: smooth hover glow & transitions
- fade_in_widget: smooth 220ms OutCubic page fade transition
"""

from __future__ import annotations

import math
import os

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
)
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QPushButton,
    QWidget,
)


class _MotionState:
    reduced_motion: bool = False


MOTION = _MotionState()


def _animations_allowed() -> bool:
    return (not MOTION.reduced_motion) and os.environ.get("QT_QPA_PLATFORM") != "offscreen"


class HeroBannerFrame(QFrame):
    """Cinematic hero banner with slow 5s float/parallax and soft light sweep."""

    def __init__(self, image_path: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("heroCard")
        self._pixmap = QPixmap(image_path) if image_path else QPixmap()
        self._phase = 0.0
        self._sweep = -0.4
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        if _animations_allowed():
            self._timer.start()

    def sync_motion(self) -> None:
        if _animations_allowed():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
            self.update()

    def _tick(self) -> None:
        win = self.window()
        if win is not None and (win.isMinimized() or not win.isVisible()):
            return
        self._phase = (self._phase + 0.042) % math.tau  # ~5s cycle at 30fps
        self._sweep += 0.008
        if self._sweep > 2.6:
            self._sweep = -0.5
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        painter.setClipPath(clip)

        if not self._pixmap.isNull():
            dy = math.sin(self._phase) * 4.0 if _animations_allowed() else 0.0
            dx = math.cos(self._phase * 0.5) * 3.0 if _animations_allowed() else 0.0
            scaled = self._pixmap.scaled(
                int(rect.width() + 18),
                int(rect.height() + 18),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = (scaled.width() - rect.width()) / 2.0 + dx
            sy = (scaled.height() - rect.height()) / 2.0 + dy
            painter.drawPixmap(QPointF(-sx, -sy), scaled)
        else:
            painter.fillRect(rect, QColor(17, 18, 26, 225))

        # Occasional soft diagonal light sweep
        if _animations_allowed() and 0.0 <= self._sweep <= 1.4:
            cx = rect.width() * self._sweep
            grad = QLinearGradient(cx - 120, 0, cx + 120, rect.height())
            grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            grad.setColorAt(0.5, QColor(255, 23, 68, 28))
            grad.setColorAt(1.0, QColor(0, 217, 255, 0))
            painter.fillRect(rect, grad)

        painter.setClipping(False)
        painter.setPen(QPen(QColor(213, 0, 249, 130), 1.2))
        painter.drawRoundedRect(rect.adjusted(0.6, 0.6, -0.6, -0.6), 14, 14)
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
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        if _animations_allowed():
            self._timer.start()

        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setBlurRadius(18)
        self._glow.setOffset(0, 0)
        self._glow.setColor(QColor(255, 23, 68, 125))
        self.setGraphicsEffect(self._glow)

    def set_launching(self, launching: bool) -> None:
        self._launching = bool(launching)
        self.update()

    def _tick(self) -> None:
        if not _animations_allowed():
            return
        win = self.window()
        if win is not None and (win.isMinimized() or not win.isVisible()):
            return
        self._sweep = (self._sweep + (0.028 if self._launching else 0.014))
        if self._sweep > 1.8:
            self._sweep = -0.4
        self._pulse = (self._pulse + 0.14) % math.tau
        if self._launching:
            self._glow.setBlurRadius(22 + 8 * math.sin(self._pulse))
            self._glow.setColor(QColor(0, 217, 255, 165))
        elif self._hovered:
            self._glow.setBlurRadius(26)
            self._glow.setColor(QColor(255, 23, 68, 195))
        else:
            self._glow.setBlurRadius(16)
            self._glow.setColor(QColor(255, 23, 68, 115))
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not _animations_allowed() or not self.isEnabled():
            return
        if 0.0 <= self._sweep <= 1.2:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.rect())
            clip = QPainterPath()
            clip.addRoundedRect(rect, 10, 10)
            painter.setClipPath(clip)
            cx = rect.width() * self._sweep
            sweep_grad = QLinearGradient(cx - 45, 0, cx + 45, rect.height())
            sweep_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep_grad.setColorAt(0.5, QColor(255, 255, 255, 55 if self._hovered else 34))
            sweep_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(rect, sweep_grad)
            painter.end()


class _HoverGlowFilter(QObject):
    """Smoothly animates neon drop-shadow glow on hover for cards and buttons."""

    def __init__(self, target: QWidget, color: QColor, base_blur: float = 0.0, hover_blur: float = 20.0) -> None:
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
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    col = QColor(255, 23, 68, 150) if accent == "crimson" else QColor(0, 217, 255, 130)
    card.installEventFilter(_HoverGlowFilter(card, col, base_blur=0.0, hover_blur=22.0))


def install_button_motion(btn: QWidget, accent: str = "cyan") -> None:
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    col = QColor(255, 23, 68, 165) if accent == "crimson" else QColor(0, 217, 255, 145)
    btn.installEventFilter(_HoverGlowFilter(btn, col, base_blur=0.0, hover_blur=16.0))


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
    widget._fade_anim = anim  # keep reference alive during animation
    anim.start()
