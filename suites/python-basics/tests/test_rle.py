from rle import rle_encode


def test_basic():
    assert rle_encode("aaabcc") == "3a1b2c"


def test_empty():
    assert rle_encode("") == ""


def test_single_char():
    assert rle_encode("x") == "1x"


def test_no_repeats():
    assert rle_encode("abc") == "1a1b1c"


def test_long_run_over_nine():
    assert rle_encode("a" * 12) == "12a"


def test_case_sensitive_and_spaces():
    assert rle_encode("aAa  ") == "1a1A1a2 "
