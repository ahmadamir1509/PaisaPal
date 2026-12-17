"""Database design tests: tables, constraints, duplicate prevention, isolation, transactions."""

import sqlite3
from decimal import Decimal

import pytest

from database.db import EXPECTED_TABLES, connect, init_db, transaction
from database.models import CATEGORIES, format_pkr, paisa_to_rupees, rupees_to_paisa


def insert_expense(conn, user_id, amount=85000, category="Groceries", date="2026-12-17", **extra):
    cols = {"user_id": user_id, "amount_paisa": amount, "category": category, "transaction_date": date, **extra}
    sql = f"INSERT INTO expenses ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    cur = conn.execute(sql, tuple(cols.values()))
    conn.commit()
    return cur.lastrowid


# ---------------------------------------------------------------- structure
def test_all_tables_created_automatically(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(EXPECTED_TABLES) <= names


def test_init_db_is_safe_to_run_twice(temp_database, conn, make_user):
    make_user()
    init_db(temp_database)  # simulates an application restart
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_data_persists_across_connections(temp_database, make_user):
    make_user("persist@example.com")
    fresh = connect(temp_database)  # new connection = like a restarted app
    try:
        assert fresh.execute("SELECT email FROM users").fetchone()["email"] == "persist@example.com"
    finally:
        fresh.close()


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        insert_expense(conn, user_id=999)


# ---------------------------------------------------------------- CHECK constraints
@pytest.mark.parametrize("amount", [0, -50000])
def test_zero_or_negative_expense_rejected(conn, make_user, amount):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_expense(conn, uid, amount=amount)


def test_all_python_categories_accepted_by_schema(conn, make_user):
    uid = make_user()
    for cat in CATEGORIES:
        insert_expense(conn, uid, category=cat)
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 12


def test_unknown_category_rejected(conn, make_user):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_expense(conn, uid, category="Crypto")


@pytest.mark.parametrize("bad_date", ["2026-02-30", "2026-13-01", "17/12/2026", "yesterday"])
def test_invalid_dates_rejected(conn, make_user, bad_date):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_expense(conn, uid, date=bad_date)


def test_invalid_budget_month_rejected(conn, make_user):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO budgets (user_id, month, category, amount_paisa) VALUES (?, '2026-13', 'Overall', 100)", (uid,)
        )


def test_spending_reduction_goal_needs_percent_and_category(conn, make_user):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO financial_goals (user_id, name, goal_type, target_percent) VALUES (?, 'Cut shopping', 'spending_reduction', 20)",
            (uid,),
        )
    conn.execute(
        "INSERT INTO financial_goals (user_id, name, goal_type, target_percent, category) "
        "VALUES (?, 'Cut shopping', 'spending_reduction', 20, 'Shopping')",
        (uid,),
    )


# ---------------------------------------------------------------- duplicate prevention
def test_only_one_active_budget_per_month_and_category(conn, make_user):
    uid = make_user()
    sql = "INSERT INTO budgets (user_id, month, category, amount_paisa) VALUES (?, '2026-12', 'Groceries', ?)"
    conn.execute(sql, (uid, 1_000_000))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(sql, (uid, 1_200_000))


def test_budget_correction_updates_existing_row(conn, make_user):
    """'My grocery budget is Rs. 10,000' then 'Actually, Rs. 12,000' -> one row, new amount."""
    uid = make_user()
    upsert = """
        INSERT INTO budgets (user_id, month, category, amount_paisa) VALUES (?, '2026-12', 'Groceries', ?)
        ON CONFLICT (user_id, month, category) WHERE is_active = 1 DO UPDATE SET amount_paisa = excluded.amount_paisa
    """
    conn.execute(upsert, (uid, rupees_to_paisa(10_000)))
    conn.execute(upsert, (uid, rupees_to_paisa(12_000)))
    rows = conn.execute("SELECT amount_paisa FROM budgets WHERE user_id = ?", (uid,)).fetchall()
    assert [r["amount_paisa"] for r in rows] == [1_200_000]


def test_idempotency_key_blocks_duplicate_expense(conn, make_user):
    uid = make_user()
    insert_expense(conn, uid, idempotency_key="req-abc-12345")
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        insert_expense(conn, uid, idempotency_key="req-abc-12345")
    insert_expense(conn, uid)  # rows without a key are still allowed
    insert_expense(conn, uid)


