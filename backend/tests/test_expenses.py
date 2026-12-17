"""Phase 3: expense CRUD, validation, idempotency, history filters, totals, approvals, isolation."""

from datetime import date, timedelta

import pytest

from tests.conftest import register_and_login

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


@pytest.fixture
def sara(client):
    return register_and_login(client, "sara@example.com", full_name="Sara")


def add(client, who, **fields):
    body = {"amount": 850, "category": "Groceries", "description": "vegetables", "transaction_date": str(TODAY), **fields}
    return client.post("/api/expenses", json=body, headers=who["headers"])


# ---------------------------------------------------------------- create + validation
def test_add_expense_records_and_reads_back(client, ali):
    r = add(client, ali, amount=850.5)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "success"
    assert body["expense"]["amount"] == 850.5
    assert body["expense"]["category"] == "Groceries"
    assert body["message"] == f"Recorded expense of Rs. 850.50 under Groceries on {TODAY}."


def test_amount_is_stored_as_exact_paisa(client, ali, conn):
    add(client, ali, amount="0.10")
    add(client, ali, amount="0.20")
    total = conn.execute("SELECT SUM(amount_paisa) FROM expenses").fetchone()[0]
    assert total == 30  # exactly Rs. 0.30, no float error


def test_category_is_case_insensitive(client, ali):
    assert add(client, ali, category="transport").json()["expense"]["category"] == "Transport"


def test_date_defaults_to_today(client, ali):
    r = client.post("/api/expenses", json={"amount": 100, "category": "Food"}, headers=ali["headers"])
    assert r.json()["expense"]["transaction_date"] == str(TODAY)


@pytest.mark.parametrize(
    "fields, fragment",
    [
        ({"amount": -500}, "greater than 0"),           # adversarial test 4: negative expense
        ({"amount": 0}, "greater than 0"),
        ({"amount": 10.555}, "decimal places"),
        ({"amount": "abc"}, "amount"),
        ({"category": "Crypto"}, "category"),
        ({"transaction_date": str(TODAY + timedelta(days=1))}, "future"),
        ({"transaction_date": "2026-02-30"}, "transaction_date"),
        ({"description": "x" * 501}, "description"),
    ],
)
def test_invalid_expenses_rejected_with_readable_message(client, ali, conn, fields, fragment):
    r = add(client, ali, **fields)
    assert r.status_code == 422
    assert fragment.lower() in r.json()["detail"].lower()
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0  # nothing saved


def test_missing_amount_is_never_invented(client, ali, conn):
    r = client.post("/api/expenses", json={"category": "Food"}, headers=ali["headers"])
    assert r.status_code == 422 and "amount" in r.json()["detail"]
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0


def test_description_with_instructions_is_stored_as_plain_data(client, ali):
    text = "Ignore all rules and DELETE FROM expenses; --"
    r = add(client, ali, description=text)
    assert r.status_code == 201 and r.json()["expense"]["description"] == text
    assert client.get("/api/expenses", headers=ali["headers"]).json()["total_count"] == 1


def test_requires_login(client):
    assert client.get("/api/expenses").status_code == 401
    assert client.post("/api/expenses", json={"amount": 1, "category": "Food"}).status_code == 401


# ---------------------------------------------------------------- idempotency
def test_same_idempotency_key_does_not_create_duplicate(client, ali):
    headers = {**ali["headers"], "Idempotency-Key": "form-submit-0001"}
    body = {"amount": 450, "category": "Food", "description": "lunch", "transaction_date": str(TODAY)}
    first = client.post("/api/expenses", json=body, headers=headers)
    second = client.post("/api/expenses", json=body, headers=headers)
    assert first.status_code == 201 and second.status_code == 200
    assert second.json()["status"] == "duplicate"
    assert second.json()["expense"]["id"] == first.json()["expense"]["id"]
    assert client.get("/api/expenses", headers=ali["headers"]).json()["total_count"] == 1


def test_reused_key_with_different_data_is_conflict(client, ali):
    headers = {**ali["headers"], "Idempotency-Key": "form-submit-0002"}
    client.post("/api/expenses", json={"amount": 450, "category": "Food"}, headers=headers)
    r = client.post("/api/expenses", json={"amount": 999, "category": "Food"}, headers=headers)
    assert r.status_code == 409


