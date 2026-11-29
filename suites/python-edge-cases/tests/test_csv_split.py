import pytest
from csv_split import split_line


def test_plain_fields():
    assert split_line("a,b,c") == ["a", "b", "c"]
    assert split_line("single") == ["single"]


def test_empty_line_and_empty_fields():
    assert split_line("") == [""]
    assert split_line(",") == ["", ""]
    assert split_line("a,") == ["a", ""]
    assert split_line(",a") == ["", "a"]
    assert split_line("a,,b") == ["a", "", "b"]
    assert split_line(",,") == ["", "", ""]


def test_quoted_separator():
    assert split_line('"a,b",c') == ["a,b", "c"]
    assert split_line('x,"a,b"') == ["x", "a,b"]
    assert split_line('"a,b"') == ["a,b"]


def test_escaped_quotes():
    assert split_line('"he said ""hi"""') == ['he said "hi"']
    assert split_line('"""",x') == ['"', "x"]
    assert split_line('"a""b",c') == ['a"b', "c"]


def test_quoted_empty_and_trailing_quoted():
    assert split_line('""') == [""]
    assert split_line('"",""') == ["", ""]
    assert split_line('a,""') == ["a", ""]
    assert split_line('"",a') == ["", "a"]
    assert split_line('"a",') == ["a", ""]


def test_whitespace_is_preserved_and_space_before_quote_is_literal():
    assert split_line(" a , b ") == [" a ", " b "]
    assert split_line(' "a",b') == [' "a"', "b"]
    assert split_line('"  a  ",b') == ["  a  ", "b"]


def test_quote_inside_unquoted_field_is_literal():
    assert split_line('a"b,c') == ['a"b', "c"]
    assert split_line('ab",c') == ['ab"', "c"]


def test_custom_separator():
    assert split_line("a;b,c;d", ";") == ["a", "b,c", "d"]
    assert split_line('"a;b";c', sep=";") == ["a;b", "c"]
    assert split_line("a\tb\t\tc", "\t") == ["a", "b", "", "c"]
    assert split_line("a|b|", "|") == ["a", "b", ""]


def test_newline_inside_quotes_is_kept():
    assert split_line('"a\nb",c') == ["a\nb", "c"]


@pytest.mark.parametrize("bad", ['"abc', '"a""', '"', 'a,"b', '"a"b', '"a"b,c', '"a" ,b', '"a"""b'])
def test_malformed_quotes_raise(bad):
    with pytest.raises(ValueError):
        split_line(bad)


@pytest.mark.parametrize("sep", ["", ",,", '"', "\n", "\r"])
def test_bad_separator_raises(sep):
    with pytest.raises(ValueError):
        split_line("a,b", sep)
