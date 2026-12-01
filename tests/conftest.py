import pytest

import src.tracker.db


@pytest.fixture(autouse=True)
def auto_isolate_db(monkeypatch, tmp_path):
    monkeypatch.setattr(src.tracker.db, "DB", str(tmp_path / "test_expenses.db"))
    src.tracker.db.init_db()