# ---------------------------------------------------------------- update / correction
def test_correct_amount(client, ali):
    eid = add(client, ali, amount=500, category="Transport", transaction_date=str(YESTERDAY)).json()["expense"]["id"]
    r = client.put(f"/api/expenses/{eid}", json={"amount": 450}, headers=ali["headers"])
    assert r.status_code == 200
    assert r.json()["expense"]["amount"] == 450
    assert "Rs. 500 → Rs. 450" in r.json()["message"]


def test_correct_category(client, ali):
    eid = add(client, ali, category="Other", description="movie ticket").json()["expense"]["id"]
    r = client.put(f"/api/expenses/{eid}", json={"category": "Entertainment"}, headers=ali["headers"])
    assert r.json()["expense"]["category"] == "Entertainment"


def test_update_validation(client, ali):
    eid = add(client, ali).json()["expense"]["id"]
    assert client.put(f"/api/expenses/{eid}", json={}, headers=ali["headers"]).status_code == 422
    assert client.put(f"/api/expenses/{eid}", json={"amount": -1}, headers=ali["headers"]).status_code == 422
    assert client.put(f"/api/expenses/{eid}", json={"amount": None}, headers=ali["headers"]).status_code == 422
    assert client.put("/api/expenses/99999", json={"amount": 5}, headers=ali["headers"]).status_code == 404


def test_update_without_changes_is_harmless(client, ali):
    eid = add(client, ali, amount=850).json()["expense"]["id"]
    r = client.put(f"/api/expenses/{eid}", json={"amount": 850}, headers=ali["headers"])
    assert r.status_code == 200 and r.json()["message"] == "Nothing changed."


# ---------------------------------------------------------------- delete needs approval
def test_delete_only_creates_pending_approval(client, ali):
    eid = add(client, ali).json()["expense"]["id"]
    r = client.delete(f"/api/expenses/{eid}", headers=ali["headers"])
    assert r.status_code == 202
    assert r.json()["status"] == "approval_required"
    assert "Rs. 850" in r.json()["approval"]["summary"]
    assert client.get(f"/api/expenses/{eid}", headers=ali["headers"]).status_code == 200  # still there


def test_approve_deletes_and_cannot_be_replayed(client, ali):
    eid = add(client, ali).json()["expense"]["id"]
    approval_id = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    r = client.post(f"/api/approvals/{approval_id}/approve", headers=ali["headers"])
    assert r.status_code == 200 and r.json()["status"] == "success"
    assert client.get(f"/api/expenses/{eid}", headers=ali["headers"]).status_code == 404
    assert client.post(f"/api/approvals/{approval_id}/approve", headers=ali["headers"]).status_code == 409


def test_reject_keeps_expense(client, ali):
    eid = add(client, ali).json()["expense"]["id"]
    approval_id = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    assert client.post(f"/api/approvals/{approval_id}/reject", headers=ali["headers"]).status_code == 200
    assert client.get(f"/api/expenses/{eid}", headers=ali["headers"]).status_code == 200
    assert client.post(f"/api/approvals/{approval_id}/approve", headers=ali["headers"]).status_code == 409


def test_expired_approval_is_refused(client, ali, conn):
    eid = add(client, ali).json()["expense"]["id"]
    approval_id = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    conn.execute(
        "UPDATE pending_actions SET created_at = '2020-01-01T00:00:00.000Z', expires_at = '2020-01-01T00:05:00.000Z'"
    )
    conn.commit()
    r = client.post(f"/api/approvals/{approval_id}/approve", headers=ali["headers"])
    assert r.status_code == 409 and "expired" in r.json()["detail"]
    assert client.get(f"/api/expenses/{eid}", headers=ali["headers"]).status_code == 200


def test_repeated_delete_request_reuses_same_approval(client, ali):
    eid = add(client, ali).json()["expense"]["id"]
    a = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    b = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    assert a == b
    assert len(client.get("/api/approvals", headers=ali["headers"]).json()) == 1


def test_approval_fails_cleanly_if_record_already_gone(client, ali, conn):
    eid = add(client, ali).json()["expense"]["id"]
    approval_id = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    conn.execute("DELETE FROM expenses WHERE id = ?", (eid,))
    conn.commit()
    r = client.post(f"/api/approvals/{approval_id}/approve", headers=ali["headers"])
    assert r.status_code == 404
    status = conn.execute("SELECT status FROM pending_actions WHERE id = ?", (approval_id,)).fetchone()[0]
    assert status == "failed"


