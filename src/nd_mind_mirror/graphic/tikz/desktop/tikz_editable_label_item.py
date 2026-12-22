"""Editable text item embedded in a TikZ node or connector label."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QTextCursor, QTextOption
from PySide6.QtWidgets import QGraphicsItem, QGraphicsTextItem


class TikZEditableLabelItem(QGraphicsTextItem):
    """Edit a diagram label in place; Ctrl+Enter inserts a line break."""

    edit_finished = Signal(str, str, str)

    def __init__(
        self,
        element_kind: str,
        element_id: str,
        text: str,
        parent=None,
    ) -> None:
        super().__init__(str(text), parent)
        self._element_kind = element_kind
        self._element_id = element_id
        self._editing = False
        self._original_text = str(text)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        option = QTextOption()
        option.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.document().setDefaultTextOption(option)

    @property
    def is_editing(self) -> bool:
        return self._editing

    def begin_edit(self) -> None:
        """Focus this label and allow direct editing on the canvas."""
        if self._editing:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            return
        self._original_text = self.toPlainText()
        self._editing = True
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextEditorInteraction
        )
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)

    def mousePressEvent(self, event) -> None:
        if self._editing:
            super().mousePressEvent(event)
            return
        event.ignore()

    def mouseDoubleClickEvent(self, event) -> None:
        self.begin_edit()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                cursor = self.textCursor()
                cursor.insertBlock()
                self.setTextCursor(cursor)
                event.accept()
                return
            self.finish_edit(commit=True)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.finish_edit(commit=False)
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if self._editing:
            self.finish_edit(commit=True)

    def finish_edit(self, *, commit: bool) -> None:
        """Commit or restore the label and return it to passive display mode."""
        if not self._editing:
            return
        text = self.toPlainText() if commit else self._original_text
        self._editing = False
        self.setPlainText(text)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.NoTextInteraction
        )
        if commit:
            self.edit_finished.emit(
                self._element_kind,
                self._element_id,
                text,
            )
