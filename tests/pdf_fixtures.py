"""Build FAKE bank statement PDFs (invented data) that mimic a real layout."""

from decimal import Decimal

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OPENING = 38898  # cents

# (date, details lines, reference, deposit cents, withdrawal cents)
ROWS = [
    ("04-Aug-2026", ["NSB_XXXXXX0001", "_INVCEFT_alex"], "S100001", 2000000, 0),
    ("05-Aug-2026", ["FT", "TO_BANKA-1234567-AL", "EX"], "100002", 0, 170000),
    ("05-Aug-2026", ["DFP2PT_70000001", "1_178500000000", "_"], "100003", 0, 1500000),
    ("10-Aug-2026", ["FT", "TO_BANKB-8000000", "01-ALEX"], "100004", 0, 40000),
    ("11-Aug-2026", ["FT", "TO_BANKC-1900000", "0001-"], "100005", 0, 100000),
    ("12-Aug-2026", ["FT", "TO_BANKB-8000000", "01-"], "100006", 0, 50000),
    (
        "17-Aug-2026",
        ["NSB_XXXXXX0001", "_INVCEFT_alex", "transfer"],
        "S100007",
        500000,
        0,
    ),
]

X_DATE1, X_DATE2, X_DETAILS, X_REF = 30, 95, 165, 285
R_DEPOSIT, R_WITHDRAWAL, R_BALANCE = 375, 435, 495
FONT = ("Helvetica", 8)


def fmt(cents):
    return f"{Decimal(cents) / 100:,.2f}"


def with_balances(rows, opening):
    """Return rows plus the true running balance after each one."""
    balance, result = opening, []
    for date_text, lines, ref, deposit, withdrawal in rows:
        balance += deposit - withdrawal
        result.append((date_text, lines, ref, deposit, withdrawal, balance))
    return result


def make_statement_pdf(
    path,
    rows=ROWS,
    opening=OPENING,
    rows_per_page=None,
    misprint=None,  # (row index, extra cents) printed on the withdrawal only
    summary_deposits_extra=0,
):
    full = with_balances(rows, opening)
    total_deposits = sum(r[3] for r in full)
    total_withdrawals = sum(r[4] for r in full)
    closing = full[-1][5]
    per_page = rows_per_page or len(full)
    pages = [full[i : i + per_page] for i in range(0, len(full), per_page)]

    c = canvas.Canvas(str(path), pagesize=A4)
    top = A4[1]
    footer = [
        "011 4 000 000 weekdays 9AM to 3PM",
        "support@example.test",
        "https://www.example.test/",
    ]
    index = 0
    for page_number, page_rows in enumerate(pages):
        c.setFont("Helvetica-Bold", 12)
        c.drawString(30, top - 40, "Monthly Statement")
        c.setFont(*FONT)
        y = top - 90
        if page_number == 0:
            c.drawString(30, y, "Savings Account Summary")
            y -= 14
            c.drawString(
                30,
                y,
                "Account Number  Opening Balance  Total Deposits  Total Withdrawals  Closing Balance",
            )
            y -= 14
            amounts = [
                opening,
                total_deposits + summary_deposits_extra,
                total_withdrawals,
                closing,
                0,
            ]
            c.drawString(30, y, "ACC-0001")
            for x, value in zip((120, 190, 270, 360, 440), amounts):
                c.drawString(x, y, fmt(value))
            y -= 30
        # table header (English line, then a second-language line)
        c.drawString(X_DATE1, y, "Transaction Date")
        c.drawString(X_DATE2, y, "Value Date")
        c.drawString(X_DETAILS, y, "Transaction Details")
        c.drawString(X_REF, y, "Reference No")
        c.drawRightString(R_DEPOSIT, y, "Deposits")
        c.drawRightString(R_WITHDRAWAL, y, "Withdrawals")
        c.drawRightString(R_BALANCE, y, "Balance")
        y -= 12
        c.drawString(X_DATE1, y, "(second language header)")
        y -= 28
        if page_number == 0:
            c.drawString(X_DETAILS, y, "B/F")
            c.drawRightString(R_BALANCE, y, fmt(opening))
            y -= 30
        for date_text, lines, ref, deposit, withdrawal, balance in page_rows:
            shown_withdrawal = withdrawal
            if misprint and misprint[0] == index:
                shown_withdrawal += misprint[1]
            c.drawString(X_DATE1, y, date_text)
            c.drawString(X_DATE2, y, date_text)
            c.drawString(X_DETAILS, y, lines[0])
            c.drawString(X_REF, y, ref)
            c.drawRightString(R_DEPOSIT, y, fmt(deposit))
            c.drawRightString(R_WITHDRAWAL, y, fmt(shown_withdrawal))
            c.drawRightString(R_BALANCE, y, fmt(balance))
            for extra in lines[1:]:
                y -= 11
                c.drawString(X_DETAILS, y, extra)
            y -= 30
            index += 1
        for i, text in enumerate(footer):
            c.drawString(58, 60 - i * 12, text)
        c.showPage()
    c.save()
    return path
