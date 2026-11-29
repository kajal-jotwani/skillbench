from word_frequency import word_frequency


def test_basic_counts():
    assert word_frequency("a b a") == [("a", 2), ("b", 1)]


def test_case_insensitive():
    assert word_frequency("The the THE cat") == [("the", 3), ("cat", 1)]


def test_punctuation_ignored():
    assert word_frequency("Hello, world! Hello.") == [("hello", 2), ("world", 1)]


def test_tie_broken_alphabetically():
    assert word_frequency("pear apple fig apple pear fig") == [
        ("apple", 2),
        ("fig", 2),
        ("pear", 2),
    ]


def test_empty_and_no_words():
    assert word_frequency("") == []
    assert word_frequency("123 !!!") == []
