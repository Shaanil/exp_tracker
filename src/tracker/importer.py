import csv
import io
import re
from datetime import datetime
from decimal import Decimal

REQUIRED_COLUMNS = ["date", "category", "amount", "type", "note"]
VALID_TYPES = {"expense", "refund"}
AMOUNT_PATTERN = re.compile(r"[0-9]+(\.[0-9]{1,2})?")

def phrase_amount(amount):
    cleaned = amount.replace(",", "").strip()
    if not AMOUNT_PATTERN.fullmatch(cleaned):
            raise ValueError(f"invalid amount {amount!r}")
    return int(Decimal(cleaned) * 100)  # exact: at most 2 decimals

#DD-MM-YYYY
def phrase_date (date):
    try:
        return datetime.strptime(date.strip(), "%d-%m-%Y").date()
    except ValueError:
        raise ValueError(f"invalid date {date!r} (use DD-MM-YYYY)") from None

## Adjustment needs to be done
def parse_csv(text, known_categories):
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != REQUIRED_COLUMNS:
        header = ",".join(REQUIRED_COLUMNS)
        return [], [f"Line 1: header must be exactly: {header}"]

    categories = {name.lower(): name for name in known_categories}
    rows, errors = [], []

    for row in reader:
        line = reader.line_num

        if None in row:  # extra values land under the key None
            errors.append(f"Line {line}: too many columns")
            continue
        if None in row.values():  # missing values are filled with None
            errors.append(f"Line {line}: too few columns")
            continue

        try:
            parsed_date = parse_date(row["date"])
            cents = parse_amount(row["amount"])
        except ValueError as error:
            errors.append(f"Line {line}: {error}")
            continue

        kind = row["type"].strip().lower()
        if kind not in VALID_TYPES:
            errors.append(
                f"Line {line}: type must be expense or refund, got {row['type']!r}"
            )
            continue
        if kind == "refund":
            cents = -cents

        rows.append(
            {
                "date": parsed_date,
                "category": categories.get(row["category"].strip().lower(), "Other"),
                "amount_cents": cents,
                "note": row["note"].strip(),
            }
        )

    if not rows and not errors:
        errors.append("File contains no expenses")

    return rows, errors