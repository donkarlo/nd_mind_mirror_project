"""Measure source-backed TikZ labels in desktop canvas and diagram units."""

from __future__ import annotations

from PySide6.QtCore import QSizeF
from PySide6.QtGui import QFont, QFontMetricsF


class TikZLabelTextLayout:
    """Calculate padded label bounds using the desktop canvas coordinate map."""

    _SCENE_WIDTH = 760.0
    _SCENE_HEIGHT = 980.0
    _LOGICAL_WIDTH = 16.0
    _LOGICAL_HEIGHT = 11.0
    _HORIZONTAL_PADDING = 24.0
    _VERTICAL_PADDING = 18.0

    def __init__(self) -> None:
        self._metrics = QFontMetricsF(QFont("Sans Serif", 10))

    def scene_size(self, text: str, shape: str = "rectangle") -> QSizeF:
        """Return the padded pixel size required for every explicit text line."""
        lines = str(text).splitlines() or [""]
        width = max(self._metrics.horizontalAdvance(line) for line in lines)
        height = self._metrics.lineSpacing() * len(lines)
        width += self._HORIZONTAL_PADDING
        height += self._VERTICAL_PADDING
        if shape == "triangle":
            width *= 1.25
            height *= 1.2
        if shape == "circle":
            diameter = max(width, height)
            return QSizeF(diameter, diameter)
        return QSizeF(width, height)

    def tikz_size(self, text: str, shape: str = "rectangle") -> tuple[float, float]:
        """Convert measured pixel bounds to the editor's TikZ coordinate units."""
        size = self.scene_size(text, shape)
        return (
            size.width() * self._LOGICAL_WIDTH / self._SCENE_WIDTH,
            size.height() * self._LOGICAL_HEIGHT / self._SCENE_HEIGHT,
        )
