"""Regression coverage for history navigation in both LaTeX editor sizes."""
import os
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication
from nd_mind_mirror.core.settings.yaml.yaml_settings import YamlSettings
from nd_mind_mirror.ui.editor.latex.latex_editor import LatexEditor
from nd_mind_mirror.ui.editor.bookmark.selection_large_latex_editor import SelectionLargeLatexEditor
from nd_mind_mirror.ui.window.main.undo_redo_controller import UndoRedoController


@pytest.mark.parametrize("large", [False, True])
def test_visual_history_reveals_changed_line(tmp_path, large):
    app = QApplication.instance() or QApplication([])
    cls = SelectionLargeLatexEditor if large else LatexEditor
    editor = cls(completions=[], source_path=tmp_path / "history.tex", app_settings=YamlSettings())
    source = "\\begin{document}\n" + "ordinary paragraph text.\n\n" * (7000 if large else 20) + "\\end{document}\n"
    editor.set_content(source)
    editor.show()
    editor.set_edit_mode("visual")
    controller = UndoRedoController()
    controller._bind_view(editor._visual_editor)
    position = source.rfind("ordinary")
    line = source.count("\n", 0, position) + 1
    edited = source[:position] + "changed " + source[position:]
    editor.apply_history_source(edited, (line, 1))
    controller._on_canonical_text_changed(weakref.ref(editor))
    controller._run_command(editor._visual_editor, "undo")
    assert editor.edit_mode == "visual"
    assert editor.toPlainText() == source
    assert editor.active_source_location()[0] == line
    controller._run_command(editor._visual_editor, "redo")
    assert editor.edit_mode == "visual"
    assert editor.toPlainText() == edited
    assert editor.active_source_location()[0] == line
    controller.deleteLater()
    editor.deleteLater()
    app.processEvents()
