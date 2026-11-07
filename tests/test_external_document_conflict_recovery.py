"""The editor must never discard or overwrite unsaved source after external edits."""

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from nd_mind_mirror.ui.window.main.autosave.document_conflict_recovery_store import (
    DocumentConflictRecoveryStore,
)
from nd_mind_mirror.ui.window.main.autosave.existing_file_document_autosave_controller import (
    ExistingFileDocumentAutosaveController,
)
from nd_mind_mirror.ui.window.main.main_window import MainWindow


APP = QApplication.instance() or QApplication([])


class StubStatusBar:
    def __init__(self):
        self.messages = []

    def showMessage(self, message, duration):
        self.messages.append((message, duration))


class StubEditorPanel:
    def __init__(self, path: Path, content: str, modified: bool):
        self.path = path
        self.content = content
        self.modified = modified
        self.reloaded = False
        self.saved = False

    def open_paths(self):
        return [self.path]

    def content_for_path(self, path):
        assert path == self.path
        return self.content

    def is_path_modified(self, path):
        assert path == self.path
        return self.modified

    def replace_content_from_disk(self, path, content):
        if self.modified:
            return False
        self.content = content
        self.reloaded = True
        return True

    def autosave_revision_matches(self, path, revision):
        return path == self.path and revision == 3

    def mark_saved(self, path):
        self.saved = True


class StubWindow:
    def __init__(self, panel, store, signature, shortcut):
        self._editor_panel = panel
        self._document_conflict_recovery = store
        self._file_signatures = {panel.path: (1, 1)}
        self._external_conflict_signatures = {}
        self._app_settings = SimpleNamespace(latex_shortcuts_file_path=shortcut)
        self.signature = signature
        self.status = StubStatusBar()

    def _file_signature(self, path):
        return self.signature

    def _disk_matches_known_content(self, path):
        return False

    def _remember_file_signature(self, path):
        self._file_signatures[path] = self.signature

    def _load_editor_file(self, path):
        return path.read_text(encoding="utf-8")

    def _sync_preview_dependency_changes(self):
        pass

    def statusBar(self):
        return self.status


def test_first_unsaved_revision_is_retained_when_latest_changes(tmp_path):
    store = DocumentConflictRecoveryStore(tmp_path / "recovery")
    original = tmp_path / "memoirs.tex"
    first = store.preserve(original, "اولین روز دبستان", "external_change")
    latest = store.preserve(original, "اولین روز دبستان، ادامه", "external_change")

    assert first == latest
    assert first.read_text(encoding="utf-8") == "اولین روز دبستان، ادامه"
    assert first.with_name("first_unsaved.tex").read_text(encoding="utf-8") == (
        "اولین روز دبستان"
    )


def test_external_change_does_not_erase_unsaved_document(tmp_path):
    path = tmp_path / "life_history.tex"
    path.write_text("old on disk", encoding="utf-8")
    panel = StubEditorPanel(path, "اولین روز دبستان، من...", modified=True)
    store = DocumentConflictRecoveryStore(tmp_path / "recovery")
    window = StubWindow(panel, store, (2, 2), tmp_path / "shortcuts.yaml")
    path.write_text("new external source", encoding="utf-8")

    MainWindow._sync_external_file_changes(window)

    assert panel.content == "اولین روز دبستان، من..."
    assert not panel.reloaded
    assert window._file_signatures[path] == (1, 1)
    assert list((tmp_path / "recovery").rglob("first_unsaved.tex"))
    assert "اولین روز دبستان" in next(
        (tmp_path / "recovery").rglob("first_unsaved.tex")
    ).read_text(encoding="utf-8")
    assert "blocked" in window.status.messages[-1][0]


def test_clean_editor_can_reload_external_file(tmp_path):
    path = tmp_path / "life_history.tex"
    path.write_text("new content", encoding="utf-8")
    panel = StubEditorPanel(path, "previous content", modified=False)
    window = StubWindow(
        panel, DocumentConflictRecoveryStore(tmp_path / "recovery"),
        (2, 2), tmp_path / "shortcuts.yaml"
    )

    MainWindow._sync_external_file_changes(window)

    assert panel.content == "new content"
    assert panel.reloaded
    assert window._file_signatures[path] == (2, 2)


def test_autosave_conflict_preserves_staged_buffer_and_disk(tmp_path):
    path = tmp_path / "life_history.tex"
    path.write_text("external source", encoding="utf-8")
    stage = tmp_path / "staged_snapshot.tmp"
    stage.write_text("اولین روز دبستان", encoding="utf-8")
    panel = StubEditorPanel(path, "اولین روز دبستان", modified=True)
    store = DocumentConflictRecoveryStore(tmp_path / "recovery")
    messages = []
    saved = []
    controller = ExistingFileDocumentAutosaveController(
        panel,
        protected_path=None,
        on_written=saved.append,
        known_signature=lambda _: (1, 1),
        disk_signature=lambda _: (2, 2),
        on_rejected=lambda p, t, reason: (
            messages.append(reason),
            store.preserve_staged(p, t, reason),
        ),
    )
    try:
        controller._pending_paths.add(path)
        controller._pending_destinations[path] = path
        controller._on_write_finished(str(path), 3, True, "", str(stage))
    finally:
        controller.shutdown()

    assert path.read_text(encoding="utf-8") == "external source"
    assert not panel.saved
    assert not saved
    assert messages == ["external_change_before_autosave"]
    assert not stage.exists()
    assert next((tmp_path / "recovery").rglob("latest_unsaved.tex")).read_text(
        encoding="utf-8"
    ) == "اولین روز دبستان"


def test_visual_pending_persian_typing_is_flushed_before_autosave():
    from PySide6.QtGui import QTextCursor
    from nd_mind_mirror.ui.editor.latex.latex_visual_editor import LatexVisualEditor

    source = (
        "\\begin{document}\n"
        "\\section{دبستان اول}\n"
        "\n"
        "\\end{document}\n"
    )
    editor = LatexVisualEditor()
    emitted = []
    editor.source_changed.connect(emitted.append)
    try:
        editor.load_source(source)
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.insertPlainText("اولین روز دبستان")
        assert editor._emit_timer.isActive()
        editor.flush_pending_source()
        assert emitted
        assert "اولین روز دبستان" in emitted[-1]
        assert not editor._emit_timer.isActive()
        source_after_edit = emitted[-1]
        editor.load_source(source_after_edit)
        assert "اولین روز دبستان" in editor.serialized_source()
    finally:
        editor.close()


def test_autosave_accepts_bytes_already_written_externally(tmp_path):
    path = tmp_path / "diary.tex"
    content = "\u062e\u0627\u0637\u0631\u0627\u062a \u062f\u0628\u0633\u062a\u0627\u0646"
    path.write_text(content, encoding="utf-8")
    stage = tmp_path / "snapshot.tmp"
    stage.write_text(content, encoding="utf-8")
    panel = StubEditorPanel(path, content, modified=True)
    saved = []
    controller = ExistingFileDocumentAutosaveController(
        panel,
        protected_path=None,
        on_written=saved.append,
        known_signature=lambda _: (1, 1),
        disk_signature=lambda _: (2, 2),
    )
    try:
        controller._pending_paths.add(path)
        controller._pending_destinations[path] = path
        controller._on_write_finished(str(path), 3, True, "", str(stage))
    finally:
        controller.shutdown()

    assert saved == [path]
    assert panel.saved
    assert not stage.exists()
    assert path.read_text(encoding="utf-8") == content
