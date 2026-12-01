"""Animated Bloodline Obsidian Shield Crest with Frost Cyan Diamond used in the launcher."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QWidget

from ..core.paths import bundle_asset


class CrestWidget(QWidget):
    """Floating Bloodline Obsidian metallic Shield-M crest (with vector fallback)."""

    def __init__(self, parent=None, size: int = 112):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._phase = 0.0
        logo_path = bundle_asset("static/brand/m_shield_logo.png")
        if not logo_path.is_file():
            logo_path = bundle_asset("assets/minilauncher-logo.png")
        self._pixmap = QPixmap(str(logo_path)) if logo_path.is_file() else QPixmap()
        self._timer = QTimer(self)
        self._timer.setInterval(90)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        self._phase += 0.07
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt callback
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if not self._pixmap.isNull():
            bob = math.sin(self._phase) * (self.height() * 0.015)
            pad = max(1.0, self.width() * 0.02)
            target = QRectF(pad, pad + bob, self.width() - pad * 2, self.height() - pad * 2)
            painter.drawPixmap(target, self._pixmap, QRectF(self._pixmap.rect()))
            return

        painter.scale(self.width() / 120.0, self.height() / 120.0)
        painter.translate(0, math.sin(self._phase) * 1.8)

        pulse = (math.sin(self._phase * 1.4) + 1.0) / 2.0

        # Subtle Crimson ambient glow behind shield
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(225, 29, 72, int(24 + pulse * 34)))
        radius = 44 + pulse * 4
        painter.drawEllipse(QPointF(60, 60), radius, radius)

        # Outer Bloodline Shield Frame
        shield = QPolygonF([
            QPointF(60, 10),
            QPointF(100, 26),
            QPointF(94, 78),
            QPointF(60, 108),
            QPointF(26, 78),
            QPointF(20, 26),
        ])
        rim_grad = QLinearGradient(20, 10, 100, 108)
        rim_grad.setColorAt(0.0, QColor("#FDA4AF"))
        rim_grad.setColorAt(0.45, QColor("#E11D48"))
        rim_grad.setColorAt(1.0, QColor("#881337"))

        painter.setPen(QPen(rim_grad, 3.2))
        painter.setBrush(QColor("#1A0C12"))
        painter.drawPolygon(shield)

        # Inner dark crimson bevel
        inner_shield = QPolygonF([
            QPointF(60, 17),
            QPointF(92, 31),
            QPointF(87, 74),
            QPointF(60, 99),
            QPointF(33, 74),
            QPointF(28, 31),
        ])
        painter.setPen(QPen(QColor(251, 113, 133, 85), 1.2))
        painter.setBrush(QColor("#240D15"))
        painter.drawPolygon(inner_shield)

        # Crimson/Rose metallic "M" emblem inside the shield
        m_grad = QLinearGradient(32, 32, 88, 90)
        m_grad.setColorAt(0.0, QColor("#FB7185"))
        m_grad.setColorAt(0.5, QColor("#E11D48"))
        m_grad.setColorAt(1.0, QColor("#9F1239"))
        painter.setPen(QPen(QColor("#FDA4AF"), 1.0))
        painter.setBrush(m_grad)
        m_poly = QPolygonF([
            QPointF(34, 80),
            QPointF(34, 38),
            QPointF(46, 38),
            QPointF(60, 58),
            QPointF(74, 38),
            QPointF(86, 38),
            QPointF(86, 80),
            QPointF(74, 80),
            QPointF(74, 57),
            QPointF(60, 76),
            QPointF(46, 57),
            QPointF(46, 80),
        ])
        painter.drawPolygon(m_poly)

        # Faceted Ice Frost Cyan Diamond nested above the "M" notch
        cyan_grad = QLinearGradient(46, 20, 74, 48)
        cyan_grad.setColorAt(0.0, QColor("#E0F2FE"))
        cyan_grad.setColorAt(0.45, QColor("#38BDF8"))
        cyan_grad.setColorAt(1.0, QColor("#0284C7"))
        painter.setPen(QPen(QColor("#BAE6FD"), 1.1))
        painter.setBrush(cyan_grad)
        diamond = QPolygonF([
            QPointF(52, 24),
            QPointF(68, 24),
            QPointF(75, 34),
            QPointF(60, 50),
            QPointF(45, 34),
        ])
        painter.drawPolygon(diamond)

        # Highlight facet lines on diamond
        painter.setPen(QPen(QColor(255, 255, 255, 160), 1.0))
        painter.drawLine(QPointF(45, 34), QPointF(75, 34))
        painter.drawLine(QPointF(54, 34), QPointF(60, 50))
        painter.drawLine(QPointF(66, 34), QPointF(60, 50))
        painter.end()
