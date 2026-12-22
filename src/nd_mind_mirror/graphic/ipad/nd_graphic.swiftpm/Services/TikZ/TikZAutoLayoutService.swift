// Compact graph layouts based on actual node dimensions and canvas bounds.

import CoreGraphics
import Foundation

final class TikZAutoLayoutService {
    private let horizontalGap: Double = 0.75
    private let verticalGap: Double = 0.65

    func positions(
        for graph: TikZGraph,
        direction: TikZAutoLayoutDirection = .topToBottom,
        canvasSize: CGSize = TikZCanvasMetadata.defaultSize
    ) -> [String: CGPoint] {
        guard !graph.nodes.isEmpty else { return [:] }
        let canvasWidth = 16.0 * Double(canvasSize.width / TikZCanvasMetadata.defaultSize.width)
        let canvasHeight = 11.0 * Double(canvasSize.height / TikZCanvasMetadata.defaultSize.height)
        let names = graph.nodes.map(\.name).sorted()
        let groups = layerGroups(graph: graph, names: names)
        guard let groups else {
            return circularPositions(
                for: graph.nodes,
                canvasWidth: canvasWidth,
                canvasHeight: canvasHeight
            )
        }

        let horizontalDirections: Set<TikZAutoLayoutDirection> = [
            .leftToRight, .rightToLeft, .rightTree, .leftTree
        ]
        let horizontal = horizontalDirections.contains(direction)
        let forward = direction == .leftToRight
            || direction == .rightTree
            || direction == .bottomToTop
        let byName = Dictionary(uniqueKeysWithValues: graph.nodes.map { ($0.name, $0) })
        let levels = groups.keys.sorted()
        let primarySizes: [Double] = levels.map { level in
            (groups[level] ?? []).compactMap { byName[$0] }
                .map { horizontal ? max($0.width, 0.2) : max($0.height, 0.2) }
                .max() ?? 1
        }
        let primaryGap = horizontal ? horizontalGap : verticalGap
        let totalPrimary = primarySizes.reduce(0, +)
            + Double(max(levels.count - 1, 0)) * primaryGap
        let mainCenter = horizontal ? canvasWidth / 2 : canvasHeight / 2
        let crossCenter = horizontal ? canvasHeight / 2 : canvasWidth / 2
        let crossGap = horizontal ? verticalGap : horizontalGap
        let crossSizes = byName.mapValues { node in
            horizontal ? max(node.height, 0.2) : max(node.width, 0.2)
        }
        let forest = TikZForestLayout(graph: graph, names: names, sizes: crossSizes)
        let crossPositions = forest.positions(
            preferredGap: crossGap,
            availableSpan: horizontal ? canvasHeight : canvasWidth
        )
        let orderedGroups = parentOrderedGroups(graph: graph, groups: groups)
        var primaryCursor = -totalPrimary / 2
        var result: [String: CGPoint] = [:]

        for (index, level) in levels.enumerated() {
            let primarySize = primarySizes[index]
            let primary = mainCenter
                + (forward ? 1.0 : -1.0)
                * (primaryCursor + primarySize / 2)

            let members = orderedGroups[level] ?? []
            let crossSizes: [Double] = members.map { name in
                guard let node = byName[name] else { return 1 }
                return horizontal ? max(node.height, 0.2) : max(node.width, 0.2)
            }
            let crossTotal = crossSizes.reduce(0, +)
                + Double(max(members.count - 1, 0)) * crossGap
            var crossCursor = -crossTotal / 2

            for (memberIndex, name) in members.enumerated() {
                let cross = crossCenter + (crossPositions?[name]
                    ?? (crossCursor + crossSizes[memberIndex] / 2))
                // Vertical layers are ordered in view coordinates, hence inverted
                // on TikZ's upward-positive Y axis.
                result[name] = horizontal
                    ? CGPoint(x: primary, y: canvasHeight - cross)
                    : CGPoint(x: cross, y: primary)
                crossCursor += crossSizes[memberIndex] + crossGap
            }
            primaryCursor += primarySize + primaryGap
        }
        return result
    }

    /// For non-tree DAGs, group each layer by the position of its predecessors.
    /// A shared child cannot belong to several disjoint subtrees at once.
    private func parentOrderedGroups(
        graph: TikZGraph,
        groups: [Int: [String]]
    ) -> [Int: [String]] {
        var parents: [String: Set<String>] = [:]
        for edge in graph.edges {
            parents[edge.target, default: []].insert(edge.source)
        }
        var result: [Int: [String]] = [:]
        var ranks: [String: Double] = [:]
        for level in groups.keys.sorted() {
            let members = groups[level] ?? []
            let scores = Dictionary(uniqueKeysWithValues: members.map { name in
                let incoming = (parents[name] ?? []).sorted().compactMap { ranks[$0] }
                let score = incoming.isEmpty ? 0 : incoming.reduce(0, +) / Double(incoming.count)
                return (name, score)
            })
            let ordered = members.sorted {
                let left = scores[$0] ?? 0
                let right = scores[$1] ?? 0
                return left == right ? $0 < $1 : left < right
            }
            result[level] = ordered
            for (index, name) in ordered.enumerated() {
                ranks[name] = (Double(index) + 0.5) / Double(max(ordered.count, 1))
            }
        }
        return result
    }

    private func layerGroups(
        graph: TikZGraph,
        names: [String]
    ) -> [Int: [String]]? {
        var indegree = Dictionary(uniqueKeysWithValues: names.map { ($0, 0) })
        var adjacency: [String: [String]] = [:]
        for edge in graph.edges
        where indegree[edge.source] != nil && indegree[edge.target] != nil {
            indegree[edge.target, default: 0] += 1
            adjacency[edge.source, default: []].append(edge.target)
        }

        var queue = names.filter { indegree[$0] == 0 }
        var layers = Dictionary(uniqueKeysWithValues: queue.map { ($0, 0) })
        var visited = 0
        while !queue.isEmpty {
            let name = queue.removeFirst()
            visited += 1
            for target in (adjacency[name] ?? []).sorted() {
                layers[target] = max(layers[target] ?? 0, (layers[name] ?? 0) + 1)
                indegree[target, default: 0] -= 1
                if indegree[target] == 0 { queue.append(target) }
            }
        }

        guard visited == names.count else { return nil }
        var groups: [Int: [String]] = [:]
        for name in names {
            groups[layers[name] ?? 0, default: []].append(name)
        }
        return groups
    }

    private func circularPositions(
        for nodes: [TikZNode],
        canvasWidth: Double,
        canvasHeight: Double
    ) -> [String: CGPoint] {
        let ordered = nodes.sorted { $0.name < $1.name }
        let center = CGPoint(x: canvasWidth / 2, y: canvasHeight / 2)
        guard ordered.count > 1 else {
            return [ordered[0].name: center]
        }
        let largest = ordered.map { max($0.width, $0.height) }.max() ?? 1
        let circumference = Double(ordered.count) * (largest + horizontalGap)
        let radius = circumference / (2 * Double.pi)
        var result: [String: CGPoint] = [:]
        for (index, node) in ordered.enumerated() {
            let angle = Double(index) * 2 * Double.pi / Double(ordered.count)
                - Double.pi / 2
            result[node.name] = CGPoint(
                x: center.x + radius * cos(angle),
                y: center.y + radius * sin(angle)
            )
        }
        return result
    }
}
