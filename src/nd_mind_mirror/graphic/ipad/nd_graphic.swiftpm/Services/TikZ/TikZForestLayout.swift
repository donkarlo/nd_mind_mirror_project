import Foundation

/// Assigns disjoint cross-axis intervals to complete subtrees, not independent layers.
final class TikZForestLayout {
    private let names: [String]
    private let sizes: [String: Double]
    private var children: [String: [String]] = [:]
    private var roots: [String] = []
    private var isForest = true

    init(graph: TikZGraph, names: [String], sizes: [String: Double]) {
        self.names = names
        self.sizes = sizes
        let valid = Set(names)
        var parents: [String: Set<String>] = [:]
        for edge in graph.edges where valid.contains(edge.source) && valid.contains(edge.target) {
            parents[edge.target, default: []].insert(edge.source)
            if !children[edge.source, default: []].contains(edge.target) {
                children[edge.source, default: []].append(edge.target)
            }
        }
        roots = names.filter { parents[$0] == nil }
        isForest = parents.values.allSatisfy { $0.count == 1 }
        // Keep sibling order as written in the document (rather than lexical node IDs).
    }

    func positions(preferredGap: Double, availableSpan: Double) -> [String: Double]? {
        guard isForest, !roots.isEmpty else { return nil }

        // Measure once per candidate gap. Preserve node dimensions and reduce only
        // whitespace if a compact forest would otherwise exceed the logical page.
        func measure(_ gap: Double) -> [String: Double]? {
            var spans: [String: Double] = [:]
            var visiting = Set<String>()
            func span(_ name: String) -> Double? {
                if let measured = spans[name] { return measured }
                guard visiting.insert(name).inserted else { return nil }
                defer { visiting.remove(name) }
                let descendants = children[name] ?? []
                var total = Double(max(descendants.count - 1, 0)) * gap
                for child in descendants {
                    guard let width = span(child) else { return nil }
                    total += width
                }
                let width = max(sizes[name] ?? 1, total)
                spans[name] = width
                return width
            }
            for root in roots {
                guard span(root) != nil else { return nil }
            }
            return spans.count == names.count ? spans : nil
        }

        func total(_ spans: [String: Double], gap: Double) -> Double {
            roots.reduce(0) { $0 + (spans[$1] ?? 0) }
                + Double(max(roots.count - 1, 0)) * gap
        }

        var gap = preferredGap
        guard var spans = measure(gap) else { return nil }
        let target = max(availableSpan - 0.3, 0)
        if total(spans, gap: gap) > target {
            var low = min(0.1, preferredGap)
            var high = preferredGap
            for _ in 0..<18 {
                let candidate = (low + high) / 2
                guard let measured = measure(candidate) else { return nil }
                if total(measured, gap: candidate) <= target {
                    low = candidate
                } else {
                    high = candidate
                }
            }
            gap = low
            guard let measured = measure(gap) else { return nil }
            spans = measured
        }

        var result: [String: Double] = [:]
        func place(_ name: String, start: Double) {
            let width = spans[name] ?? 1
            let descendants = children[name] ?? []
            let childTotal = descendants.reduce(0) { $0 + (spans[$1] ?? 0) }
                + Double(max(descendants.count - 1, 0)) * gap
            var cursor = start + (width - childTotal) / 2
            result[name] = start + width / 2
            for child in descendants {
                place(child, start: cursor)
                cursor += (spans[child] ?? 0) + gap
            }
        }

        var cursor = -total(spans, gap: gap) / 2
        for root in roots {
            place(root, start: cursor)
            cursor += (spans[root] ?? 0) + gap
        }
        return result
    }
}
