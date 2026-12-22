from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QFrame,
)

from .tikz_connector_path_item import TikZConnectorPathItem
from .tikz_editable_label_item import TikZEditableLabelItem


class TikZDesktopCanvasView(QGraphicsView):
    """Provide mouse drawing, node resizing, moving, and TikZ connector gestures."""

    shape_created = Signal(str, float, float, float, float)
    node_moved = Signal(str, float, float)
    node_resized = Signal(str, float, float, float, float)
    connector_created = Signal(str, str, str, object)
    label_edit_finished = Signal(str, str, str)
    connector_context_requested = Signal(str, object)
    delete_requested = Signal()
    node_context_requested = Signal(str, object)

    _SCENE_WIDTH = 760
    _SCENE_HEIGHT = 980
    _LOGICAL_WIDTH = 16.0
    _LOGICAL_HEIGHT = 11.0
    _NAME_ROLE = 0x101
    _SHAPE_ROLE = 0x102
    _EDGE_ROLE = 0x103
    _SHAPE_TOOLS = {"rectangle", "round", "triangle"}
    _CONNECTOR_TOOLS = {
        "connector_straight",
        "connector_curve",
        "connector_polyline",
    }
    _RESIZE_HANDLES = (
        "top_left",
        "top",
        "top_right",
        "right",
        "bottom_right",
        "bottom",
        "bottom_left",
        "left",
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self._canvas_width = self._SCENE_WIDTH
        self._canvas_height = self._SCENE_HEIGHT
        self._logical_width = self._LOGICAL_WIDTH
        self._logical_height = self._LOGICAL_HEIGHT
        self._scene.setSceneRect(0, 0, self._canvas_width, self._canvas_height)

        self.setScene(self._scene)
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
        )
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setBackgroundBrush(QColor("#e9edf2"))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(420, 520)

        self.tool = "select"
        self._last_shape = "rectangle"
        self._zoom_factor = 1.0
        self._nodes_by_name: dict[str, QGraphicsItem] = {}
        self._label_items: dict[tuple[str, str], TikZEditableLabelItem] = {}
        self._connector_paths: dict[str, TikZConnectorPathItem] = {}
        self._drag_origin: QPointF | None = None
        self._drag_current: QPointF | None = None
        self._draw_preview: QGraphicsRectItem | None = None
        self._start_positions: dict[str, QPointF] = {}

        self._resize_item: QGraphicsItem | None = None
        self._resize_handle: str | None = None
        self._resize_origin: QPointF | None = None
        self._resize_origin_rect: QRectF | None = None
        self._move_handle_item: QGraphicsItem | None = None
        self._move_handle_origin: QPointF | None = None
        self._move_handle_start: QPointF | None = None

        self._connector_source: QGraphicsItem | None = None
        self._connector_kind = "straight"
        self._last_connector_kind = "straight"
        self._connector_samples: list[QPointF] = []


    def set_tool(self, tool: str) -> None:
        """Select a canvas tool and remember the latest connector geometry."""
        self.tool = str(tool)
        if self.tool in self._SHAPE_TOOLS:
            self._last_shape = "circle" if self.tool == "round" else self.tool
        if self.tool in self._CONNECTOR_TOOLS:
            self._last_connector_kind = self.tool.removeprefix("connector_")

    def set_canvas_size(self, width: int, height: int) -> None:
        """Expand the scrollable canvas while retaining the base coordinate scale."""
        self._canvas_width = max(int(width), 64)
        self._canvas_height = max(int(height), 64)
        self._logical_width = self._LOGICAL_WIDTH * self._canvas_width / self._SCENE_WIDTH
        self._logical_height = self._LOGICAL_HEIGHT * self._canvas_height / self._SCENE_HEIGHT
        self._scene.setSceneRect(0, 0, self._canvas_width, self._canvas_height)

    def set_nodes(self, nodes, connectors=()) -> None:
        """Replace rendered TikZ objects and keep the active node selected."""
        selected_name = self.selected_node_name()
        self._label_items.clear()
        self._connector_paths.clear()
        self._scene.clear()
        self._nodes_by_name = {}

        for node in nodes:
            center = self._scene_point(node.x, node.y)
            width = max(node.width / self._LOGICAL_WIDTH * self._SCENE_WIDTH, 30)
            height = max(node.height / self._LOGICAL_HEIGHT * self._SCENE_HEIGHT, 26)
            rect = QRectF(-width / 2, -height / 2, width, height)
            fill = QColor(node.fill)
            stroke = QColor(node.stroke)
            if not fill.isValid():
                fill = QColor("white")
            if not stroke.isValid():
                stroke = QColor("black")

            if node.shape in {"circle", "ellipse"}:
                item = QGraphicsEllipseItem(rect)
            elif node.shape == "triangle":
                item = QGraphicsPolygonItem(self._triangle_polygon(width, height))
            else:
                item = QGraphicsRectItem(rect)

            item.setBrush(QBrush(fill))
            item.setPen(QPen(stroke, 2))
            item.setPos(center)
            item.setData(self._NAME_ROLE, node.name)
            item.setData(self._SHAPE_ROLE, node.shape)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
            item.setZValue(1)
            item.setToolTip(f"{node.name}: {node.label}")
            self._scene.addItem(item)
            self._nodes_by_name[node.name] = item

            text = TikZEditableLabelItem(
                "node", node.name, node.label, item
            )
            text.setDefaultTextColor(QColor("#202124"))
            text_width = max(width - 20, 36)
            text.setTextWidth(text_width)
            text.setPos(
                -text_width / 2,
                -text.boundingRect().height() / 2,
            )
            text.setZValue(2)
            text.edit_finished.connect(self.label_edit_finished.emit)
            self._label_items[("node", node.name)] = text

            if node.name == selected_name:
                item.setSelected(True)

        for connector in connectors:
            self._add_connector_item(connector)
        self.viewport().update()

    def begin_label_edit(self, element_kind: str, element_id: str) -> None:
        """Start editing a node or connector label directly on the canvas."""
        label = self._label_items.get((element_kind, element_id))
        if label is None:
            return
        label.setVisible(True)
        label.begin_edit()

    def selected_node_name(self) -> str | None:
        """Return the selected canonical node identifier, if any."""
        selected = self._selected_node_item()
        if selected is None:
            return None
        value = selected.data(self._NAME_ROLE)
        return str(value) if value else None

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.scale(self._zoom_factor, self._zoom_factor)

    def wheelEvent(self, event) -> None:
        """Zoom around the mouse pointer when Ctrl is held; otherwise scroll."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                factor = 1.18 ** (delta / 120.0)
                self._zoom_factor = max(
                    0.25,
                    min(6.0, self._zoom_factor * factor),
                )
                self.resetTransform()
                self.fitInView(
                    self._scene.sceneRect(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                )
                self.scale(self._zoom_factor, self._zoom_factor)
                event.accept()
                return
        super().wheelEvent(event)

    def drawForeground(self, painter, rect) -> None:
        super().drawForeground(painter, rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        selected = self._selected_node_item()
        if selected is not None:
            bounds = selected.mapRectToScene(selected.boundingRect()).normalized()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#3977db"), 1.6, Qt.PenStyle.DashLine))
            painter.drawRect(bounds)
            painter.setPen(QPen(QColor("#3977db"), 1.5))
            painter.setBrush(QBrush(QColor("white")))
            for handle in self._handle_points(bounds).values():
                painter.drawEllipse(handle, 6.5, 6.5)

            painter.setPen(QPen(QColor("#1f67c1"), 1.0))
            painter.setBrush(QBrush(QColor("#4b8ce5")))
            for point in self._connection_points(bounds):
                painter.drawEllipse(point, 3.5, 3.5)

            move_point = self._move_handle_point(bounds)
            painter.setPen(QPen(QColor("white"), 1.2))
            painter.setBrush(QBrush(QColor("#3977db")))
            painter.drawEllipse(move_point, 10, 10)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(
                QPointF(move_point.x() - 5, move_point.y()),
                QPointF(move_point.x() + 5, move_point.y()),
            )
            painter.drawLine(
                QPointF(move_point.x(), move_point.y() - 5),
                QPointF(move_point.x(), move_point.y() + 5),
            )

        if self._connector_source is not None and self._connector_samples:
            source_bounds = self._node_bounds(self._connector_source)
            current = self._connector_samples[-1]
            target = self._node_item_at_scene(current)
            start = self._boundary_point(self._connector_source, current)
            end = (
                self._boundary_point(target, start)
                if target is not None and target is not self._connector_source
                else current
            )
            path = self._connector_path(
                start,
                end,
                self._connector_kind,
                self._connector_route_points(self._connector_samples),
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#3977db"), 2, Qt.PenStyle.DashLine))
            painter.drawPath(path)

        painter.restore()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        pos = event.position().toPoint()
        hit = self.itemAt(pos)
        focus = self._scene.focusItem()
        if isinstance(focus, TikZEditableLabelItem) and focus.is_editing:
            if hit is focus:
                super().mousePressEvent(event)
                return
            # Finish before Qt dispatches to items that the save may replace.
            focus.finish_edit(commit=True)
            hit = self.itemAt(pos)
        if hit is not None and hit.data(self._EDGE_ROLE):
            self._select_connector(hit.data(self._EDGE_ROLE))
            event.accept()
            return
        node = self._node_item_from(hit)
        if node is not None and self.tool == "select":
            self._last_shape = node.data(self._SHAPE_ROLE)

        point = self.mapToScene(event.position().toPoint())

        if self.tool in self._SHAPE_TOOLS:
            self._begin_shape_drag(point)
            event.accept()
            return

        if self.tool in self._CONNECTOR_TOOLS:
            source = self._node_item_at_scene(point)
            if source is not None:
                self._begin_connector(source, point, self.tool.removeprefix("connector_"))
            event.accept()
            return

        selected = self._selected_node_item()
        if selected is not None:
            if self._move_handle_at(selected, point):
                self._begin_handle_move(selected, point)
                event.accept()
                return
            handle = self._resize_handle_at(selected, point)
            if handle is not None:
                self._begin_resize(selected, handle, point)
                event.accept()
                return

        connection_source = self._connection_source_at(point)
        if connection_source is not None:
            self._begin_connector(
                connection_source,
                point,
                self._last_connector_kind,
            )
            event.accept()
            return

        super().mousePressEvent(event)
        self._start_positions = {
            str(item.data(self._NAME_ROLE)): item.pos()
            for item in self._scene.selectedItems()
            if item.data(self._NAME_ROLE)
        }

    def mouseMoveEvent(self, event) -> None:
        point = self.mapToScene(event.position().toPoint())

        if self._move_handle_item is not None:
            self._update_handle_move(point)
            event.accept()
            return

        if self._resize_item is not None:
            self._update_resize(point)
            event.accept()
            return

        if self._connector_source is not None:
            self._append_connector_sample(point)
            self.viewport().update()
            event.accept()
            return

        if self._draw_preview is not None and self._drag_origin is not None:
            self._drag_current = point
            self._draw_preview.setRect(QRectF(self._drag_origin, point).normalized())
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return

        point = self.mapToScene(event.position().toPoint())

        if self._move_handle_item is not None:
            self._finish_handle_move()
            event.accept()
            return

        if self._resize_item is not None:
            self._finish_resize()
            event.accept()
            return

        if self._connector_source is not None:
            self._finish_connector(point)
            event.accept()
            return

        if self._draw_preview is not None and self._drag_origin is not None:
            self._finish_shape(point)
            event.accept()
            return

        super().mouseReleaseEvent(event)
        for name, old_position in self._start_positions.items():
            item = self._nodes_by_name.get(name)
            if item is None or item.pos() == old_position:
                continue
            x, y = self._tikz_point(item.pos())
            self.node_moved.emit(name, x, y)
        self._start_positions.clear()
        self.viewport().update()

    def _select_connector(self, edge_id: str) -> None:
        self._scene.clearSelection()
        self._connector_paths[edge_id].setSelected(True)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.viewport().update()

    def selected_connector_id(self) -> str | None:
        selected = self._scene.selectedItems()
        return selected[0].data(self._EDGE_ROLE) if len(selected) == 1 else None

    def keyPressEvent(self, event) -> None:
        focus = self._scene.focusItem()
        editing = isinstance(focus, TikZEditableLabelItem) and focus.is_editing
        if event.key() == Qt.Key.Key_Delete and not editing:
            self.delete_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseDoubleClickEvent(event)
            return
        pos = event.position().toPoint()
        hit = self.itemAt(pos)
        node = self._node_item_from(hit)
        point = self.mapToScene(pos)
        if node is not None:
            self._last_shape = node.data(self._SHAPE_ROLE)
            self.begin_label_edit("node", node.data(self._NAME_ROLE))
        elif hit is not None and hit.data(self._EDGE_ROLE):
            self.begin_label_edit("connector", hit.data(self._EDGE_ROLE))
        elif hit is None and self._scene.sceneRect().contains(point):
            x, y = self._tikz_point(point)
            self.shape_created.emit(self._last_shape, x, y, 2.0, 1.0)
        event.accept()

    def contextMenuEvent(self, event) -> None:
        hit = self.itemAt(event.pos())
        if isinstance(hit, TikZEditableLabelItem) and hit.is_editing:
            super().contextMenuEvent(event)
            return
        if hit is not None and hit.data(self._EDGE_ROLE):
            edge_id = hit.data(self._EDGE_ROLE)
            self._select_connector(edge_id)
            self.connector_context_requested.emit(edge_id, event.globalPos())
            event.accept()
            return
        item = self._node_item_from(hit)
        name = item.data(self._NAME_ROLE) if item is not None else None
        if not name:
            super().contextMenuEvent(event)
            return
        self.node_context_requested.emit(str(name), event.globalPos())
        event.accept()

    def _begin_shape_drag(self, point: QPointF) -> None:
        self._drag_origin = point
        self._drag_current = point
        self._draw_preview = QGraphicsRectItem()
        self._draw_preview.setPen(
            QPen(QColor("#3977db"), 2, Qt.PenStyle.DashLine)
        )
        self._draw_preview.setBrush(QColor(57, 119, 219, 35))
        self._draw_preview.setZValue(10)
        self._scene.addItem(self._draw_preview)

    def _finish_shape(self, point: QPointF) -> None:
        rect = self._draw_preview.rect().normalized()
        self._scene.removeItem(self._draw_preview)
        self._draw_preview = None
        if rect.width() >= 18 and rect.height() >= 18:
            center = rect.center()
            width = rect.width() / self._SCENE_WIDTH * self._LOGICAL_WIDTH
            height = rect.height() / self._SCENE_HEIGHT * self._LOGICAL_HEIGHT
        else:
            center = self._drag_current or point
            width, height = 2.0, 1.0
        x, y = self._tikz_point(center)
        shape = self.tool
        if shape == "round":
            shape = (
                "circle"
                if abs(rect.width() - rect.height()) < 18
                else "ellipse"
            )
        self._drag_origin = None
        self._drag_current = None
        self._last_shape = shape
        self.shape_created.emit(shape, x, y, width, height)

    def _begin_resize(
        self,
        item: QGraphicsItem,
        handle: str,
        point: QPointF,
    ) -> None:
        self._resize_item = item
        self._resize_handle = handle
        self._resize_origin = point
        self._resize_origin_rect = item.mapRectToScene(item.boundingRect()).normalized()

    def _update_resize(self, point: QPointF) -> None:
        if (
            self._resize_item is None
            or self._resize_handle is None
            or self._resize_origin is None
            or self._resize_origin_rect is None
        ):
            return
        delta = point - self._resize_origin
        rect = self._resized_rect(
            self._resize_origin_rect,
            self._resize_handle,
            delta,
        )
        self._set_item_rect(self._resize_item, rect)
        self.viewport().update()

    def _finish_resize(self) -> None:
        item = self._resize_item
        if item is None:
            return
        bounds = item.mapRectToScene(item.boundingRect()).normalized()
        name = str(item.data(self._NAME_ROLE))
        x, y = self._tikz_point(bounds.center())
        width = bounds.width() / self._SCENE_WIDTH * self._LOGICAL_WIDTH
        height = bounds.height() / self._SCENE_HEIGHT * self._LOGICAL_HEIGHT
        self._resize_item = None
        self._resize_handle = None
        self._resize_origin = None
        self._resize_origin_rect = None
        self.node_resized.emit(name, x, y, width, height)

    def _begin_connector(
        self,
        source: QGraphicsItem,
        point: QPointF,
        geometry: str,
    ) -> None:
        self._connector_source = source
        self._connector_kind = geometry
        self._last_connector_kind = geometry
        self._connector_samples = [point]
        self.viewport().update()

    def _append_connector_sample(self, point: QPointF) -> None:
        if not self._connector_samples:
            self._connector_samples = [point]
            return
        previous = self._connector_samples[-1]
        if math.hypot(point.x() - previous.x(), point.y() - previous.y()) >= 5:
            self._connector_samples.append(point)

    def _finish_connector(self, point: QPointF) -> None:
        source_item = self._connector_source
        source_name = (
            str(source_item.data(self._NAME_ROLE))
            if source_item is not None
            else ""
        )
        target_item = self._node_item_at_scene(point)
        target_name = (
            str(target_item.data(self._NAME_ROLE))
            if target_item is not None
            else ""
        )
        samples = list(self._connector_samples)
        samples.append(point)
        geometry = self._connector_kind
        route_points = self._connector_route_points(samples)

        self._connector_source = None
        self._connector_samples = []
        self.viewport().update()

        if source_name and target_name and source_name != target_name:
            self.connector_created.emit(
                source_name,
                target_name,
                geometry,
                route_points,
            )

    def _connector_route_points(self, samples: list[QPointF]) -> list[QPointF]:
        if len(samples) < 2:
            return []
        if self._connector_kind == "curve":
            start = samples[0]
            end = samples[-1]
            dx = end.x() - start.x()
            dy = end.y() - start.y()
            length = max(math.hypot(dx, dy), 1.0)
            perpendicular = QPointF(-dy / length, dx / length)
            offsets = []
            for index, sample in enumerate(samples[1:-1], start=1):
                ratio = index / (len(samples) - 1)
                baseline = QPointF(start.x() + dx * ratio, start.y() + dy * ratio)
                offsets.append(
                    (sample.x() - baseline.x()) * perpendicular.x()
                    + (sample.y() - baseline.y()) * perpendicular.y()
                )
            offset = sum(offsets) / len(offsets) if offsets else min(length * 0.16, 42)
            offset = max(min(offset, length * 0.4), -length * 0.4)
            first = QPointF(
                start.x() + dx / 3 + perpendicular.x() * offset,
                start.y() + dy / 3 + perpendicular.y() * offset,
            )
            second = QPointF(
                start.x() + 2 * dx / 3 + perpendicular.x() * offset,
                start.y() + 2 * dy / 3 + perpendicular.y() * offset,
            )
            return [first, second]
        if self._connector_kind == "polyline":
            return self._simplify_waypoints(samples[1:-1])
        return []

    @staticmethod
    def _simplify_waypoints(points: list[QPointF]) -> list[QPointF]:
        if len(points) <= 6:
            return points
        last = len(points) - 1
        return [points[round(index * last / 5)] for index in range(6)]

    def _begin_resize_or_move(self, item: QGraphicsItem, point: QPointF) -> None:
        handle = self._resize_handle_at(item, point)
        if handle is not None:
            self._begin_resize(item, handle, point)

    def _resize_handle_at(self, item: QGraphicsItem, point: QPointF) -> str | None:
        bounds = item.mapRectToScene(item.boundingRect()).normalized()
        for handle, handle_point in self._handle_points(bounds).items():
            if math.hypot(point.x() - handle_point.x(), point.y() - handle_point.y()) <= 11:
                return handle
        return None

    def _connection_source_at(self, point: QPointF) -> QGraphicsItem | None:
        selected = self._selected_node_item()
        if selected is None:
            return None
        bounds = selected.mapRectToScene(selected.boundingRect()).normalized()
        for connection_point in self._connection_points(bounds):
            if math.hypot(
                point.x() - connection_point.x(),
                point.y() - connection_point.y(),
            ) <= 11:
                return selected
        return None

    def _node_item_at_scene(self, point: QPointF) -> QGraphicsItem | None:
        item = self._node_item_from(self.itemAt(self.mapFromScene(point)))
        if item is not None:
            return item
        for candidate in self._nodes_by_name.values():
            if candidate.mapRectToScene(candidate.boundingRect()).adjusted(
                -10, -10, 10, 10
            ).contains(point):
                return candidate
        return None

    @classmethod
    def _node_item_from(cls, item: QGraphicsItem | None) -> QGraphicsItem | None:
        while item is not None:
            if item.data(cls._NAME_ROLE):
                return item
            item = item.parentItem()
        return None

    def _selected_node_item(self) -> QGraphicsItem | None:
        for item in self._scene.selectedItems():
            node_item = self._node_item_from(item)
            if node_item is not None:
                return node_item
        return None

    @classmethod
    def _handle_points(cls, rect: QRectF) -> dict[str, QPointF]:
        return {
            "top_left": QPointF(rect.left(), rect.top()),
            "top": QPointF(rect.center().x(), rect.top()),
            "top_right": QPointF(rect.right(), rect.top()),
            "right": QPointF(rect.right(), rect.center().y()),
            "bottom_right": QPointF(rect.right(), rect.bottom()),
            "bottom": QPointF(rect.center().x(), rect.bottom()),
            "bottom_left": QPointF(rect.left(), rect.bottom()),
            "left": QPointF(rect.left(), rect.center().y()),
        }

    @classmethod
    def _move_handle_point(cls, rect: QRectF) -> QPointF:
        return QPointF(rect.center().x(), max(rect.top() - 38, 12))

    def _move_handle_at(self, item: QGraphicsItem, point: QPointF) -> bool:
        bounds = item.mapRectToScene(item.boundingRect()).normalized()
        handle = self._move_handle_point(bounds)
        return math.hypot(point.x() - handle.x(), point.y() - handle.y()) <= 13

    def _begin_handle_move(self, item: QGraphicsItem, point: QPointF) -> None:
        self._move_handle_item = item
        self._move_handle_origin = point
        self._move_handle_start = item.pos()

    def _update_handle_move(self, point: QPointF) -> None:
        if (
            self._move_handle_item is None
            or self._move_handle_origin is None
            or self._move_handle_start is None
        ):
            return
        delta = point - self._move_handle_origin
        candidate = self._move_handle_start + delta
        local_bounds = self._move_handle_item.boundingRect()
        scene_bounds = self._scene.sceneRect()
        candidate_x = min(
            max(candidate.x(), scene_bounds.left() - local_bounds.left()),
            scene_bounds.right() - local_bounds.right(),
        )
        candidate_y = min(
            max(candidate.y(), scene_bounds.top() - local_bounds.top()),
            scene_bounds.bottom() - local_bounds.bottom(),
        )
        self._move_handle_item.setPos(candidate_x, candidate_y)
        self.viewport().update()

    def _finish_handle_move(self) -> None:
        item = self._move_handle_item
        self._move_handle_item = None
        self._move_handle_origin = None
        self._move_handle_start = None
        if item is None:
            return
        name = str(item.data(self._NAME_ROLE))
        x, y = self._tikz_point(item.pos())
        self.node_moved.emit(name, x, y)

    @staticmethod
    def _connection_points(rect: QRectF) -> list[QPointF]:
        offset = 13.0
        center = rect.center()
        return [
            QPointF(center.x(), rect.top() - offset),
            QPointF(rect.right() + offset, center.y()),
            QPointF(center.x(), rect.bottom() + offset),
            QPointF(rect.left() - offset, center.y()),
        ]

    def _resized_rect(
        self,
        base: QRectF,
        handle: str,
        delta: QPointF,
    ) -> QRectF:
        left, right = base.left(), base.right()
        top, bottom = base.top(), base.bottom()
        if "left" in handle:
            left += delta.x()
        if "right" in handle:
            right += delta.x()
        if "top" in handle:
            top += delta.y()
        if "bottom" in handle:
            bottom += delta.y()

        minimum_width = 22.0
        minimum_height = 22.0
        if right - left < minimum_width:
            if "left" in handle:
                left = right - minimum_width
            else:
                right = left + minimum_width
        if bottom - top < minimum_height:
            if "top" in handle:
                top = bottom - minimum_height
            else:
                bottom = top + minimum_height

        left = max(0.0, left)
        top = max(0.0, top)
        right = min(float(self._canvas_width), right)
        bottom = min(float(self._canvas_height), bottom)
        if right - left < minimum_width:
            right = min(float(self._canvas_width), left + minimum_width)
        if bottom - top < minimum_height:
            bottom = min(float(self._canvas_height), top + minimum_height)
        return QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()

    @classmethod
    def _set_item_rect(cls, item: QGraphicsItem, bounds: QRectF) -> None:
        width, height = bounds.width(), bounds.height()
        if isinstance(item, QGraphicsRectItem):
            item.setRect(-width / 2, -height / 2, width, height)
        elif isinstance(item, QGraphicsEllipseItem):
            item.setRect(-width / 2, -height / 2, width, height)
        elif isinstance(item, QGraphicsPolygonItem):
            item.setPolygon(cls._triangle_polygon(width, height))
        item.setPos(bounds.center())

    @staticmethod
    def _triangle_polygon(width: float, height: float) -> QPolygonF:
        return QPolygonF([
            QPointF(0, -height / 2),
            QPointF(width / 2, height / 2),
            QPointF(-width / 2, height / 2),
        ])

    def _add_connector_item(self, connector) -> None:
        source = self._nodes_by_name.get(connector.source_name)
        target = self._nodes_by_name.get(connector.target_name)
        if source is None or target is None:
            return

        waypoints = [self._scene_point(x, y) for x, y in connector.waypoints]
        source_toward = waypoints[0] if waypoints else target.pos()
        target_toward = waypoints[-1] if waypoints else source.pos()
        start = self._boundary_point(source, source_toward)
        end = self._boundary_point(target, target_toward)
        path = self._connector_path(start, end, connector.geometry, waypoints)

        item = TikZConnectorPathItem(
            path,
            connector.edge_id,
            lambda edge_id: self.begin_label_edit("connector", edge_id),
        )
        color = QColor("black")
        item.setPen(QPen(color, 2))
        item.setZValue(0)
        self._connector_paths[connector.edge_id] = item
        self._scene.addItem(item)

        label = TikZEditableLabelItem(
            "connector", connector.edge_id, connector.label
        )
        label.setData(self._EDGE_ROLE, connector.edge_id)
        label.setDefaultTextColor(color)
        label.setTextWidth(180)
        label.setZValue(3)
        label.setVisible(bool(connector.label))
        bounds = label.boundingRect()
        label_point = path.pointAtPercent(0.5)
        label.setPos(
            label_point.x() - bounds.width() / 2,
            label_point.y() - bounds.height() / 2,
        )
        label.edit_finished.connect(self.label_edit_finished.emit)
        self._label_items[("connector", connector.edge_id)] = label
        self._scene.addItem(label)

        if connector.directed:
            arrow = QGraphicsPolygonItem(self._arrow_polygon(start, end, connector, waypoints))
            arrow.setData(self._EDGE_ROLE, connector.edge_id)
            arrow.setBrush(QBrush(color))
            arrow.setPen(QPen(color, 1))
            arrow.setZValue(0.5)
            arrow.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self._scene.addItem(arrow)

    @classmethod
    def _connector_path(
        cls,
        start: QPointF,
        end: QPointF,
        geometry: str,
        waypoints: list[QPointF],
    ) -> QPainterPath:
        path = QPainterPath(start)
        if geometry == "curve" and len(waypoints) >= 2:
            path.cubicTo(waypoints[0], waypoints[1], end)
        elif geometry == "polyline" and waypoints:
            for waypoint in waypoints:
                path.lineTo(waypoint)
            path.lineTo(end)
        else:
            path.lineTo(end)
        return path

    @classmethod
    def _arrow_polygon(
        cls,
        start: QPointF,
        end: QPointF,
        connector,
        waypoints: list[QPointF],
    ) -> QPolygonF:
        if connector.geometry == "curve" and len(waypoints) >= 2:
            previous = waypoints[-1]
        elif connector.geometry == "polyline" and waypoints:
            previous = waypoints[-1]
        else:
            previous = start
        dx = end.x() - previous.x()
        dy = end.y() - previous.y()
        length = max(math.hypot(dx, dy), 1.0)
        unit_x, unit_y = dx / length, dy / length
        base = QPointF(end.x() - unit_x * 12, end.y() - unit_y * 12)
        perpendicular = QPointF(-unit_y * 5, unit_x * 5)
        return QPolygonF([
            end,
            QPointF(base.x() + perpendicular.x(), base.y() + perpendicular.y()),
            QPointF(base.x() - perpendicular.x(), base.y() - perpendicular.y()),
        ])

    @classmethod
    def _boundary_point(cls, item: QGraphicsItem, toward: QPointF) -> QPointF:
        bounds = item.mapRectToScene(item.boundingRect()).normalized()
        center = bounds.center()
        dx, dy = toward.x() - center.x(), toward.y() - center.y()
        radius_x = max(bounds.width() / 2, 1.0)
        radius_y = max(bounds.height() / 2, 1.0)
        if isinstance(item, QGraphicsEllipseItem):
            scale = 1 / math.sqrt(
                max((dx / radius_x) ** 2 + (dy / radius_y) ** 2, 1e-9)
            )
        else:
            scale_x = radius_x / abs(dx) if abs(dx) > 1e-9 else math.inf
            scale_y = radius_y / abs(dy) if abs(dy) > 1e-9 else math.inf
            scale = min(scale_x, scale_y)
        return QPointF(center.x() + dx * scale, center.y() + dy * scale)

    def drawBackground(self, painter, rect) -> None:
        """Keep the page independent of item selection and scene rebuilds."""
        super().drawBackground(painter, rect)
        painter.save()
        painter.setBrush(QColor("white"))
        painter.setPen(QPen(QColor("#cfd6df"), 1))
        painter.drawRect(self._scene.sceneRect())
        painter.restore()

    def _scene_point(self, x: float, y: float) -> QPointF:
        return QPointF(
            x / self._logical_width * self._canvas_width,
            (1 - y / self._logical_height) * self._canvas_height,
        )

    def _tikz_point(self, point: QPointF) -> tuple[float, float]:
        x = point.x() / self._canvas_width * self._logical_width
        y = (1 - point.y() / self._canvas_height) * self._logical_height
        return round(x, 3), round(y, 3)
