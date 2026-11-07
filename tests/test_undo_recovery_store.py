"""Keep user writing recoverable before any large source-level Undo."""

import gzip

from nd_mind_mirror.ui.window.main.autosave.document_undo_recovery_store import (
    DocumentUndoRecoveryStore,
)


def test_pre_undo_snapshot_keeps_exact_persian_text(tmp_path):
    store = DocumentUndoRecoveryStore(tmp_path / "undo")
    document = tmp_path / "old_diary.tex"
    source = "اولین روز دبستان\n" * 100

    saved = store.preserve(document, source)

    assert saved.suffix == ".gz"
    with gzip.open(saved, "rt", encoding="utf-8") as handle:
        assert handle.read() == source
