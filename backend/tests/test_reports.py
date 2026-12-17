"""Phase 10: monthly report, trend and dashboard figures - all calculated from real rows."""

from datetime import date

import pytest

from tests.conftest import register_and_login
from tools.report_tool import _add_months

TODAY = date.today()
FIRST = TODAY.replace(day=1)
PREV = _add_months(FIRST, -1)


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


def add(client, who, amount, category, day, kind="expense"):
    r = client.post("/api/expenses", json={"amount": amount, "category": category, "transaction_date": str(day),
                                           "transaction_type": kind}, headers=who["headers"])
    assert r.status_code == 201, r.text


def test_monthly_report_numbers(client, ali):
    add(client, ali, 3000, "Groceries", FIRST)
    add(client, ali, 1000, "Transport", FIRST)
    add(client, ali, 85000, "Other", FIRST, "income")
    add(client, ali, 2000, "Groceries", PREV)
    client.post("/api/budgets", json={"category": "Groceries", "amount": 4000}, headers=ali["headers"])

    r = client.get("/api/reports/monthly", headers=ali["headers"]).json()
    assert r["month"] == FIRST.strftime("%Y-%m")
    assert (r["total_expenses"], r["total_income"], r["transactions"]) == (4000, 85000, 3)
    assert [(c["category"], c["total"], c["share"]) for c in r["by_category"]] == [("Groceries", 3000, 75.0), ("Transport", 1000, 25.0)]
    assert r["top_category"] == "Groceries"
    assert r["previous_month"] == {"month": PREV.strftime("%Y-%m"), "total_expenses": 2000, "change_percent": 100.0}
    assert len(r["daily"]) >= 28 and r["daily"][0]["total"] == 4000 and sum(d["total"] for d in r["daily"]) == 4000
    assert [(t["month"], t["expenses"]) for t in r["trend"][-2:]] == [(PREV.strftime("%Y-%m"), 2000), (FIRST.strftime("%Y-%m"), 4000)]
    assert len(r["trend"]) == 6
    assert r["budget_comparison"] == [{"category": "Groceries", "budget": 4000, "spent": 3000, "utilization": 75.0,
                                       "level": r["budget_comparison"][0]["level"]}]


def test_previous_month_report_and_validation(client, ali):
    add(client, ali, 2000, "Groceries", PREV)
    r = client.get(f"/api/reports/monthly?month={PREV:%Y-%m}", headers=ali["headers"]).json()
    assert r["total_expenses"] == 2000 and r["trend"][-1]["month"] == PREV.strftime("%Y-%m")
    future = _add_months(FIRST, 1)
    assert client.get(f"/api/reports/monthly?month={future:%Y-%m}", headers=ali["headers"]).status_code == 422
    assert client.get("/api/reports/monthly?month=2026-13", headers=ali["headers"]).status_code == 422


def test_empty_month_is_honest(client, ali):
    r = client.get("/api/reports/monthly", headers=ali["headers"]).json()
    assert r["total_expenses"] == 0 and r["by_category"] == [] and r["top_category"] is None
    assert r["previous_month"]["change_percent"] is None


def test_dashboard_summary(client, ali):
    add(client, ali, 3000, "Groceries", FIRST)
    client.post("/api/memory", json={"key": "monthly_income", "value": "85000"}, headers=ali["headers"])
    client.post("/api/budgets", json={"category": "Overall", "amount": 20000}, headers=ali["headers"])
    client.post("/api/goals", json={"name": "Laptop", "goal_type": "savings_target", "target_amount": 50000},
                headers=ali["headers"])
    d = client.get("/api/reports/dashboard", headers=ali["headers"]).json()
    assert d["monthly_income"] == 85000 and d["total_expenses"] == 3000
    assert d["budget"]["amount"] == 20000 and d["budget"]["remaining"] == 17000
    assert [r["amount"] for r in d["recent"]] == [3000]
    assert d["goals"][0]["name"] == "Laptop" and d["goals_total"] == 1
    assert len(d["trend"]) == 6 and d["by_category"][0]["category"] == "Groceries"


def test_reports_are_per_user(client, ali):
    add(client, ali, 3000, "Groceries", FIRST)
    sara = register_and_login(client, "sara@example.com", full_name="Sara Ahmed")
    assert client.get("/api/reports/dashboard", headers=sara["headers"]).json()["total_expenses"] == 0
    assert client.get("/api/reports/monthly", headers=sara["headers"]).json()["transactions"] == 0
    assert client.get("/api/reports/dashboard").status_code == 401
