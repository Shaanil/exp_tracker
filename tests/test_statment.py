from datetime import date

import pytest

from src.tracker.statement import (
    check_statement,
    parse_row_line,
    read_statement,
)
from tests.pdf_fixtures import ROWS, make_statement_pdf


@pytest.fixture
def statement(tmp_path):
    return read_statement(make_statement_pdf(tmp_path / "statement.pdf"))


def words(*texts):
    return [{"text": text, "x0": i} for i, text in enumerate(texts)]


def test_every_transaction_is_read(statement):
    assert len(statement.transactions) == len(ROWS)
    first = statement.transactions[0]
    assert first.txn_date == date(2026, 8, 4)
    assert first.reference == "S100001"
    assert (first.deposit_cents, first.withdrawal_cents) == (2000000, 0)
    assert first.balance_cents == 2038898


def test_wrapped_details_are_rejoined(statement):
    # wrapped lines are joined with a space, even where the bank broke a word
    assert statement.transactions[0].details == "NSB_XXXXXX0001 _INVCEFT_alex"
    assert statement.transactions[1].details == "FT TO_BANKA-1234567-AL EX"
    assert statement.transactions[6].details == "NSB_XXXXXX0001 _INVCEFT_alex transfer"


def test_brought_forward_row_is_the_opening_balance_not_a_transaction(statement):
    assert statement.opening_cents == 38898
    assert all(t.reference != "B/F" for t in statement.transactions)


def test_headers_and_footers_do_not_leak_into_details(statement):
    for t in statement.transactions:
        assert "example.test" not in t.details
        assert "weekdays" not in t.details
        assert "Reference" not in t.details
        assert "header" not in t.details


def test_consistent_statement_has_no_problems(statement):
    assert check_statement(statement) == []


def test_statement_spanning_two_pages(tmp_path):
    path = make_statement_pdf(tmp_path / "two.pdf", rows_per_page=4)
    statement = read_statement(path)
    assert len(statement.transactions) == len(ROWS)
    assert check_statement(statement) == []
    # page 2's repeated header must not be glued onto page 1's last row
    assert "Transaction" not in statement.transactions[3].details
    assert "Reference" not in statement.transactions[3].details


def test_one_misread_amount_is_reported_once_and_names_the_row(tmp_path):
    path = make_statement_pdf(tmp_path / "bad.pdf", misprint=(2, 100))
    problems = check_statement(read_statement(path))
    row_problems = [p for p in problems if "ref 100003" in p]
    assert len(row_problems) == 1
    assert [p for p in problems if p.startswith("ref")] == []  # no other rows blamed


def test_wrong_summary_total_is_reported(tmp_path):
    path = make_statement_pdf(tmp_path / "sum.pdf", summary_deposits_extra=100)
    problems = check_statement(read_statement(path))
    assert any(p.startswith("total deposits") for p in problems)


def test_row_line_is_parsed():
    row = parse_row_line(
        words(
            "05-Aug-2026",
            "05-Aug-2026",
            "FT",
            "015563",
            "0.00",
            "1,700.00",
            "18,688.98",
        )
    )
    assert (row.txn_date, row.details, row.reference) == (
        date(2026, 8, 5),
        "FT",
        "015563",
    )
    assert (row.deposit_cents, row.withdrawal_cents, row.balance_cents) == (
        0,
        170000,
        1868898,
    )


def test_line_that_is_not_a_row_returns_none():
    assert parse_row_line(words("Savings", "Account", "Summary")) is None
    assert parse_row_line(words("B/F", "388.98")) is None


def test_unreadable_row_fails_loudly():
    with pytest.raises(ValueError, match="cannot read row"):
        parse_row_line(
            words(
                "05-Aug-2026",
                "05-Aug-2026",
                "FT",
                "015563",
                "0.00",
                "oops",
                "18,688.98",
            )
        )
