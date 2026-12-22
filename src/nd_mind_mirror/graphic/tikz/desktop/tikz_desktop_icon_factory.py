from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


class TikZDesktopIconFactory:
    """Draw compact, consistent toolbar symbols for desktop TikZ tools."""

    _SIZE = 24
    _INK = QColor("#30465f")
    _ACCENT = QColor("#3977db")

    @classmethod
    def icon(cls, name: str) -> QIcon:
        """Create a vector-like icon without external image assets."""
        pixmap = QPixmap(cls._SIZE, cls._SIZE)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(cls._INK, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))

        if name == "select":
            painter.setBrush(QBrush(QColor("white")))
            painter.drawPolygon(QPolygonF([
                QPointF(4, 2), QPointF(18, 14), QPointF(11, 15),
                QPointF(8, 22), QPointF(4, 2),
            ]))
        elif name == "rectangle":
            painter.drawRoundedRect(QRectF(3, 5, 18, 14), 1.5, 1.5)
        elif name == "ellipse":
            painter.drawEllipse(QRectF(4, 4, 16, 16))
        elif name == "triangle":
            painter.drawPolygon(QPolygonF([
                QPointF(12, 3), QPointF(21, 20), QPointF(3, 20)
            ]))
        elif name == "layout":
            painter.drawRoundedRect(QRectF(3, 3, 8, 7), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(13, 3, 8, 7), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(8, 14, 8, 7), 1.0, 1.0)
            painter.drawLine(QPointF(7, 10), QPointF(12, 14))
            painter.drawLine(QPointF(17, 10), QPointF(12, 14))
        elif name == "connector_straight":
            cls._draw_arrow(painter, QPointF(3, 19), QPointF(20, 5))
        elif name == "connector_curve":
            path = QPainterPath(QPointF(3, 19))
            path.cubicTo(QPointF(6, 4), QPointF(15, 4), QPointF(20, 11))
            painter.drawPath(path)
            cls._draw_arrow_head(painter, QPointF(17, 7), QPointF(20, 11))
        elif name == "connector_polyline":
            path = QPainterPath(QPointF(3, 19))
            path.lineTo(QPointF(9, 12))
            path.lineTo(QPointF(14, 16))
            path.lineTo(QPointF(20, 5))
            painter.drawPath(path)
            cls._draw_arrow_head(painter, QPointF(17, 8), QPointF(20, 5))
        elif name in {"undo", "redo"}:
            reverse = name == "redo"
            start_x, end_x = (19, 5) if reverse else (5, 19)
            path = QPainterPath(QPointF(start_x, 8))
            path.cubicTo(QPointF(8 if reverse else 16, 2), QPointF(4 if reverse else 20, 20), QPointF(end_x, 16))
            painter.drawPath(path)
            tip = QPointF(end_x, 16)
            base = QPointF(end_x + (4 if reverse else -4), 12)
            cls._draw_arrow_head(painter, base, tip)
        elif name == "fill":
            painter.setBrush(QBrush(cls._ACCENT))
            painter.drawRect(QRectF(4, 5, 16, 14))
            painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        elif name == "outline":
            painter.drawRect(QRectF(4, 5, 16, 14))
        elif name == "label":
            painter.drawLine(QPointF(5, 19), QPointF(18, 6))
            painter.drawPolygon(QPolygonF([
                QPointF(17, 5), QPointF(20, 4), QPointF(19, 7)
            ]))
            painter.drawLine(QPointF(4, 20), QPointF(8, 19))
        elif name == "size":
            painter.drawRect(QRectF(5, 5, 14, 14))
            painter.setBrush(QBrush(QColor("white")))
            for point in (QPointF(5, 5), QPointF(12, 5), QPointF(19, 5),
                          QPointF(19, 12), QPointF(19, 19), QPointF(12, 19),
                          QPointF(5, 19), QPointF(5, 12)):
                painter.drawEllipse(point, 1.8, 1.8)
        elif name == "duplicate":
            painter.drawRect(QRectF(7, 3, 13, 14))
            painter.drawRect(QRectF(4, 7, 13, 14))
        elif name == "delete":
            painter.drawRect(QRectF(6, 8, 12, 12))
            painter.drawLine(QPointF(4, 6), QPointF(20, 6))
            painter.drawLine(QPointF(9, 4), QPointF(15, 4))
            painter.drawLine(QPointF(10, 10), QPointF(10, 17))
            painter.drawLine(QPointF(14, 10), QPointF(14, 17))

        painter.end()
        return QIcon(pixmap)

    @classmethod
    def _draw_arrow(cls, painter: QPainter, start: QPointF, end: QPointF) -> None:
        painter.drawLine(start, end)
        cls._draw_arrow_head(painter, QPointF(end.x() - 5, end.y() + 1), end)

    @classmethod
    def _draw_arrow_head(cls, painter: QPainter, base: QPointF, tip: QPointF) -> None:
        dx = tip.x() - base.x()
        dy = tip.y() - base.y()
        length = max((dx * dx + dy * dy) ** 0.5, 1.0)
        perpendicular = QPointF(-dy / length * 3.2, dx / length * 3.2)
        painter.drawPolygon(QPolygonF([
            tip,
            QPointF(base.x() + perpendicular.x(), base.y() + perpendicular.y()),
            QPointF(base.x() - perpendicular.x(), base.y() - perpendicular.y()),
        ]))
