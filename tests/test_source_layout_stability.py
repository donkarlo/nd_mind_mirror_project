"""Exercise the native source layout without rewriting unchanged formats."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication
from nd_mind_mirror.ui.editor.base.text_editor import TextEditor


def test_reapplying_source_layout_preserves_document_revision():
    app = QApplication.instance() or QApplication([])
    editor = TextEditor()
    editor.setPlainText("    English text\nمتن فارسی")
    editor.apply_line_height(200)
    editor._apply_block_layout_preferences()
    revision = editor.document().revision()
    editor._apply_block_layout_preferences()
    assert editor.document().revision() == revision
    editor.deleteLater()
    app.processEvents()


def test_cursor_decoration_updates_after_document_event():
    app = QApplication.instance() or QApplication([])
    editor = TextEditor()
    editor.setPlainText("First\nSecond")
    cursor = QTextCursor(editor.document())
    cursor.movePosition(QTextCursor.MoveOperation.End)
    editor.setTextCursor(cursor)
    assert editor._selection_refresh_timer.isActive()
    app.processEvents()
    assert not editor._selection_refresh_timer.isActive()
    assert any(selection.cursor.blockNumber() == 1 for selection in editor.extraSelections())
    editor.deleteLater()
    app.processEvents()
