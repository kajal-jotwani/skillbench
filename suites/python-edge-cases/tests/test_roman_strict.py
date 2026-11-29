import pytest
from roman_strict import int_to_roman, roman_to_int


@pytest.mark.parametrize(
    "text,value",
    [
        ("I", 1),
        ("IV", 4),
        ("IX", 9),
        ("XL", 40),
        ("XC", 90),
        ("CD", 400),
        ("CM", 900),
        ("XIV", 14),
        ("MCMXCIV", 1994),
        ("MMXXIV", 2024),
        ("MMMCMXCIX", 3999),
        ("MMMDCCCLXXXVIII", 3888),
        ("MMM", 3000),
    ],
)
def test_valid_numerals(text, value):
    assert roman_to_int(text) == value


@pytest.mark.parametrize(
    "bad",
    [
        "IIII",
        "VV",
        "VX",
        "IC",
        "IL",
        "XM",
        "XD",
        "VL",
        "LC",
        "DM",
        "IIX",
        "XXXX",
        "CCCC",
        "MMMM",
        "IVI",
        "IXI",
        "XCX",
        "CMC",
        "IIV",
        "LL",
        "DD",
        "IVX",
        "VIV",
        "MCMM",
    ],
)
def test_non_canonical_forms_raise(bad):
    with pytest.raises(ValueError):
        roman_to_int(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        " ",
        " IV",
        "IV ",
        "IV\n",
        "iv",
        "Iv",
        "mcmxciv",
        "I V",
        "A",
        "IV1",
        chr(0x2163),
        chr(0x2160),
    ],
)
def test_garbage_raises(bad):
    with pytest.raises(ValueError):
        roman_to_int(bad)


def test_int_to_roman_known():
    assert int_to_roman(1) == "I"
    assert int_to_roman(4) == "IV"
    assert int_to_roman(1994) == "MCMXCIV"
    assert int_to_roman(3888) == "MMMDCCCLXXXVIII"
    assert int_to_roman(3999) == "MMMCMXCIX"
    assert int_to_roman(444) == "CDXLIV"


@pytest.mark.parametrize("bad", [0, -1, 4000, 10**6, 1.0, True, "5", None])
def test_int_to_roman_invalid_raises(bad):
    with pytest.raises(ValueError):
        int_to_roman(bad)


def test_round_trip_all_values():
    seen = set()
    for n in range(1, 4000):
        r = int_to_roman(n)
        assert roman_to_int(r) == n
        seen.add(r)
    assert len(seen) == 3999
