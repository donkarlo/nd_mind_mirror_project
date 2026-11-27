"""Locate the changed span between canonical source revisions."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceTextDifference:
    start: int
    old_end: int
    new_end: int

    @classmethod
    def between(cls, old: str, new: str):
        start = cls.common_prefix_length(old, new)
        suffix = cls.common_suffix_length(old, new, start)
        return cls(start, len(old) - suffix, len(new) - suffix)

    @staticmethod
    def common_prefix_length(left: str, right: str) -> int:
        limit = min(len(left), len(right))
        index = 0
        block = 8_192
        while (
            index + block <= limit
            and left[index:index + block] == right[index:index + block]
        ):
            index += block
        while index < limit and left[index] == right[index]:
            index += 1
        return index

    @staticmethod
    def common_suffix_length(left: str, right: str, prefix: int) -> int:
        limit = min(len(left), len(right)) - max(int(prefix), 0)
        suffix = 0
        block = 8_192
        while suffix + block <= limit:
            left_start = len(left) - suffix - block
            right_start = len(right) - suffix - block
            if (
                left[left_start:left_start + block]
                != right[right_start:right_start + block]
            ):
                break
            suffix += block
        while (
            suffix < limit
            and left[len(left) - suffix - 1] == right[len(right) - suffix - 1]
        ):
            suffix += 1
        return suffix
