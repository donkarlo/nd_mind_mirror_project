"""Regression contracts for the full raster extent and parent-aware TikZ layout."""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src/nd_mind_mirror/graphic/ipad/nd_graphic.swiftpm"


def read(relative: str) -> str:
    return (PACKAGE / relative).read_text(encoding="utf-8")


def test_native_drawing_surface_tracks_logical_bounds_after_layout_and_loading():
    surface = read("Views/RasterPencilCanvasView.swift")
    creation = read("Views/PencilCanvasHistoryRebaseController.swift")
    assert "let size = bounds.size" in surface
    assert "if contentSize != size { contentSize = size }" in surface
    assert surface.index("super.layoutSubviews()") < surface.rindex("synchronizeDrawingArea()")
    assert "RasterPencilCanvasView(frame: frame)" in creation
    assert creation.index("canvas.drawing = drawing") < creation.index("canvas.synchronizeDrawingArea()")


def test_resize_recreates_native_surface_with_existing_drawing_and_restores_viewport():
    canvas = read("Views/PencilCanvasView.swift")
    resize = canvas.split("} else if sizeChanged {", 1)[1].split("} else if fitRequested {", 1)[0]
    assert "coordinator.replaceCanvas(" in resize
    assert "drawing: coordinator.canvas?.drawing ?? drawing" in resize
    assert "restoreViewportAfterCanvasResize(previousViewport)" in resize


def test_tree_layout_reserves_entire_subtree_intervals_instead_of_sorting_each_layer():
    layout = read("Services/TikZ/TikZAutoLayoutService.swift")
    forest = read("Services/TikZ/TikZForestLayout.swift")
    assert "TikZForestLayout(graph: graph" in layout
    assert "crossPositions?[name]" in layout
    assert "let width = max(sizes[name] ?? 1, total)" in forest
    assert "var cursor = start + (width - childTotal) / 2" in forest
    assert "cursor += (spans[child] ?? 0) + gap" in forest
    assert "parents.values.allSatisfy { $0.count == 1 }" in forest
    assert "parentOrderedGroups(graph: graph, groups: groups)" in layout
