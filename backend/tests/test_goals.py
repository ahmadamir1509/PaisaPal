"""Phase 5a: financial goals - creation rules, calculated progress, contributions, approvals, isolation."""

import math
from datetime import date, timedelta

import pytest

from tests.conftest import register_and_login

TODAY = date.today()
LAST_MONTH_DAY = date.fromordinal(TODAY.replace(day=1).toordinal() - 1).replace(day=15)


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


def create(client, who, **body):
    return client.post("/api/goals", json=body, headers=who["headers"])


def spend(client, who, amount, category, when=TODAY):
    r = client.post("/api/expenses", json={"amount": amount, "category": category, "transaction_date": str(when)}, headers=who["headers"])
    assert r.status_code == 201, r.text


# ---------------------------------------------------------------- creation rules
def test_create_savings_target(client, ali):
    r = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=50000)
    assert r.status_code == 201
    g = r.json()["goal"]
    assert g["status"] == "active" and g["current_amount"] == 0
    assert g["progress"]["state"] == "in_progress" and g["progress"]["remaining"] == 50000


@pytest.mark.parametrize(
    "body",
    [
        {"name": "x", "goal_type": "savings_target"},                                          # no target
        {"name": "x", "goal_type": "savings_target", "target_amount": -5},
        {"name": "x", "goal_type": "savings_target", "target_amount": 100, "target_percent": 20},
        {"name": "x", "goal_type": "spending_reduction", "target_percent": 20},                 # no category
        {"name": "x", "goal_type": "spending_reduction", "category": "Shopping", "target_percent": 120},
        {"name": "x", "goal_type": "spending_reduction", "category": "Shopping", "target_percent": 20, "target_amount": 5},
        {"name": "x", "goal_type": "monthly_savings", "target_amount": 100, "current_amount": 50},
        {"name": "x", "goal_type": "savings_target", "target_amount": 100, "target_date": str(TODAY - timedelta(days=1))},
        {"name": "", "goal_type": "savings_target", "target_amount": 100},
        {"name": "x", "goal_type": "invest_in_crypto", "target_amount": 100},
    ],
)
def test_invalid_goals_rejected(client, ali, body):
    assert create(client, ali, **body).status_code == 422


def test_duplicate_active_name_rejected_but_reusable_after_completion(client, ali):
    gid = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=100).json()["goal"]["id"]
    assert create(client, ali, name="laptop", goal_type="savings_target", target_amount=200).status_code == 409
    client.put(f"/api/goals/{gid}", json={"status": "completed"}, headers=ali["headers"])
    assert create(client, ali, name="Laptop", goal_type="savings_target", target_amount=200).status_code == 201


# ---------------------------------------------------------------- progress: savings_target
def test_savings_target_monthly_needed(client, ali):
    target_date = TODAY + timedelta(days=100)
    g = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=50000,
               current_amount=10000, target_date=str(target_date)).json()["goal"]
    months = (target_date.year - TODAY.year) * 12 + target_date.month - TODAY.month + 1
    p = g["progress"]
    assert p["percent"] == 20.0 and p["remaining"] == 40000 and p["months_left"] == months
    assert p["monthly_needed"] == math.ceil(4_000_000 / months) / 100


def test_contribution_completes_goal(client, ali):
    gid = create(client, ali, name="Phone", goal_type="savings_target", target_amount=30000).json()["goal"]["id"]
    r = client.post(f"/api/goals/{gid}/contribute", json={"amount": 12500.5}, headers=ali["headers"])
    assert r.json()["goal"]["current_amount"] == 12500.5 and r.json()["goal"]["status"] == "active"
    r = client.post(f"/api/goals/{gid}/contribute", json={"amount": 17500}, headers=ali["headers"])
    assert r.json()["goal"]["status"] == "completed"
    assert r.json()["goal"]["progress"]["state"] == "achieved"
    assert "Goal reached" in r.json()["message"]
    assert client.post(f"/api/goals/{gid}/contribute", json={"amount": 1}, headers=ali["headers"]).status_code == 409


def test_contribution_validation(client, ali):
    gid = create(client, ali, name="Save", goal_type="monthly_savings", target_amount=10000).json()["goal"]["id"]
    assert client.post(f"/api/goals/{gid}/contribute", json={"amount": 100}, headers=ali["headers"]).status_code == 422
    gid2 = create(client, ali, name="Car", goal_type="savings_target", target_amount=10000).json()["goal"]["id"]
    assert client.post(f"/api/goals/{gid2}/contribute", json={"amount": -100}, headers=ali["headers"]).status_code == 422


