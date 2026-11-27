import logging
import sys


class FilteredTerminalStream:
    """Forward terminal output except the repetitive search-context diagnostic lines."""

    def __init__(self, stream) -> None:
        """Wrap one existing stdout/stderr stream without changing its terminal identity."""
        self._stream = stream
        self._pending = ""

    @staticmethod
    def _is_noise(line: str) -> bool:
        """Recognize only the diagnostic pattern observed during Persian Visual editing."""
        normalized = str(line).strip().casefold()
        return normalized.startswith("search string ") and " not found in context " in normalized

    def write(self, text) -> int:
        """Buffer partial writes so a diagnostic is removed only after a full line is available."""
        value = str(text)
        self._pending += value
        while "\n" in self._pending:
            line, self._pending = self._pending.split("\n", 1)
            if not self._is_noise(line):
                self._stream.write(line + "\n")
        return len(value)

    def flush(self) -> None:
        """Flush pending non-noise text and then flush the wrapped stream."""
        if self._pending and not self._is_noise(self._pending):
            self._stream.write(self._pending)
        self._pending = ""
        self._stream.flush()

    def isatty(self) -> bool:
        """Preserve the wrapped stream's TTY status."""
        return bool(getattr(self._stream, "isatty", lambda: False)())

    def fileno(self) -> int:
        """Expose the wrapped stream's file descriptor for libraries that request it."""
        return int(self._stream.fileno())

    @property
    def encoding(self):
        """Expose the wrapped stream's encoding."""
        return getattr(self._stream, "encoding", "utf-8")

    @property
    def errors(self):
        """Expose the wrapped stream's error policy."""
        return getattr(self._stream, "errors", "strict")

    def __getattr__(self, name):
        """Delegate uncommon stream attributes to the original stream."""
        return getattr(self._stream, name)

    @classmethod
    def install(cls) -> None:
        """Suppress only repetitive search-context diagnostics while preserving real errors."""
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        if not isinstance(old_stdout, cls):
            sys.stdout = cls(old_stdout)
        if not isinstance(old_stderr, cls):
            sys.stderr = cls(old_stderr)

        root = logging.getLogger()
        for handler in list(root.handlers):
            if not isinstance(handler, logging.StreamHandler):
                continue
            stream = getattr(handler, "stream", None)
            try:
                if stream is old_stdout:
                    handler.setStream(sys.stdout)
                elif stream is old_stderr:
                    handler.setStream(sys.stderr)
            except (AttributeError, ValueError):
                continue
