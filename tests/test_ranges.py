"""Range parsing and satisfaction, against node-semver's own documented
behaviour for each shorthand - these are the de facto reference semantics."""

import pytest

from semver_ranges import Range, RangeError, Version, satisfies


def check(range_text, matches, excludes):
    parsed = Range.parse(range_text)
    for version in matches:
        assert parsed.test(version), f"{range_text} should match {version}"
    for version in excludes:
        assert not parsed.test(version), f"{range_text} should exclude {version}"


class TestCaret:
    """^: compatible-with, where 'compatible' depends on which component is
    the leftmost non-zero one - the family of cases a naive implementation
    gets wrong for 0.x versions."""

    def test_normal_major(self):
        check("^1.2.3", ["1.2.3", "1.2.4", "1.9.9"], ["1.2.2", "2.0.0", "0.9.9"])

    def test_zero_major_nonzero_minor(self):
        """^0.2.3: the minor is the boundary here, not the major."""
        check("^0.2.3", ["0.2.3", "0.2.9"], ["0.3.0", "0.1.9", "0.2.2"])

    def test_zero_major_zero_minor(self):
        """^0.0.3: nothing is promised below patch; only this exact patch."""
        check("^0.0.3", ["0.0.3"], ["0.0.4", "0.0.2", "0.1.0"])

    def test_caret_with_partial_minor(self):
        """major is nonzero, so it is still the boundary: 1.3.0 is included,
        unlike ^1.2.3 where patch is fixed."""
        check("^1.2.x", ["1.2.0", "1.2.9", "1.3.0", "1.9.9"], ["1.1.9", "2.0.0"])

    def test_caret_zero_major_partial_minor(self):
        check("^0.2.x", ["0.2.0", "0.2.9"], ["0.3.0"])

    def test_caret_zero_major_zero_minor_partial_patch(self):
        check("^0.0.x", ["0.0.0", "0.0.9"], ["0.1.0"])

    def test_caret_with_only_major(self):
        check("^1", ["1.0.0", "1.9.9"], ["2.0.0", "0.9.9"])

    def test_caret_major_zero_only(self):
        check("^0", ["0.0.0", "0.9.9"], ["1.0.0"])

    def test_caret_with_prerelease(self):
        """^1.2.3-beta can match 1.2.3-beta.2 (same core, compatible tag) but
        not other 1.2.x releases' prereleases."""
        check("^1.2.3-beta", ["1.2.3-beta.2", "1.2.4"], ["1.2.3-alpha", "2.0.0"])


class TestTilde:
    """~: patch-level changes if a minor is given, minor-level if not."""

    def test_full_version(self):
        check("~1.2.3", ["1.2.3", "1.2.9"], ["1.3.0", "1.2.2"])

    def test_partial_minor(self):
        check("~1.2", ["1.2.0", "1.2.9"], ["1.3.0", "1.1.9"])

    def test_major_only(self):
        check("~1", ["1.0.0", "1.9.9"], ["2.0.0"])

    def test_tilde_arrow_alias(self):
        """~> is an alias some tools use for the same thing."""
        assert Range.parse("~>1.2.3").test("1.2.5")
        assert not Range.parse("~>1.2.3").test("1.3.0")


class TestXRange:
    def test_patch_wildcard(self):
        check("1.2.x", ["1.2.0", "1.2.9"], ["1.3.0", "1.1.9"])

    def test_minor_wildcard(self):
        check("1.x", ["1.0.0", "1.9.9"], ["2.0.0", "0.9.9"])

    def test_minor_wildcard_with_capital_x(self):
        check("1.X", ["1.0.0"], ["2.0.0"])

    def test_bare_star_matches_everything_stable(self):
        check("*", ["0.0.0", "1.2.3", "99.9.9"], [])

    def test_x_with_greater_than(self):
        """node-semver convention: '>1.2.x' means '>= the next minor'."""
        check(">1.2.x", ["1.3.0", "2.0.0"], ["1.2.9", "1.2.0"])

    def test_x_with_less_than(self):
        check("<1.2.x", ["1.1.9", "0.9.9"], ["1.2.0", "1.3.0"])


