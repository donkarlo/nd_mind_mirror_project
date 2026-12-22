"""Watch for canonical TikZ open requests from the shared bridge."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal


class TikZDesktopOpenEventController(QObject):
    """Emit bridge TikZ open requests for the desktop editor."""

    requested = Signal(str)
    _POLL_INTERVAL_MS = 70

    def __init__(self, workspace_root: str | Path, parent=None) -> None:
        super().__init__(parent)
        self._event_path = (
            Path(workspace_root).expanduser().resolve()
            / ".nd_mind_mirror"
            / "tikz_desktop_open_event.json"
        )
        self._signature = self._file_signature()
        self._timer = QTimer(self)
        self._timer.setInterval(self._POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()

    def _poll(self) -> None:
        """Read each newly written atomic event once."""
        signature = self._file_signature()
        if signature is None or signature == self._signature:
            return
        self._signature = signature
        try:
            payload = json.loads(self._event_path.read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            return
        path = str(payload.get("path", "")).strip()
        if path:
            self.requested.emit(path)

    def _file_signature(self) -> tuple[int, int] | None:
        """Return the event file revision without reading its contents."""
        try:
            stat = self._event_path.stat()
        except OSError:
            return None
        return int(stat.st_mtime_ns), int(stat.st_size)
