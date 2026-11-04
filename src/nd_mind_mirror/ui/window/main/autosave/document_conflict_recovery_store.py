"""Durable local recovery snapshots for documents with conflicting external writes."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile


class DocumentConflictRecoveryStore:
    """Keep both the first and latest unsaved source outside the synced repository."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (
            Path.home() / ".local" / "share" / "nd_mind_mirror"
            / "recovery" / "conflicts"
        )

    def preserve(self, document_path: str | Path, content: str, reason: str) -> Path:
        """Preserve a complete editor buffer without modifying the document on disk."""
        path = Path(document_path).expanduser().resolve(strict=False)
        digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:24]
        folder = self._root / digest
        folder.mkdir(parents=True, exist_ok=True)
        extension = path.suffix or ".txt"
        first = folder / f"first_unsaved{extension}"
        latest = folder / f"latest_unsaved{extension}"
        payload = content.encode("utf-8")

        if not first.exists():
            self._write_exclusively(first, payload)
        if not latest.exists() or latest.read_bytes() != payload:
            self._write_atomically(latest, payload)

        details = {
            "original_path": str(path),
            "reason": str(reason),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "first_recovery": str(first),
            "latest_recovery": str(latest),
        }
        self._write_atomically(
            folder / "recovery.json",
            json.dumps(details, ensure_ascii=False, indent=2).encode("utf-8"),
        )
        return latest

    def preserve_staged(
        self, document_path: str | Path, staged_path: Path, reason: str
    ) -> Path:
        """Recover the exact immutable autosave snapshot before its staging cleanup."""
        return self.preserve(
            document_path, staged_path.read_text(encoding="utf-8"), reason
        )

    @staticmethod
    def _write_exclusively(path: Path, payload: bytes) -> None:
        try:
            with path.open("xb") as stream:
                os.chmod(path, 0o600)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            pass

    @staticmethod
    def _write_atomically(path: Path, payload: bytes) -> None:
        descriptor, raw_path = tempfile.mkstemp(
            dir=path.parent, prefix=".recovery_", suffix=".tmp"
        )
        temporary = Path(raw_path)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
