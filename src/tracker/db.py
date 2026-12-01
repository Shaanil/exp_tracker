import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

DB = Path("data/expenses.db")
DB.parent.mkdir(parents=True, exist_ok=True)
DB.touch(exist_ok=True)


def get_conn():
    return sqlite3.connect(DB)


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                note TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS budgets (
                category TEXT PRIMARY KEY,
                amount_cents INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS imports (
                file_hash TEXT PRIMARY KEY,
                imported_at TEXT NOT NULL,
                row_count INTEGER NOT NULL
            )
        """)


init_db()


def add_expense(d, category, amount, note):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO expenses (date, category, amount_cents, note) VALUES (?, ?, ?, ?)",
            (d.isoformat(), category, round(amount * 100), note),
        )


def delete_expense(expense_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))


def load_expenses():
    with get_conn() as conn:
        df = pd.read_sql_query(
            "SELECT * FROM expenses ORDER BY date DESC, id DESC", conn
        )
    df["amount"] = df["amount_cents"] / 100
    return df


def set_budget(category, amount):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO budgets (category, amount_cents) VALUES (?, ?)",
            (category, round(amount * 100)),
        )


def load_budgets():
    with get_conn() as conn:
        rows = conn.execute("SELECT category, amount_cents FROM budgets").fetchall()
    return {category: cents / 100 for category, cents in rows}


def import_exists(file_hash):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM imports WHERE file_hash = ?", (file_hash,)
        ).fetchone()
    return row is not None


def save_import(rows, file_hash):
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO expenses (date, category, amount_cents, note) VALUES (?, ?, ?, ?)",
            [
                (r["date"].isoformat(), r["category"], r["amount_cents"], r["note"])
                for r in rows
            ],
        )
        conn.execute(
            "INSERT INTO imports (file_hash, imported_at, row_count) VALUES (?, ?, ?)",
            (file_hash, datetime.now().isoformat(timespec="seconds"), len(rows)),
        )
