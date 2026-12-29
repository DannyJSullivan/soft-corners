import pytest

from inventory.rules import COLUMNS, Screen, arrange, many_lines, one_line, serial_text, settle_grading, sku_text


@pytest.mark.parametrize(
    ("skus", "text"),
    [
        ([], ""),
        ([None, None], ""),
        (["PD25-003"], "PD25-003"),
        (["PD25-010", "PD25-008", "PD25-009"], "PD25-008 to 010"),
        (["PD-9", "PD-10"], "PD-9 to 10"),
        (["A-099", "A-100", None], "A-099 to 100"),
        (["7", "8"], "7 to 8"),
        (["A1", "A3"], "A1, A3"),
        (["A01", "A2"], "A01, A2"),  # written differently, so not one after the other
        (["box/red", "A1", "A2", "Z9", "B 4"], "A1 to 2, B 4 and 2 more"),
    ],
)
def test_the_skus_of_a_line(skus, text):
    assert sku_text(skus) == text


@pytest.mark.parametrize(
    ("serials", "print_run", "text"),
    [([], 50, ""), ([23], 50, "23/50"), ([23, None, 7], 50, "7/50, 23/50"), ([4], None, "4"), ([3, 1, 2], 5, "1/5, 2/5 and 1 more")],
)  # fmt: skip
def test_the_serial_numbers_of_a_line(serials, print_run, text):
    assert serial_text(serials, print_run) == text


@pytest.mark.parametrize("screen", Screen)
def test_columns_start_with_the_sku_on(screen):
    columns = arrange(None, screen)

    assert "sku" in [column.key for column in columns if column.shown]
    assert {column.key for column in columns} == set(COLUMNS)


def test_chosen_columns_come_first_in_their_own_order():
    columns = arrange(["team", "sku", "team", "a column that was dropped"], Screen.DESKTOP)

    assert [column.key for column in columns if column.shown] == ["team", "sku"]
    assert [column.key for column in columns][:3] == ["team", "sku", "number"]
    assert len(columns) == len(COLUMNS)
    assert not any(column.shown for column in arrange([], Screen.PHONE))


@pytest.mark.parametrize(
    ("changes", "settled"),
    [
        ({"grade_id": 1}, {"grade_id": 1, "condition": None}),
        ({"condition": "poor"}, {"condition": "poor", "grade_id": None, "cert_number": None}),
        ({"grade_id": None}, {"grade_id": None, "cert_number": None}),
        ({"notes": "x"}, {"notes": "x"}),
        ({"condition": None}, {"condition": None}),
    ],
)
def test_a_card_is_graded_or_raw(changes, settled):
    assert settle_grading(changes) == settled


def test_what_is_typed_is_tidied():
    assert one_line("  Binder \t 1\n\0") == "Binder 1"
    assert many_lines(" a\n b\0 ") == "a\n b"
