"""Parse and update the editable named-node subset of canonical TikZ source."""

from __future__ import annotations

import re
from pathlib import Path

from .tikz_connector_source_entry import TikZConnectorSourceEntry
from .tikz_node_source_entry import TikZNodeSourceEntry
from .tikz_label_text_layout import TikZLabelTextLayout


class TikZSourceDocument:
    """Apply source-preserving edits to named TikZ nodes."""

    _NODE = re.compile(
        r"\\node(?P<options>\[[^\]]*\])?\s*"
        r"\((?P<name>[^)]+)\)\s*at\s*"
        r"\((?P<x>-?[0-9.]+)\s*,\s*(?P<y>-?[0-9.]+)\)\s*"
        r"\{(?P<label>[^{}]*)\}\s*;"
    )

    _DRAW_COMMAND = re.compile(
        r"\\draw(?P<options>\[[^\]]*\])?\s*(?P<body>[^;]+);",
        re.DOTALL,
    )
    _COORDINATE = re.compile(r"\((-?[0-9.]+)\s*,\s*(-?[0-9.]+)\)")

    def __init__(self, path: str | Path, source: str | None = None) -> None:
        self.path = Path(path).expanduser().resolve()
        self.source = source if source is not None else self.path.read_text(encoding="utf-8")
        self._label_layout = TikZLabelTextLayout()

    def nodes(self) -> list[TikZNodeSourceEntry]:
        """Return supported nodes while leaving other TikZ commands untouched."""
        result = []
        for match in self._NODE.finditer(self.source):
            options = self._options(self._raw_options(match))
            if options.get("regular polygon sides") == "3":
                shape = "triangle"
            elif "ellipse" in options:
                shape = "ellipse"
            elif "circle" in options:
                shape = "circle"
            else:
                shape = "rectangle"
            default_width = 1.5 if shape == "circle" else 1.8 if shape == "ellipse" else 2.0
            default_height = 1.5 if shape == "circle" else 1.1 if shape == "ellipse" else 1.0
            label = self._unescape(match.group("label"))
            width = self._measurement(
                options.get("minimum width"), default_width
            )
            height = self._measurement(
                options.get("minimum height"), default_height
            )
            if label:
                fitted_width, fitted_height = self._label_layout.tikz_size(
                    label, shape
                )
                width = max(width, fitted_width)
                height = max(height, fitted_height)
            if shape == "circle":
                width = height = max(width, height)
            result.append(TikZNodeSourceEntry(
                name=match.group("name").strip(),
                label=label,
                x=float(match.group("x")),
                y=float(match.group("y")),
                width=width,
                height=height,
                shape=shape,
                fill=options.get("fill") or "white",
                stroke=options.get("draw") or "black",
                start=match.start(),
                end=match.end(),
                command=match.group(0),
            ))
        return result

    def connectors(self) -> list[TikZConnectorSourceEntry]:
        """Return named-node connectors while leaving unsupported paths untouched."""
        node_names = {node.name for node in self.nodes()}
        edge_occurrences: dict[str, int] = {}
        result = []
        for match in self._DRAW_COMMAND.finditer(self.source):
            body = match.group("body")
            names = re.findall(r"\(([^)]+)\)", body)
            if len(names) < 2 or names[0].strip() not in node_names:
                continue
            if names[-1].strip() not in node_names:
                continue
            waypoints = []
            for x_text, y_text in self._COORDINATE.findall(body):
                waypoints.append((float(x_text), float(y_text)))
            intermediate = tuple(waypoints)
            geometry = (
                "curve" if ".. controls" in body
                else "polyline" if intermediate
                else "straight"
            )
            source_name = names[0].strip()
            target_name = names[-1].strip()
            pair = f"{source_name}->{target_name}"
            occurrence = edge_occurrences.get(pair, 0)
            edge_occurrences[pair] = occurrence + 1
            label_match = re.search(
                r"node(?:\[[^\]]*\])?\s*\{([^{}]*)\}",
                body,
            )
            label_start = None
            label_end = None
            label = ""
            if label_match is not None:
                label = self._unescape(label_match.group(1))
                label_start = match.start("body") + label_match.start(1)
                label_end = match.start("body") + label_match.end(1)
            options = match.group("options") or ""
            result.append(TikZConnectorSourceEntry(
                edge_id=f"{pair}#{occurrence}",
                source_name=source_name,
                target_name=target_name,
                label=label,
                geometry=geometry,
                waypoints=intermediate,
                directed="->" in options or "Latex" in options,
                start=match.start(),
                end=match.end(),
                label_start=label_start,
                label_end=label_end,
                command=match.group(0),
            ))
        return result

    def move_node(self, name: str, x: float, y: float) -> str:
        """Move one node without changing its options or label."""
        return self._replace_node(name, lambda match: self._replace_groups(
            match, x=self._number(x), y=self._number(y)
        ))

    def resize_node(
        self,
        name: str,
        width: float,
        height: float,
        x: float | None = None,
        y: float | None = None,
    ) -> str:
        """Resize a node and update its center while retaining other options."""
        def update(match):
            options = self._options(self._raw_options(match))
            target_width = max(width, 0.2)
            target_height = max(height, 0.2)
            options["minimum width"] = f"{target_width:.3f}cm"
            options["minimum height"] = f"{target_height:.3f}cm"
            if "circle" in options or "ellipse" in options:
                options.pop("circle", None)
                options.pop("ellipse", None)
                options["circle" if abs(width - height) < 0.08 else "ellipse"] = None
            command = self._replace_options(match, options)
            if x is None or y is None:
                return command
            updated_match = self._NODE.fullmatch(command)
            return self._replace_groups(
                updated_match,
                x=self._number(x),
                y=self._number(y),
            )
        return self._replace_node(name, update)

    def update_label(self, name: str, label: str) -> str:
        """Update a node label and fit its stored bounds to the new text."""
        def update(match):
            options = self._options(self._raw_options(match))
            shape = (
                "triangle" if options.get("regular polygon sides") == "3"
                else "circle" if "circle" in options
                else "ellipse" if "ellipse" in options
                else "rectangle"
            )
            if label:
                width, height = self._label_layout.tikz_size(label, shape)
                options["minimum width"] = f"{max(width, 0.2):.3f}cm"
                options["minimum height"] = f"{max(height, 0.2):.3f}cm"
                if "\n" in label and "align" not in options:
                    options["align"] = "center"
            command = self._replace_options(match, options)
            updated_match = self._NODE.fullmatch(command)
            return self._replace_groups(
                updated_match,
                label=self._escape(label),
            )
        return self._replace_node(name, update)

    def update_connector_label(self, edge_id: str, label: str) -> str:
        """Replace or add one connector label without rewriting its route."""
        connector = next(
            (edge for edge in self.connectors() if edge.edge_id == edge_id),
            None,
        )
        if connector is None:
            return self.source
        encoded = self._escape(label)
        if connector.label_start is not None and connector.label_end is not None:
            updated = (
                self.source[:connector.label_start]
                + encoded
                + self.source[connector.label_end:]
            )
            if "\n" in label:
                updated = self._ensure_connector_label_alignment(
                    edge_id, updated
                )
            return updated
        command = self.source[connector.start:connector.end]
        if not label and connector.label_start is None:
            return self.source
        label_node = (
            " node[midway, fill=white, inner sep=1pt, align=center] "
            + f"{{{encoded}}}"
        )
        insertion = command.rfind(";")
        if insertion < 0:
            return self.source
        updated = command[:insertion].rstrip() + label_node + command[insertion:]
        result = (
            self.source[:connector.start]
            + updated
            + self.source[connector.end:]
        )
        if "\n" in label:
            result = self._ensure_connector_label_alignment(edge_id, result)
        return result

    def _ensure_connector_label_alignment(
        self,
        edge_id: str,
        source: str,
    ) -> str:
        """Center multiline text within an existing connector label node."""
        connector = next(
            (edge for edge in TikZSourceDocument(self.path, source).connectors()
             if edge.edge_id == edge_id),
            None,
        )
        if connector is None:
            return source
        command = source[connector.start:connector.end]
        pattern = re.compile(r"node(?:\[(?P<options>[^\]]*)\])?(?P<space>\s*\{)")
        match = pattern.search(command)
        if match is None or "align" in (match.group("options") or ""):
            return source
        options = match.group("options") or ""
        replacement = f"node[{options + ', ' if options else ''}align=center]{match.group('space')}"
        updated_command = command[:match.start()] + replacement + command[match.end():]
        return (
            source[:connector.start]
            + updated_command
            + source[connector.end:]
        )

    def update_colors(
        self,
        name: str,
        fill: str | None = None,
        stroke: str | None = None,
    ) -> str:
        """Change fill or outline color while preserving other node options."""
        def update(match):
            options = self._options(self._raw_options(match))
            if fill is not None:
                options["fill"] = fill
            if stroke is not None:
                options["draw"] = stroke
            return self._replace_options(match, options)
        return self._replace_node(name, update)

    def delete_connector(self, edge_id: str) -> str:
        """Remove only the selected occurrence, including its inline label."""
        for edge in self.connectors():
            if edge.edge_id == edge_id:
                return self.source[:edge.start] + self.source[edge.end:]
        return self.source

    def delete_node(self, name: str) -> str:
        """Remove one matching named node command."""
        match = self._find_node(name)
        if match is None:
            return self.source
        return self.source[:match.start()] + self.source[match.end():]

    def duplicate_node(self, name: str) -> str:
        """Duplicate a named node with a fresh name and a small offset."""
        node = next((item for item in self.nodes() if item.name == name), None)
        match = self._find_node(name)
        if node is None or match is None:
            return self.source
        command = self._replace_groups(
            match,
            name=self._next_name(),
            x=self._number(node.x + 0.35),
            y=self._number(node.y - 0.35),
        )
        return self._insert_command(command)

    def add_node(
        self,
        shape: str,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> str:
        """Insert a standard editable node before the TikZ environment closes."""
        options: dict[str, str | None] = {
            "draw": "black",
            "fill": "white",
            "minimum width": f"{max(width, 0.2):.3f}cm",
            "minimum height": f"{max(height, 0.2):.3f}cm",
        }
        if shape == "ellipse":
            options["ellipse"] = None
        elif shape == "circle":
            options["circle"] = None
        elif shape == "triangle":
            options["regular polygon"] = None
            options["regular polygon sides"] = "3"
        command = (
            f"\\node[{self._serialize_options(options)}] ({self._next_name()}) at "
            f"({self._number(x)},{self._number(y)}) {{}};"
        )
        return self._insert_command(command)

    def add_connector(
        self,
        source_name: str,
        target_name: str,
        geometry: str,
        waypoints: tuple[tuple[float, float], ...] = (),
    ) -> str:
        """Append a directed connector between two existing named nodes."""
        node_names = {node.name for node in self.nodes()}
        if source_name not in node_names or target_name not in node_names:
            return self.source
        if source_name == target_name:
            return self.source
        if geometry == "curve" and len(waypoints) >= 2:
            route = (
                f" .. controls {self._coordinate(waypoints[0])}"
                f" and {self._coordinate(waypoints[1])} .. "
            )
        elif geometry == "polyline" and waypoints:
            route = "".join(
                f" -- {self._coordinate(point)}" for point in waypoints
            ) + " -- "
        else:
            route = " -- "
        command = f"\\draw[->] ({source_name}){route}({target_name});"
        return self._insert_command(command)

    def _insert_command(self, command: str) -> str:
        close = self.source.rfind("\\end{tikzpicture}")
        if close < 0:
            return self.source
        prefix = "" if close == 0 or self.source[close - 1] == "\n" else "\n"
        return self.source[:close] + prefix + command + "\n" + self.source[close:]

    def _replace_node(self, name: str, transform) -> str:
        match = self._find_node(name)
        if match is None:
            return self.source
        return self.source[:match.start()] + transform(match) + self.source[match.end():]

    def _find_node(self, name: str):
        return next(
            (match for match in self._NODE.finditer(self.source)
             if match.group("name").strip() == name),
            None,
        )

    def _next_name(self) -> str:
        used = {node.name for node in self.nodes()}
        index = 1
        while f"node{index}" in used:
            index += 1
        return f"node{index}"

    @staticmethod
    def _raw_options(match) -> str:
        raw = match.group("options") or ""
        return raw[1:-1] if raw.startswith("[") and raw.endswith("]") else raw

    @classmethod
    def _replace_options(cls, match, options: dict[str, str | None]) -> str:
        serialized = f"[{cls._serialize_options(options)}]"
        if match.group("options") is None:
            return match.group(0).replace("\\node", f"\\node{serialized}", 1)
        return cls._replace_groups(match, options=serialized)

    @staticmethod
    def _replace_groups(match, **values) -> str:
        command = match.group(0)
        replacements = []
        for group, value in values.items():
            start, end = match.span(group)
            if start < 0:
                continue
            replacements.append((start - match.start(), end - match.start(), value))
        for start, end, value in sorted(replacements, reverse=True):
            command = command[:start] + value + command[end:]
        return command

    @staticmethod
    def _options(raw: str) -> dict[str, str | None]:
        result = {}
        for part in raw.split(","):
            key, separator, value = part.strip().partition("=")
            if key:
                result[key.strip()] = value.strip() if separator else None
        return result

    @staticmethod
    def _serialize_options(options: dict[str, str | None]) -> str:
        return ", ".join(
            key if value is None else f"{key}={value}"
            for key, value in options.items()
        )

    @staticmethod
    def _measurement(value: str | None, default: float) -> float:
        if not value:
            return default
        match = re.match(r"\s*(-?[0-9.]+)", value)
        return float(match.group(1)) if match else default

    @classmethod
    def _coordinate(cls, point: tuple[float, float]) -> str:
        return f"({cls._number(point[0])},{cls._number(point[1])})"

    @staticmethod
    def _number(value: float) -> str:
        return f"{value:.3f}".rstrip("0").rstrip(".") or "0"

    @staticmethod
    def _escape(value: str) -> str:
        lines = str(value).replace("\r", "").split("\n")
        return r"\\".join(
            line.replace("\\", r"\textbackslash{}")
            .replace("{", r"\{")
            .replace("}", r"\}")
            .replace("_", r"\_")
            .replace("%", r"\%")
            .replace("#", r"\#")
            .replace("&", r"\&")
            .replace("$", r"\$")
            for line in lines
        )

    @staticmethod
    def _unescape(value: str) -> str:
        text = str(value).replace(r"\\", "\n")
        return (
            text.replace(r"\textbackslash{}", "\\")
            .replace(r"\_", "_")
            .replace(r"\%", "%")
            .replace(r"\#", "#")
            .replace(r"\&", "&")
            .replace(r"\$", "$")
            .replace(r"\{", "{")
            .replace(r"\}", "}")
        )
