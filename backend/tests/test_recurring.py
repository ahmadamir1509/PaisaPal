"""Phase 5b: recurring expenses - date maths, confirmation before recording, no duplicates, approvals."""

from datetime import date, timedelta

import pytest

from tests.conftest import register_and_login
from tools.recurring_tool import add_months, count_missed, next_occurrence

TODAY = date.today()


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


def create(client, who, **body):
    payload = {"name": "Rent", "amount": 40000, "category": "Rent", "frequency": "monthly", **body}
    return client.post("/api/recurring", json=payload, headers=who["headers"])


def expenses(client, who):
    return client.get("/api/expenses", headers=who["headers"]).json()


# ---------------------------------------------------------------- date maths
def test_month_end_dates_do_not_drift():
    start = date(2027, 1, 31)
    feb = next_occurrence(start, start, "monthly")
    mar = next_occurrence(start, feb, "monthly")
    assert (feb, mar) == (date(2027, 2, 28), date(2027, 3, 31))
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)  # leap year


def test_weekly_daily_yearly():
    s = date(2026, 12, 1)
    assert next_occurrence(s, s, "weekly") == date(2026, 12, 8)
    assert next_occurrence(s, s, "daily") == date(2026, 12, 2)
    leap = date(2028, 2, 29)
    assert next_occurrence(leap, leap, "yearly") == date(2029, 2, 28)
    assert next_occurrence(leap, date(2029, 2, 28), "yearly") == date(2030, 2, 28)


def test_count_missed():
    s = date(2026, 10, 5)
    assert count_missed(s, s, "monthly", date(2026, 12, 17)) == 3   # 5 Oct, 5 Nov, 5 Dec
    assert count_missed(s, s, "monthly", date(2026, 10, 4)) == 0


# ---------------------------------------------------------------- create / validate
def test_create_does_not_record_a_transaction(client, ali):
    r = create(client, ali)
    assert r.status_code == 201
    item = r.json()["recurring"]
    assert item["next_due_date"] == str(TODAY) and item["due_state"] == "due_today"
    assert "will not be recorded until you confirm" in r.json()["message"]
    assert expenses(client, ali)["total_count"] == 0  # templates are not transactions


@pytest.mark.parametrize(
    "body",
    [
        {"amount": -100},
        {"amount": 0},
        {"frequency": "hourly"},
        {"category": "Crypto"},
        {"start_date": str(TODAY), "next_due_date": str(TODAY - timedelta(days=1))},
        {"name": ""},
    ],
)
def test_invalid_recurring_rejected(client, ali, body):
    assert create(client, ali, **body).status_code == 422


def test_duplicate_active_name_conflict(client, ali):
    create(client, ali)
    assert create(client, ali, name="rent").status_code == 409


def test_monthly_total(client, ali):
    create(client, ali, name="Transport", amount=1000, category="Transport", frequency="weekly")
    create(client, ali, name="Internet", amount=3000, category="Utilities", frequency="monthly")
    assert client.get("/api/recurring", headers=ali["headers"]).json()["monthly_total"] == pytest.approx(4333.33 + 3000)


# ---------------------------------------------------------------- due / record / skip
def test_overdue_items_listed_with_missed_count(client, ali):
    start = TODAY - timedelta(days=40)
    create(client, ali, start_date=str(start))
    create(client, ali, name="Gym", category="Healthcare", amount=3000, start_date=str(TODAY + timedelta(days=3)))
    due = client.get("/api/recurring/due", headers=ali["headers"]).json()
    assert [d["name"] for d in due] == ["Rent"]
    assert due[0]["due_state"] == "overdue" and due[0]["missed_occurrences"] >= 2


def test_record_creates_one_expense_and_advances(client, ali):
    rid = create(client, ali, name="Internet", amount=3000, category="Utilities").json()["recurring"]["id"]
    r = client.post(f"/api/recurring/{rid}/record", json={"amount": 3250, "description": "Internet - December"}, headers=ali["headers"])
    assert r.status_code == 201
    exp = r.json()["expense"]
    assert (exp["amount"], exp["source"], exp["recurring_id"], exp["transaction_date"]) == (3250, "recurring", rid, str(TODAY))
    assert r.json()["recurring"]["next_due_date"] == str(next_occurrence(TODAY, TODAY, "monthly"))
    assert r.json()["recurring"]["amount"] == 3000  # override applies to this occurrence only
    # Clicking "Record" again: the next occurrence is not due yet -> nothing recorded
    again = client.post(f"/api/recurring/{rid}/record", headers=ali["headers"])
    assert again.status_code == 422 and "not due yet" in again.json()["detail"]
    assert expenses(client, ali)["total_count"] == 1


