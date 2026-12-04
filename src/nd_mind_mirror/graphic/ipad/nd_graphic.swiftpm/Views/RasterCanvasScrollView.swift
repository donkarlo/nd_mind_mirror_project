import UIKit

/// Reports real viewport size changes, including rotation and ruler layout.
final class RasterCanvasScrollView: UIScrollView {
    var onViewportSizeChanged: (() -> Void)?
    private var lastViewportSize = CGSize.zero

    override func layoutSubviews() {
        super.layoutSubviews()
        guard bounds.size != lastViewportSize else { return }
        lastViewportSize = bounds.size
        DispatchQueue.main.async { [weak self] in
            self?.onViewportSizeChanged?()
        }
    }
}
