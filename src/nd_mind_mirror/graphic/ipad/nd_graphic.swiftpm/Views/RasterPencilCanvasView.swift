import PencilKit
import UIKit

/// A non-scrolling PencilKit surface whose drawing area matches the logical raster page.
/// The enclosing scroll view exclusively owns pan and zoom.
@MainActor
final class RasterPencilCanvasView: PKCanvasView {
    override func layoutSubviews() {
        synchronizeDrawingArea()
        super.layoutSubviews()
        synchronizeDrawingArea()
    }

    func synchronizeDrawingArea() {
        let size = bounds.size
        guard size.width > 0, size.height > 0 else { return }
        if contentInset != .zero { contentInset = .zero }
        if contentSize != size { contentSize = size }
        if contentOffset != .zero { contentOffset = .zero }
    }
}
