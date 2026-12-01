"""Heading edits retain structural appearance without adding LaTeX markup."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QMimeData, Qt
from PySide6.QtGui import QKeyEvent, QInputMethodEvent, QTextCursor, QFont
from PySide6.QtWidgets import QApplication

from nd_mind_mirror.ui.editor.latex.latex_visual_editor import (
    LatexVisualEditor, _VISUAL_HEADING_PROPERTY,
)

APP = QApplication.instance() or QApplication([])


@pytest.mark.parametrize("command", ["part", "chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph"])
@pytest.mark.parametrize("offset", [0, 3, 5])
def test_heading_keeps_style_during_typing(command, offset):
    editor = LatexVisualEditor()
    try:
        editor.load_source(f"\\begin{{document}}\n\\{command}{{عنوان}}\n\\end{{document}}")
        block = editor.document().firstBlock()
        while block.isValid() and block.text() != "عنوان":
            block = block.next()
        assert block.isValid()
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + offset)
        editor.setTextCursor(cursor)
        expected = editor._heading_char_format(command)
        editor.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_unknown,
                                       Qt.KeyboardModifier.NoModifier, "ب"))
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + offset + 1)
        actual = cursor.charFormat()
        assert actual.fontWeight() == QFont.Weight.Bold
        assert actual.fontPointSize() == expected.fontPointSize()
        assert actual.property(_VISUAL_HEADING_PROPERTY)
        assert r"\textbf" not in editor.serialized_source()
        assert f"\\{command}{{" in editor.serialized_source()
    finally:
        editor.close()
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

@pytest.mark.parametrize("operation", ["paste", "ime", "replace"])
def test_heading_keeps_style_for_other_input(operation):
    editor = LatexVisualEditor()
    try:
        editor.load_source("\\begin{document}\n\\section{عنوان}\n\\end{document}")
        block = editor.document().firstBlock()
        while block.isValid() and block.text() != "عنوان":
            block = block.next()
        assert block.isValid()
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + 2)
        if operation == "replace":
            cursor.setPosition(block.position() + 3, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        if operation == "paste":
            mime = QMimeData()
            mime.setText("ب")
            editor.insertFromMimeData(mime)
        elif operation == "ime":
            event = QInputMethodEvent()
            event.setCommitString("ب")
            editor.inputMethodEvent(event)
        else:
            editor.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_unknown,
                                           Qt.KeyboardModifier.NoModifier, "ب"))
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + 3)
        assert cursor.charFormat().property(_VISUAL_HEADING_PROPERTY)
        assert cursor.charFormat().fontPointSize() == editor._heading_char_format("section").fontPointSize()
        assert r"\textbf" not in editor.serialized_source()
    finally:
        editor.close()
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

def test_enter_after_heading_starts_normal_prose():
    editor = LatexVisualEditor()
    try:
        editor.load_source("\\begin{document}\n\\section{عنوان}\n\\end{document}")
        block = editor.document().firstBlock()
        while block.isValid() and block.text() != "عنوان":
            block = block.next()
        assert block.isValid()
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        editor.setTextCursor(cursor)
        editor.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                       Qt.KeyboardModifier.NoModifier, "\n"))
        editor.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_unknown,
                                       Qt.KeyboardModifier.NoModifier, "ب"))
        assert not editor.textCursor().charFormat().property(_VISUAL_HEADING_PROPERTY)
        assert editor.textCursor().charFormat().fontPointSize() == editor.font().pointSizeF()
        assert r"\textbf" not in editor.serialized_source()
    finally:
        editor.close()
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_windowed_heading_keeps_style_and_surrounding_source(tmp_path):
    from nd_mind_mirror.ui.editor.latex.windowed_latex_visual_editor import WindowedLatexVisualEditor

    settings = tmp_path / "settings.yaml"
    settings.write_text("{}")
    editor = WindowedLatexVisualEditor(settings)
    try:
        prose = "Ordinary paragraph text preserved outside the window.\n" * 2500
        source = "\\begin{document}\n\\section{عنوان}\n" + prose + "\\end{document}\n"
        editor.load_source(source)
        assert editor._source_window.virtualized
        block = editor.document().firstBlock()
        while block.isValid() and block.text() != "عنوان":
            block = block.next()
        assert block.isValid()
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        editor.setTextCursor(cursor)
        editor.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_unknown,
                                       Qt.KeyboardModifier.NoModifier, "ب"))
        assert editor.textCursor().charFormat().property(_VISUAL_HEADING_PROPERTY)
        assert editor.serialized_source() == source.replace("عنوان", "عنوانب", 1)
    finally:
        editor.close()
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
