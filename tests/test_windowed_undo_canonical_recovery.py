"""Ctrl+Z must never paste the complete source into a virtualized Source window."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from nd_mind_mirror.core.settings.yaml.yaml_settings import YamlSettings
from nd_mind_mirror.ui.editor.bookmark.selection_large_latex_editor import (
    SelectionLargeLatexEditor,
)
from nd_mind_mirror.ui.window.main.undo_redo_controller import UndoRedoController


def test_windowed_source_undo_redo_keeps_the_whole_document(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    source = "\\begin{document}\n" + "خاطرات کودکی\n" * 15000 + "\\end{document}\n"
    editor = SelectionLargeLatexEditor(
        completions=[], source_path=tmp_path / "diary.tex", app_settings=YamlSettings(),
    )
    editor.set_content(source)
    assert editor.source_is_windowed
    controller = UndoRedoController()
    controller._bind_view(editor)

    editor.moveCursor(editor.textCursor().MoveOperation.Start)
    editor.insertPlainText("امروز ")
    edited = "امروز " + source
    assert editor.canonical_source() == edited

    controller._run_command(editor, "undo")
    assert editor.canonical_source() == source
    assert editor.toPlainText() == source
    assert len(editor.visible_source_text()) < len(source)

    controller._run_command(editor, "redo")
    assert editor.canonical_source() == edited
    assert editor.toPlainText() == edited
    assert len(editor.visible_source_text()) < len(edited)

    controller.deleteLater()
    editor.deleteLater()
    app.processEvents()
