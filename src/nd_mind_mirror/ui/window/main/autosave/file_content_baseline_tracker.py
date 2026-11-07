"""Distinguish metadata-only synchronization from actual external file edits."""

from __future__ import annotations

import hashlib
from pathlib import Path


class FileContentBaselineTracker:
    """Keep a digest of the last file content explicitly adopted by the editor."""

    def __init__(self) -> None:
        self._digests: dict[Path, bytes] = {}

    def remember(self, path: str | Path) -> None:
        """Acknowledge the bytes loaded or successfully saved by the editor."""
        canonical = Path(path).expanduser().resolve(strict=False)
        try:
            self._digests[canonical] = self._digest(canonical)
        except OSError:
            self._digests.pop(canonical, None)

    def matches(self, path: str | Path) -> bool:
        """Accept changed timestamps only when every byte still matches the baseline."""
        canonical = Path(path).expanduser().resolve(strict=False)
        baseline = self._digests.get(canonical)
        if baseline is None:
            return False
        try:
            return self._digest(canonical) == baseline
        except OSError:
            return False

    def forget(self, path: str | Path) -> None:
        """Drop a baseline when its original path is removed."""
        canonical = Path(path).expanduser().resolve(strict=False)
        self._digests.pop(canonical, None)

    @staticmethod
    def _digest(path: Path) -> bytes:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.digest()
