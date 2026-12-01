import sqlite3
from datetime import date

import pytest

from src.tracker import db
from src.tracker.services import (
    add_expense,
    import_csv,
    load_expenses,
    spent_this_month,
)

HEADER = "date,category,amount,type,note\n"


def csv_bytes(*lines):
    return (HEADER + "".join(line + "\n" for line in lines)).encode("utf-8")


def imports_count():
    with db.get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0]


def test_valid_file_is_imported():
    result = import_csv(
        csv_bytes(
            "01-11-2026,Food,12.50,expense,Lunch",
            "03-11-2026,Food,5.00,refund,Returned",
        )
    )
    assert (result.status, result.imported, result.errors) == ("imported", 2, [])

    df = load_expenses().sort_values("id")
    assert list(df["amount_cents"]) == [1250, -500]
    assert list(df["date"]) == ["2026-11-01", "2026-11-03"]
    assert list(df["note"]) == ["Lunch", "Returned"]


def test_refund_reduces_the_monthly_total():
    today = date.today().strftime("%d-%m-%Y")
    import_csv(
        csv_bytes(f"{today},Food,50.00,expense,a", f"{today},Food,20.00,refund,b")
    )
    assert spent_this_month()["amount"].sum() == 30.00


def test_same_file_twice_is_only_imported_once():
    data = csv_bytes("01-11-2026,Food,12.50,expense,Lunch")
    assert import_csv(data).status == "imported"
    assert import_csv(data).status == "duplicate"
    assert len(load_expenses()) == 1
    assert imports_count() == 1


def test_a_bad_row_rejects_the_whole_file_and_saves_nothing():
    result = import_csv(
        csv_bytes(
            "01-11-2026,Food,12.50,expense,fine",
            "02-11-2026,Food,oops,expense,broken",
        )
    )
    assert result.status == "rejected"
    assert result.errors and result.errors[0].startswith("Line 3:")
    assert load_expenses().empty
    assert imports_count() == 0  # a rejected file is not remembered


def test_corrected_file_can_be_imported_after_a_rejection():
    assert import_csv(csv_bytes("01-11-2026,Food,oops,expense,x")).status == "rejected"
    assert import_csv(csv_bytes("01-11-2026,Food,1.00,expense,x")).status == "imported"


def test_wrong_header_and_empty_file_are_rejected():
    assert import_csv(b"date,amount\n01-11-2026,5\n").status == "rejected"
    assert import_csv(b"").status == "rejected"
    assert load_expenses().empty


def test_file_that_is_not_utf8_is_rejected():
    result = import_csv(b"\xff\xfe\x00 not utf-8 \x80\x81")
    assert result.status == "rejected"
    assert result.errors == ["File is not valid UTF-8 text"]


def test_excel_bom_at_start_of_file_is_handled():
    data = b"\xef\xbb\xbf" + csv_bytes("01-11-2026,Food,1.00,expense,x")
    assert import_csv(data).status == "imported"


def test_existing_expenses_are_unchanged_by_an_import():
    add_expense(date(2026, 10, 1), "Fun", 9.99, "mine")
    import_csv(csv_bytes("01-11-2026,Food,1.00,expense,x"))
    df = load_expenses()
    assert len(df) == 2
    assert "mine" in set(df["note"])


# ---------- the all-or-nothing guarantee, tested at the database level ----------


def test_failure_halfway_through_saving_leaves_the_database_unchanged():
    good = {
        "date": date(2026, 11, 1),
        "category": "Food",
        "amount_cents": 100,
        "note": "",
    }
    bad = {**good, "category": None}  # category is NOT NULL, so this insert fails
    with pytest.raises(sqlite3.IntegrityError):
        db.save_import([good, good, bad], "hash-1")
    assert load_expenses().empty
    assert imports_count() == 0


def test_saving_the_same_hash_twice_rolls_back_the_second_batch():
    row = {
        "date": date(2026, 11, 1),
        "category": "Food",
        "amount_cents": 100,
        "note": "",
    }
    db.save_import([row], "same-hash")
    with pytest.raises(sqlite3.IntegrityError):
        db.save_import([row, row], "same-hash")
    assert len(load_expenses()) == 1