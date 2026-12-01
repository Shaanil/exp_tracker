from datetime import date

import pytest

from src.tracker.importer import parse_amount, parse_csv, parse_date

CATEGORIES = ["Food", "Transport", "Bills", "Other"]
HEADER = "date,category,amount,type,note\n"


# ---------- parse_amount ----------


@pytest.mark.parametrize(
    "text, cents",
    [
        ("12.50", 1250),
        ("0.10", 10),
        ("1,200.00", 120000),
        ("19.99", 1999),
        ("0.29", 29),
        ("1.15", 115),
        ("8.20", 820),
        ("5", 500),
        ("0", 0),
        (" 12.50 ", 1250),
        ("1,2,3", 12300),
    ],
)
def test_parse_amount_valid(text, cents):
    result = parse_amount(text)
    assert result == cents
    assert isinstance(result, int)  # SQLite cannot store Decimal or float cents


@pytest.mark.parametrize(
    "text",
    ["", "abc", "12.345", "12.999", "0.001", "-5", "1e3", "nan", "inf", "12.", ".5"],
)
def test_parse_amount_invalid(text):
    with pytest.raises(ValueError):
        parse_amount(text)


# ---------- parse_date ----------


def test_parse_date_valid():
    assert parse_date("01-11-2026") == date(2026, 11, 1)
    assert parse_date(" 29-02-2028 ") == date(2028, 2, 29)


@pytest.mark.parametrize("text", ["2026-11-01", "31-02-2026", "01/11/2026", "", "abc"])
def test_parse_date_invalid(text):
    with pytest.raises(ValueError):
        parse_date(text)


# ---------- parse_csv ----------


def test_valid_file_returns_all_rows_and_no_errors():
    text = (
        HEADER
        + "01-11-2026,Food,12.50,expense,Lunch\n02-11-2026,Bills,1200.00,expense,Rent\n"
    )
    rows, errors = parse_csv(text, CATEGORIES)
    assert errors == []
    assert rows == [
        {
            "date": date(2026, 11, 1),
            "category": "Food",
            "amount_cents": 1250,
            "note": "Lunch",
        },
        {
            "date": date(2026, 11, 2),
            "category": "Bills",
            "amount_cents": 120000,
            "note": "Rent",
        },
    ]


def test_refund_is_stored_as_negative_cents():
    rows, errors = parse_csv(
        HEADER + "03-11-2026,Food,25.00,refund,Returned\n", CATEGORIES
    )
    assert errors == []
    assert rows[0]["amount_cents"] == -2500


def test_type_is_case_insensitive():
    rows, errors = parse_csv(HEADER + "03-11-2026,Food,1.00, REFUND ,x\n", CATEGORIES)
    assert errors == []
    assert rows[0]["amount_cents"] == -100


def test_unknown_category_becomes_other():
    rows, errors = parse_csv(HEADER + "01-11-2026,Gadgets,5.00,expense,x\n", CATEGORIES)
    assert errors == []
    assert rows[0]["category"] == "Other"


def test_category_matching_ignores_case_and_spaces():
    rows, _ = parse_csv(HEADER + "01-11-2026, food ,5.00,expense,x\n", CATEGORIES)
    assert rows[0]["category"] == "Food"


def test_bad_date_reports_line_number():
    text = HEADER + "01-11-2026,Food,1.00,expense,a\n2026-11-02,Food,1.00,expense,b\n"
    _, errors = parse_csv(text, CATEGORIES)
    assert len(errors) == 1
    assert errors[0].startswith("Line 3:")
    assert "date" in errors[0]


def test_all_errors_are_reported_not_just_the_first():
    text = HEADER + "01-11-2026,Food,abc,expense,a\n01-11-2026,Food,1.00,gift,b\n"
    _, errors = parse_csv(text, CATEGORIES)
    assert len(errors) == 2
    assert errors[0].startswith("Line 2:")
    assert errors[1].startswith("Line 3:")


def test_wrong_header_is_rejected():
    rows, errors = parse_csv("date,amount\n01-11-2026,5\n", CATEGORIES)
    assert rows == []
    assert errors and errors[0].startswith("Line 1:")


def test_empty_file_is_rejected():
    rows, errors = parse_csv("", CATEGORIES)
    assert rows == []
    assert errors


def test_header_only_file_is_rejected():
    rows, errors = parse_csv(HEADER, CATEGORIES)
    assert rows == []
    assert errors == ["File contains no expenses"]


def test_blank_lines_are_ignored():
    text = HEADER + "01-11-2026,Food,1.00,expense,a\n\n02-11-2026,Food,2.00,expense,b\n"
    rows, errors = parse_csv(text, CATEGORIES)
    assert errors == []
    assert len(rows) == 2


def test_too_few_and_too_many_columns():
    text = HEADER + "01-11-2026,Food,1.00\n01-11-2026,Food,1.00,expense,a,EXTRA\n"
    _, errors = parse_csv(text, CATEGORIES)
    assert errors == ["Line 2: too few columns", "Line 3: too many columns"]


def test_one_bad_row_means_errors_even_if_other_rows_are_fine():
    text = HEADER + "01-11-2026,Food,1.00,expense,a\n01-11-2026,Food,oops,expense,b\n"
    rows, errors = parse_csv(text, CATEGORIES)
    assert errors  # caller must not save anything when this is non-empty
    assert len(rows) == 1
