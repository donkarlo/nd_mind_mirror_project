"""Keep compressed recovery copies before destructive history operations."""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import hashlib
import os
from pathlib import Path
import tempfile


class DocumentUndoRecoveryStore:
    """Store recent pre-Undo source versions separately from the synced workspace."""

    _MAX_VERSIONS = 10

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (
            Path.home() / ".local" / "share" / "nd_mind_mirror"
            / "recovery" / "undo"
        )

    def preserve(self, document_path: str | Path | None, content: str) -> Path:
        """Durably persist the exact buffer before allowing a large text removal."""
        identity = str(Path(document_path).expanduser().resolve(strict=False)) if document_path else "unsaved-editor"
        folder = self._root / hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        suffix = Path(identity).suffix or ".txt"
        target = folder / f"before_undo_{stamp}{suffix}.gz"
        descriptor, temporary_name = tempfile.mkstemp(dir=folder, prefix=".snapshot_", suffix=".tmp")
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                with gzip.GzipFile(fileobj=stream, mode="wb", compresslevel=6) as archive:
                    archive.write(content.encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

        versions = sorted(folder.glob("before_undo_*.gz"), reverse=True)
        for old in versions[self._MAX_VERSIONS:]:
            old.unlink(missing_ok=True)
        return target