def test_same_occurrence_can_never_be_recorded_twice(client, ali, conn):
    rid = create(client, ali).json()["recurring"]["id"]
    assert client.post(f"/api/recurring/{rid}/record", headers=ali["headers"]).status_code == 201
    # Simulate a stale/replayed request: put the due date back to the already-recorded date
    conn.execute("UPDATE recurring_expenses SET next_due_date = ? WHERE id = ?", (str(TODAY), rid))
    conn.commit()
    r = client.post(f"/api/recurring/{rid}/record", headers=ali["headers"])
    assert r.status_code == 409 and "already recorded" in r.json()["detail"]
    assert expenses(client, ali)["total_count"] == 1
    # The failed attempt rolled back completely: due date unchanged
    assert client.get(f"/api/recurring/{rid}", headers=ali["headers"]).json()["next_due_date"] == str(TODAY)


def test_catch_up_overdue_occurrences_one_by_one(client, ali):
    rid = create(client, ali, frequency="weekly", amount=500, category="Transport", name="Bus pass",
                 start_date=str(TODAY - timedelta(days=14))).json()["recurring"]["id"]
    dates = [client.post(f"/api/recurring/{rid}/record", headers=ali["headers"]).json()["expense"]["transaction_date"] for _ in range(3)]
    assert dates == [str(TODAY - timedelta(days=14)), str(TODAY - timedelta(days=7)), str(TODAY)]
    assert client.post(f"/api/recurring/{rid}/record", headers=ali["headers"]).status_code == 422


def test_skip_advances_without_recording(client, ali):
    rid = create(client, ali).json()["recurring"]["id"]
    r = client.post(f"/api/recurring/{rid}/skip", headers=ali["headers"])
    assert r.status_code == 200 and r.json()["expense"] is None
    assert r.json()["recurring"]["due_state"] == "upcoming"
    assert expenses(client, ali)["total_count"] == 0


def test_not_due_yet_cannot_be_recorded_or_skipped(client, ali):
    rid = create(client, ali, start_date=str(TODAY + timedelta(days=5))).json()["recurring"]["id"]
    assert client.post(f"/api/recurring/{rid}/record", headers=ali["headers"]).status_code == 422
    assert client.post(f"/api/recurring/{rid}/skip", headers=ali["headers"]).status_code == 422


# ---------------------------------------------------------------- update / deactivate
def test_update(client, ali):
    rid = create(client, ali).json()["recurring"]["id"]
    h = ali["headers"]
    r = client.put(f"/api/recurring/{rid}", json={"amount": 42000, "next_due_date": str(TODAY + timedelta(days=3))}, headers=h)
    assert r.status_code == 200 and r.json()["recurring"]["amount"] == 42000
    assert client.put(f"/api/recurring/{rid}", json={"next_due_date": str(TODAY - timedelta(days=30))}, headers=h).status_code == 422
    assert client.put(f"/api/recurring/{rid}", json={"is_active": False}, headers=h).status_code == 422  # needs approval
    assert client.put(f"/api/recurring/{rid}", json={}, headers=h).status_code == 422


def test_deactivate_needs_approval_and_keeps_history(client, ali):
    h = ali["headers"]
    rid = create(client, ali).json()["recurring"]["id"]
    client.post(f"/api/recurring/{rid}/record", headers=h)
    r = client.delete(f"/api/recurring/{rid}", headers=h)
    assert r.status_code == 202 and "already recorded are kept" in r.json()["approval"]["summary"]
    assert client.get(f"/api/recurring/{rid}", headers=h).json()["is_active"] is True
    client.post(f"/api/approvals/{r.json()['approval']['id']}/approve", headers=h)

    item = client.get(f"/api/recurring/{rid}", headers=h).json()
    assert item["is_active"] is False and item["due_state"] == "inactive"
    assert expenses(client, ali)["items"][0]["recurring_id"] == rid      # history kept
    assert client.get("/api/recurring", headers=h).json()["items"] == []   # hidden by default
    assert len(client.get("/api/recurring", params={"include_inactive": True}, headers=h).json()["items"]) == 1
    assert client.post(f"/api/recurring/{rid}/record", headers=h).status_code == 409
    assert client.delete(f"/api/recurring/{rid}", headers=h).status_code == 409

    # Same name can be used again; re-activating the old one would then clash
    assert create(client, ali).status_code == 201
    assert client.put(f"/api/recurring/{rid}", json={"is_active": True}, headers=h).status_code == 409


def test_recurring_isolation(client, ali):
    sara = register_and_login(client, "sara@example.com", full_name="Sara")
    rid = create(client, ali).json()["recurring"]["id"]
    s = sara["headers"]
    assert client.get(f"/api/recurring/{rid}", headers=s).status_code == 404
    assert client.post(f"/api/recurring/{rid}/record", headers=s).status_code == 404
    assert client.post(f"/api/recurring/{rid}/skip", headers=s).status_code == 404
    assert client.put(f"/api/recurring/{rid}", json={"amount": 1}, headers=s).status_code == 404
    assert client.delete(f"/api/recurring/{rid}", headers=s).status_code == 404
    assert client.get("/api/recurring/due", headers=s).json() == []
