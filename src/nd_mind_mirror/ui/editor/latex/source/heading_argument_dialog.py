"""Edit a LaTeX heading title in its own bidirectional text document."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTextEdit, QVBoxLayout

from nd_mind_mirror.core.latex.direction.latex_text_direction_resolver import (
    LatexTextDirectionResolver, TextDirection,
)


class HeadingArgumentDialog(QDialog):
    """Keep title layout independent of the surrounding LaTeX syntax."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit LaTeX heading title")
        self.resize(560, 220)
        self._resolver = LatexTextDirectionResolver()
        self._updating_direction = False
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Only the text inside the braces will be replaced."))
        self.editor = QTextEdit(self)
        self.editor.setAcceptRichText(False)
        if parent is not None:
            self.editor.setFont(parent.font())
        self.editor.setPlainText(title)
        layout.addWidget(self.editor)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.editor.textChanged.connect(self._update_direction)
        self._update_direction()
        self.editor.setFocus()

    def title_text(self) -> str:
        return self.editor.toPlainText()

    def _update_direction(self) -> None:
        if self._updating_direction:
            return
        self._updating_direction = True
        try:
            block = self.editor.document().firstBlock()
            while block.isValid():
                rtl = self._resolver.resolve(block.text()) == TextDirection.RIGHT_TO_LEFT
                direction = Qt.RightToLeft if rtl else Qt.LeftToRight
                alignment = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute
                fmt = block.blockFormat()
                if fmt.layoutDirection() != direction or fmt.alignment() != alignment:
                    fmt.setLayoutDirection(direction)
                    fmt.setAlignment(alignment)
                    QTextCursor(block).setBlockFormat(fmt)
                block = block.next()
        finally:
            self._updating_direction = False
