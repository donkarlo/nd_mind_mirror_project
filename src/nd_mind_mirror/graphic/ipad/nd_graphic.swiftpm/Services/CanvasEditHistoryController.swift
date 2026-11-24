import PencilKit
import SwiftUI
import UIKit

/// Keeps raster and TikZ edits in one ordered Undo/Redo timeline.
@MainActor
final class CanvasEditHistoryController: ObservableObject {
    struct Snapshot {
        let drawing: PKDrawing
        let backgroundImage: UIImage?
    }

    struct EditState {
        enum Workspace: Equatable {
            case canvas
            case tikz
        }

        let canvas: Snapshot?
        let tikzPath: String?
        let tikzSource: String?
        let workspace: Workspace
    }

    struct Checkpoint {
        fileprivate let undoStack: [EditState]
        fileprivate let redoStack: [EditState]
        fileprivate let currentState: EditState?
        fileprivate let gestureStartState: EditState?
    }

    @Published private(set) var canUndo = false
    @Published private(set) var canRedo = false

    private let maximumDepth: Int
    private var undoStack: [EditState] = []
    private var redoStack: [EditState] = []
    private var currentState: EditState?
    private var gestureStartState: EditState?
    private var previousTikZHistoryGroup: String?
    private var lastGroupedTikZEditAt = -Double.greatestFiniteMagnitude

    init(maximumDepth: Int = 200) {
        self.maximumDepth = max(1, maximumDepth)
    }

    func reset(drawing: PKDrawing, backgroundImage: UIImage?) {
        undoStack.removeAll(keepingCapacity: false)
        redoStack.removeAll(keepingCapacity: false)
        currentState = EditState(
            canvas: Snapshot(drawing: drawing, backgroundImage: backgroundImage),
            tikzPath: nil,
            tikzSource: nil,
            workspace: .canvas
        )
        gestureStartState = nil
        resetTikZGrouping()
        refreshAvailability()
    }

    /// Updates the raster state without adding an Undo step.
    func setCurrentCanvas(drawing: PKDrawing, backgroundImage: UIImage?) {
        let state = currentState
        currentState = EditState(
            canvas: Snapshot(drawing: drawing, backgroundImage: backgroundImage),
            tikzPath: state?.tikzPath,
            tikzSource: state?.tikzSource,
            workspace: .canvas
        )
        gestureStartState = nil
        resetTikZGrouping()
    }

    /// Opens a TikZ baseline while preserving the shared Undo/Redo timeline.
    func setCurrentTikZ(path: String, source: String) {
        let state = currentState
        currentState = EditState(
            canvas: state?.canvas,
            tikzPath: path,
            tikzSource: source,
            workspace: .tikz
        )
        gestureStartState = nil
        resetTikZGrouping()
    }

    func beginGesture() {
        guard gestureStartState == nil else { return }
        gestureStartState = stateForWorkspace(.canvas)
    }

    func makeCheckpoint() -> Checkpoint {
        Checkpoint(
            undoStack: undoStack,
            redoStack: redoStack,
            currentState: currentState,
            gestureStartState: gestureStartState
        )
    }

    @discardableResult
    func restoreCheckpoint(_ checkpoint: Checkpoint) -> Snapshot? {
        undoStack = checkpoint.undoStack
        redoStack = checkpoint.redoStack
        currentState = checkpoint.currentState
        gestureStartState = checkpoint.gestureStartState
        refreshAvailability()
        return currentCanvasSnapshot
    }

    @discardableResult
    func commitGesture(drawing: PKDrawing, backgroundImage: UIImage?) -> Bool {
        let previous = gestureStartState ?? stateForWorkspace(.canvas)
        gestureStartState = nil
        resetTikZGrouping()
        return commit(
            previous: previous,
            next: state(
                basedOn: previous,
                canvas: Snapshot(drawing: drawing, backgroundImage: backgroundImage),
                workspace: .canvas
            )
        )
    }

    @discardableResult
    func record(drawing: PKDrawing, backgroundImage: UIImage?) -> Bool {
        gestureStartState = nil
        resetTikZGrouping()
        let previous = stateForWorkspace(.canvas)
        return commit(
            previous: previous,
            next: state(
                basedOn: previous,
                canvas: Snapshot(drawing: drawing, backgroundImage: backgroundImage),
                workspace: .canvas
            )
        )
    }

