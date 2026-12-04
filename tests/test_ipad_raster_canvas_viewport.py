"""Regression contracts for the native iPad raster viewport."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src/nd_mind_mirror/graphic/ipad/nd_graphic.swiftpm"


def test_document_fit_is_independent_of_manual_100_percent_zoom():
    content = (PACKAGE / "Views/ContentView.swift").read_text()
    canvas = (PACKAGE / "Views/PencilCanvasView.swift").read_text()
    assert "fitRequestToken += 1" in content
    assert "if documentChanged || fitRequested" in canvas
    assert "coordinator.fitCanvas(reset: true)" in canvas
    assert "coordinator.setZoomTo100Percent()" in canvas
    assert "let safeFit = min(fit, 1.0)" in canvas


def test_resize_updates_logical_frames_at_identity_zoom():
    canvas = (PACKAGE / "Views/PencilCanvasView.swift").read_text()
    resize = canvas.split("if sizeChanged {", 1)[1].split("let documentTokenChanged", 1)[0]
    assert resize.index("scroll.setZoomScale(1.0") < resize.index("coordinator.contentView?.frame = frame")
    assert "scroll.contentSize = logicalCanvasSize" in resize
    assert "restoreViewportAfterCanvasResize(previousViewport)" in canvas


def test_fitting_axes_recenter_and_viewport_size_changes_are_observed():
    canvas = (PACKAGE / "Views/PencilCanvasView.swift").read_text()
    scroll = (PACKAGE / "Views/RasterCanvasScrollView.swift").read_text()
    assert "- canvasMargins.left - canvasMargins.right" in canvas
    assert "- canvasMargins.top - canvasMargins.bottom" in canvas
    assert "offset.x = -insets.left" in canvas
    assert "offset.y = -insets.top" in canvas
    assert "scroll.onViewportSizeChanged" in canvas
    assert "guard bounds.size != lastViewportSize" in scroll


def test_reported_906_pixel_page_fits_without_horizontal_pan():
    # The inset arithmetic used by centerCanvas: the remaining space excludes
    # configured margins, so a fitting axis has one valid resting offset.
    width = 906
    for viewport, zoom, left, right in [(820, 0.6, 0, 0), (820, 0.6, 80, 20), (1024, 1.0, 40, 20)]:
        content = width * zoom
        extra = max((viewport - content - left - right) / 2, 0)
        leading, trailing = extra + left, extra + right
        minimum = -leading
        maximum = max(minimum, content - viewport + trailing)
        assert abs(minimum - maximum) < 1e-8
        assert -minimum + content <= viewport + 1e-8
