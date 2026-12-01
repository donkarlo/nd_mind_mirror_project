from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

from nd_mind_mirror.core.latex.structure.latex_structure_heading_catalog import (
    LatexStructureHeadingCatalog,
)


class TextDirection(str, Enum):
    LEFT_TO_RIGHT = "ltr"
    RIGHT_TO_LEFT = "rtl"


@dataclass(frozen=True)
class DirectionDecision:
    direction: TextDirection
    reason: str


class LatexTextDirectionResolver:
    """Resolve visual direction for LaTeX prose and detect strong Arabic-script letters."""

    _COMMAND_RE = re.compile(r"\\[A-Za-z@]+\*?")
    _LEADING_COMMAND_RE = re.compile(r"^\\([A-Za-z@]+)\*?")
    _COMMENT_RE = re.compile(r"(?<!\\)%")
    _NON_PROSE_ARGUMENT_COMMAND_RE = re.compile(
        r"\\(?:cite[A-Za-z]*|ref|eqref|pageref|autoref|cref|Cref|label)"
        r"\*?(?:\[[^\]]*\])?\{[^{}]*\}"
    )

    _ALWAYS_LTR_LEADING_COMMANDS = {
        "addcontentsline",
        "addtocounter",
        "addtolength",
        "author",
        "begin",
        "bibliography",
        "bibliographystyle",
        "chapter",
        "date",
        "def",
        "documentclass",
        "end",
        "include",
        "includegraphics",
        "input",
        "label",
        "let",
        "maketitle",
        "newcommand",
        "paragraph",
        "part",
        "providecommand",
        "renewcommand",
        "section",
        "setcounter",
        "setlength",
        "subparagraph",
        "subsection",
        "subsubsection",
        "title",
        "usegdlibrary",
        "usepackage",
        "usetikzlibrary",
    }

    def __init__(
        self,
        mode: str = "auto",
        persian_ratio_threshold: float = 0.35,
    ) -> None:
        self.set_preferences(mode, persian_ratio_threshold)

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def persian_ratio_threshold(self) -> float:
        return self._persian_ratio_threshold

    def set_preferences(
        self,
        mode: str,
        persian_ratio_threshold: float,
    ) -> None:
        normalized = str(mode or "auto").strip().casefold()
        if normalized not in {"auto", "rtl", "ltr"}:
            normalized = "auto"
        self._mode = normalized
        self._persian_ratio_threshold = max(
            0.05,
            min(float(persian_ratio_threshold), 0.95),
        )

    def resolve(self, line: str) -> TextDirection:
        return self.decide(line).direction

    def decide(self, line: str) -> DirectionDecision:
        stripped = line.lstrip()

        if not stripped:
            return DirectionDecision(
                TextDirection.LEFT_TO_RIGHT,
                "empty",
            )

        if self._is_math_delimiter_line(stripped):
            return DirectionDecision(
                TextDirection.LEFT_TO_RIGHT,
                "math-delimiter",
            )

        heading_text = self._heading_argument_text(stripped)
        if heading_text is None and self._is_structural_or_setup_command_line(stripped):
            return DirectionDecision(
                TextDirection.LEFT_TO_RIGHT,
                "latex-control-line",
            )

        if self._mode == "ltr":
            return DirectionDecision(
                TextDirection.LEFT_TO_RIGHT,
                "forced-ltr",
            )

        searchable = self._text_for_language_detection(
            heading_text if heading_text is not None else line
        )
        rtl_count, ltr_count = self._strong_script_counts(searchable)

        if self._mode == "rtl":
            return DirectionDecision(
                TextDirection.RIGHT_TO_LEFT,
                "forced-rtl-prose",
            )

        strong_total = rtl_count + ltr_count
        if strong_total == 0:
            return DirectionDecision(
                TextDirection.LEFT_TO_RIGHT,
                "no-strong-script",
            )

        rtl_ratio = rtl_count / strong_total
        if rtl_count > 0 and rtl_ratio >= self._persian_ratio_threshold:
            return DirectionDecision(
                TextDirection.RIGHT_TO_LEFT,
                f"rtl-ratio={rtl_ratio:.3f}",
            )

        return DirectionDecision(
            TextDirection.LEFT_TO_RIGHT,
            f"rtl-ratio={rtl_ratio:.3f}",
        )

    @classmethod
    def contains_arabic_script_letters(cls, text: str) -> bool:
        """Return True only for strong Arabic-script letters, not combining marks."""
        return any(
            cls._is_arabic_script_letter(character)
            for character in str(text or "")
        )

    @classmethod
    def _heading_argument_text(cls, line: str) -> str | None:
        span = cls.heading_argument_span(line)
        if span is not None:
            return line[span[0]:span[1]]
        if LatexStructureHeadingCatalog.COMMAND_PATTERN.match(line.lstrip()):
            return ""
        return None

    @classmethod
    def heading_argument_span(cls, line: str) -> tuple[int, int] | None:
        """Return the mandatory title's logical range, excluding its braces.

        An unfinished title extends to the end of the line. DeepSection has
        a numeric level argument before the title.
        """
        match = LatexStructureHeadingCatalog.COMMAND_PATTERN.match(
            line, len(line) - len(line.lstrip())
        )
        if match is None:
            return None
        position = match.end()
        while position < len(line) and line[position].isspace():
            position += 1
        if position < len(line) and line[position] == "[":
            end = cls._argument_end(line, position, "[", "]")
            if end is None:
                return None
            position = end + 1
        while position < len(line) and line[position].isspace():
            position += 1
        if match.group("kind") == "DeepSection":
            if position >= len(line) or line[position] != "{":
                return None
            end = cls._argument_end(line, position, "{", "}")
            if end is None:
                return None
            position = end + 1
            while position < len(line) and line[position].isspace():
                position += 1
        if position >= len(line) or line[position] != "{":
            return None
        end = cls._argument_end(line, position, "{", "}")
        return position + 1, len(line) if end is None else end

    @staticmethod
    def _argument_end(text: str, start: int, opener: str, closer: str) -> int | None:
        depth = 0
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if escaped:
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
                if depth == 0:
                    return index
        return None

    def _is_structural_or_setup_command_line(self, stripped: str) -> bool:
        match = self._LEADING_COMMAND_RE.match(stripped)
        if match is None:
            return False
        return match.group(1) in self._ALWAYS_LTR_LEADING_COMMANDS

    def _is_math_delimiter_line(self, stripped: str) -> bool:
        return (
            stripped.startswith("$$")
            or stripped.startswith(r"\[")
            or stripped.startswith(r"\]")
            or stripped.startswith(r"\(")
            or stripped.startswith(r"\)")
        )

    def _text_for_language_detection(self, line: str) -> str:
        comment_match = self._COMMENT_RE.search(line)
        if comment_match is not None:
            before = line[: comment_match.start()]
            after = line[comment_match.start() + 1 :]
            line = before + " " + after

        line = self._NON_PROSE_ARGUMENT_COMMAND_RE.sub(" ", line)
        line = self._COMMAND_RE.sub(" ", line)
        line = re.sub(r"[{}\[\]$&_~^]", " ", line)
        return line

    def _strong_script_counts(self, text: str) -> tuple[int, int]:
        rtl_count = 0
        ltr_count = 0

        for character in text:
            bidi = unicodedata.bidirectional(character)
            if character.isalpha():
                if bidi in {"R", "AL"}:
                    rtl_count += 1
                elif bidi == "L":
                    ltr_count += 1

        return rtl_count, ltr_count

    @staticmethod
    def _is_arabic_script_letter(character: str) -> bool:
        if not character.isalpha():
            return False

        codepoint = ord(character)
        return (
            0x0600 <= codepoint <= 0x06FF
            or 0x0750 <= codepoint <= 0x077F
            or 0x0870 <= codepoint <= 0x089F
            or 0x08A0 <= codepoint <= 0x08FF
            or 0xFB50 <= codepoint <= 0xFDFF
            or 0xFE70 <= codepoint <= 0xFEFF
        )