    @discardableResult
    func recordTikZ(
        path: String,
        source: String,
        historyGroup: String? = nil
    ) -> Bool {
        let previous = stateForWorkspace(.tikz)
        guard previous.tikzPath != path || previous.tikzSource != source else {
            return false
        }

        let now = ProcessInfo.processInfo.systemUptime
        let isContinuation = historyGroup != nil
            && historyGroup == previousTikZHistoryGroup
            && now - lastGroupedTikZEditAt < 0.55

        gestureStartState = nil
        previousTikZHistoryGroup = historyGroup
        lastGroupedTikZEditAt = now

        let next = state(
            basedOn: previous,
            tikzPath: path,
            tikzSource: source,
            workspace: .tikz
        )
        if isContinuation {
            redoStack.removeAll(keepingCapacity: false)
            currentState = next
            refreshAvailability()
            return true
        }

        return commit(previous: previous, next: next)
    }

    func cancelGesture() -> Snapshot? {
        gestureStartState = nil
        return currentCanvasSnapshot
    }

    func undo() -> EditState? {
        gestureStartState = nil
        resetTikZGrouping()
        guard let currentState, let previous = undoStack.popLast() else {
            refreshAvailability()
            return nil
        }
        redoStack.append(currentState)
        trim(&redoStack)
        self.currentState = previous
        refreshAvailability()
        return previous
    }

    func redo() -> EditState? {
        gestureStartState = nil
        resetTikZGrouping()
        guard let currentState, let next = redoStack.popLast() else {
            refreshAvailability()
            return nil
        }
        undoStack.append(currentState)
        trim(&undoStack)
        self.currentState = next
        refreshAvailability()
        return next
    }

    private var currentCanvasSnapshot: Snapshot? {
        currentState?.canvas
    }

    private func stateForWorkspace(_ workspace: EditState.Workspace) -> EditState {
        let state = currentState
        return EditState(
            canvas: state?.canvas,
            tikzPath: state?.tikzPath,
            tikzSource: state?.tikzSource,
            workspace: workspace
        )
    }

    private func state(
        basedOn previous: EditState,
        canvas: Snapshot? = nil,
        tikzPath: String? = nil,
        tikzSource: String? = nil,
        workspace: EditState.Workspace
    ) -> EditState {
        EditState(
            canvas: canvas ?? previous.canvas,
            tikzPath: tikzPath ?? previous.tikzPath,
            tikzSource: tikzSource ?? previous.tikzSource,
            workspace: workspace
        )
    }

    private func commit(previous: EditState, next: EditState) -> Bool {
        if statesAreEquivalent(previous, next) {
            currentState = next
            refreshAvailability()
            return false
        }

        undoStack.append(previous)
        trim(&undoStack)
        redoStack.removeAll(keepingCapacity: false)
        currentState = next
        refreshAvailability()
        return true
    }

    private func statesAreEquivalent(_ lhs: EditState, _ rhs: EditState) -> Bool {
        guard lhs.workspace == rhs.workspace,
              lhs.tikzPath == rhs.tikzPath,
              lhs.tikzSource == rhs.tikzSource else {
            return false
        }
        switch (lhs.canvas, rhs.canvas) {
        case (nil, nil):
            return true
        case let (left?, right?):
            return snapshotsAreEquivalent(left, right)
        default:
            return false
        }
    }

    private func snapshotsAreEquivalent(_ lhs: Snapshot, _ rhs: Snapshot) -> Bool {
        guard lhs.drawing.dataRepresentation() == rhs.drawing.dataRepresentation() else {
            return false
        }
        return imagesAreEquivalent(lhs.backgroundImage, rhs.backgroundImage)
    }

    private func imagesAreEquivalent(_ lhs: UIImage?, _ rhs: UIImage?) -> Bool {
        if lhs === rhs { return true }
        switch (lhs, rhs) {
        case (nil, nil):
            return true
        case let (left?, right?):
            return left.pngData() == right.pngData()
        default:
            return false
        }
    }

    private func resetTikZGrouping() {
        previousTikZHistoryGroup = nil
        lastGroupedTikZEditAt = -Double.greatestFiniteMagnitude
    }

    private func trim(_ stack: inout [EditState]) {
        let overflow = stack.count - maximumDepth
        if overflow > 0 {
            stack.removeFirst(overflow)
        }
    }

    private func refreshAvailability() {
        canUndo = !undoStack.isEmpty
        canRedo = !redoStack.isEmpty
    }
}