def test_overdue_savings_goal(client, ali, conn):
    gid = create(client, ali, name="Trip", goal_type="savings_target", target_amount=10000,
                 target_date=str(TODAY + timedelta(days=10))).json()["goal"]["id"]
    conn.execute("UPDATE financial_goals SET target_date = ? WHERE id = ?", (str(TODAY - timedelta(days=1)), gid))
    conn.commit()
    assert client.get(f"/api/goals/{gid}", headers=ali["headers"]).json()["progress"]["state"] == "overdue"


# ---------------------------------------------------------------- progress: monthly_savings
def test_monthly_savings_uses_savings_category_this_month(client, ali):
    gid = create(client, ali, name="Monthly saving", goal_type="monthly_savings", target_amount=10000).json()["goal"]["id"]
    spend(client, ali, 4000, "Savings")
    spend(client, ali, 9999, "Food")                   # other categories do not count
    spend(client, ali, 5000, "Savings", LAST_MONTH_DAY)  # last month does not count
    p = client.get(f"/api/goals/{gid}", headers=ali["headers"]).json()["progress"]
    assert (p["current"], p["percent"], p["state"]) == (4000, 40.0, "in_progress")
    spend(client, ali, 6000, "Savings")
    assert client.get(f"/api/goals/{gid}", headers=ali["headers"]).json()["progress"]["state"] == "achieved"


# ---------------------------------------------------------------- progress: spending_reduction
def test_spending_reduction_compares_with_last_month(client, ali):
    spend(client, ali, 10000, "Shopping", LAST_MONTH_DAY)
    spend(client, ali, 7000, "Shopping")
    gid = create(client, ali, name="Cut shopping", goal_type="spending_reduction", category="shopping",
                 target_percent=20).json()["goal"]["id"]
    p = client.get(f"/api/goals/{gid}", headers=ali["headers"]).json()["progress"]
    assert (p["baseline"], p["target"], p["current"], p["remaining"], p["state"]) == (10000, 8000, 7000, 1000, "on_track")
    spend(client, ali, 1500, "Shopping")
    p = client.get(f"/api/goals/{gid}", headers=ali["headers"]).json()["progress"]
    assert p["state"] == "behind" and p["remaining"] == -500


def test_spending_reduction_without_baseline(client, ali):
    g = create(client, ali, name="Cut fun", goal_type="spending_reduction", category="Entertainment", target_percent=10).json()["goal"]
    assert g["progress"]["state"] == "no_baseline"


# ---------------------------------------------------------------- update / delete
def test_update_goal_rules(client, ali):
    gid = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=50000).json()["goal"]["id"]
    monthly = create(client, ali, name="Monthly", goal_type="monthly_savings", target_amount=5000).json()["goal"]["id"]
    h = ali["headers"]
    r = client.put(f"/api/goals/{gid}", json={"target_amount": 60000, "name": "Gaming laptop"}, headers=h)
    assert r.status_code == 200 and r.json()["goal"]["target_amount"] == 60000
    assert client.put(f"/api/goals/{gid}", json={"target_percent": 20}, headers=h).status_code == 422
    assert client.put(f"/api/goals/{monthly}", json={"current_amount": 100}, headers=h).status_code == 422
    assert client.put(f"/api/goals/{gid}", json={"name": "monthly"}, headers=h).status_code == 409
    assert client.put(f"/api/goals/{gid}", json={}, headers=h).status_code == 422
    assert client.put(f"/api/goals/{gid}", json={"status": "cancelled"}, headers=h).json()["goal"]["status"] == "cancelled"
    assert [g["id"] for g in client.get("/api/goals", params={"status": "active"}, headers=h).json()] == [monthly]


def test_delete_goal_requires_approval(client, ali):
    gid = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=50000).json()["goal"]["id"]
    r = client.delete(f"/api/goals/{gid}", headers=ali["headers"])
    assert r.status_code == 202 and "Laptop" in r.json()["approval"]["summary"]
    assert client.get(f"/api/goals/{gid}", headers=ali["headers"]).status_code == 200
    client.post(f"/api/approvals/{r.json()['approval']['id']}/approve", headers=ali["headers"])
    assert client.get(f"/api/goals/{gid}", headers=ali["headers"]).status_code == 404


def test_goal_isolation(client, ali):
    sara = register_and_login(client, "sara@example.com", full_name="Sara")
    gid = create(client, ali, name="Laptop", goal_type="savings_target", target_amount=50000).json()["goal"]["id"]
    for call in (
        lambda: client.get(f"/api/goals/{gid}", headers=sara["headers"]),
        lambda: client.put(f"/api/goals/{gid}", json={"name": "x"}, headers=sara["headers"]),
        lambda: client.post(f"/api/goals/{gid}/contribute", json={"amount": 1}, headers=sara["headers"]),
        lambda: client.delete(f"/api/goals/{gid}", headers=sara["headers"]),
    ):
        assert call().status_code == 404
    assert client.get("/api/goals", headers=sara["headers"]).json() == []
