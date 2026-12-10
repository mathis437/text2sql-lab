from text2sql.compare import diagnose, results_match


def test_column_names_and_numeric_type_are_ignored():
    assert results_match([(3,)], [(3.0,)])


def test_rounding_to_two_decimals():
    assert results_match([(1.234,)], [(1.23,)])
    assert not results_match([(1.234,)], [(1.25,)])


def test_row_order_matters_only_when_ordered():
    a, b = [(1, "x"), (2, "y")], [(2, "y"), (1, "x")]
    assert results_match(a, b, ordered=False)
    assert not results_match(a, b, ordered=True)
    assert diagnose(a, b, ordered=True) == "wrong_order"


def test_column_order_is_ignored():
    assert results_match([("a", 1)], [(1, "a")])


def test_extra_or_missing_rows_and_columns_are_wrong():
    assert not results_match([(1,), (2,)], [(1,)])
    assert not results_match([(1,)], [(1,), (2,)])
    assert not results_match([(1,)], [(1, 2)])
    assert diagnose([(1,), (2,)], [(1,)]) == "wrong_row_count"
    assert diagnose([(1, 2)], [(1,)]) == "wrong_column_count"


def test_strings_are_exact_after_trim():
    assert results_match([("Rock",)], [(" Rock ",)])
    assert not results_match([("Rock",)], [("rock",)])


def test_month_text_is_not_month_number():
    assert not results_match([(1, 10.0)], [("01", 10.0)])


def test_null_matches_null_only():
    assert results_match([(None,)], [(None,)])
    assert not results_match([(None,)], [(0,)])
