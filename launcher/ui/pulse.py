"""Smooth dual-tone Bloodline Crimson -> Ice Frost Cyan activity waveform visualiser."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget


class PulseWidget(QWidget):
    """Animated smooth Crimson -> Rose -> Ice Cyan waveform line graph (no fake telemetry)."""

    def __init__(self, parent=None, height: int = 68):
        super().__init__(parent)
        self.setObjectName("pulseCard")
        self.setFixedHeight(height)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(75)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        self._phase += 0.14
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt callback
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = max(1, self.width()), max(1, self.height())
        mid_y = height / 2.0
        pad = 8.0

        # Subtle horizontal baseline
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        painter.drawLine(QPointF(pad, mid_y), QPointF(width - pad, mid_y))

        grad = QLinearGradient(0, 0, width, 0)
        grad.setColorAt(0.0, QColor("#E11D48"))
        grad.setColorAt(0.45, QColor("#FB7185"))
        grad.setColorAt(0.68, QColor("#38BDF8"))
        grad.setColorAt(1.0, QColor("#38BDF8"))

        path = QPainterPath()
        steps = 48
        for i in range(steps + 1):
            t = i / steps
            x = pad + t * (width - 2 * pad)
            envelope = math.sin(math.pi * t) ** 0.85
            amp = (
                math.sin(self._phase + t * 14.0) * 0.55
                + math.sin(self._phase * 0.65 - t * 8.0) * 0.45
            )
            y = mid_y + amp * envelope * (height * 0.36)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        painter.setPen(QPen(grad, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # Secondary harmonic glow
        path2 = QPainterPath()
        for i in range(steps + 1):
            t = i / steps
            x = pad + t * (width - 2 * pad)
            envelope = math.sin(math.pi * t)
            amp = math.cos(self._phase * 0.9 + t * 10.0) * 0.5
            y = mid_y + amp * envelope * (height * 0.24)
            if i == 0:
                path2.moveTo(x, y)
            else:
                path2.lineTo(x, y)

        glow_grad = QLinearGradient(0, 0, width, 0)
        glow_grad.setColorAt(0.0, QColor(225, 29, 72, 95))
        glow_grad.setColorAt(1.0, QColor(56, 189, 248, 95))
        painter.setPen(QPen(glow_grad, 1.4))
        painter.drawPath(path2)
        painter.end()
