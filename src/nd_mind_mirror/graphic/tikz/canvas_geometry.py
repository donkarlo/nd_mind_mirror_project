"""Canvas geometry shared by iPad-backed TikZ preview renderers."""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TikZCanvasGeometry:
    """Resolve logical and pixel canvas geometry from canonical source metadata."""

    pixel_width: int
    pixel_height: int
    logical_width: float = 16.0
    logical_height: float = 11.0

    DEFAULT_WIDTH = 760
    DEFAULT_HEIGHT = 980
    MAX_DIMENSION = 1400
    _MARKER = re.compile(
        r"^%\s*nd_mind_mirror_canvas\s*:\s*(\d+)\s*x\s*(\d+)\s*$",
        re.MULTILINE | re.IGNORECASE,
    )

    @classmethod
    def from_source(cls, source: str) -> "TikZCanvasGeometry":
        """Return marked canvas geometry, or the iPad default when metadata is absent."""
        marked = cls.from_marker(source)
        if marked is not None:
            return marked
        return cls(pixel_width=cls.DEFAULT_WIDTH, pixel_height=cls.DEFAULT_HEIGHT)

    @classmethod
    def update_source_size(cls, source: str, width: int, height: int) -> str:
        """Store an expanded canvas size in canonical source metadata."""
        marker = f"% nd_mind_mirror_canvas: {max(width, 64)}x{max(height, 64)}"
        if cls._MARKER.search(source):
            return cls._MARKER.sub(marker, source, count=1)
        return marker + "\n" + source

    @classmethod
    def from_marker(cls, source: str) -> "TikZCanvasGeometry | None":
        """Return explicit source-backed geometry without guessing for generic TikZ."""
        match = cls._MARKER.search(source)
        if match is None:
            return None
        source_width = max(int(match.group(1)), 64)
        source_height = max(int(match.group(2)), 64)
        logical_width = 16.0 * source_width / cls.DEFAULT_WIDTH
        logical_height = 11.0 * source_height / cls.DEFAULT_HEIGHT
        return cls(
            pixel_width=source_width,
            pixel_height=source_height,
            logical_width=logical_width,
            logical_height=logical_height,
        )
