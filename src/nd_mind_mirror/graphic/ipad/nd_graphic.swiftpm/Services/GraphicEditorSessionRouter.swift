// Routes one shared Mind Mirror bridge session to the correct iPad editor.

import Foundation
import SwiftUI
import UIKit

@MainActor
final class GraphicEditorSessionRouter: ObservableObject {
    enum Workspace {
        case image
        case tikz
    }

    static let shared = GraphicEditorSessionRouter()

    @Published private(set) var workspace: Workspace = .image
    @Published private(set) var tikzPath: String?
    @Published private(set) var tikzSource = ""
    @Published private(set) var tikzPreviewImage: UIImage?
    @Published private(set) var tikzStatus = ""
    @Published private(set) var canUndoTikZ = false
    @Published private(set) var canRedoTikZ = false

    let documentNavigation = GraphicDocumentNavigationHistory()

    func navigateFromTikZ(to path: String?) {
        guard let path else { return }
        tikzSourceSyncScheduler.flush()
        sendCommand?(["type": "open_recent_graphic", "path": path])
    }

    private var sendCommand: (([String: Any]) -> Void)?
    private var nextRevision = 1
    private var latestRevision = 0
    private weak var editHistory: CanvasEditHistoryController?
    private var restoreCanvas: ((CanvasEditHistoryController.Snapshot) -> Void)?
    private let tikzSourceSyncScheduler = TikZSourceSyncScheduler(
        updateRateHz: 20.0
    )

    private init() {}

    func attachSender(_ sender: @escaping ([String: Any]) -> Void) {
        sendCommand = sender
    }

    func attachHistory(
        _ history: CanvasEditHistoryController,
        restoreCanvas: @escaping (CanvasEditHistoryController.Snapshot) -> Void
    ) {
        editHistory = history
        self.restoreCanvas = restoreCanvas
        synchronizeHistoryAvailability()
    }

    func synchronizeHistoryAvailability() {
        canUndoTikZ = editHistory?.canUndo ?? false
        canRedoTikZ = editHistory?.canRedo ?? false
    }

    func activateImageWorkspace() {
        workspace = .image
        synchronizeHistoryAvailability()
    }

    func openTikZ(
        path: String,
        source: String,
        previewPNGBase64: String?,
        message: String? = nil
    ) {
        documentNavigation.recordOpened(path: path)
        tikzSourceSyncScheduler.cancel()
        latestRevision = 0
        tikzPath = path
        tikzSource = source
        editHistory?.setCurrentTikZ(path: path, source: source)
        applyPreview(previewPNGBase64)
        tikzStatus = message ?? "Live — \(path)"
        workspace = .tikz
        synchronizeHistoryAvailability()
    }

    func updateTikZSource(_ source: String, historyGroup: String? = nil) {
        guard let path = tikzPath, !path.isEmpty, source != tikzSource else { return }
        guard editHistory?.recordTikZ(
            path: path,
            source: source,
            historyGroup: historyGroup
        ) != false else {
            return
        }
        synchronizeHistoryAvailability()
        applyLocalTikZSource(source)
    }

    func undoTikZ() {
        guard let state = editHistory?.undo() else { return }
        applyHistoryState(state)
    }

    func redoTikZ() {
        guard let state = editHistory?.redo() else { return }
        applyHistoryState(state)
    }

    func applyHistoryState(_ state: CanvasEditHistoryController.EditState) {
        let tikzChanged = state.tikzPath != tikzPath
            || state.tikzSource != tikzSource
        if let path = state.tikzPath, let source = state.tikzSource {
            tikzPath = path
            tikzSource = source
            if tikzChanged {
                applyLocalTikZSource(source)
            }
        } else {
            tikzPath = nil
            tikzSource = ""
        }

        if let snapshot = state.canvas {
            restoreCanvas?(snapshot)
        }
        workspace = state.workspace == .canvas ? .image : .tikz
        synchronizeHistoryAvailability()
    }

    private func applyLocalTikZSource(_ source: String) {
        // Update the vector canvas synchronously; throttle only Ubuntu uploads.
        tikzSource = source
        tikzStatus = "Saving TikZ…"
        tikzSourceSyncScheduler.submit { [weak self] in
            self?.sendLatestTikZSource()
        }
    }

    func requestTikZRender() {
        guard let path = tikzPath, !path.isEmpty else {
            return
        }
        tikzSourceSyncScheduler.flush()
        sendCommand?([
            "type": "render_tikz",
            "path": path,
        ])
        tikzStatus = "Rendering TikZ…"
    }

    func applyExternalTikZSource(path: String?, source: String?) {
        guard let path, path == tikzPath, let source else { return }
        tikzSourceSyncScheduler.cancel()
        latestRevision = 0
        tikzSource = source
        editHistory?.setCurrentTikZ(path: path, source: source)
        tikzStatus = "Desktop update — \(path)"
    }

    func applyTikZResponse(
        path: String?,
        source: String?,
        previewPNGBase64: String?,
        clientRevision: Int?,
        message: String?
    ) {
        if let path, path != tikzPath { return }

        let revision = clientRevision ?? 0
        let responseIsCurrent = revision == 0 || revision >= latestRevision
        guard responseIsCurrent else {
            return
        }

        // A save ACK can arrive while a newer local edit is waiting for the
        // 20 Hz uploader. Never let that echoed older source overwrite the
        // newer vector state that is already visible on the iPad.
        if let source,
           (revision == 0 || source == tikzSource) {
            tikzSource = source
        }

        applyPreview(previewPNGBase64)

        if revision > 0 && tikzSourceSyncScheduler.hasPendingUpdate {
            tikzStatus = "Saving TikZ…"
        } else {
            tikzStatus = message ?? "TikZ saved"
        }
    }

    func showTikZError(_ message: String) {
        tikzStatus = message
    }

    func closeTikZ() {
        tikzSourceSyncScheduler.flush()
        workspace = .image
        tikzPath = nil
        tikzSource = ""
        tikzPreviewImage = nil
        tikzStatus = ""
        latestRevision = 0
        synchronizeHistoryAvailability()
    }

    private func sendLatestTikZSource() {
        guard let path = tikzPath, !path.isEmpty else {
            return
        }

        let revision = nextRevision
        nextRevision += 1
        latestRevision = revision
        sendCommand?([
            "type": "update_tikz",
            "path": path,
            "source": tikzSource,
            "client_revision": revision,
        ])
    }

    private func applyPreview(_ base64: String?) {
        guard let base64,
              let data = Data(base64Encoded: base64),
              let image = UIImage(data: data) else {
            return
        }
        tikzPreviewImage = image
    }
}
