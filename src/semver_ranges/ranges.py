"""Version ranges: carets, tildes, hyphens, x-ranges, comparator sets.

The constant to hold onto: **everything here reduces to a comparator set** -
a conjunction of `(operator, version)` pairs - because that is the only form
that is both easy to test a version against and easy to verify. ``^1.2.3``,
``~1.2.3``, ``1.2.x`` and ``1.2.3 - 2.0.0`` all desugar to `>=`/`<` pairs
before anything is compared, which means the comparator-pair matcher is tested
once and every shorthand inherits that correctness rather than needing its own
matching logic that could disagree with the others.

**Prereleases are excluded from ranges by default.** `npm`'s rule, carried
over because it matches what every range actually means in practice: a range
written as ``^1.2.3`` should not suddenly match `2.0.0-alpha.1`, a version
explicitly marked not ready. A prerelease only satisfies a range when the
range itself names a version with the *same major.minor.patch* and a
prerelease tag - ``^1.2.3-beta`` can match `1.2.3-beta.2`, because that is
clearly what was intended.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from .version import Version, VersionError

__all__ = ["Comparator", "Range", "RangeError", "satisfies"]


class RangeError(ValueError):
    """A string that is not a valid range."""


_OPERATORS: dict[str, Callable[[Version, Version], bool]] = {
    "=": lambda a, b: a == b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}

#: Matches one comparator: an operator (optional, default =) then a version,
#: where the version's parts may be partial (for an x-range) or 'x'/'X'/'*'.
_PART = r"[xX*]|\d+"
_COMPARATOR = re.compile(
    rf"""
    ^
    (?P<op>=|>=|<=|>|<|\^|~>?)?
    \s*
    (?P<major>{_PART})
    (?:\.(?P<minor>{_PART}))?
    (?:\.(?P<patch>{_PART}))?
    (?:-(?P<prerelease>[0-9A-Za-z.-]+))?
    (?:\+(?P<build>[0-9A-Za-z.-]+))?
    $
    """,
    re.VERBOSE,
)

_WILDCARD = {"x", "X", "*", None}


@dataclass(frozen=True)
class Comparator:
    """One ``operator version`` pair: the atom every range reduces to."""

    operator: str
    version: Version

    def test(self, version: Version) -> bool:
        return _OPERATORS[self.operator](version, self.version)

    def __str__(self) -> str:
        prefix = "" if self.operator == "=" else self.operator
        return f"{prefix}{self.version}"


def _is_wildcard(part: str | None) -> bool:
    return part is None or part in {"x", "X", "*"}


def _parse_partial(
    major: str, minor: str | None, patch: str | None
) -> tuple[int | None, int | None, int | None]:
    """Parse the three parts of a (possibly partial) version.

    Returns None for any part that is a wildcard or absent, which every
    x-range handler below turns into "match any value here".
    """
    if _is_wildcard(major):
        return None, None, None
    parsed_major = int(major)
    if _is_wildcard(minor):
        return parsed_major, None, None
    parsed_minor = int(minor)
    if _is_wildcard(patch):
        return parsed_major, parsed_minor, None
    return parsed_major, parsed_minor, int(patch)


def _one_comparator_set(text: str) -> tuple[Comparator, ...]:
    """Parse one hyphen-free, space-separated group of comparators.

    A single x-range or caret/tilde expands to one or two comparators; plain
    comparators pass through unchanged; several in a row (``>=1.2.3 <2.0.0``)
    all apply, which is exactly the AND that a comparator set means.
    """
    pieces = text.split()
    if not pieces:
        raise RangeError(f"{text!r} has no comparators")
    comparators: list[Comparator] = []
    for piece in pieces:
        comparators.extend(_parse_one(piece, text))
    # A bare wildcard ("*", "x") parses to zero comparators by design - it
    # matches everything, which is exactly what an empty AND means.
    return tuple(comparators)


def _parse_one(piece: str, original: str) -> tuple[Comparator, ...]:
    match = _COMPARATOR.match(piece)
    if not match:
        raise RangeError(
            f"{piece!r} in {original!r} is not a version or comparator"
        )
    op = match.group("op") or "="
    major, minor, patch = _parse_partial(
        match.group("major"), match.group("minor"), match.group("patch")
    )
    prerelease = (
        tuple(match.group("prerelease").split("."))
        if match.group("prerelease")
        else ()
    )

    if op == "^":
        return _caret(major, minor, patch, prerelease)
    if op in {"~", "~>"}:
        return _tilde(major, minor, patch, prerelease)
    if major is None:
        # A bare wildcard ('*', 'x') with no operator: matches everything.
        if op != "=":
            raise RangeError(f"{piece!r}: {op} needs a concrete version")
        return ()
    if minor is None or patch is None:
        # An x-range with a plain comparator: 1.2.x, 1.x, or with >, >=, etc.
        return _x_range(op, major, minor, patch)

    version = Version(major, minor, patch, prerelease)
    return (Comparator(op, version),)


def _x_range(
    op: str, major: int, minor: int | None, patch: int | None
) -> tuple[Comparator, ...]:
    """``1.2.x``, ``1.x``, each optionally with a comparator.

    A bare ``1.2.x`` means "anything in 1.2", i.e. ``>=1.2.0 <1.3.0``. With an
    explicit comparator the wildcard parts are filled with 0 and the operator
    is used directly - ``>1.2.x`` means ``>=1.3.0`` by the node-semver
    convention this follows, since "greater than any patch of 1.2" is the
    next minor.
    """
    low_minor = minor if minor is not None else 0
    low = Version(major, low_minor, patch if patch is not None else 0)
    if op == "=":
        if minor is None:
            return (
                Comparator(">=", low),
                Comparator("<", Version(major + 1, 0, 0)),
            )
        return (
            Comparator(">=", low),
            Comparator("<", Version(major, minor + 1, 0)),
        )
    if op in {">=", "<"}:
        return (Comparator(op, low),)
    if op == ">":
        # Exclusive lower bound on a range: the next value up.
        if patch is not None:
            return (Comparator(">=", Version(major, low_minor, patch + 1)),)
        if minor is not None:
            return (Comparator(">=", Version(major, minor + 1, 0)),)
        return (Comparator(">=", Version(major + 1, 0, 0)),)
    if op == "<=":
        if patch is not None:
            return (Comparator("<", Version(major, low_minor, patch + 1)),)
        if minor is not None:
            return (Comparator("<", Version(major, minor + 1, 0)),)
        return (Comparator("<", Version(major + 1, 0, 0)),)
    raise RangeError(f"{op} cannot be combined with a partial version")


def _caret(
    major: int,
    minor: int | None,
    patch: int | None,
    prerelease: tuple[str, ...],
) -> tuple[Comparator, ...]:
    """``^1.2.3``: compatible changes, npm's rule.

    "Compatible" has a different meaning depending on whether the leftmost
    non-zero component is major, minor or patch, because that component is
    the one semver promises will not introduce a breaking change above it:

    - ``^1.2.3``  -> >=1.2.3 <2.0.0   (major is the boundary)
    - ``^0.2.3``  -> >=0.2.3 <0.3.0   (0.x: minor is the boundary)
    - ``^0.0.3``  -> >=0.0.3 <0.0.4   (0.0.x: nothing is promised; patch-locked)

    Getting this family of cases wrong - treating every ^0.x.y as "any patch,
    same minor" - is the single most common caret-range bug, because it is
    right for 0.2.x and silently wrong for 0.0.x.
    """
    low_minor = minor if minor is not None else 0
    low_patch = patch if patch is not None else 0
    low = Version(major, low_minor, low_patch, prerelease)
    if minor is None:
        # ^1.x or ^1 : anything with this major (or, for major 0, exactly 0).
        high = Version(major + 1, 0, 0) if major > 0 else Version(1, 0, 0)
        return (Comparator(">=", low), Comparator("<", high))
    if patch is None:
        # ^1.2.x
        if major > 0:
            high = Version(major + 1, 0, 0)
        elif minor > 0:
            high = Version(0, minor + 1, 0)
        else:
            high = Version(0, 1, 0)
        return (Comparator(">=", low), Comparator("<", high))
    if major > 0:
        high = Version(major + 1, 0, 0)
    elif minor > 0:
        high = Version(major, minor + 1, 0)
    else:
        high = Version(major, minor, patch + 1)
    return (Comparator(">=", low), Comparator("<", high))


def _tilde(
    major: int,
    minor: int | None,
    patch: int | None,
    prerelease: tuple[str, ...],
) -> tuple[Comparator, ...]:
    """``~1.2.3``: reasonably close - patch-level if a minor was given,
    minor-level if it was not.

    ``~1.2`` and ``~1.2.0`` are often assumed to mean the same thing and the
    spec actually distinguishes a bare ``~1.2`` (treated as ``~1.2.x``, so
    minor-level) from nothing at all like it for ``~1`` (major-level, same as
    caret with no minor).
    """
    low_minor = minor if minor is not None else 0
    low_patch = patch if patch is not None else 0
    low = Version(major, low_minor, low_patch, prerelease)
    if minor is None:
        return (Comparator(">=", low), Comparator("<", Version(major + 1, 0, 0)))
    return (Comparator(">=", low), Comparator("<", Version(major, minor + 1, 0)))


def _parse_hyphen(text: str) -> tuple[Comparator, ...]:
    """``1.2.3 - 2.3.4``: inclusive on both ends, with the usual x-range
    rules applied to each side independently.

    An open upper bound (``1.2.3 - 2.3``) means through the end of that minor,
    so the upper comparator must be built the same way an x-range's upper
    bound is - not simply "<=2.3.0", which would exclude 2.3.5.
    """
    left, right = (part.strip() for part in text.split(" - ", 1))
    low_match = _COMPARATOR.match(left)
    high_match = _COMPARATOR.match(right)
    if not low_match or not high_match or low_match.group("op") or high_match.group("op"):
        raise RangeError(f"{text!r} is not a valid hyphen range")
    low_major, low_minor, low_patch = _parse_partial(
        low_match.group("major"), low_match.group("minor"), low_match.group("patch")
    )
    high_major, high_minor, high_patch = _parse_partial(
        high_match.group("major"), high_match.group("minor"), high_match.group("patch")
    )
    low_prerelease = (
        tuple(low_match.group("prerelease").split("."))
        if low_match.group("prerelease")
        else ()
    )
    high_prerelease = (
        tuple(high_match.group("prerelease").split("."))
        if high_match.group("prerelease")
        else ()
    )
    low = Comparator(
        ">=",
        Version(
            low_major or 0, low_minor or 0, low_patch or 0, low_prerelease
        ),
    )
    high = _x_range("<=", high_major, high_minor, high_patch)[0] if (
        high_minor is None or high_patch is None
    ) else Comparator(
        "<=", Version(high_major, high_minor, high_patch, high_prerelease)
    )
    return (low, high)


@dataclass(frozen=True)
class Range:
    """A version range: an OR of comparator sets, each itself an AND.

    ``1.2.3 || ^2.0.0`` is satisfied by anything either half matches; within
    a half, every comparator must agree.
    """

    sets: tuple[tuple[Comparator, ...], ...]
    source: str = ""

    @classmethod
    def parse(cls, text: str) -> "Range":
        if not isinstance(text, str):
            raise RangeError(f"a range must be a string, not {type(text).__name__}")
        cleaned = text.strip()
        if not cleaned:
            raise RangeError("an empty string matches nothing and everything "
                              "ambiguously; use '*' to mean 'any version'")
        sets = tuple(
            _parse_hyphen(group) if " - " in group else _one_comparator_set(group)
            for group in (piece.strip() for piece in cleaned.split("||"))
        )
        return cls(sets=sets, source=cleaned)

    def test(self, version: Version | str) -> bool:
        """Whether ``version`` satisfies this range.

        A prerelease version only matches if some comparator set names a
        comparator version with the same major.minor.patch and a prerelease
        tag of its own - npm's rule, carried over because a range should not
        silently start matching versions explicitly marked not production
        ready.
        """
        target = version if isinstance(version, Version) else Version.parse(version)
        return any(self._set_matches(group, target) for group in self.sets)

    def _set_matches(
        self, comparators: tuple[Comparator, ...], target: Version
    ) -> bool:
        if not all(comparator.test(target) for comparator in comparators):
            return False
        if not target.prerelease:
            return True
        return any(
            comparator.version.prerelease
            and comparator.version.core() == target.core()
            for comparator in comparators
        )

    def __str__(self) -> str:
        return self.source


def satisfies(version: str, range_text: str) -> bool:
    """Convenience: ``satisfies("1.2.3", "^1.0.0")``."""
    return Range.parse(range_text).test(version)
