"""Version parsing and precedence, against the semver.org specification."""

import pytest

from semver_ranges import Version, VersionError


class TestParsing:
    @pytest.mark.parametrize(
        "text,major,minor,patch,prerelease,build",
        [
            ("1.2.3", 1, 2, 3, (), ()),
            ("0.0.0", 0, 0, 0, (), ()),
            ("1.2.3-alpha", 1, 2, 3, ("alpha",), ()),
            ("1.2.3-alpha.1", 1, 2, 3, ("alpha", "1"), ()),
            ("1.2.3-0.3.7", 1, 2, 3, ("0", "3", "7"), ()),
            ("1.2.3+build.5", 1, 2, 3, (), ("build", "5")),
            ("1.2.3-beta+exp.sha.5114f85", 1, 2, 3, ("beta",),
             ("exp", "sha", "5114f85")),
            ("v1.2.3", 1, 2, 3, (), ()),
            ("V1.2.3", 1, 2, 3, (), ()),
            ("  1.2.3  ", 1, 2, 3, (), ()),
        ],
    )
    def test_each_form(self, text, major, minor, patch, prerelease, build):
        version = Version.parse(text)
        assert (version.major, version.minor, version.patch) == (major, minor, patch)
        assert version.prerelease == prerelease
        assert version.build == build

    @pytest.mark.parametrize(
        "bad",
        [
            "1.2", "1", "1.2.3.4", "01.2.3", "1.02.3", "1.2.03",
            "1.2.3-", "1.2.3-.", "1.2.3+", "abc", "", "-1.2.3",
            "1.-2.3", "1.2.-3", "1.2.3-alpha_beta", "1.2.3+build!",
        ],
    )
    def test_invalid_strings_are_refused(self, bad):
        with pytest.raises(VersionError):
            Version.parse(bad)

    def test_leading_zeros_in_a_prerelease_numeric_identifier_are_refused(self):
        """The spec: a numeric identifier must not have leading zeros, even
        though an alphanumeric one may contain any digits."""
        with pytest.raises(VersionError):
            Version.parse("1.2.3-01")

    def test_a_non_string_is_refused(self):
        with pytest.raises(VersionError, match="must be a string"):
            Version.parse(1.2)

    def test_direct_construction_validates_too(self):
        with pytest.raises(VersionError):
            Version(-1, 0, 0)

    def test_a_boolean_component_is_refused(self):
        with pytest.raises(VersionError):
            Version(True, 0, 0)


class TestStringRoundTrip:
    @pytest.mark.parametrize(
        "text",
        ["1.2.3", "1.2.3-alpha.1", "1.2.3+build.5", "1.2.3-beta+exp.sha.1"],
    )
    def test_str_reproduces_the_input(self, text):
        assert str(Version.parse(text)) == text

    def test_a_leading_v_is_not_reproduced(self):
        assert str(Version.parse("v1.2.3")) == "1.2.3"


