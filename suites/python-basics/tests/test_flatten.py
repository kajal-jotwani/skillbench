from flatten import flatten


def test_already_flat():
    assert flatten([1, 2, 3]) == [1, 2, 3]


def test_one_level():
    assert flatten([1, [2, 3], 4]) == [1, 2, 3, 4]


def test_deep_nesting():
    assert flatten([1, [2, [3, [4, [5]]]]]) == [1, 2, 3, 4, 5]


def test_empty_lists():
    assert flatten([]) == []
    assert flatten([[], [[]], [1, []]]) == [1]


def test_strings_and_tuples_not_expanded():
    assert flatten(["ab", ["cd", (1, 2)]]) == ["ab", "cd", (1, 2)]


def test_input_not_modified():
    data = [1, [2, [3]]]
    flatten(data)
    assert data == [1, [2, [3]]]
