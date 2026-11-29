from slugify import slugify


def test_simple():
    assert slugify("Hello World") == "hello-world"


def test_punctuation_runs_collapse():
    assert slugify("Hello,   World!!  Again") == "hello-world-again"


def test_strip_edges():
    assert slugify("  --Hello--  ") == "hello"


def test_digits_kept():
    assert slugify("Python 3.11 release") == "python-3-11-release"


def test_empty_and_symbols_only():
    assert slugify("") == ""
    assert slugify("!!! ???") == ""


def test_already_slug():
    assert slugify("already-a-slug") == "already-a-slug"