class TestPrecedence:
    """Against the semver.org specification's own example sequence."""

    OFFICIAL_SEQUENCE = [
        "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
        "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0",
    ]

    def test_the_official_sequence_sorts_correctly(self):
        versions = [Version.parse(text) for text in self.OFFICIAL_SEQUENCE]
        assert sorted(versions) == versions

    def test_the_official_sequence_shuffled_still_sorts_correctly(self):
        import random

        versions = [Version.parse(text) for text in self.OFFICIAL_SEQUENCE]
        shuffled = versions[:]
        random.Random(1).shuffle(shuffled)
        assert sorted(shuffled) == versions

    def test_a_prerelease_has_lower_precedence_than_the_same_release(self):
        """The single most common semver bug: a version with a prerelease tag
        does not sort after the plain version just because the tag's text
        sorts after nothing."""
        assert Version.parse("1.0.0-alpha") < Version.parse("1.0.0")

    def test_build_metadata_is_ignored_for_precedence(self):
        """The spec is explicit that build metadata plays no role at all."""
        assert Version.parse("1.0.0+build.1") == Version.parse("1.0.0+build.2")
        assert not (Version.parse("1.0.0+a") < Version.parse("1.0.0+b"))
        assert not (Version.parse("1.0.0+a") > Version.parse("1.0.0+b"))

    def test_numeric_prerelease_identifiers_compare_numerically(self):
        """Not lexically: '9' must sort before '10'."""
        assert Version.parse("1.0.0-9") < Version.parse("1.0.0-10")

    def test_numeric_identifiers_always_sort_before_alphanumeric_ones(self):
        """'9' < 'alpha' lexicographically is false; the spec requires it to
        be true anyway, because numeric identifiers are a different kind of
        thing from alphanumeric ones."""
        assert Version.parse("1.0.0-9") < Version.parse("1.0.0-alpha")

    def test_a_larger_set_of_identifiers_has_higher_precedence(self):
        """When all shared identifiers are equal, more identifiers wins -
        alpha.1 is 'more specified' than alpha."""
        assert Version.parse("1.0.0-alpha") < Version.parse("1.0.0-alpha.1")

    def test_major_minor_patch_dominate_prerelease(self):
        assert Version.parse("1.0.0-zzzzz") < Version.parse("1.0.1-aaaaa")

    def test_equal_versions_compare_equal(self):
        assert Version.parse("1.2.3") == Version.parse("1.2.3")

    def test_ordering_operators_are_consistent(self):
        a, b = Version.parse("1.0.0"), Version.parse("2.0.0")
        assert a < b and b > a and a <= b and b >= a and a != b

    def test_sorting_by_precedence_ignores_build_but_keeps_distinct_objects(self):
        """Two versions equal in precedence can still differ in build, and
        sorting must not silently merge or drop either."""
        versions = [Version.parse("1.0.0+b"), Version.parse("1.0.0+a")]
        ordered = sorted(versions)
        assert {str(v) for v in ordered} == {"1.0.0+b", "1.0.0+a"}

    def test_comparison_with_a_non_version_is_not_implemented(self):
        with pytest.raises(TypeError):
            Version.parse("1.0.0") < "1.0.0"


class TestProperties:
    def test_is_prerelease(self):
        assert Version.parse("1.0.0-alpha").is_prerelease
        assert not Version.parse("1.0.0").is_prerelease

    def test_is_stable(self):
        """0.y.z is never stable, per the spec's 'anything may change'."""
        assert Version.parse("1.0.0").is_stable
        assert not Version.parse("0.9.0").is_stable
        assert not Version.parse("1.0.0-alpha").is_stable

    def test_core_strips_prerelease_and_build(self):
        core = Version.parse("1.2.3-alpha+build").core()
        assert str(core) == "1.2.3"

    def test_without_build_keeps_prerelease(self):
        stripped = Version.parse("1.2.3-alpha+build").without_build()
        assert str(stripped) == "1.2.3-alpha"

    def test_bump_major_resets_minor_and_patch(self):
        assert str(Version.parse("1.2.3").bump_major()) == "2.0.0"

    def test_bump_minor_resets_patch(self):
        assert str(Version.parse("1.2.3").bump_minor()) == "1.3.0"

    def test_bump_patch(self):
        assert str(Version.parse("1.2.3").bump_patch()) == "1.2.4"

    def test_iteration_gives_the_core_triple(self):
        assert tuple(Version.parse("1.2.3-alpha")) == (1, 2, 3)


class TestHashing:
    def test_versions_equal_in_precedence_hash_equal(self):
        """Required because __eq__ ignores build metadata - if the hashes
        disagreed, equal versions could occupy different slots in a set."""
        a, b = Version.parse("1.0.0+a"), Version.parse("1.0.0+b")
        assert a == b
        assert hash(a) == hash(b)

    def test_a_set_deduplicates_by_precedence(self):
        versions = {Version.parse("1.0.0+a"), Version.parse("1.0.0+b")}
        assert len(versions) == 1