class TestHyphenRange:
    def test_full_versions_both_sides(self):
        check(
            "1.2.3 - 2.3.4",
            ["1.2.3", "1.2.9", "2.3.4"],
            ["1.2.2", "2.3.5"],
        )

    def test_open_upper_bound(self):
        """1.2.3 - 2.3 means through the end of 2.3, i.e. up to 2.4.0
        exclusive - not literally 2.3.0."""
        check("1.2.3 - 2.3", ["2.3.0", "2.3.9"], ["2.4.0"])

    def test_open_lower_bound(self):
        check("1.2 - 2.3.4", ["1.2.0", "1.9.9"], ["1.1.9"])

    def test_both_open(self):
        check("1 - 2", ["1.0.0", "2.9.9"], ["3.0.0", "0.9.9"])


class TestPlainComparators:
    def test_exact_version(self):
        check("1.2.3", ["1.2.3"], ["1.2.4", "1.2.2"])

    def test_greater_than(self):
        check(">1.2.3", ["1.2.4", "2.0.0"], ["1.2.3", "1.2.2"])

    def test_greater_or_equal(self):
        check(">=1.2.3", ["1.2.3", "1.2.4"], ["1.2.2"])

    def test_less_than(self):
        check("<2.0.0", ["1.9.9"], ["2.0.0", "2.0.1"])

    def test_less_or_equal(self):
        check("<=2.0.0", ["2.0.0", "1.9.9"], ["2.0.1"])

    def test_several_comparators_and_together(self):
        check(">=1.2.3 <2.0.0", ["1.2.3", "1.9.9"], ["1.2.2", "2.0.0"])

    def test_with_explicit_equals(self):
        check("=1.2.3", ["1.2.3"], ["1.2.4"])


class TestOr:
    def test_either_set_matches(self):
        check("1.2.3 || 2.0.0", ["1.2.3", "2.0.0"], ["1.5.0", "3.0.0"])

    def test_or_of_ranges(self):
        check("<1.0.0 || >=2.0.0", ["0.9.0", "2.0.0", "3.0.0"], ["1.0.0", "1.5.0"])

    def test_three_way_or(self):
        check("1.0.0 || 2.0.0 || 3.0.0", ["1.0.0", "2.0.0", "3.0.0"], ["1.5.0"])


class TestPrereleaseExclusion:
    """npm's rule: a prerelease only satisfies a range when the range itself
    names a comparator with the same major.minor.patch and its own
    prerelease tag. Getting this wrong means a range written before any
    prerelease existed suddenly starts matching one."""

    def test_a_caret_range_excludes_unrelated_prereleases(self):
        assert not satisfies("2.0.0-alpha.1", "^1.0.0")
        assert not satisfies("1.5.0-beta", "^1.0.0")

    def test_a_wildcard_still_excludes_prereleases(self):
        assert not satisfies("1.0.0-alpha", "*")

    def test_a_range_naming_a_prerelease_can_match_one_with_the_same_core(self):
        assert satisfies("1.2.3-beta.2", ">=1.2.3-beta <1.3.0")

    def test_a_range_naming_a_prerelease_excludes_a_different_core(self):
        assert not satisfies("1.2.4-beta", ">=1.2.3-beta <1.3.0")

    def test_the_plain_version_1_2_3_dash_beta_as_a_comparator(self):
        assert satisfies("1.2.3-beta", "1.2.3-beta")
        assert not satisfies("1.2.3-beta.1", "1.2.3-beta")


class TestInvalidRanges:
    @pytest.mark.parametrize(
        "bad",
        ["", "not a range", "^", "~", ">=", "1.2.3 -", "- 1.2.3", ">1.2.3 <"],
    )
    def test_refused(self, bad):
        with pytest.raises(RangeError):
            Range.parse(bad)

    def test_a_non_string_is_refused(self):
        with pytest.raises(RangeError, match="must be a string"):
            Range.parse(1.0)


class TestComparatorRendering:
    def test_str_of_a_simple_range(self):
        assert str(Range.parse("^1.2.3")) == "^1.2.3"

    def test_comparator_str_omits_equals_prefix(self):
        from semver_ranges.ranges import Comparator

        comparator = Comparator("=", Version.parse("1.2.3"))
        assert str(comparator) == "1.2.3"

    def test_comparator_str_keeps_other_operators(self):
        from semver_ranges.ranges import Comparator

        comparator = Comparator(">=", Version.parse("1.2.3"))
        assert str(comparator) == ">=1.2.3"


class TestAcceptsVersionObjectsToo:
    def test_test_accepts_a_version_instance(self):
        parsed = Range.parse("^1.0.0")
        assert parsed.test(Version.parse("1.5.0"))
        assert not parsed.test(Version.parse("2.0.0"))
