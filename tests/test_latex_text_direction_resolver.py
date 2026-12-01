from nd_mind_mirror.core.latex.direction.latex_text_direction_resolver import (
    LatexTextDirectionResolver,
    TextDirection,
)


def test_setup_commands_remain_ltr_but_persian_headings_are_rtl() -> None:
    resolver = LatexTextDirectionResolver()

    assert resolver.resolve(r"\section{مقدمه}") == TextDirection.RIGHT_TO_LEFT
    assert resolver.resolve(r"\begin{frame}{عنوان فارسی}") == TextDirection.LEFT_TO_RIGHT


def test_persian_prose_is_rtl() -> None:
    resolver = LatexTextDirectionResolver()

    assert resolver.resolve("این یک متن فارسی است.") == TextDirection.RIGHT_TO_LEFT


def test_mixed_persian_english_prose_is_rtl() -> None:
    resolver = LatexTextDirectionResolver()

    assert resolver.resolve(
        "این مدل از Transformer برای پیش‌بینی استفاده می‌کند."
    ) == TextDirection.RIGHT_TO_LEFT


def test_long_citation_key_does_not_dominate_language_detection() -> None:
    resolver = LatexTextDirectionResolver()

    assert resolver.resolve(
        r"\cite{a-very-long-english-citation-key-2026} متن فارسی کوتاه است."
    ) == TextDirection.RIGHT_TO_LEFT


def test_english_prose_is_ltr() -> None:
    resolver = LatexTextDirectionResolver()

    assert resolver.resolve(
        "Transformer model predicts the sequence."
    ) == TextDirection.LEFT_TO_RIGHT

def test_heading_direction_uses_title_not_command_or_label() -> None:
    resolver = LatexTextDirectionResolver()
    for title in (
        r"\section*{123 متن فارسی ۴۵۶}",
        r"\subsection[Short title]{متن فارسی}\label{a-very-long-english-label}",
        r"\paragraph{עברית 123}",
        r"\ndsectionfive{عنوان}",
        r"\DeepSection{6}{عنوان}",
        r"\subparagraph{متن فارسی",
        r"\section{\textit{عنوان} 123}",
    ):
        assert resolver.resolve(title) == TextDirection.RIGHT_TO_LEFT
    assert resolver.resolve(r"\section{English 123}") == TextDirection.LEFT_TO_RIGHT
    assert resolver.resolve(r"\section{123}") == TextDirection.LEFT_TO_RIGHT
    assert resolver.resolve(r"\label{عنوان}") == TextDirection.LEFT_TO_RIGHT
    assert resolver.resolve(r"\section{عنوان}").value == "rtl"