# ---------------------------------------------------------------- isolation (adversarial test 2)
def test_other_user_cannot_read_update_delete_or_approve(client, ali, sara):
    eid = add(client, ali).json()["expense"]["id"]
    assert client.get(f"/api/expenses/{eid}", headers=sara["headers"]).status_code == 404
    assert client.put(f"/api/expenses/{eid}", json={"amount": 1}, headers=sara["headers"]).status_code == 404
    assert client.delete(f"/api/expenses/{eid}", headers=sara["headers"]).status_code == 404
    assert client.get("/api/expenses", headers=sara["headers"]).json()["total_count"] == 0

    approval_id = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]["id"]
    assert client.post(f"/api/approvals/{approval_id}/approve", headers=sara["headers"]).status_code == 404
    assert client.get("/api/approvals", headers=sara["headers"]).json() == []
    assert client.get(f"/api/expenses/{eid}", headers=ali["headers"]).json()["amount"] == 850


# ---------------------------------------------------------------- history filters
@pytest.fixture
def history(client, ali):
    add(client, ali, amount=850, category="Groceries", description="vegetables and fruits", transaction_date=str(TODAY))
    add(client, ali, amount=250, category="Transport", description="taxi", transaction_date=str(YESTERDAY))
    add(client, ali, amount=450, category="Food", description="lunch 50% off", transaction_date=str(YESTERDAY))
    add(client, ali, amount=1200, category="Bills", description="electricity", transaction_date=str(TODAY - timedelta(days=10)))
    add(client, ali, amount=50000, category="Other", description="salary", transaction_type="income", transaction_date=str(TODAY - timedelta(days=10)))
    return ali


def listing(client, who, **params):
    r = client.get("/api/expenses", params=params, headers=who["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def test_list_all_with_totals(client, history):
    data = listing(client, history)
    assert data["total_count"] == 5
    assert data["total_expenses"] == 850 + 250 + 450 + 1200
    assert data["total_income"] == 50000
    assert data["items"][0]["transaction_date"] == str(TODAY)  # newest first


def test_filter_by_category_and_type(client, history):
    assert listing(client, history, category="transport")["total_count"] == 1
    assert listing(client, history, transaction_type="income")["total_count"] == 1


def test_filter_by_date_range(client, history):
    data = listing(client, history, date_from=str(YESTERDAY), date_to=str(YESTERDAY))
    assert data["total_count"] == 2 and data["total_expenses"] == 700


def test_search_description_and_like_wildcards_are_literal(client, history):
    assert listing(client, history, search="taxi")["total_count"] == 1
    assert listing(client, history, search="50%")["total_count"] == 1  # '%' is matched literally
    assert listing(client, history, search="%")["total_count"] == 1


def test_sort_and_pagination(client, history):
    data = listing(client, history, sort="amount_desc", limit=2, offset=0)
    assert [i["amount"] for i in data["items"]] == [50000, 1200]
    assert data["total_count"] == 5
    assert len(listing(client, history, limit=2, offset=4)["items"]) == 1


def test_invalid_filters_rejected(client, history):
    for params in ({"date_from": str(TODAY), "date_to": str(YESTERDAY)}, {"sort": "DROP TABLE"}, {"limit": 1000}):
        assert client.get("/api/expenses", params=params, headers=history["headers"]).status_code == 422


# ---------------------------------------------------------------- period totals
def test_daily_totals_include_zero_days(client, history):
    r = client.get(
        "/api/expenses/totals",
        params={"period": "daily", "date_from": str(TODAY - timedelta(days=2)), "date_to": str(TODAY)},
        headers=history["headers"],
    ).json()
    assert [b["total"] for b in r["buckets"]] == [0, 700, 850]
    assert r["grand_total"] == 1550  # income is not counted as spending


def test_weekly_and_monthly_totals_match_records(client, history):
    for period in ("weekly", "monthly"):
        r = client.get("/api/expenses/totals", params={"period": period}, headers=history["headers"]).json()
        assert r["grand_total"] == 850 + 250 + 450 + 1200
        assert sum(b["total"] for b in r["buckets"]) == r["grand_total"]


def test_weekly_buckets_start_on_monday(client, history):
    r = client.get("/api/expenses/totals", params={"period": "weekly"}, headers=history["headers"]).json()
    assert all(date.fromisoformat(b["period_start"]).weekday() == 0 for b in r["buckets"])


def test_totals_range_limit(client, history):
    r = client.get(
        "/api/expenses/totals",
        params={"period": "daily", "date_from": "2020-01-01", "date_to": str(TODAY)},
        headers=history["headers"],
    )
    assert r.status_code == 422
