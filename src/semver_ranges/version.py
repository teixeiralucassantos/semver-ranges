"""Semantic versions, per the semver 2.0.0 specification.

**Precedence is not comparison.** `1.0.0-alpha` has a prerelease tag, and the
spec is explicit that a version with one has *lower* precedence than the same
version without one, even though `-alpha` sorts after nothing lexically. Build
metadata (`+build.1`) is the opposite: the spec says it is **ignored** for
precedence entirely, so `1.0.0+a` and `1.0.0+b` are equal versions that merely
render differently. Getting either of these backwards is the single most
common semver bug, and it is silent - both versions parse fine, and the wrong
answer only shows up when a range decides a package the author marked as a
pre-release is "newer" than a stable one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator

__all__ = ["Version", "VersionError"]


class VersionError(ValueError):
    """A string that is not a valid semver version."""


#: From the semver.org specification's own regular expression, split into
#: named groups rather than used as one block, because the places this
#: library needs to inspect - is there a prerelease, is there build metadata -
#: are exactly the named groups.
_NUMERIC = r"0|[1-9]\d*"
_PRERELEASE_ID = r"(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
_BUILD_ID = r"[0-9a-zA-Z-]+"

_PATTERN = re.compile(
    rf"""
    ^
    (?P<major>{_NUMERIC})
    \.
    (?P<minor>{_NUMERIC})
    \.
    (?P<patch>{_NUMERIC})
    (?:-(?P<prerelease>{_PRERELEASE_ID}(?:\.{_PRERELEASE_ID})*))?
    (?:\+(?P<build>{_BUILD_ID}(?:\.{_BUILD_ID})*))?
    $
    """,
    re.VERBOSE,
)


def _prerelease_key(identifiers: tuple[str, ...]) -> tuple:
    """A sort key implementing the spec's prerelease comparison rule.

    Numeric identifiers compare numerically and are always lower than
    alphanumeric ones, which compare as strings (ASCII order). Getting the
    "numeric always lower" part backwards is easy: '9' < 'alpha'
    lexicographically is false, but the spec requires it to be true.
    """
    key = []
    for identifier in identifiers:
        if identifier.isdigit():
            key.append((0, int(identifier), ""))
        else:
            key.append((1, 0, identifier))
    return tuple(key)


@dataclass(frozen=True, repr=False)
class Version:
    """A parsed semantic version: major.minor.patch[-prerelease][+build]."""

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("major", "minor", "patch"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise VersionError(
                    f"{name} must be a non-negative integer, got {value!r}"
                )

    @classmethod
    def parse(cls, text: str) -> "Version":
        """Parse ``"1.2.3-rc.1+build.5"`` and its relatives.

        A leading ``v`` (as in ``v1.2.3``, extremely common in the wild and
        not part of the spec) is stripped before matching, since refusing it
        would make this unusable on the majority of real-world version
        strings for a purity the spec does not even ask for.
        """
        if not isinstance(text, str):
            raise VersionError(
                f"a version must be a string, not {type(text).__name__}"
            )
        stripped = text.strip()
        if stripped.startswith(("v", "V")):
            stripped = stripped[1:]
        match = _PATTERN.match(stripped)
        if not match:
            raise VersionError(
                f"{text!r} is not a valid semantic version; expected "
                "major.minor.patch, optionally with -prerelease and/or "
                "+build (see semver.org)"
            )
        prerelease = (
            tuple(match.group("prerelease").split("."))
            if match.group("prerelease")
            else ()
        )
        build = (
            tuple(match.group("build").split(".")) if match.group("build") else ()
        )
        return cls(
            major=int(match.group("major")),
            minor=int(match.group("minor")),
            patch=int(match.group("patch")),
            prerelease=prerelease,
            build=build,
        )

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    @property
    def is_stable(self) -> bool:
        """Whether this is a release the spec considers production-ready.

        0.y.z versions are explicitly "anything may change at any time" in
        the spec, so they are not stable even without a prerelease tag.
        """
        return not self.prerelease and self.major > 0

    def core(self) -> "Version":
        """Just major.minor.patch, with prerelease and build stripped."""
        return Version(self.major, self.minor, self.patch)

    def without_build(self) -> "Version":
        """This version with build metadata removed.

        Build metadata does not affect precedence at all, so two versions
        that differ only in it are the *same* version for comparison - this
        is the normal form that makes that explicit and checkable.
        """
        return Version(self.major, self.minor, self.patch, self.prerelease)

    def bump_major(self) -> "Version":
        return Version(self.major + 1, 0, 0)

    def bump_minor(self) -> "Version":
        return Version(self.major, self.minor + 1, 0)

    def bump_patch(self) -> "Version":
        return Version(self.major, self.minor, self.patch + 1)

    def _precedence_key(self) -> tuple:
        """The sort key implementing semver precedence.

        A version with no prerelease must sort *above* the same version with
        one, which is why the flag is inverted here: ``not self.prerelease``
        is True (1) for a release and False (0) for a prerelease, and False
        sorts first.
        """
        return (
            self.major,
            self.minor,
            self.patch,
            not self.prerelease,
            _prerelease_key(self.prerelease) if self.prerelease else (),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        # Build metadata is excluded from precedence by the spec, and
        # therefore from equality: 1.0.0+a and 1.0.0+b are the same version.
        return self._precedence_key() == other._precedence_key()

    def __hash__(self) -> int:
        return hash(self._precedence_key())

    def __lt__(self, other: "Version") -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._precedence_key() < other._precedence_key()

    def __le__(self, other: "Version") -> bool:
        return self == other or self < other

    def __gt__(self, other: "Version") -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return other < self

    def __ge__(self, other: "Version") -> bool:
        return self == other or self > other

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + ".".join(self.build)
        return text

    def __iter__(self) -> Iterator[int]:
        return iter((self.major, self.minor, self.patch))

    def __repr__(self) -> str:
        return f"Version({str(self)!r})"
