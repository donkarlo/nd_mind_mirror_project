"""Regression tests for Dropbox metadata-only changes and autosave commits."""

from nd_mind_mirror.ui.window.main.autosave.file_content_baseline_tracker import (
    FileContentBaselineTracker,
)


def test_metadata_only_change_keeps_known_content(tmp_path):
    file_path = tmp_path / "life_history.tex"
    file_path.write_text("کودکی\n", encoding="utf-8")
    tracker = FileContentBaselineTracker()
    tracker.remember(file_path)
    file_path.touch()
    assert tracker.matches(file_path)


def test_same_length_external_rewrite_is_a_conflict(tmp_path):
    file_path = tmp_path / "life_history.tex"
    file_path.write_text("ب", encoding="utf-8")
    tracker = FileContentBaselineTracker()
    tracker.remember(file_path)
    file_path.write_text("ت", encoding="utf-8")
    assert not tracker.matches(file_path)
