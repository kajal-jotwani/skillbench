from itertools import pairwise

import pytest
from version_cmp import compare_versions

SPEC_ORDER = [
    "1.0.0-alpha",
    "1.0.0-alpha.1",
    "1.0.0-alpha.beta",
    "1.0.0-beta",
    "1.0.0-beta.2",
    "1.0.0-beta.11",
    "1.0.0-rc.1",
    "1.0.0",
    "2.0.0",
    "2.1.0",
    "2.1.1",
]


def test_spec_ordering_chain():
    for lo, hi in pairwise(SPEC_ORDER):
        assert compare_versions(lo, hi) == -1
        assert compare_versions(hi, lo) == 1
        assert compare_versions(lo, lo) == 0


def test_all_pairs_consistent():
    for i, a in enumerate(SPEC_ORDER):
        for j, b in enumerate(SPEC_ORDER):
            assert compare_versions(a, b) == (i > j) - (i < j)


def test_numeric_not_lexical():
    assert compare_versions("1.10.0", "1.9.0") == 1
    assert compare_versions("1.0.10", "1.0.9") == 1
    assert compare_versions("10.0.0", "9.99.99") == 1
    assert compare_versions("1.0.0-rc.10", "1.0.0-rc.9") == 1


def test_huge_numbers():
    assert compare_versions("1.0.99999999999999999999", "1.0.99999999999999999998") == 1
    assert compare_versions("1.0.0-99999999999999999999", "1.0.0-9999999999999999999") == 1


def test_build_metadata_ignored():
    assert compare_versions("1.0.0+build1", "1.0.0+build2") == 0
    assert compare_versions("1.0.0+001", "1.0.0") == 0
    assert compare_versions("1.0.0-alpha+x", "1.0.0-alpha") == 0
    assert compare_versions("1.0.0-alpha+zzz", "1.0.0-beta+aaa") == -1
    assert compare_versions("1.0.0+a.b-c", "1.0.0") == 0


def test_numeric_identifier_lower_than_alphanumeric():
    assert compare_versions("1.0.0-1", "1.0.0-a") == -1
    assert compare_versions("1.0.0-9", "1.0.0-0a") == -1
    assert compare_versions("1.0.0-alpha.1", "1.0.0-alpha.a") == -1
    assert compare_versions("1.0.0-2", "1.0.0-10") == -1


def test_ascii_ordering_of_alphanumerics():
    assert compare_versions("1.0.0-Alpha", "1.0.0-alpha") == -1
    assert compare_versions("1.0.0-a-b", "1.0.0-a") == 1
    assert compare_versions("1.0.0-alpha-1", "1.0.0-alpha.1") == 1
    assert compare_versions("1.0.0-0a", "1.0.0-0b") == -1


def test_longer_prerelease_wins_when_prefix_equal():
    assert compare_versions("1.0.0-a.b.c", "1.0.0-a.b") == 1
    assert compare_versions("1.0.0-a.b", "1.0.0-a.b.0") == -1


def test_zero_identifier_valid():
    assert compare_versions("0.0.0", "0.0.0-0") == 1
    assert compare_versions("0.0.1", "0.1.0") == -1


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "1",
        "1.0",
        "1.0.0.0",
        "01.0.0",
        "1.00.0",
        "1.0.00",
        "v1.0.0",
        " 1.0.0",
        "1.0.0 ",
        "1.0.0-",
        "1.0.0+",
        "1.0.0-01",
        "1.0.0-alpha.01",
        "1.0.0-a..b",
        "1.0.0-.a",
        "1.0.0-a.",
        "1.0.0+a..b",
        "1.0.0-a_b",
        "1.0.0-" + chr(0x3B1),
        "-1.0.0",
        "1.-1.0",
        "1.0.0-a+b+c",
        "1.0.0+" + chr(0xE9),
    ],
)
def test_invalid_versions_raise(bad):
    with pytest.raises(ValueError):
        compare_versions(bad, "1.0.0")
    with pytest.raises(ValueError):
        compare_versions("1.0.0", bad)
