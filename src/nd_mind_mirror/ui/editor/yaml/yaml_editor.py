"""Provide a plain-text YAML editor with safe native block layout."""

from pathlib import Path
import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QFontMetricsF,
    QKeyEvent,
    QTextCursor,
    QTextFormat,
    QTextOption,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from nd_mind_mirror.ui.window.main.logical_line_number_overlay import LogicalLineNumberOverlay
from nd_mind_mirror.ui.editor.base.source_line_commands import SourceLineCommands
from nd_mind_mirror.core.settings.yaml.yaml_settings import YamlSettings
from nd_mind_mirror.core.yaml.formatting.yaml_formatter import YamlFormatter
from nd_mind_mirror.ui.editor.cursor.cursor_appearance_controller import (
    CursorAppearanceController,
)
from nd_mind_mirror.ui.highlighter.yaml.yaml_syntax_highlighter import (
    YamlSyntaxHighlighter,
)


class YamlEditor(QPlainTextEdit):
    """Edit YAML in Qt's plain-text widget, avoiding rich-document painting."""

    content_changed = Signal(str)
    modification_changed = Signal(bool)

    def __init__(
        self,
        source_path: str | Path,
        app_settings: YamlSettings,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._source_path = Path(source_path).expanduser().resolve()
        self._indent_size = 4
        self._tab_size = 4
        self._formatter = YamlFormatter(self._indent_size)
        self._configured_font_family = ""
        self._configured_font_size = 16
        self._font_min_size = 6
        self._font_max_size = 40
        self._current_line_color = QColor("#eaf4ff")
        self._search_highlight_ranges: list[tuple[int, int, bool]] = []
        self._source_update_debounce_ms = 70
        self._source_large_document_threshold_chars = 120000
        self._source_large_document_debounce_ms = 180
        self._content_emit_timer = QTimer(self)
        self._content_emit_timer.setSingleShot(True)
        self._content_emit_timer.timeout.connect(self._flush_content)
        self._cursor_appearance = CursorAppearanceController(self)
        self.apply_settings(app_settings)
        self._highlighter = YamlSyntaxHighlighter(self.document())
        self.textChanged.connect(self._emit_content)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self.document().modificationChanged.connect(
            self.modification_changed.emit
        )

        self._nd_logical_line_numbers = LogicalLineNumberOverlay(self)

    @property
    def source_path(self) -> Path:
        """Return the canonical source path."""
        return self._source_path

    @property
    def tab_size(self) -> int:
        """Return the configured source indentation unit."""
        return self._tab_size

    @property
    def configured_font_size(self) -> int:
        """Return the configured source font size."""
        return self._configured_font_size

    def set_source_path(self, source_path: str | Path) -> None:
        """Update the source path without changing editor preferences."""
        self._source_path = Path(source_path).expanduser().resolve()

    def apply_settings(self, app_settings: YamlSettings) -> None:
        """Apply YAML and shared source-editor preferences."""
        self._indent_size = max(int(app_settings.editor_indent_size), 1)
        self._formatter.set_indent_size(self._indent_size)
        self._tab_size = max(1, min(int(app_settings.editor_tab_size), 16))
        self._source_update_debounce_ms = app_settings.editor_source_update_debounce_ms
        self._source_large_document_threshold_chars = app_settings.editor_source_large_document_threshold_chars
        self._source_large_document_debounce_ms = app_settings.editor_source_large_document_debounce_ms
        self._content_emit_timer.setInterval(self._source_update_debounce_ms)
        self.apply_font_preferences(
            font_family=app_settings.editor_font_family,
            font_size=app_settings.editor_source_font_size,
            font_min_size=app_settings.editor_font_min_size,
            font_max_size=app_settings.editor_font_max_size,
        )
        self.apply_indentation_preferences(
            tab_size=app_settings.editor_tab_size,
            guides_enabled=app_settings.editor_indent_guides_enabled,
            guide_color=app_settings.editor_indent_guide_color,
            guide_width=app_settings.editor_indent_guide_width,
        )
        self.apply_visual_preferences(
            soft_wrap=app_settings.editor_soft_wrap,
            wrap_marker=app_settings.editor_wrap_marker,
            wrap_marker_color=app_settings.editor_wrap_marker_color,
            wrap_marker_margin=app_settings.editor_wrap_marker_margin,
            current_line_highlight=app_settings.editor_current_line_highlight,
            cursor_width=app_settings.editor_cursor_width,
        )

    def apply_font_preferences(
        self,
        font_family: str,
        font_size: int,
        font_min_size: int,
        font_max_size: int,
    ) -> None:
        """Set the fixed-width source font and remember the configured zoom."""
        self._font_min_size = max(int(font_min_size), 1)
        self._font_max_size = max(int(font_max_size), self._font_min_size)
        self._configured_font_family = str(font_family).strip()
        self._configured_font_size = max(
            self._font_min_size,
            min(int(font_size), self._font_max_size),
        )
        font = self.font()
        if self._configured_font_family:
            font.setFamily(self._configured_font_family)
        else:
            font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(self._configured_font_size)
        self.setFont(font)
        self._update_tab_stop_distance()

    def apply_indentation_preferences(
        self,
        tab_size: int,
        guides_enabled: bool = True,
        guide_color: str = "#d0d0d0",
        guide_width: float = 1.0,
    ) -> None:
        """Apply spaces-per-Tab and native tab display width."""
        del guides_enabled, guide_color, guide_width
        self._tab_size = max(1, min(int(tab_size), 16))
        self._update_tab_stop_distance()

    def _update_tab_stop_distance(self) -> None:
        metrics = QFontMetricsF(self.font())
        self.setTabStopDistance(
            max(metrics.horizontalAdvance(" "), 1.0) * float(self._tab_size)
        )

    def apply_visual_preferences(
        self,
        *,
        soft_wrap: bool,
        wrap_marker: str,
        wrap_marker_color: str,
        wrap_marker_margin: int,
        current_line_highlight: str,
        cursor_width: int,
    ) -> None:
        """Apply native wrapping and current-line presentation."""
        del wrap_marker, wrap_marker_color, wrap_marker_margin
        self._current_line_color = QColor(current_line_highlight)
        self.setCursorWidth(max(int(cursor_width), 1))
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
            if soft_wrap
            else QPlainTextEdit.LineWrapMode.NoWrap
        )
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self._highlight_current_line()

    def apply_cursor_preferences(
        self,
        *,
        color: str,
        size_percent: int,
        thickness: int,
    ) -> None:
        """Apply the shared custom caret appearance."""
        self._cursor_appearance.apply(
            color=color,
            size_percent=size_percent,
            thickness=thickness,
        )

    def reset_font_zoom(self) -> None:
        """Restore the source font size configured in settings."""
        font = self.font()
        if self._configured_font_family:
            font.setFamily(self._configured_font_family)
        font.setPointSize(self._configured_font_size)
        self.setFont(font)
        self._update_tab_stop_distance()

    def apply_line_height(self, percent: int) -> None:
        """Keep the standard native line height for a plain-text document."""
        del percent

    def apply_content_padding(
        self, *, top: int = 0, left: int = 0, right: int = 0
    ) -> None:
        """Keep the plain-text viewport available to its line-number gutter."""
        del top, left, right

    def set_content(self, content: str) -> None:
        """Load source text without marking the new document as modified."""
        self.blockSignals(True)
        self.setPlainText(content)
        self.document().setModified(False)
        self.blockSignals(False)
        self.content_changed.emit(content)
        self.modification_changed.emit(False)

    def mark_saved(self) -> None:
        """Mark the current document state as saved."""
        self.document().setModified(False)

    def format_document(self) -> None:
        """Format indentation as one undoable edit while restoring the caret."""
        source = self.toPlainText()
        formatted = self._formatter.format(source)
        if formatted == source:
            return
        active = self.textCursor()
        anchor = self._location_for_position(active.anchor())
        position = self._location_for_position(active.position())
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        edit.select(QTextCursor.SelectionType.Document)
        edit.insertText(formatted)
        edit.endEditBlock()
        restored = QTextCursor(self.document())
        restored.setPosition(self._position_for_location(anchor))
        restored.setPosition(
            self._position_for_location(position),
            QTextCursor.MoveMode.KeepAnchor,
        )
        self.setTextCursor(restored)

    def source_selection_range(self) -> tuple[int, int]:
        """Return the selected source range in document coordinates."""
        cursor = self.textCursor()
        return min(cursor.anchor(), cursor.position()), max(
            cursor.anchor(), cursor.position()
        )

    def view_state(self) -> dict[str, int]:
        """Capture cursor and scroll position for tab restoration."""
        return {
            "cursor": int(self.textCursor().position()),
            "vertical": int(self.verticalScrollBar().value()),
            "horizontal": int(self.horizontalScrollBar().value()),
        }

    def restore_view_state(self, state: dict | None) -> None:
        """Restore a previously captured cursor and scroll position."""
        if not isinstance(state, dict):
            return
        try:
            position = int(state.get("cursor", 0))
            vertical = int(state.get("vertical", 0))
            horizontal = int(state.get("horizontal", 0))
        except (TypeError, ValueError):
            return
        cursor = self.textCursor()
        cursor.setPosition(
            max(0, min(position, max(self.document().characterCount() - 1, 0)))
        )
        self.setTextCursor(cursor)
        self.verticalScrollBar().setValue(vertical)
        self.horizontalScrollBar().setValue(horizontal)

    def go_to_line(self, line_number: int, align_top: bool = True) -> None:
        """Move the caret to a one-based logical source line."""
        block = self.document().findBlockByNumber(max(int(line_number) - 1, 0))
        if not block.isValid():
            return
        self.setTextCursor(QTextCursor(block))
        self.ensureCursorVisible()
        self.setFocus()

    def first_visible_source_position(self) -> tuple[int, int]:
        """Return the one-based source position at the top of the viewport."""
        cursor = self.cursorForPosition(self.viewport().rect().topLeft())
        return max(cursor.blockNumber() + 1, 1), max(
            cursor.positionInBlock() + 1, 1
        )

    def set_search_highlights(
        self,
        ranges: list[tuple[int, int]],
        current_index: int = -1,
    ) -> None:
        """Render search matches through QPlainTextEdit's native selection layer."""
        self._search_highlight_ranges = [
            (int(start), int(end), index == int(current_index))
            for index, (start, end) in enumerate(ranges)
            if int(end) > int(start)
        ]
        self._highlight_current_line()

    def clear_search_highlights(self) -> None:
        """Remove search highlights while retaining the current-line highlight."""
        if self._search_highlight_ranges:
            self._search_highlight_ranges = []
            self._highlight_current_line()

    def _highlight_current_line(self) -> None:
        selections = []
        if not self.isReadOnly():
            current = QTextEdit.ExtraSelection()
            current.format.setBackground(self._current_line_color)
            current.format.setProperty(
                QTextFormat.Property.FullWidthSelection, True
            )
            current.cursor = self.textCursor()
            current.cursor.clearSelection()
            selections.append(current)
        limit = max(self.document().characterCount() - 1, 0)
        for start, end, is_current in self._search_highlight_ranges:
            if start < 0 or start >= limit:
                continue
            cursor = QTextCursor(self.document())
            cursor.setPosition(min(start, limit))
            cursor.setPosition(min(end, limit), QTextCursor.MoveMode.KeepAnchor)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            selection.format.setBackground(
                QColor("#ffd27a" if is_current else "#fff3a6")
            )
            selections.append(selection)
        self.setExtraSelections(selections)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Keep source indentation and YAML-aware Enter behavior."""
        from nd_mind_mirror.ui.window.main.source_tab_indentation_controller import (
            SourceTabIndentationController,
        )

        control = Qt.KeyboardModifier.ControlModifier
        if event.key() == Qt.Key.Key_D:
            if event.modifiers() == control:
                SourceLineCommands.duplicate(self)
                event.accept()
                return
            if event.modifiers() == (control | Qt.KeyboardModifier.ShiftModifier):
                SourceLineCommands.delete(self)
                event.accept()
                return

        if SourceTabIndentationController._handle_tab_key(self, event):
            return
        if (
            event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}
            and not bool(
                event.modifiers()
                & (
                    Qt.KeyboardModifier.ControlModifier
                    | Qt.KeyboardModifier.AltModifier
                )
            )
        ):
            self._insert_yaml_newline()
            event.accept()
            return
        super().keyPressEvent(event)

    def _insert_yaml_newline(self) -> None:
        """Insert a newline with context-aware YAML indentation."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            cursor.removeSelectedText()
        block = cursor.block()
        position_in_block = cursor.position() - block.position()
        before_cursor = block.text()[:position_in_block]
        leading_match = re.match(r"^[ ]*", before_cursor)
        leading = leading_match.group(0) if leading_match else ""
        stripped = before_cursor.strip()
        next_prefix = leading
        if stripped:
            if self._opens_yaml_child(stripped) or self._is_sequence_mapping(stripped):
                next_prefix += " " * self._indent_size
            elif stripped.startswith("-") and self._is_sequence_scalar(stripped):
                next_prefix += "- "
        cursor.beginEditBlock()
        cursor.insertText("\n" + next_prefix)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def _opens_yaml_child(self, stripped: str) -> bool:
        """Return whether a YAML line opens an indented child block."""
        content = self._strip_inline_comment(stripped).rstrip()
        return bool(content) and (
            content.endswith(":") or content in {"-", "- |", "- >"}
        )

    def _is_sequence_mapping(self, stripped: str) -> bool:
        """Return whether a sequence item contains an inline mapping entry."""
        content = self._strip_inline_comment(stripped).strip()
        return bool(
            content.startswith("-")
            and re.match(r"[^:]+:\s+.+$", content[1:].strip())
        )

    def _is_sequence_scalar(self, stripped: str) -> bool:
        """Return whether a sequence item should continue with another dash."""
        content = self._strip_inline_comment(stripped).strip()
        if not content.startswith("-"):
            return False
        body = content[1:].strip()
        return bool(body) and not re.match(r"[^:]+:\s*.*$", body)

    @staticmethod
    def _strip_inline_comment(text: str) -> str:
        """Strip the simple inline-comment form used by indentation heuristics."""
        return text.split(" #", 1)[0]

    def _location_for_position(self, position: int) -> tuple[int, int]:
        """Convert an absolute document position to zero-based line and column."""
        maximum = max(self.document().characterCount() - 1, 0)
        bounded = max(0, min(int(position), maximum))
        block = self.document().findBlock(bounded)
        if not block.isValid():
            return 0, 0
        return block.blockNumber(), bounded - block.position()

    def _position_for_location(self, location: tuple[int, int]) -> int:
        """Convert a zero-based line and column to a bounded document position."""
        line, column = location
        block = self.document().findBlockByNumber(max(int(line), 0))
        if not block.isValid():
            return max(self.document().characterCount() - 1, 0)
        return block.position() + min(max(int(column), 0), len(block.text()))

    def _emit_content(self) -> None:
        """Debounce source emission according to the current document size."""
        interval = (
            self._source_large_document_debounce_ms
            if self.document().characterCount()
            >= self._source_large_document_threshold_chars
            else self._source_update_debounce_ms
        )
        self._content_emit_timer.setInterval(interval)
        self._content_emit_timer.start()

    def _flush_content(self) -> None:
        """Emit the complete YAML source text."""
        self.content_changed.emit(self.toPlainText())
