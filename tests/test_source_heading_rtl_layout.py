"""Source direction is native Qt BiDi; stored LaTeX remains unchanged."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication

from nd_mind_mirror.core.latex.direction.latex_text_direction_resolver import (
    LatexTextDirectionResolver, TextDirection,
)
from nd_mind_mirror.ui.editor.base.text_editor import TextEditor


@pytest.mark.parametrize("large_mode", [False, True])
def test_source_heading_rtl_and_numbers_ltr(large_mode):
    app = QApplication.instance() or QApplication([])
    editor = TextEditor()
    try:
        editor.set_large_document_mode(large_mode)
        resolver = LatexTextDirectionResolver()
        editor.set_block_direction_resolver(
            lambda line: Qt.RightToLeft if resolver.resolve(line) == TextDirection.RIGHT_TO_LEFT else Qt.LeftToRight
        )
        source = r"\section{123 متن فارسی ۴۵۶}" + "\n" + r"\section{English 123}"
        editor.resize(800, 300)
        editor.setPlainText(source)
        editor._apply_block_layout_preferences()
        editor.show()
        app.processEvents()
        block = editor.document().firstBlock()
        assert block.blockFormat().layoutDirection() == Qt.RightToLeft
        assert block.next().blockFormat().layoutDirection() == Qt.LeftToRight
        line = block.layout().lineAt(0)
        text = block.text()
        for digits in ("123", "۴۵۶"):
            start = text.index(digits)
            # Interior digit carets must advance from left to right.
            assert line.cursorToX(start + 1)[0] < line.cursorToX(start + 2)[0]
        assert editor.toPlainText() == source
    finally:
        editor.close()
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
