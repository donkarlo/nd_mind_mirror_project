"""Desktop interactions on temporary plan files without an iPad connection."""

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from nd_mind_mirror.graphic.tikz.desktop import TikZDesktopEditorWindow, TikZSourceDocument


class LocalEditor(TikZDesktopEditorWindow):
    def _write_source(self, source, synchronize):
        super()._write_source(source, synchronize=False)


@pytest.fixture
def editor(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "plan.tex"
    path.write_text(r"""\begin{tikzpicture}
\node[regular polygon,regular polygon sides=3] (a) at (3,5) {A};
\node (b) at (13,5) {B};
\draw[->] (a) -- node {test} (b);
\draw (a) .. controls (5,8) and (11,8) .. (b);
\end{tikzpicture}
""")
    window = LocalEditor(path, tmp_path)
    window.show()
    app.processEvents()
    yield window
    window.close()
    window.deleteLater()
    app.processEvents()


def test_blank_double_click(editor):
    view = editor._canvas
    viewport = view.viewport()
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(viewport, left, pos=view.mapFromScene(view._nodes_by_name["a"].pos()))
    point = view.mapFromScene(430, 250)
    QTest.mouseClick(viewport, left, pos=point)
    QTest.mouseDClick(viewport, left, pos=point)
    QTest.mouseRelease(viewport, left, pos=point)
    nodes = TikZSourceDocument(editor._source_path).nodes()
    assert len(nodes) == 3 and nodes[-1].shape == "triangle"
    image = viewport.grab().toImage()
    assert image.pixelColor(view.mapFromScene(80, 80)).name() == "#ffffff"


def test_delete_and_undo(editor):
    view = editor._canvas
    source = editor._source
    path = view._connector_paths["a->b#1"].path()
    point = view.mapFromScene(path.pointAtPercent(0.5))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert view.selected_connector_id() == "a->b#1"
    QTest.keyClick(view, Qt.Key.Key_Delete)
    assert editor._source_path.read_text() == source.replace(
        r"\draw (a) .. controls (5,8) and (11,8) .. (b);", ""
    )
    editor.undo()
    assert editor._source_path.read_text() == source


def test_label_context_menu(editor):
    view = editor._canvas
    viewport = view.viewport()
    point = view.mapFromScene(view._connector_paths["a->b#0"].path().pointAtPercent(0.5))
    seen = []

    def choose_delete():
        menu = QApplication.activePopupWidget()
        if menu:
            action = menu.actions()[0]
            seen.append((action.text(), action.icon().isNull()))
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())

    QTimer.singleShot(50, choose_delete)
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point, viewport.mapToGlobal(point))
    QApplication.sendEvent(viewport, event)
    assert seen == [("Delete", False)]
    assert "node {test}" not in editor._source and "controls" in editor._source


def test_delete_edits_text_inside_connector(editor):
    view = editor._canvas
    viewport = view.viewport()
    point = view.mapFromScene(view._connector_paths["a->b#0"].path().pointAtPercent(0.5))
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseDClick(viewport, Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=point)
    QTest.keyClick(view, Qt.Key.Key_Home)
    QTest.keyClick(view, Qt.Key.Key_Delete)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert len(view._connector_paths) == 2
    assert TikZSourceDocument(editor._source_path).connectors()[0].label == "est"


def test_shape_tool_double_click_creates_once(editor):
    view = editor._canvas
    editor._set_tool("round")
    pos = view.mapFromScene(350, 240)
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(view.viewport(), left, pos=pos)
    QTest.mouseDClick(view.viewport(), left, pos=pos)
    QTest.mouseRelease(view.viewport(), left, pos=pos)
    nodes = TikZSourceDocument(editor._source_path).nodes()
    assert len(nodes) == 3 and nodes[-1].shape == "circle"


def test_default_shape_and_margin(editor):
    view = editor._canvas
    for point in (view.mapFromScene(-30, 120), view.mapFromScene(180, 120)):
        QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    nodes = TikZSourceDocument(editor._source_path).nodes()
    assert len(nodes) == 3 and nodes[-1].shape == "rectangle"


@pytest.mark.parametrize("fraction", [0.12, 0.985])
def test_straight_line_and_arrowhead(editor, fraction):
    view = editor._canvas
    path = view._connector_paths["a->b#0"].path()
    point = view.mapFromScene(path.pointAtPercent(fraction))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert view.selected_connector_id() == "a->b#0"
    QTest.keyClick(view, Qt.Key.Key_Delete)
    assert "node {test}" not in editor._source and "controls" in editor._source