def test_recurring_occurrence_recorded_only_once(conn, make_user):
    uid = make_user()
    rid = conn.execute(
        "INSERT INTO recurring_expenses (user_id, name, amount_paisa, category, frequency, start_date, next_due_date) "
        "VALUES (?, 'Rent', 4000000, 'Rent', 'monthly', '2026-12-01', '2026-12-01')",
        (uid,),
    ).lastrowid
    insert_expense(conn, uid, amount=4000000, category="Rent", date="2026-12-01", source="recurring", recurring_id=rid)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        insert_expense(conn, uid, amount=4000000, category="Rent", date="2026-12-01", source="recurring", recurring_id=rid)


def test_memory_key_is_unique_and_upsert_corrects_value(conn, make_user):
    """Monthly income lives in user_memory; a correction updates, never duplicates."""
    uid = make_user()
    upsert = """
        INSERT INTO user_memory (user_id, memory_type, key, value, value_type) VALUES (?, 'profile', 'monthly_income', ?, 'amount')
        ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value
    """
    conn.execute(upsert, (uid, "80000.00"))
    conn.execute(upsert, (uid, "95000.00"))
    rows = conn.execute("SELECT value FROM user_memory WHERE user_id = ?", (uid,)).fetchall()
    assert [r["value"] for r in rows] == ["95000.00"]


@pytest.mark.parametrize("bad_key", ["Monthly Income", "1income", "income;drop", ""])
def test_memory_key_format_enforced(conn, make_user, bad_key):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO user_memory (user_id, memory_type, key, value) VALUES (?, 'preference', ?, 'x')", (uid, bad_key)
        )


# ---------------------------------------------------------------- isolation, cascade, triggers
def test_user_filter_isolates_records(conn, make_user):
    alice, bob = make_user("alice@example.com"), make_user("bob@example.com")
    insert_expense(conn, alice, amount=100)
    insert_expense(conn, bob, amount=200)
    rows = conn.execute("SELECT amount_paisa FROM expenses WHERE user_id = ?", (alice,)).fetchall()
    assert [r["amount_paisa"] for r in rows] == [100]


def test_deleting_user_cascades_to_their_data(conn, make_user):
    uid = make_user()
    insert_expense(conn, uid)
    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0


def test_updated_at_changes_on_update(conn, make_user):
    uid = make_user()
    eid = insert_expense(conn, uid)
    conn.execute("UPDATE expenses SET created_at = '2020-01-01T00:00:00.000Z', updated_at = '2020-01-01T00:00:00.000Z' WHERE id = ?", (eid,))
    conn.commit()
    row = conn.execute("SELECT created_at, updated_at FROM expenses WHERE id = ?", (eid,)).fetchone()
    assert row["updated_at"] > "2026"  # trigger replaced the old value with "now"


def test_transaction_rolls_back_all_steps_on_error(conn, make_user):
    uid = make_user()
    with pytest.raises(sqlite3.IntegrityError):
        with transaction(conn):
            conn.execute(
                "INSERT INTO expenses (user_id, amount_paisa, category, transaction_date) VALUES (?, 500, 'Food', '2026-12-17')",
                (uid,),
            )
            conn.execute(
                "INSERT INTO expenses (user_id, amount_paisa, category, transaction_date) VALUES (?, -1, 'Food', '2026-12-17')",
                (uid,),
            )
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0


# ---------------------------------------------------------------- money helpers
def test_money_conversion_is_exact():
    assert rupees_to_paisa("850.50") == 85050
    assert rupees_to_paisa(0.1) + rupees_to_paisa(0.2) == rupees_to_paisa(0.3)
    assert paisa_to_rupees(85050) == Decimal("850.50")
    assert format_pkr(1_200_000) == "Rs. 12,000"
    assert format_pkr(85050) == "Rs. 850.50"


@pytest.mark.parametrize("bad", [0, -500, "abc", "nan", "1e12"])
def test_money_conversion_rejects_invalid(bad):
    with pytest.raises(ValueError):
        rupees_to_paisa(bad)
