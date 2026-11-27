"""Install persistent editor visuals without owning bookmark behavior."""

from __future__ import annotations

from nd_mind_mirror.ui.window.main.logical_line_number_overlay import (
    LogicalLineNumberOverlay,
)


class PersistentEditorVisuals:
    """Attach line numbers and shared Source presentation.

    Bookmark ownership intentionally does not live here.  Range bookmarks are
    implemented by RangeBookmarkEditorMixin for both regular and virtualized
    large LaTeX editors.  Keeping this startup visual layer bookmark-free avoids
    re-installing the retired line/selection bookmark system over the canonical
    character-range model.
    """

    _installed = False

    @classmethod
    def install(cls) -> None:
        """Install visual construction hooks exactly once before tabs are created."""
        if cls._installed:
            return


        # Initialize the remaining desktop integrations.
        from nd_mind_mirror.ui.window.main.runtime_fixes import LateRuntimeFixes
        from nd_mind_mirror.ui.window.main.image_sequence_fix import ImageSequenceFix
        from nd_mind_mirror.ui.window.main.editor_runtime_extensions import (
            EditorRuntimeExtensions,
        )
        from nd_mind_mirror.ui.window.main.workspace_reference_controller import (
            WorkspaceReferenceController,
        )

        LateRuntimeFixes.install()
        ImageSequenceFix.install()
        EditorRuntimeExtensions.install()
        WorkspaceReferenceController.install()
        cls._installed = True

    @staticmethod
    def _hide_legacy_bookmark_gutters(editor) -> None:
        """Hide UI gutters that belonged to the retired line-bookmark model."""
        for name in ("_source_bookmark_gutter", "_visual_bookmark_gutter"):
            gutter = getattr(editor, name, None)
            if gutter is None:
                continue
            gutter.hide()
            gutter.setFixedWidth(0)

    @staticmethod
    def _apply_content_padding(editor) -> None:
        """Use normal editor padding now that no bookmark gutter reserves width."""
        app_settings = editor._app_settings
        editor.apply_content_padding(
            top=app_settings.editor_source_padding_top,
            left=app_settings.editor_source_padding_left,
            right=app_settings.editor_source_padding_right,
        )
        visual = getattr(editor, "_visual_editor", None)
        if visual is not None:
            visual.apply_content_padding(
                top=app_settings.editor_visual_padding_top,
                left=app_settings.editor_visual_padding_left,
                right=app_settings.editor_visual_padding_right,
            )

    @staticmethod
    def _attach_latex_features(editor) -> None:
        """Attach line numbers and shared Source presentation only.

        Caret ownership lives in CursorAppearanceController for both Source and
        Visual, so startup visuals do not install a second caret renderer.
        """
        PersistentEditorVisuals._attach_source_line_numbers(editor)
        PersistentEditorVisuals._hide_legacy_bookmark_gutters(editor)
        PersistentEditorVisuals._apply_content_padding(editor)

    @staticmethod
    def _attach_source_line_numbers(editor) -> None:
        """Attach one gutter that numbers QTextDocument blocks, not soft wraps."""
        if getattr(editor, "_nd_logical_line_numbers", None) is not None:
            return
        editor._nd_logical_line_numbers = LogicalLineNumberOverlay(editor)

