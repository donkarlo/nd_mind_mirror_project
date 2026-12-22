from dataclasses import dataclass


@dataclass(frozen=True)
class TikZConnectorSourceEntry:
    """Describe a named-node connector supported by the desktop canvas."""

    edge_id: str
    source_name: str
    target_name: str
    label: str
    geometry: str
    waypoints: tuple[tuple[float, float], ...]
    directed: bool
    start: int
    end: int
    label_start: int | None
    label_end: int | None
    command: str
