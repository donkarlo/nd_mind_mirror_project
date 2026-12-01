from pathlib import Path

from nd_mind_mirror.ui.editor.latex.visual_source_window import VisualSourceWindow


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _large_document(line_count: int = 70000) -> tuple[str, str, str, str]:
    prefix = "\\documentclass{article}\n\\begin{document}\n"
    body = "".join(
        f"Persian story prose line {index:05d} with enough text for windowing.\n"
        for index in range(line_count)
    )
    suffix = "\\end{document}\n"
    return prefix + body + suffix, prefix, body, suffix


def test_large_visual_projection_is_bounded_and_full_source_is_preserved():
    full_source, prefix, body, suffix = _large_document()
    window = VisualSourceWindow()
    window.configure(
        threshold_chars=120000,
        pages_above=2,
        pages_below=2,
        estimated_chars_per_page=2400,
        min_lines_per_page=12,
        max_lines_per_page=45,
        max_window_chars=40000,
    )

    projected = window.select(
        full_source=full_source,
        prefix=prefix,
        body=body,
        suffix=suffix,
        focus_line=35000,
    )

    assert len(full_source) > 3_000_000
    assert window.virtualized is True
    assert len(projected) <= 40000
    assert window.splice(projected) == full_source


def test_distant_structure_navigation_selects_a_different_visual_window():
    full_source, prefix, body, suffix = _large_document()
    window = VisualSourceWindow()
    window.configure(
        threshold_chars=120000,
        pages_above=2,
        pages_below=2,
        estimated_chars_per_page=2400,
        min_lines_per_page=12,
        max_lines_per_page=45,
        max_window_chars=40000,
    )
    first = window.select(
        full_source=full_source,
        prefix=prefix,
        body=body,
        suffix=suffix,
        focus_line=1000,
    )
    first_bounds = (window.window_start_line, window.window_end_line)
    second = window.select(
        full_source=full_source,
        prefix=prefix,
        body=body,
        suffix=suffix,
        focus_line=60000,
    )
    second_bounds = (window.window_start_line, window.window_end_line)

    assert first_bounds != second_bounds
    assert first != second
    assert window.contains_line(60000)


def test_active_visual_architecture_has_no_runtime_method_patch():
    enhanced = (
        PROJECT_ROOT
        / "src/nd_mind_mirror/ui/window/main/enhanced_main_window.py"
    ).read_text(encoding="utf-8")
    windowed = (
        PROJECT_ROOT
        / "src/nd_mind_mirror/ui/editor/latex/windowed_latex_visual_editor.py"
    ).read_text(encoding="utf-8")
    from inspect import getsource
    from nd_mind_mirror.ui.editor.latex.latex_editor import LatexEditor
    from nd_mind_mirror.ui.editor.latex.core.latex_editor_core import LatexEditor as CoreEditor

    assert "VisualWindowController" not in enhanced
    assert "MethodType" not in enhanced
    assert "MethodType" not in windowed
    assert issubclass(LatexEditor, CoreEditor)
    assert "WindowedLatexVisualEditor(" in getsource(CoreEditor.__init__)


def test_structure_keeps_parsing_the_complete_canonical_source(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from nd_mind_mirror.ui.panel.structure.latex_structure_panel import LatexStructurePanel

    app = QApplication.instance() or QApplication([])
    panel = LatexStructurePanel()
    try:
        source = "\\section{First}\n" + "ordinary text\n" * 100 + "\\section{Last}\n"
        panel.set_document(tmp_path / "whole.tex", source, immediate=True)
        assert panel._source == source
        assert len(panel._all_items_in_source_order()) == 2
        assert panel._structure == panel._latex_parser.parse(source)
    finally:
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
