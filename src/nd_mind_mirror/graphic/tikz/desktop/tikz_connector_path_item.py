"""Selectable path item that starts in-place editing of its connector label."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainterPathStroker, QPen
from PySide6.QtWidgets import QGraphicsPathItem


class TikZConnectorPathItem(QGraphicsPathItem):
    """Route connector double-clicks to the corresponding label editor."""

    def __init__(self, path, edge_id: str, on_edit) -> None:
        super().__init__(path)
        self._edge_id = edge_id
        self._on_edit = on_edit
        self.setFlag(self.GraphicsItemFlag.ItemIsSelectable, True)
        self.setData(0x103, edge_id)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)

    def boundingRect(self):
        return self.path().controlPointRect().adjusted(-6, -6, 6, 6)

    def paint(self, painter, option, widget=None):
        if not self.isSelected():
            super().paint(painter, option, widget)
            return
        painter.save()
        painter.setPen(QPen(QColor("#3977db"), 4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())
        painter.restore()

    def shape(self):
        """Use a generous invisible hit area around the visible route."""
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self.path())

    def mouseDoubleClickEvent(self, event) -> None:
        self._on_edit(self._edge_id)
        event.accept()
