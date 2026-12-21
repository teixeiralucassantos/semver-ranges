"""Picking a version out of a list: what a package manager actually does with
a range, once parsing is done.
"""

from __future__ import annotations

from typing import Iterable

from .ranges import Range
from .version import Version

__all__ = ["max_satisfying", "min_satisfying", "sort", "valid_range"]


def _as_versions(candidates: Iterable[Version | str]) -> list[Version]:
    return [
        candidate if isinstance(candidate, Version) else Version.parse(candidate)
        for candidate in candidates
    ]


def sort(versions: Iterable[Version | str], *, reverse: bool = False) -> list[Version]:
    """Sort by semver precedence, ascending by default."""
    return sorted(_as_versions(versions), reverse=reverse)


def max_satisfying(
    candidates: Iterable[Version | str], range_text: str
) -> Version | None:
    """The highest version in ``candidates`` that satisfies the range.

    What ``npm install`` resolves to: not "any match" but the *best* match,
    which is why this exists as a separate function rather than leaving
    callers to filter-then-max and risk forgetting the max.
    """
    parsed = Range.parse(range_text)
    matching = [v for v in _as_versions(candidates) if parsed.test(v)]
    return max(matching) if matching else None


def min_satisfying(
    candidates: Iterable[Version | str], range_text: str
) -> Version | None:
    """The lowest version in ``candidates`` that satisfies the range.

    What a minimum-version-resolution strategy wants, or a tool checking
    "is the oldest version we support actually still allowed".
    """
    parsed = Range.parse(range_text)
    matching = [v for v in _as_versions(candidates) if parsed.test(v)]
    return min(matching) if matching else None


def valid_range(range_text: str) -> bool:
    """Whether ``range_text`` parses, without raising."""
    try:
        Range.parse(range_text)
    except Exception:
        return False
    return True
