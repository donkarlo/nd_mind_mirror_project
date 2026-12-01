"""Connect Source title editing to the canonical document's normal edit path."""
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog

from nd_mind_mirror.core.latex.direction.latex_text_direction_resolver import LatexTextDirectionResolver
from nd_mind_mirror.ui.editor.latex.source.heading_argument_dialog import HeadingArgumentDialog


class HeadingArgumentController:
    """Replace only the selected title, as one native undoable source edit."""

    def __init__(self, editor) -> None:
        self._editor = editor

    @staticmethod
    def _qt_offset(text: str, offset: int) -> int:
        return len(text[:offset].encode("utf-16-le")) // 2

    def title_cursor(self, cursor: QTextCursor) -> QTextCursor | None:
        block = cursor.block()
        text = block.text()
        span = LatexTextDirectionResolver.heading_argument_span(text)
        if span is None:
            return None
        start, end = (self._qt_offset(text, offset) for offset in span)
        result = QTextCursor(block)
        result.setPosition(block.position() + start)
        result.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
        return result

    def edit(self, cursor: QTextCursor) -> bool:
        title = self.title_cursor(cursor)
        if title is None or self._editor.isReadOnly():
            return False
        document = self._editor.document()
        revision = document.revision()
        original = title.selectedText()
        dialog = HeadingArgumentDialog(original, self._editor)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            replacement = dialog.title_text()
            if replacement == original or document.revision() != revision:
                return False
            title.beginEditBlock()
            try:
                title.insertText(replacement)
            finally:
                title.endEditBlock()
            self._editor.setTextCursor(title)
            return True
        finally:
            dialog.deleteLater()
