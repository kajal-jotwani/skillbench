import pytest
from chunk_list import chunk_list


def test_even_split():
    assert chunk_list([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_remainder():
    assert chunk_list([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]


def test_size_larger_than_list():
    assert chunk_list([1, 2], 5) == [[1, 2]]


def test_empty():
    assert chunk_list([], 3) == []


def test_input_not_modified():
    items = [1, 2, 3]
    chunk_list(items, 2)
    assert items == [1, 2, 3]


def test_bad_size():
    for bad in (0, -1):
        with pytest.raises(ValueError):
            chunk_list([1, 2, 3], bad)
