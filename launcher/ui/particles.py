"""Rich lightweight Canvas-style 2D particle system for MAVIX (crimson, magenta, cyan)."""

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
    QColor(124, 255, 0),   # Toxic Lime #7CFF00
    QColor(101, 232, 0),   # Lime Green #65E800
    QColor(124, 255, 0),
    QColor(148, 163, 184), # Titanium Silver
    QColor(56, 189, 248),  # Subtle Ice Cyan
)


class _Particle:
    __slots__ = ("x", "y", "vx", "vy", "r", "color", "alpha", "phase", "spark", "speed")

    def __init__(self, w: int, h: int, rng: random.Random) -> None:
        self.x = rng.uniform(0.0, max(1.0, float(w)))
        self.y = rng.uniform(0.0, max(1.0, float(h)))
        self.speed = rng.uniform(0.55, 1.45)
        self.vx = rng.uniform(-0.28, 0.28) * self.speed
        self.vy = rng.uniform(-0.55, -0.14) * self.speed
        self.spark = rng.random() < 0.24
        self.r = rng.uniform(2.2, 3.8) if self.spark else rng.uniform(1.1, 2.4)
        self.color = rng.choice(_PALETTE)
        self.alpha = rng.randint(135, 230) if self.spark else rng.randint(65, 140)
        self.phase = rng.uniform(0.0, math.tau)


class ParticleOverlay(QWidget):
    """Non-intrusive background particle canvas behind MAVIX UI elements."""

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
        self._timer.setInterval(33 if self._intensity == "high" else 45)
        self._timer.timeout.connect(self._step)
        self._sync_timer()

    def set_motion_config(self, intensity: str, reduced_motion: bool) -> None:
        self._intensity = intensity if intensity in INTENSITY_COUNTS else "medium"
        self._reduced_motion = bool(reduced_motion)
        self._timer.setInterval(55 if self._intensity == "low" else (33 if self._intensity == "high" else 45))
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
        target = 0 if self._reduced_motion else INTENSITY_COUNTS.get(self._intensity, 52)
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
        self._ambient_phase = (self._ambient_phase + 0.018) % math.tau
        for p in self._particles:
            p.x += p.vx + math.sin(self._ambient_phase + p.phase) * 0.12
            p.y += p.vy
            p.phase += 0.05
            if p.y < -10:
                p.y = h + 8.0
                p.x = self._rng.uniform(0.0, float(w))
            if p.x < -10:
                p.x = w + 8.0
            elif p.x > w + 10:
                p.x = -8.0
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        w, h = max(1, self.width()), max(1, self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Layered red, purple and cyan ambient lighting
        dx = math.sin(self._ambient_phase) * 46.0
        dy = math.cos(self._ambient_phase * 0.7) * 24.0
        g1 = QRadialGradient(QPointF(w * 0.14 + dx, h * 0.22 + dy), max(w, h) * 0.45)
        g1.setColorAt(0.0, QColor(124, 255, 0, 24))
        g1.setColorAt(0.5, QColor(101, 232, 0, 10))
        g1.setColorAt(1.0, QColor(10, 11, 13, 0))
        painter.fillRect(self.rect(), g1)

        g2 = QRadialGradient(QPointF(w * 0.85 - dx, h * 0.75 - dy), max(w, h) * 0.42)
        g2.setColorAt(0.0, QColor(124, 255, 0, 18))
        g2.setColorAt(0.55, QColor(42, 46, 53, 12))
        g2.setColorAt(1.0, QColor(10, 11, 13, 0))
        painter.fillRect(self.rect(), g2)

        if self._reduced_motion:
            return

        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            pulse = 0.68 + 0.32 * math.sin(p.phase)
            a = max(18, min(240, int(p.alpha * pulse)))
            col = QColor(p.color.red(), p.color.green(), p.color.blue(), a)
            if p.spark:
                painter.setBrush(QColor(p.color.red(), p.color.green(), p.color.blue(), int(a * 0.22)))
                painter.drawEllipse(QPointF(p.x, p.y), p.r * 2.6, p.r * 2.6)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(p.x, p.y), p.r, p.r)
        painter.end()
