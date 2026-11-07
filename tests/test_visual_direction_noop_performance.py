"""Regression: Visual typing must not reformat an unchanged paragraph."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from nd_mind_mirror.ui.editor.latex.latex_visual_editor import LatexVisualEditor


def test_visual_direction_noop_does_not_emit_contents_changed():
    app = QApplication.instance() or QApplication([])
    editor = LatexVisualEditor()
    editor.setPlainText("این متن فارسی است " * 80)
    block = editor.document().firstBlock()

    editor._apply_direction_to_block(block)
    assert block.blockFormat().layoutDirection() == Qt.LayoutDirection.RightToLeft
    events = []
    editor.document().contentsChanged.connect(lambda: events.append(True))
    for _ in range(20):
        editor._apply_direction_to_block(block)
    assert events == []


def test_visual_direction_changes_when_script_changes():
    app = QApplication.instance() or QApplication([])
    editor = LatexVisualEditor()
    editor.setPlainText("Hello world")
    block = editor.document().firstBlock()
    editor._apply_direction_to_block(block)
    assert block.blockFormat().layoutDirection() == Qt.LayoutDirection.LeftToRight

    editor.setPlainText("نوشته فارسی")
    block = editor.document().firstBlock()
    editor._apply_direction_to_block(block)
    assert block.blockFormat().layoutDirection() == Qt.LayoutDirection.RightToLeft
