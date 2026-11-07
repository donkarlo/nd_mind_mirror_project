"""Autosave only to an unchanged existing file; recover rejected snapshots."""

from __future__ import annotations

from collections.abc import Callable
import filecmp
import os
from pathlib import Path

from nd_mind_mirror.ui.window.main.autosave.low_sync_document_autosave_controller import (
    LowSyncDocumentAutosaveController,
)


class ExistingFileDocumentAutosaveController(LowSyncDocumentAutosaveController):
    """Guard each atomic commit against external writes and deleted destinations."""

    def __init__(
        self,
        *args,
        known_signature: Callable[[Path], tuple[int, int] | None] | None = None,
        disk_signature: Callable[[Path], tuple[int, int] | None] | None = None,
        disk_matches_known_content: Callable[[Path], bool] | None = None,
        on_rejected: Callable[[Path, Path | None, str], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._known_signature = known_signature
        self._disk_signature = disk_signature
        self._disk_matches_known_content = disk_matches_known_content
        self._on_rejected = on_rejected

    def _reject_snapshot(
        self, path: Path, temporary: Path | None, reason: str
    ) -> None:
        """Preserve the staged bytes before discarding a rejected write."""
        if self._on_rejected is not None:
            try:
                self._on_rejected(path, temporary, reason)
            except Exception as exc:
                # An undeliverable recovery must not destroy the only staged copy.
                print(f"Mind Mirror autosave recovery error: {exc}", flush=True)
                return
        self._remove_temp(temporary)

    def _on_write_finished(
        self,
        raw_path: str,
        revision: int,
        success: bool,
        message: str,
        raw_temporary: str,
    ) -> None:
        source_path = Path(raw_path).expanduser().resolve(strict=False)
        destination = self._pending_destinations.pop(source_path, source_path)
        self._pending_paths.discard(source_path)
        temporary = Path(raw_temporary) if raw_temporary else None

        if destination is None:
            self._remove_temp(temporary)
            return
        destination = destination.expanduser().resolve(strict=False)
        if not success or temporary is None:
            self._reject_snapshot(destination, temporary, message or "staging_failed")
            return
        if not destination.is_file() or not destination.parent.is_dir():
            self._reject_snapshot(destination, temporary, "destination_missing")
            return
        if not self._editor_panel.autosave_revision_matches(destination, revision):
            # The buffer has changed since staging. The next autosave will
            # capture the newer revision; never commit the stale snapshot.
            self._remove_temp(temporary)
            return
        if self._known_signature is not None and self._disk_signature is not None:
            known = self._known_signature(destination)
            current = self._disk_signature(destination)
            if known is not None and current != known:
                if filecmp.cmp(destination, temporary, shallow=False):
                    # The external writer already stored these exact bytes.
                    self._remove_temp(temporary)
                    self._on_written(destination)
                    self._editor_panel.mark_saved(destination)
                    return
                if not (
                    self._disk_matches_known_content is not None
                    and self._disk_matches_known_content(destination)
                ):
                    self._reject_snapshot(
                        destination, temporary, "external_change_before_autosave"
                    )
                    return
        try:
            os.replace(temporary, destination)
        except OSError as exc:
            self._reject_snapshot(destination, temporary, f"write_failed: {exc}")
            return

        self._on_written(destination)
        self._editor_panel.mark_saved(destination)
