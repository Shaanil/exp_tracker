"""Read the transactions out of a text-based bank statement PDF.

Spike, written for one layout: Transaction Date, Value Date, Transaction
Details, Reference No, Deposits, Withdrawals, Balance. It fails loudly on
anything it does not understand instead of guessing, and it checks its own
result against the balances printed on the statement.
"""

import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import pdfplumber

from src.tracker.importer import parse_amount

DATE_PATTERN = re.compile(r"\d{2}-[A-Za-z]{3}-\d{4}")
MONEY_PATTERN = re.compile(r"[\d,]+\.\d{2}")
LINE_TOLERANCE = 3  # words whose tops differ by less than this (points) share a line


@dataclass
class Transaction:
    txn_date: date
    details: str
    reference: str
    deposit_cents: int
    withdrawal_cents: int
    balance_cents: int


@dataclass
class Summary:
    opening_cents: int
    deposits_cents: int
    withdrawals_cents: int
    closing_cents: int


@dataclass
class Statement:
    transactions: list
    opening_cents: int | None
    summary: Summary | None


def group_lines(words):
    """Group pdfplumber words into visual lines, each sorted left to right."""
    lines = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def find_details_columns(lines):
    """Return (left, right) x-range of the 'Transaction Details' column."""
    for line in lines:
        texts = [w["text"] for w in line]
        if "Reference" in texts and "Deposits" in texts:
            transaction_words = [w for w in line if w["text"] == "Transaction"]
            reference = next(w for w in line if w["text"] == "Reference")
            if len(transaction_words) >= 2:
                return transaction_words[1]["x0"] - 5, reference["x0"] - 2
    return None


def parse_row_line(line):
    """Return a Transaction if this line starts a row, else None.

    A row starts with two dates and ends with: reference, deposit,
    withdrawal, balance. Anything between the dates and the reference is
    the first line of the details.
    """
    texts = [w["text"] for w in line]
    if len(texts) < 2 or not (
        DATE_PATTERN.fullmatch(texts[0]) and DATE_PATTERN.fullmatch(texts[1])
    ):
        return None
    try:
        txn_date = datetime.strptime(texts[0], "%d-%b-%Y").date()
        *middle, deposit, withdrawal, balance = texts[2:]
        reference = middle.pop()
        return Transaction(
            txn_date,
            " ".join(middle),
            reference,
            parse_amount(deposit),
            parse_amount(withdrawal),
            parse_amount(balance),
        )
    except (ValueError, IndexError):
        raise ValueError(f"cannot read row: {' '.join(texts)}") from None


def parse_summary_line(texts):
    """Return a Summary for the line holding the five summary amounts."""
    if len(texts) < 5 or any(DATE_PATTERN.fullmatch(t) for t in texts):
        return None
    amounts = texts[-5:]
    if not all(MONEY_PATTERN.fullmatch(t) for t in amounts):
        return None
    opening, deposits, withdrawals, closing, _uncleared = (
        parse_amount(t) for t in amounts
    )
    return Summary(opening, deposits, withdrawals, closing)


def read_statement(pdf_path):
    transactions, opening, summary, columns = [], None, None, None
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            lines = group_lines(page.extract_words())
            columns = find_details_columns(lines) or columns
            current = None  # a row's details never continue onto the next page
            for line in lines:
                texts = [w["text"] for w in line]
                row = parse_row_line(line)
                if row is not None:
                    transactions.append(row)
                    current = row
                elif "B/F" in texts:  # brought forward: the opening balance
                    if opening is None:
                        opening = parse_amount(texts[-1])
                    current = None
                elif summary is None and (found := parse_summary_line(texts)):
                    summary = found
                elif current is not None and columns is not None:
                    left, right = columns
                    # A wrapped-details line has words ONLY in the details column.
                    # (A footer such as "...weekdays 9AM to 3PM" starts further left
                    # but its last words can drift into that column.)
                    if all(left <= w["x0"] < right for w in line):
                        part = " ".join(w["text"] for w in line)
                        # rejoined with a space, which is cosmetic only
                        current.details = f"{current.details} {part}".strip()
    if transactions and columns is None:
        raise ValueError("could not find the table header")
    return Statement(transactions, opening, summary)


def money(cents):
    return f"{Decimal(cents) / 100:,.2f}"


def check_statement(statement):
    """Return a list of problems; an empty list means everything reconciles."""
    problems = []
    if statement.opening_cents is None:
        problems.append("no opening balance (B/F row) found")
        return problems

    balance = statement.opening_cents
    for t in statement.transactions:
        balance += t.deposit_cents - t.withdrawal_cents
        if balance != t.balance_cents:
            problems.append(
                f"{t.txn_date:%d-%b-%Y} ref {t.reference}: expected balance "
                f"{money(balance)} but the statement says {money(t.balance_cents)}"
            )
            balance = t.balance_cents  # resync so one bad row is reported once

    summary = statement.summary
    if summary is None:
        problems.append("summary box not found")
        return problems
    deposits = sum(t.deposit_cents for t in statement.transactions)
    withdrawals = sum(t.withdrawal_cents for t in statement.transactions)
    closing = (
        statement.transactions[-1].balance_cents if statement.transactions else None
    )
    checks = [
        ("opening balance", statement.opening_cents, summary.opening_cents),
        ("total deposits", deposits, summary.deposits_cents),
        ("total withdrawals", withdrawals, summary.withdrawals_cents),
        ("closing balance", closing, summary.closing_cents),
    ]
    for name, found, printed in checks:
        if found != printed:
            problems.append(
                f"{name}: rows give {money(found) if found is not None else 'nothing'}"
                f" but the summary says {money(printed)}"
            )
    return problems


def main(argv):
    if len(argv) != 2:
        print("usage: python -m src.tracker.statement_pdf STATEMENT.pdf")
        return 2
    statement = read_statement(argv[1])
    for t in statement.transactions:
        print(
            f"{t.txn_date:%d-%m-%Y} {t.reference:>10} {money(t.deposit_cents):>12} "
            f"{money(t.withdrawal_cents):>12} {money(t.balance_cents):>12}  "
            f"{t.details[:40]}"
        )
    problems = check_statement(statement)
    print()
    if problems:
        print(f"{len(statement.transactions)} rows read, {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"OK: {len(statement.transactions)} rows read and every balance reconciles")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
