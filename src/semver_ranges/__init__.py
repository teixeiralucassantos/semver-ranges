"""Parse, compare and satisfy semantic version ranges."""

from .ranges import Comparator, Range, RangeError, satisfies
from .select import max_satisfying, min_satisfying, sort, valid_range
from .version import Version, VersionError

__version__ = "0.1.0"

__all__ = [
    "Comparator",
    "Range",
    "RangeError",
    "Version",
    "VersionError",
    "max_satisfying",
    "min_satisfying",
    "satisfies",
    "sort",
    "valid_range",
]
