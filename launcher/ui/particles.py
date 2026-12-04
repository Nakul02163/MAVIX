"""Lightweight cyberpunk ambient particle overlay for Mavix (low-CPU, pauses when minimized)."""

from __future__ import annotations

import math
import os
import random

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget

INTENSITY_COUNTS = {
    "off": 0,
    "low": 14,
    "medium": 26,
    "high": 42,
}

_PALETTE = (
    QColor(255, 23, 68),   # Crimson Red #FF1744
    QColor(255, 23, 68),
    QColor(0, 217, 255),   # Electric Cyan #00D9FF
    QColor(0, 217, 255),
    QColor(213, 0, 249),   # Neon Magenta #D500F9
)


class _Particle:
    __slots__ = ("x", "y", "vx", "vy", "r", "color", "alpha", "phase", "spark")

    def __init__(self, w: int, h: int, rng: random.Random) -> None:
        self.x = rng.uniform(0.0, max(1.0, float(w)))
        self.y = rng.uniform(0.0, max(1.0, float(h)))
        self.vx = rng.uniform(-0.22, 0.22)
        self.vy = rng.uniform(-0.45, -0.10)
        self.spark = rng.random() < 0.16
        self.r = rng.uniform(1.8, 3.2) if self.spark else rng.uniform(1.0, 2.2)
        self.color = rng.choice(_PALETTE)
        self.alpha = rng.randint(95, 195) if self.spark else rng.randint(45, 115)
        self.phase = rng.uniform(0.0, math.tau)


class ParticleOverlay(QWidget):
    """Non-intrusive background particle canvas behind Mavix UI cards."""

    def __init__(self, parent=None, intensity: str = "medium", reduced_motion: bool = False) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._rng = random.Random(42)
        self._intensity = intensity if intensity in INTENSITY_COUNTS else "medium"
        self._reduced_motion = bool(reduced_motion)
        self._ambient_phase = 0.0
        self._particles: list[_Particle] = []
        self._timer = QTimer(self)
        self._timer.setInterval(16 if self._intensity == "high" else 24)
        self._timer.timeout.connect(self._step)
        self._sync_timer()

    def set_motion_config(self, intensity: str, reduced_motion: bool) -> None:
        self._intensity = intensity if intensity in INTENSITY_COUNTS else "medium"
        self._reduced_motion = bool(reduced_motion)
        self._timer.setInterval(33 if self._intensity == "low" else (16 if self._intensity == "high" else 22))
        self._rebuild_particles()
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._timer.stop()
            return
        if self._reduced_motion or INTENSITY_COUNTS.get(self._intensity, 0) == 0:
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def _rebuild_particles(self) -> None:
        target = 0 if self._reduced_motion else INTENSITY_COUNTS.get(self._intensity, 26)
        w, h = max(800, self.width()), max(600, self.height())
        if len(self._particles) < target:
            while len(self._particles) < target:
                self._particles.append(_Particle(w, h, self._rng))
        elif len(self._particles) > target:
            self._particles = self._particles[:target]

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._rebuild_particles()

    def _step(self) -> None:
        win = self.window()
        if win is not None and (win.isMinimized() or not win.isVisible()):
            return
        w, h = max(1, self.width()), max(1, self.height())
        self._ambient_phase = (self._ambient_phase + 0.015) % math.tau
        for p in self._particles:
            p.x += p.vx + math.sin(self._ambient_phase + p.phase) * 0.08
            p.y += p.vy
            p.phase += 0.04
            if p.y < -8:
                p.y = h + 6.0
                p.x = self._rng.uniform(0.0, float(w))
            if p.x < -8:
                p.x = w + 6.0
            elif p.x > w + 8:
                p.x = -6.0
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        w, h = max(1, self.width()), max(1, self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Subtle slow-moving ambient neon glow blobs
        dx = math.sin(self._ambient_phase) * 38.0
        g1 = QRadialGradient(QPointF(w * 0.16 + dx, h * 0.18), max(w, h) * 0.42)
        g1.setColorAt(0.0, QColor(255, 23, 68, 28))
        g1.setColorAt(0.55, QColor(213, 0, 249, 12))
        g1.setColorAt(1.0, QColor(7, 7, 11, 0))
        painter.fillRect(self.rect(), g1)

        g2 = QRadialGradient(QPointF(w * 0.84 - dx, h * 0.78), max(w, h) * 0.38)
        g2.setColorAt(0.0, QColor(0, 217, 255, 22))
        g2.setColorAt(1.0, QColor(7, 7, 11, 0))
        painter.fillRect(self.rect(), g2)

        if self._reduced_motion:
            return

        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            pulse = 0.72 + 0.28 * math.sin(p.phase)
            a = max(12, min(230, int(p.alpha * pulse)))
            col = QColor(p.color.red(), p.color.green(), p.color.blue(), a)
            if p.spark:
                glow = QColor(p.color.red(), p.color.green(), p.color.blue(), a // 3)
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(p.x, p.y), p.r * 2.3, p.r * 2.3)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(p.x, p.y), p.r, p.r)
        painter.end()
