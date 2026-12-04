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
    "low": 24,
    "medium": 52,
    "high": 85,
}

_PALETTE = (
    QColor(255, 23, 68),   # Crimson Red #FF1744
    QColor(255, 23, 68),
    QColor(0, 217, 255),   # Electric Cyan #00D9FF
    QColor(0, 217, 255),
    QColor(213, 0, 249),   # Neon Magenta #D500F9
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
        self._timer.setInterval(16 if self._intensity == "high" else 22)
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
        g1.setColorAt(0.0, QColor(255, 23, 68, 46))
        g1.setColorAt(0.5, QColor(213, 0, 249, 22))
        g1.setColorAt(1.0, QColor(7, 7, 11, 0))
        painter.fillRect(self.rect(), g1)

        g2 = QRadialGradient(QPointF(w * 0.85 - dx, h * 0.75 - dy), max(w, h) * 0.42)
        g2.setColorAt(0.0, QColor(0, 217, 255, 36))
        g2.setColorAt(0.55, QColor(213, 0, 249, 14))
        g2.setColorAt(1.0, QColor(7, 7, 11, 0))
        painter.fillRect(self.rect(), g2)

        if self._reduced_motion:
            return

        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            pulse = 0.68 + 0.32 * math.sin(p.phase)
            a = max(18, min(240, int(p.alpha * pulse)))
            col = QColor(p.color.red(), p.color.green(), p.color.blue(), a)
            if p.spark:
                halo = QRadialGradient(QPointF(p.x, p.y), p.r * 3.4)
                halo.setColorAt(0.0, QColor(p.color.red(), p.color.green(), p.color.blue(), int(a * 0.55)))
                halo.setColorAt(1.0, QColor(p.color.red(), p.color.green(), p.color.blue(), 0))
                painter.setBrush(halo)
                painter.drawEllipse(QPointF(p.x, p.y), p.r * 3.4, p.r * 3.4)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(p.x, p.y), p.r, p.r)
        painter.end()
