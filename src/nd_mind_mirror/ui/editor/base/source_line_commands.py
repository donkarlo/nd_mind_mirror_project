"""Logical line operations shared by rich and plain source editors."""

from PySide6.QtGui import QTextCursor


class SourceLineCommands:
    @staticmethod
    def duplicate(editor) -> None:
        if editor.isReadOnly():
            return
        caret = editor.textCursor()
        block = caret.block()
        column = caret.positionInBlock()
        edit = QTextCursor(block)
        edit.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        edit.beginEditBlock()
        edit.insertText("\n" + block.text())
        edit.setPosition(edit.block().position() + column)
        edit.endEditBlock()
        editor.setTextCursor(edit)
        editor.ensureCursorVisible()

    @staticmethod
    def delete(editor) -> None:
        if editor.isReadOnly():
            return
        block = editor.textCursor().block()
        edit = QTextCursor(block)
        edit.beginEditBlock()
        if block.next().isValid():
            edit.setPosition(block.next().position(), QTextCursor.MoveMode.KeepAnchor)
        else:
            # Include the preceding newline when deleting the last paragraph.
            edit.setPosition(max(0, block.position() - 1))
            edit.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        edit.removeSelectedText()
        edit.endEditBlock()
        editor.setTextCursor(edit)
        editor.ensureCursorVisible()
