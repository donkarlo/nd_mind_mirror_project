"""Exercise the Qt-owned caret controller lifetime without shutdown callbacks."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QTextEdit
from shiboken6 import isValid

from nd_mind_mirror.ui.editor.cursor.cursor_appearance_controller import CursorAppearanceController
from nd_mind_mirror.ui.editor.cursor.caret_scroll_margin_controller import CaretScrollMarginController


def test_cursor_controllers_are_destroyed_with_editor():
    app = QApplication.instance() or QApplication([])
    editor = QTextEdit()
    caret = CursorAppearanceController(editor)
    margin = CaretScrollMarginController(editor)
    assert caret._editor is editor
    assert margin._editor is editor
    assert caret._viewport is editor.viewport()
    assert margin._viewport is editor.viewport()
    editor.show()
    editor.setPlainText("Text")
    editor.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(caret)
    assert not isValid(margin)
    assert caret._editor is None
    assert margin._editor is None
    assert caret._viewport is None
    assert margin._viewport is None
    app.processEvents()
