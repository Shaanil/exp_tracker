import hashlib
import sqlite3
from datetime import date

import pandas as pd

from src.tracker import db, importer
from src.tracker.models import ImportResult

CATEGORIES = ["Food", "Transport", "Bills", "Shopping", "Fun", "Other"]


def add_expense(d, category, amount, note):
    return db.add_expense(d, category, amount, note)


def delete_expense(expense_id):
    return db.delete_expense(expense_id)


def load_expenses():
    return db.load_expenses()


def set_budget(category, amount):
    return db.set_budget(category, amount)


def load_budgets():
    return db.load_budgets()


def total_budget():
    return sum(load_budgets().values())


def spent_by_category(cat):
    spent_by_cat = spent_this_month().groupby("category")["amount"].sum()
    return spent_by_cat.get(cat, 0.0)


def budget_by_category(cat):
    return db.load_budgets().get(cat, 0.0)


def spent_ratio(spent, budget):
    if budget > 0:
        ratio = spent / budget
    else:
        ratio = 0
    return ratio


def spent_this_month():
    today = date.today()
    df = db.load_expenses()
    df["date"] = pd.to_datetime(df["date"])
    this_month = df[
        (df["date"].dt.month == today.month) & (df["date"].dt.year == today.year)
    ]
    return this_month


def import_csv(file_bytes):
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    if db.import_exists(file_hash):
        return ImportResult("duplicate")

    try:
        text = file_bytes.decode("utf-8-sig")  # utf-8-sig BOM Direction
    except UnicodeDecodeError:
        return ImportResult("rejected", errors=["File is not valid UTF-8 text"])

    rows, errors = importer.parse_csv(text, CATEGORIES)
    if errors:
        return ImportResult("rejected", errors=errors)

    try:
        db.save_import(rows, file_hash)
    except sqlite3.IntegrityError:  # same file saved at the same moment elsewhere
        return ImportResult("duplicate")
    return ImportResult("imported", imported=len(rows))
