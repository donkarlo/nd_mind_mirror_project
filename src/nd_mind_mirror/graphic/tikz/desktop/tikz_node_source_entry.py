"""Parsed geometry for one source-backed TikZ node."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TikZNodeSourceEntry:
    """Describe a named node and the exact source span that owns it."""

    name: str
    label: str
    x: float
    y: float
    width: float
    height: float
    shape: str
    fill: str
    stroke: str
    start: int
    end: int
    command: str
