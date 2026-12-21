# semver-ranges

Parse, compare and satisfy semantic version ranges — caret, tilde, hyphen,
x-ranges, OR groups — checked against the semver.org specification's own
precedence sequence and node-semver's documented range semantics, not against
examples this code made up.

## Problem

Semver has two rules that look optional and are not, and both fail silently:

- **A prerelease sorts *below* the same release**, even though its tag sorts
  after nothing lexically: `1.0.0-alpha < 1.0.0`. Get this backwards and a
  range quietly starts treating an alpha build as the newest version.
- **Build metadata plays no role in precedence at all.** `1.0.0+a` and
  `1.0.0+b` are the *same* version. Treat them as different and a package
  manager reports phantom updates forever.

Ranges have their own trap: the `^0.x.y` family. `^1.2.3` means "anything
before 2.0.0" because major is the boundary — but `^0.2.3` means "anything
before 0.3.0" because for a 0.x release, minor is the boundary, and `^0.0.3`
means "only this exact patch" because nothing is promised below that. Treating
every `^0.x.y` the same as `^1.x.y` is the single most common caret-range bug.

## Install

```bash
pip install -e ".[dev]"
```

Requires Python 3.10+. No runtime dependencies.

## Usage

```python
from semver_ranges import Version, satisfies, max_satisfying, sort

satisfies("1.5.0", "^1.0.0")                 # True
satisfies("2.0.0-alpha.1", "^1.0.0")         # False - prereleases excluded by default
max_satisfying(["1.0.0", "1.2.0", "2.0.0"], "^1.0.0")   # Version('1.2.0')

Version.parse("1.0.0-alpha") < Version.parse("1.0.0")    # True
Version.parse("1.0.0+a") == Version.parse("1.0.0+b")     # True - build is ignored
```

### Supported range syntax

| Form | Meaning |
| --- | --- |
| `1.2.3` | exact version |
| `>=1.2.3 <2.0.0` | comparator set (AND) |
| `1.2.3 \|\| 2.0.0` | OR of comparator sets |
| `^1.2.3` | compatible-with (see the `^0.x.y` note below) |
| `~1.2.3` | reasonably close (patch-level; minor-level if patch omitted) |
| `1.2.x`, `1.x`, `*` | x-range |
| `1.2.3 - 2.3.4` | inclusive hyphen range |

## Decisions worth knowing

**Everything reduces to a comparator set before matching.** `^1.2.3`, `~1.2.x`
and `1.2.3 - 2.0.0` all desugar to `>=`/`<` pairs first; there is exactly one
matcher, tested once, and every shorthand inherits its correctness rather than
needing its own matching logic that could quietly disagree with the others.

**The `^0.x.y` family is handled by which component is the leftmost non-zero
one**, because that is the component semver's own compatibility promise is
about:

| Range | Meaning | Matches | Excludes |
| --- | --- | --- | --- |
| `^1.2.3` | up to next major | `1.9.9` | `2.0.0` |
| `^0.2.3` | up to next minor | `0.2.9` | `0.3.0` |
| `^0.0.3` | this patch only | — | `0.0.4` |

**Prereleases are excluded from a range by default** (npm's rule). `^1.2.3`
should not suddenly start matching `2.0.0-alpha.1` just because it technically
falls in the numeric window — that version is explicitly marked not ready. A
prerelease only satisfies a range when the range itself names a comparator
with the *same* `major.minor.patch` and a prerelease tag of its own:
`^1.2.3-beta` can match `1.2.3-beta.2`.

**A hyphen range's open upper bound means through the end of that component**,
not the literal zero of the next one: `1.2.3 - 2.3` matches `2.3.9` (through
the end of 2.3.x) and excludes `2.4.0` — built with the same x-range logic an
`<=1.2.x` comparator uses, not a bare `<=2.3.0`.

**Numeric prerelease identifiers compare numerically, alphanumeric ones
compare as strings, and numeric always sorts below alphanumeric.**
`1.0.0-9 < 1.0.0-alpha` even though `'9' < 'alpha'` is false lexically — the
spec requires numeric identifiers to be a different, always-lower kind of
thing.

## Architecture

| Module | Responsibility |
| --- | --- |
| `version.py` | Parsing and precedence comparison for one version. |
| `ranges.py` | Every range shorthand, desugared to comparator sets. |
| `select.py` | Picking the best match from a pool of candidates. |

```
src/semver_ranges/
    __init__.py  version.py  ranges.py  select.py
tests/
    test_version.py  test_ranges.py  test_select.py
```

## Tests

```bash
pytest
```

130 tests, mostly against external reference behaviour rather than
self-consistency:

- The full semver.org specification's own precedence example sequence,
  shuffled and re-sorted.
- Every range shorthand checked against node-semver's documented semantics,
  including the full `^0.x.y` family and the hyphen range's open-bound rule.
- 5,000 random versions round-tripped through `str()` and `parse()`.
- 4,000 random version/range pairs checked against an independently-derived
  comparator evaluation, to catch the matcher and the desugaring disagreeing
  with each other.

Bugs these caught:

- **The prerelease-identifier regex's alternation wasn't grouped**, so the
  `|` inside it spread across the entire named group instead of staying
  local — `1.2.3-rc.1+build.5` failed to parse at all, including the exact
  example from the specification's own grammar.
- **A bare wildcard (`*`, `x`) desugared to zero comparators**, which an
  earlier version of the parser rejected as "no comparators" instead of
  treating as the empty AND it actually is — "match everything."

And my own test for `^1.2.x` initially asserted the wrong boundary: with a
nonzero major, `^1.2.x` is still major-bounded (so `1.3.0` *is* included),
unlike `^1.2.3` where the patch is pinned. The code was right; my first
expectation for it wasn't.

## Known limitations

- **No build-metadata matching in ranges.** Per spec, build metadata plays no
  role in precedence, so a range cannot target it — this is correct, not a
  gap, but worth stating since some tools' ranges do something nonstandard
  here.
- **No caret ranges on prerelease-only partial versions** like `^1.2.3-0`
  interacting with x-ranges — that combination is undefined in most
  implementations and is refused here rather than guessed at.
- **Comparator sets inside an OR are not simplified or deduplicated.**
  `1.x || 1.x` parses as two identical sets rather than being collapsed to
  one; harmless for correctness, wasteful if ranges are compared structurally.
- **No "loose" parsing mode.** Some ecosystems' version strings
  (`1.2.3.4`, `1.2`) are accepted loosely by some tools; this library sticks to
  the specification plus the de facto `v` prefix.
- **~190,000 version-tests a second** in CPython. Fine for dependency
  resolution at install time; not meant for a hot loop checking millions of
  versions.

## License

MIT — see [LICENSE](LICENSE).
