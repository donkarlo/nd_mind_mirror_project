// Convert between source canvas coordinates and SwiftUI canvas points.

import CoreGraphics
import Foundation

struct TikZCoordinateMapper {
    let canvasWidth: Double = 16
    let canvasHeight: Double = 11

    func viewPoint(for tikzPoint: CGPoint, in size: CGSize) -> CGPoint {
        let width = logicalWidth(in: size)
        let height = logicalHeight(in: size)
        return CGPoint(
            x: CGFloat(Double(tikzPoint.x) / width) * size.width,
            y: CGFloat(1 - Double(tikzPoint.y) / height) * size.height
        )
    }

    func tikzPoint(for viewPoint: CGPoint, in size: CGSize) -> CGPoint {
        let safeWidth = max(size.width, 1)
        let safeHeight = max(size.height, 1)
        let width = logicalWidth(in: size)
        let height = logicalHeight(in: size)
        let x = min(max(Double(viewPoint.x / safeWidth) * width, 0), width)
        let y = min(max((1 - Double(viewPoint.y / safeHeight)) * height, 0), height)
        return CGPoint(x: x, y: y)
    }

    func viewSize(width: Double, height: Double, in size: CGSize) -> CGSize {
        let logicalWidth = logicalWidth(in: size)
        let logicalHeight = logicalHeight(in: size)
        return CGSize(
            width: max(CGFloat(width / logicalWidth) * size.width, 36),
            height: max(CGFloat(height / logicalHeight) * size.height, 28)
        )
    }

    func logicalWidth(in size: CGSize) -> Double {
        canvasWidth * Double(max(size.width, 1) / TikZCanvasMetadata.defaultSize.width)
    }

    func logicalHeight(in size: CGSize) -> Double {
        canvasHeight * Double(max(size.height, 1) / TikZCanvasMetadata.defaultSize.height)
    }

    func number(_ value: Double) -> String {
        let rounded = (value * 1000).rounded() / 1000
        return String(format: "%.3f", rounded)
            .replacingOccurrences(of: #"0+$"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"\.$"#, with: "", options: .regularExpression)
    }
}
