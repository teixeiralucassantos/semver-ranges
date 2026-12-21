"""Selecting a version from a pool - what a package manager actually does."""

import pytest

from semver_ranges import Version, max_satisfying, min_satisfying, sort, valid_range


POOL = ["0.9.0", "1.0.0", "1.2.3", "1.9.9", "2.0.0", "2.0.0-rc.1", "2.1.0"]


class TestMaxSatisfying:
    def test_the_highest_match_is_chosen(self):
        assert str(max_satisfying(POOL, "^1.0.0")) == "1.9.9"

    def test_no_match_gives_none(self):
        assert max_satisfying(POOL, ">=5.0.0") is None

    def test_prereleases_are_excluded_unless_named(self):
        assert str(max_satisfying(POOL, "^2.0.0")) == "2.1.0"

    def test_accepts_version_objects_as_candidates(self):
        candidates = [Version.parse(text) for text in POOL]
        assert str(max_satisfying(candidates, "^1.0.0")) == "1.9.9"

    def test_an_empty_pool_gives_none(self):
        assert max_satisfying([], "*") is None


class TestMinSatisfying:
    def test_the_lowest_match_is_chosen(self):
        assert str(min_satisfying(POOL, "^1.0.0")) == "1.0.0"

    def test_no_match_gives_none(self):
        assert min_satisfying(POOL, ">=5.0.0") is None

    def test_min_and_max_agree_on_a_single_match_range(self):
        result_min = min_satisfying(POOL, "1.2.3")
        result_max = max_satisfying(POOL, "1.2.3")
        assert result_min == result_max == Version.parse("1.2.3")


class TestSort:
    def test_ascending_by_default(self):
        ordered = sort(["2.0.0", "1.0.0", "1.5.0"])
        assert [str(v) for v in ordered] == ["1.0.0", "1.5.0", "2.0.0"]

    def test_descending(self):
        ordered = sort(["1.0.0", "2.0.0"], reverse=True)
        assert [str(v) for v in ordered] == ["2.0.0", "1.0.0"]

    def test_prereleases_sort_before_their_release(self):
        ordered = sort(["1.0.0", "1.0.0-alpha"])
        assert [str(v) for v in ordered] == ["1.0.0-alpha", "1.0.0"]

    def test_accepts_version_objects(self):
        versions = [Version.parse("2.0.0"), Version.parse("1.0.0")]
        assert [str(v) for v in sort(versions)] == ["1.0.0", "2.0.0"]


class TestValidRange:
    @pytest.mark.parametrize(
        "text", ["^1.2.3", "~1.2", "1.x", "1.2.3 - 2.0.0", "*", ">=1.0.0 <2.0.0"]
    )
    def test_valid_ranges(self, text):
        assert valid_range(text)

    @pytest.mark.parametrize("text", ["", "not a range", "^", "1.2.3 -"])
    def test_invalid_ranges(self, text):
        assert not valid_range(text)
