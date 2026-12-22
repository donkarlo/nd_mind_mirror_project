"""Standalone desktop editor for source-backed TikZ diagrams."""

from __future__ import annotations

import math
import os
from pathlib import Path

from PySide6.QtCore import QTimer, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QToolBar,
    QToolButton,
)

from nd_mind_mirror.graphic.tikz.tikz_bridge_notifier import TikZBridgeNotifier
from nd_mind_mirror.graphic.tikz.canvas_geometry import TikZCanvasGeometry
from .tikz_desktop_auto_layout_service import TikZDesktopAutoLayoutService
from .tikz_desktop_canvas_view import TikZDesktopCanvasView
from .tikz_desktop_icon_factory import TikZDesktopIconFactory
from .tikz_source_document import TikZSourceDocument


class TikZDesktopEditorWindow(QMainWindow):
    """Edit a conservative named-node TikZ subset with live canonical file saves."""

    _TOOLS = (
        ("select", "Select and move", "select"),
        ("rectangle", "Rectangle", "rectangle"),
        ("round", "Circle / ellipse", "ellipse"),
        ("triangle", "Triangle", "triangle"),
        ("connector_straight", "Straight connector", "connector_straight"),
        ("connector_curve", "Curved connector", "connector_curve"),
        ("connector_polyline", "Polyline connector", "connector_polyline"),
    )
    _COLORS = ("white", "yellow", "orange", "pink", "red", "purple",
               "blue", "cyan", "green", "lime", "gray", "black")

    def __init__(
        self,
        source_path: str | Path,
        workspace_root: str | Path,
        bridge_http_url: str = "http://127.0.0.1:8766",
        token: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self._source_path = Path(source_path).expanduser().resolve()
        self._workspace_root = Path(workspace_root).expanduser().resolve()
        self._notifier = TikZBridgeNotifier(
            workspace_root=self._workspace_root,
            bridge_http_url=bridge_http_url,
            token=token,
        )
        self._layout_service = TikZDesktopAutoLayoutService()
        self._source = self._source_path.read_text(encoding="utf-8")
        self._signature = self._file_signature()
        self._history = [self._source]
        self._history_position = 0

        self.setWindowTitle(f"TikZ Desktop — {self._source_path.name}")
        self.resize(960, 820)
        self._canvas = TikZDesktopCanvasView(self)
        self.setCentralWidget(self._canvas)
        self._build_toolbar()
        self._canvas.shape_created.connect(self._create_shape)
        self._canvas.node_moved.connect(self._move_node)
        self._canvas.node_resized.connect(self._resize_node)
        self._canvas.connector_created.connect(self._create_connector)
        self._canvas.label_edit_finished.connect(self._save_label)
        self._canvas.connector_context_requested.connect(self._show_connector_menu)
        self._canvas.delete_requested.connect(self._delete_selected)
        self._canvas.node_context_requested.connect(self._show_node_menu)
        self._render_source()

        self._disk_timer = QTimer(self)
        self._disk_timer.setInterval(300)
        self._disk_timer.timeout.connect(self._reload_external_source)
        self._disk_timer.start()
        self.statusBar().showMessage("Changes save to the canonical TikZ source.")

    def _build_toolbar(self) -> None:
        """Create a compact toolbar that follows the main iPad drawing tools."""
        toolbar = QToolBar("TikZ tools", self)
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)
        group = QActionGroup(self)
        group.setExclusive(True)
        self._tool_group = group
        for key, label, icon_name in self._TOOLS:
            action = self._toolbar_action(
                icon_name,
                label,
                lambda tool=key: self._set_tool(tool),
            )
            action.setCheckable(True)
            action.setData(key)
            group.addAction(action)
            toolbar.addAction(action)
            if key == "select":
                action.setChecked(True)

        toolbar.addSeparator()
        layout_menu = QMenu(self)
        layout_choices = (
            ("top_to_bottom", "Top to Bottom"),
            ("bottom_to_top", "Bottom to Top"),
            ("left_to_right", "Left to Right"),
            ("right_to_left", "Right to Left"),
            ("right_tree", "Right Tree"),
            ("left_tree", "Left Tree"),
        )
        for direction, title in layout_choices:
            action = layout_menu.addAction(title)
            action.triggered.connect(
                lambda checked=False, layout_direction=direction, layout_title=title:
                    self._auto_layout(layout_direction, layout_title)
            )
        layout_button = QToolButton(toolbar)
        layout_button.setIcon(TikZDesktopIconFactory.icon("layout"))
        layout_button.setToolTip("Auto layout")
        layout_button.setStatusTip("Arrange nodes automatically")
        layout_button.setMenu(layout_menu)
        layout_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        toolbar.addWidget(layout_button)
        self._layout_button = layout_button

        toolbar.addSeparator()
        self._undo_action = self._toolbar_action("undo", "Undo", self.undo)
        self._undo_action.setShortcut("Ctrl+Z")
        toolbar.addAction(self._undo_action)
        self._redo_action = self._toolbar_action("redo", "Redo", self.redo)
        self._redo_action.setShortcut("Ctrl+Shift+Z")
        toolbar.addAction(self._redo_action)

        toolbar.addSeparator()
        toolbar.addAction(self._toolbar_action(
            "fill", "Fill color", lambda: self._choose_color(fill=True)
        ))
        toolbar.addAction(self._toolbar_action(
            "outline", "Outline color", lambda: self._choose_color(fill=False)
        ))
        toolbar.addAction(self._toolbar_action(
            "label", "Edit label", self._edit_selected_label
        ))
        toolbar.addAction(self._toolbar_action(
            "size", "Set exact size", self._resize_selected
        ))
        toolbar.addAction(self._toolbar_action(
            "duplicate", "Duplicate shape", self._duplicate_selected
        ))
        delete_action = self._toolbar_action("delete", "Delete shape or connector (Delete)", self._delete_selected)
        toolbar.addAction(delete_action)

    def _toolbar_action(self, icon_name: str, label: str, callback) -> QAction:
        """Create an icon-only action with a readable tooltip and status tip."""
        action = QAction(TikZDesktopIconFactory.icon(icon_name), label, self)
        action.setToolTip(label)
        action.setStatusTip(label)
        action.triggered.connect(lambda checked=False: callback())
        return action

    def _set_tool(self, tool: str) -> None:
        self._canvas.set_tool(tool)
        for action in self._tool_group.actions():
            if action.data() == tool:
                action.setChecked(True)
                break
        if tool == "select":
            message = (
                "Drag a shape to move it; drag white handles to resize it, "
                "or drag a blue point to connect shapes."
            )
        elif tool in TikZDesktopCanvasView._CONNECTOR_TOOLS:
            message = "Drag from one shape to another to draw a connector."
        else:
            message = "Drag on the canvas to draw a shape."
        self.statusBar().showMessage(message)

    def _render_source(self) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        canvas = TikZCanvasGeometry.from_source(self._source)
        self._canvas.set_canvas_size(canvas.pixel_width, canvas.pixel_height)
        self._canvas.set_nodes(document.nodes(), document.connectors())
        self._undo_action.setEnabled(self._history_position > 0)
        self._redo_action.setEnabled(self._history_position + 1 < len(self._history))

    def _create_shape(self, shape: str, x: float, y: float, width: float, height: float) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        source = document.add_node(shape, x, y, width, height)
        self._apply_source(source, "Create shape")
        self._set_tool("select")

    def _move_node(self, name: str, x: float, y: float) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        self._apply_source(document.move_node(name, x, y), "Move shape")

    def _resize_node(
        self,
        name: str,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        self._apply_source(
            document.resize_node(name, width, height, x, y),
            "Resize shape",
        )

    def _create_connector(
        self,
        source_name: str,
        target_name: str,
        geometry: str,
        waypoints,
    ) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        tikz_points = tuple(self._canvas._tikz_point(point) for point in waypoints)
        source = document.add_connector(
            source_name,
            target_name,
            geometry,
            tikz_points,
        )
        self._apply_source(source, "Create connector")

    def _auto_layout(self, direction: str, title: str) -> None:
        """Arrange nodes and expand the canvas only when their bounds exceed it."""
        document = TikZSourceDocument(self._source_path, self._source)
        canvas = TikZCanvasGeometry.from_source(self._source)
        positions = self._layout_service.positions(
            document.nodes(),
            document.connectors(),
            direction,
            canvas.logical_width,
            canvas.logical_height,
        )
        if not positions:
            self.statusBar().showMessage("No named shapes to arrange.", 2500)
            return

        nodes = {node.name: node for node in document.nodes()}
        margin = 0.3
        min_x = min(positions[name][0] - nodes[name].width / 2 for name in positions)
        min_y = min(positions[name][1] - nodes[name].height / 2 for name in positions)
        shift_x = max(margin - min_x, 0.0)
        shift_y = max(margin - min_y, 0.0)
        max_x = max(
            positions[name][0] + nodes[name].width / 2 + shift_x
            for name in positions
        )
        max_y = max(
            positions[name][1] + nodes[name].height / 2 + shift_y
            for name in positions
        )
        needed_width = max(canvas.logical_width, max_x + margin)
        needed_height = max(canvas.logical_height, max_y + margin)

        source = self._source
        for name, (x, y) in positions.items():
            source = TikZSourceDocument(self._source_path, source).move_node(
                name,
                x + shift_x,
                y + shift_y,
            )
        if needed_width > canvas.logical_width or needed_height > canvas.logical_height:
            pixel_width = max(
                canvas.pixel_width,
                int(math.ceil(needed_width * TikZCanvasGeometry.DEFAULT_WIDTH / 16.0)),
            )
            pixel_height = max(
                canvas.pixel_height,
                int(math.ceil(needed_height * TikZCanvasGeometry.DEFAULT_HEIGHT / 11.0)),
            )
            source = TikZCanvasGeometry.update_source_size(
                source,
                pixel_width,
                pixel_height,
            )
        self._apply_source(source, f"{title} layout")

    def _edit_label(self, name: str) -> None:
        """Start editing a node label directly inside its shape."""
        self._canvas.begin_label_edit("node", name)

    def _save_label(
        self,
        element_kind: str,
        element_id: str,
        label: str,
    ) -> None:
        """Persist an inline node or connector label to canonical source."""
        document = TikZSourceDocument(self._source_path, self._source)
        if element_kind == "connector":
            source = document.update_connector_label(element_id, label)
        else:
            source = document.update_label(element_id, label)
        self._apply_source(source, "Edit label")

    def _edit_selected_label(self) -> None:
        name = self._canvas.selected_node_name()
        if name:
            self._edit_label(name)

    def _resize_selected(self) -> None:
        name = self._canvas.selected_node_name()
        if not name:
            self.statusBar().showMessage("Select a shape first.", 2500)
            return
        node = next((item for item in TikZSourceDocument(
            self._source_path, self._source
        ).nodes() if item.name == name), None)
        if node is None:
            return
        width, accepted = QInputDialog.getDouble(
            self, "Resize shape", "Width (cm):", node.width, 0.2, 12.0, 2
        )
        if not accepted:
            return
        height, accepted = QInputDialog.getDouble(
            self, "Resize shape", "Height (cm):", node.height, 0.2, 12.0, 2
        )
        if not accepted:
            return
        document = TikZSourceDocument(self._source_path, self._source)
        self._apply_source(document.resize_node(name, width, height), "Resize shape")

    def _duplicate_selected(self) -> None:
        name = self._canvas.selected_node_name()
        if name:
            document = TikZSourceDocument(self._source_path, self._source)
            self._apply_source(document.duplicate_node(name), "Duplicate shape")

    def _show_connector_menu(self, edge_id: str, global_position) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu::item { color: #ce3030; }"
            "QMenu::item:selected { background: #ffe4e4; color: #ac1515; }"
        )
        delete = menu.addAction(TikZDesktopIconFactory.icon("delete"), "Delete")
        delete.setIconVisibleInMenu(True)
        chosen = menu.exec(global_position)
        menu.deleteLater()
        if chosen is delete and self._canvas.selected_connector_id() == edge_id:
            self._delete_connector(edge_id)

    def _delete_connector(self, edge_id: str) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        self._apply_source(document.delete_connector(edge_id), "Delete connector")

    def _delete_selected(self) -> None:
        edge_id = self._canvas.selected_connector_id()
        if edge_id:
            self._delete_connector(edge_id)
            return
        name = self._canvas.selected_node_name()
        if name:
            self._delete_node(name)

    def _delete_node(self, name: str) -> None:
        document = TikZSourceDocument(self._source_path, self._source)
        self._apply_source(document.delete_node(name), "Delete shape")

    def _show_node_menu(self, name: str, global_position) -> None:
        menu = QMenu(self)
        edit = menu.addAction("Edit label…")
        duplicate = menu.addAction("Duplicate")
        delete = menu.addAction("Delete")
        chosen = menu.exec(global_position)
        if chosen == edit:
            self._edit_label(name)
        elif chosen == duplicate:
            document = TikZSourceDocument(self._source_path, self._source)
            self._apply_source(document.duplicate_node(name), "Duplicate shape")
        elif chosen == delete:
            self._delete_node(name)

    def _choose_color(self, fill: bool) -> None:
        name = self._canvas.selected_node_name()
        if not name:
            self.statusBar().showMessage("Select a shape first.", 2500)
            return
        colors, accepted = QInputDialog.getItem(
            self,
            "Shape color",
            "Color:",
            list(self._COLORS),
            0,
            False,
        )
        if not accepted:
            return
        document = TikZSourceDocument(self._source_path, self._source)
        source = document.update_colors(
            name, fill=colors if fill else None, stroke=None if fill else colors
        )
        self._apply_source(source, "Change color")

    def undo(self) -> None:
        if self._history_position <= 0:
            return
        self._history_position -= 1
        self._write_source(self._history[self._history_position], synchronize=True)
        self._update_local_source(self._history[self._history_position])

    def redo(self) -> None:
        if self._history_position + 1 >= len(self._history):
            return
        self._history_position += 1
        self._write_source(self._history[self._history_position], synchronize=True)
        self._update_local_source(self._history[self._history_position])

    def _apply_source(self, source: str, description: str) -> None:
        if source == self._source:
            return
        self._history = self._history[: self._history_position + 1]
        self._history.append(source)
        self._history_position += 1
        self._write_source(source, synchronize=True)
        self._update_local_source(source)
        self.statusBar().showMessage(f"{description} — saved", 1800)

    def _write_source(self, source: str, synchronize: bool) -> None:
        temporary = self._source_path.with_name(f".{self._source_path.name}.ndtikz.tmp")
        temporary.write_text(source, encoding="utf-8")
        os.replace(temporary, self._source_path)
        self._signature = self._file_signature()
        if synchronize:
            self._notifier.sync_on_ipad(self._source_path, source)

    def _update_local_source(self, source: str) -> None:
        self._source = source
        self._render_source()

    def _reload_external_source(self) -> None:
        signature = self._file_signature()
        if signature is None or signature == self._signature:
            return
        try:
            source = self._source_path.read_text(encoding="utf-8")
        except OSError:
            self.statusBar().showMessage("TikZ file is unavailable.", 3000)
            return
        self._signature = signature
        if source == self._source:
            return
        self._source = source
        self._history = [source]
        self._history_position = 0
        self._render_source()
        self.statusBar().showMessage("Updated from another editor.", 2500)

    def _file_signature(self):
        try:
            stat = self._source_path.stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None
