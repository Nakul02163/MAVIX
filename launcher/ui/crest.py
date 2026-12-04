"""Original MAVIX Metallic Crimson & Silver Shield-M Emblem Widget."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QWidget

from ..core.paths import bundle_asset


class CrestWidget(QWidget):
    """Preserves the original metallic red M + silver/steel Shield emblem."""

    def __init__(self, parent=None, size: int = 112):
        super().__init__(parent)
        self.setFixedSize(size, size)
        logo_path = bundle_asset("static/brand/m_shield_logo.png")
        if not logo_path.is_file():
            logo_path = bundle_asset("static/brand/mavix_logo.png")
        self._pixmap = QPixmap(str(logo_path)) if logo_path.is_file() else QPixmap()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt callback
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if not self._pixmap.isNull():
            pad = max(1.0, self.width() * 0.02)
            target = QRectF(pad, pad, self.width() - pad * 2, self.height() - pad * 2)
            painter.drawPixmap(target, self._pixmap, QRectF(self._pixmap.rect()))
            return

        painter.scale(self.width() / 120.0, self.height() / 120.0)
        shield = QPolygonF([
            QPointF(60, 10), QPointF(100, 26), QPointF(94, 78),
            QPointF(60, 108), QPointF(26, 78), QPointF(20, 26),
        ])
        rim_grad = QLinearGradient(20, 10, 100, 108)
        rim_grad.setColorAt(0.0, QColor("#E2E8F0"))
        rim_grad.setColorAt(0.5, QColor("#94A3B8"))
        rim_grad.setColorAt(1.0, QColor("#475569"))
        painter.setPen(QPen(rim_grad, 3.0))
        painter.setBrush(QColor("#11121A"))
        painter.drawPolygon(shield)

        painter.setPen(QPen(QColor("#FF1744"), 1.0))
        painter.setBrush(QColor("#FF1744"))
        m_poly = QPolygonF([
            QPointF(34, 80), QPointF(34, 38), QPointF(46, 38), QPointF(60, 58),
            QPointF(74, 38), QPointF(86, 38), QPointF(86, 80), QPointF(74, 80),
            QPointF(74, 57), QPointF(60, 76), QPointF(46, 57), QPointF(46, 80),
        ])
        painter.drawPolygon(m_poly)
        painter.end()
