"""Calculate compact, node-size-aware layouts for desktop TikZ graphs."""

from __future__ import annotations

import math


class TikZDesktopAutoLayoutService:
    """Place named TikZ nodes in six directional graph layouts."""

    _HORIZONTAL_GAP = 0.75
    _VERTICAL_GAP = 0.65
    _CANVAS_CENTER = (8.0, 5.5)

    def positions(
        self,
        nodes,
        connectors,
        direction: str,
        canvas_width: float = 16.0,
        canvas_height: float = 11.0,
    ) -> dict[str, tuple[float, float]]:
        """Return new TikZ centers while preserving node dimensions."""
        if not nodes:
            return {}
        by_name = {node.name: node for node in nodes}
        names = sorted(by_name)
        groups = self._layer_groups(names, connectors)
        if groups is None:
            return self._circular_positions(nodes, canvas_width, canvas_height)

        horizontal = direction in {
            "left_to_right", "right_to_left", "right_tree", "left_tree"
        }
        forward = direction in {
            "left_to_right", "right_tree", "bottom_to_top"
        }
        levels = sorted(groups)
        primary_sizes = [
            max(
                (
                    max(
                        by_name[name].width if horizontal else by_name[name].height,
                        0.2,
                    )
                    for name in groups[level]
                ),
                default=1.0,
            )
            for level in levels
        ]
        primary_gap = self._HORIZONTAL_GAP if horizontal else self._VERTICAL_GAP
        total_primary = sum(primary_sizes) + max(len(levels) - 1, 0) * primary_gap
        main_center = canvas_width / 2 if horizontal else canvas_height / 2
        cross_center = canvas_height / 2 if horizontal else canvas_width / 2
        cross_gap = self._VERTICAL_GAP if horizontal else self._HORIZONTAL_GAP
        cross_sizes = {
            name: max(
                by_name[name].height if horizontal else by_name[name].width,
                0.2,
            )
            for name in names
        }
        cross_positions = self._forest_positions(
            names,
            connectors,
            cross_sizes,
            cross_gap,
            canvas_height if horizontal else canvas_width,
        )
        ordered_groups = self._parent_ordered_groups(groups, connectors)
        primary_cursor = -total_primary / 2
        result: dict[str, tuple[float, float]] = {}

        for index, level in enumerate(levels):
            primary_size = primary_sizes[index]
            sign = 1.0 if forward else -1.0
            primary = main_center + sign * (primary_cursor + primary_size / 2)
            members = ordered_groups[level]
            member_sizes = [
                max(
                    by_name[name].height if horizontal else by_name[name].width,
                    0.2,
                )
                for name in members
            ]
            cross_total = sum(member_sizes) + max(len(members) - 1, 0) * cross_gap
            cross_cursor = -cross_total / 2

            for member_index, name in enumerate(members):
                fallback = cross_cursor + member_sizes[member_index] / 2
                cross = cross_center + cross_positions.get(name, fallback)
                if horizontal:
                    result[name] = (primary, canvas_height - cross)
                else:
                    result[name] = (cross, primary)
                cross_cursor += member_sizes[member_index] + cross_gap
            primary_cursor += primary_size + primary_gap

        return result

    @staticmethod
    def _layer_groups(names, connectors):
        """Assign directed graph layers or signal that the graph has a cycle."""
        indegree = {name: 0 for name in names}
        adjacency = {name: [] for name in names}
        for connector in connectors:
            source, target = connector.source_name, connector.target_name
            if source not in indegree or target not in indegree:
                continue
            indegree[target] += 1
            adjacency[source].append(target)

        queue = [name for name in names if indegree[name] == 0]
        layers = {name: 0 for name in queue}
        visited = 0
        while queue:
            name = queue.pop(0)
            visited += 1
            for target in sorted(adjacency[name]):
                layers[target] = max(layers.get(target, 0), layers[name] + 1)
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if visited != len(names):
            return None

        groups: dict[int, list[str]] = {}
        for name in names:
            groups.setdefault(layers.get(name, 0), []).append(name)
        return groups

    @staticmethod
    def _parent_ordered_groups(groups, connectors):
        """Order nodes in each layer by the ranks of their incoming parents."""
        parents: dict[str, set[str]] = {}
        for connector in connectors:
            parents.setdefault(connector.target_name, set()).add(connector.source_name)
        result = {}
        ranks = {}
        for level in sorted(groups):
            members = groups[level]
            def score(name):
                incoming = [ranks[parent] for parent in sorted(parents.get(name, ()))
                            if parent in ranks]
                return sum(incoming) / len(incoming) if incoming else 0.0
            ordered = sorted(members, key=lambda name: (score(name), name))
            result[level] = ordered
            count = max(len(ordered), 1)
            for index, name in enumerate(ordered):
                ranks[name] = (index + 0.5) / count
        return result

    @staticmethod
    def _forest_positions(names, connectors, sizes, preferred_gap, available_span):
        """Center complete subtrees while keeping sibling ranges disjoint."""
        children = {name: [] for name in names}
        parents: dict[str, set[str]] = {}
        valid = set(names)
        for connector in connectors:
            source, target = connector.source_name, connector.target_name
            if source not in valid or target not in valid:
                continue
            parents.setdefault(target, set()).add(source)
            if target not in children[source]:
                children[source].append(target)
        roots = [name for name in names if name not in parents]
        if not roots or any(len(value) != 1 for value in parents.values()):
            return {}

        def measure(gap):
            spans = {}
            visiting = set()
            def span(name):
                if name in spans:
                    return spans[name]
                if name in visiting:
                    return None
                visiting.add(name)
                descendants = children[name]
                total = max(len(descendants) - 1, 0) * gap
                for child in descendants:
                    child_span = span(child)
                    if child_span is None:
                        return None
                    total += child_span
                visiting.remove(name)
                spans[name] = max(sizes.get(name, 1.0), total)
                return spans[name]
            for root in roots:
                if span(root) is None:
                    return None
            return spans if len(spans) == len(names) else None

        def total_span(spans, gap):
            return sum(spans[root] for root in roots) + max(len(roots) - 1, 0) * gap

        gap = preferred_gap
        spans = measure(gap)
        if spans is None:
            return {}
        target = max(available_span - 0.3, 0.0)
        if total_span(spans, gap) > target:
            low, high = min(0.1, preferred_gap), preferred_gap
            for _ in range(18):
                candidate = (low + high) / 2
                measured = measure(candidate)
                if measured is None:
                    return {}
                if total_span(measured, candidate) <= target:
                    low = candidate
                else:
                    high = candidate
            gap = low
            spans = measure(gap)
            if spans is None:
                return {}

        result = {}
        def place(name, start):
            width = spans.get(name, 1.0)
            descendants = children[name]
            child_total = sum(spans.get(child, 1.0) for child in descendants)
            child_total += max(len(descendants) - 1, 0) * gap
            cursor = start + (width - child_total) / 2
            result[name] = start + width / 2
            for child in descendants:
                place(child, cursor)
                cursor += spans.get(child, 1.0) + gap

        cursor = -total_span(spans, gap) / 2
        for root in roots:
            place(root, cursor)
            cursor += spans[root] + gap
        return result

    def _circular_positions(self, nodes, canvas_width: float, canvas_height: float):
        """Arrange nodes around a compact circle when graph layers cycle."""
        ordered = sorted(nodes, key=lambda node: node.name)
        center = (canvas_width / 2, canvas_height / 2)
        if len(ordered) == 1:
            return {ordered[0].name: center}
        largest = max(max(node.width, node.height) for node in ordered)
        circumference = len(ordered) * (largest + self._HORIZONTAL_GAP)
        radius = circumference / (2 * math.pi)
        result = {}
        for index, node in enumerate(ordered):
            angle = index * 2 * math.pi / len(ordered) - math.pi / 2
            result[node.name] = (
                center[0] + radius * math.cos(angle),
                center[1] + radius * math.sin(angle),
            )
        return result
