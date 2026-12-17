"""Phase 4: budgets, deterministic calculations, threshold alerts, duplicates, approvals, isolation."""

from datetime import date

import pytest

from schemas.budget import BudgetCreate
from tests.conftest import register_and_login
from tools.budget_tool import assess, set_budget

TODAY = date.today()
MONTH = TODAY.strftime("%Y-%m")
PREV_MONTH = (TODAY.replace(day=1).toordinal() - 1)
PREV_MONTH = date.fromordinal(PREV_MONTH).strftime("%Y-%m")


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


def budget(client, who, category, amount, month=MONTH, **extra):
    return client.post("/api/budgets", json={"month": month, "category": category, "amount": amount, **extra}, headers=who["headers"])


def spend(client, who, amount, category, when=None, kind="expense"):
    r = client.post(
        "/api/expenses",
        json={"amount": amount, "category": category, "transaction_date": str(when or TODAY), "transaction_type": kind},
        headers=who["headers"],
    )
    assert r.status_code == 201, r.text


def summary(client, who, month=MONTH):
    r = client.get("/api/budgets/summary", params={"month": month}, headers=who["headers"])
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- pure calculation (no LLM)
@pytest.mark.parametrize(
    "spent, amount, expected",
    [
        (0, 1000, (0.0, "ok", None)),
        (7_499, 10_000, (75.0, "warning", 75)),       # 74.99 rounds to 75.0 -> crosses 75
        (7_400, 10_000, (74.0, "ok", None)),
        (7_500, 10_000, (75.0, "warning", 75)),
        (8_999, 10_000, (90.0, "critical", 90)),
        (8_900, 10_000, (89.0, "warning", 75)),
        (9_000, 10_000, (90.0, "critical", 90)),
        (10_000, 10_000, (100.0, "exceeded", 100)),
        (12_000, 10_000, (120.0, "exceeded", 100)),
    ],
)
def test_assess_thresholds(spent, amount, expected):
    assert assess(spent, amount, [75, 90, 100]) == expected


def test_assess_zero_and_missing_budget_are_safe():
    assert assess(0, 0, [75, 90, 100]) == (None, "ok", None)          # no division by zero
    assert assess(500, 0, [75, 90, 100]) == (None, "exceeded", None)
    assert assess(500, None, []) == (None, "ok", None)


def test_assess_custom_thresholds_and_overspend_without_100():
    assert assess(5_000, 10_000, [50]) == (50.0, "warning", 50)
    assert assess(11_000, 10_000, [50]) == (110.0, "exceeded", 50)  # over budget is always exceeded


# ---------------------------------------------------------------- create / validate / duplicates
def test_create_budget(client, ali):
    r = budget(client, ali, "groceries", 10000)
    assert r.status_code == 201
    body = r.json()
    assert body["budget"]["category"] == "Groceries"
    assert body["budget"]["alert_thresholds"] == [75, 90, 100]
    assert "Rs. 10,000" in body["message"]


def test_month_defaults_to_current(client, ali):
    r = client.post("/api/budgets", json={"category": "Overall", "amount": 50000}, headers=ali["headers"])
    assert r.json()["budget"]["month"] == MONTH


@pytest.mark.parametrize(
    "payload",
    [
        {"category": "Food", "amount": -1},
        {"category": "Food", "amount": 10.555},
        {"category": "Crypto", "amount": 100},
        {"category": "Food", "amount": 100, "month": "2026-13"},
        {"category": "Food", "amount": 100, "month": "Dec 2026"},
        {"category": "Food", "amount": 100, "alert_thresholds": [0]},
        {"category": "Food", "amount": 100, "alert_thresholds": [10, 20, 30, 40, 50, 60]},
    ],
)
def test_invalid_budgets_rejected(client, ali, payload):
    assert client.post("/api/budgets", json=payload, headers=ali["headers"]).status_code == 422


def test_zero_budget_allowed(client, ali):
    assert budget(client, ali, "Entertainment", 0).status_code == 201


def test_duplicate_budget_via_form_is_conflict(client, ali):
    budget(client, ali, "Groceries", 10000)
    r = budget(client, ali, "Groceries", 12000)
    assert r.status_code == 409 and "already exists" in r.json()["detail"]


def test_agent_correction_updates_existing_budget(client, ali, conn):
    """'My grocery budget is Rs. 10,000' ... 'Actually, Rs. 12,000' -> one row, new amount."""
    uid = ali["user"]["id"]
    first = set_budget(conn, uid, BudgetCreate(category="Groceries", amount=10000), upsert=True)
    second = set_budget(conn, uid, BudgetCreate(category="Groceries", amount=12000), upsert=True)
    assert first.status == second.status == "success"
    assert second.message.endswith("from Rs. 10,000 to Rs. 12,000.")
    assert second.data["id"] == first.data["id"]
    rows = conn.execute("SELECT amount_paisa FROM budgets WHERE user_id = ?", (uid,)).fetchall()
    assert [r[0] for r in rows] == [1_200_000]


def test_same_category_different_month_is_allowed(client, ali):
    assert budget(client, ali, "Groceries", 10000).status_code == 201
    assert budget(client, ali, "Groceries", 9000, month=PREV_MONTH).status_code == 201


# ---------------------------------------------------------------- update / delete
def test_update_amount_and_thresholds(client, ali):
    bid = budget(client, ali, "Food", 5000).json()["budget"]["id"]
    r = client.put(f"/api/budgets/{bid}", json={"amount": 6000, "alert_thresholds": [100, 80]}, headers=ali["headers"])
    assert r.status_code == 200
    assert r.json()["budget"]["amount"] == 6000
    assert r.json()["budget"]["alert_thresholds"] == [80, 100]  # sorted
    assert client.put(f"/api/budgets/{bid}", json={}, headers=ali["headers"]).status_code == 422
    assert client.put(f"/api/budgets/{bid}", json={"amount": None}, headers=ali["headers"]).status_code == 422


def test_delete_budget_needs_approval(client, ali):
    bid = budget(client, ali, "Food", 5000).json()["budget"]["id"]
    r = client.delete(f"/api/budgets/{bid}", headers=ali["headers"])
    assert r.status_code == 202
    assert client.get(f"/api/budgets/{bid}", headers=ali["headers"]).status_code == 200
    approve = client.post(f"/api/approvals/{r.json()['approval']['id']}/approve", headers=ali["headers"])
    assert approve.status_code == 200
    assert client.get(f"/api/budgets/{bid}", headers=ali["headers"]).status_code == 404


# ---------------------------------------------------------------- calculate_budget
def test_summary_calculates_from_real_records(client, ali):
    budget(client, ali, "Overall", 50000)
    budget(client, ali, "Groceries", 10000)
    budget(client, ali, "Transport", 4000)
    spend(client, ali, 9200, "Groceries")        # 92% -> critical
    spend(client, ali, 1000, "Transport")        # 25% -> ok
    spend(client, ali, 3000, "Shopping")         # no budget -> unbudgeted
    spend(client, ali, 80000, "Other", kind="income")  # income is not spending

    s = summary(client, ali)
    assert s["total_spent"] == 13200
    assert s["overall"]["source"] == "overall"
    assert s["overall"]["remaining"] == 50000 - 13200
    assert s["overall"]["utilization"] == 26.4
    assert s["overall"]["level"] == "ok"

    cats = {c["category"]: c for c in s["categories"]}
    assert cats["Groceries"]["remaining"] == 800
    assert cats["Groceries"]["utilization"] == 92.0
    assert cats["Groceries"]["level"] == "critical"
    assert cats["Transport"]["level"] == "ok"
    assert [u["category"] for u in s["unbudgeted"]] == ["Shopping"]

    assert len(s["alerts"]) == 1
    assert s["alerts"][0]["message"] == "Groceries budget: 92% of Rs. 10,000 used, Rs. 800 left."


def test_alerts_sorted_by_severity_and_exceeded_message(client, ali):
    budget(client, ali, "Food", 1000)
    budget(client, ali, "Bills", 1000)
    spend(client, ali, 800, "Food")    # warning
    spend(client, ali, 1250, "Bills")  # exceeded
    alerts = summary(client, ali)["alerts"]
    # No Overall budget -> total (Rs. 2,050) is compared to the category sum (Rs. 2,000): also exceeded.
    assert [(a["category"], a["level"]) for a in alerts] == [
        ("Overall budget", "exceeded"),
        ("Bills budget", "exceeded"),
        ("Food budget", "warning"),
    ]
    assert alerts[1]["message"] == "Bills budget exceeded by Rs. 250 (125% of Rs. 1,000)."


def test_overall_falls_back_to_sum_of_categories(client, ali):
    budget(client, ali, "Food", 6000)
    budget(client, ali, "Bills", 4000)
    spend(client, ali, 9500, "Food")
    s = summary(client, ali)
    assert s["overall"]["source"] == "sum_of_categories"
    assert s["overall"]["amount"] == 10000
    assert s["overall"]["level"] == "critical"
    assert any("sum of your category budgets" in n for n in s["notes"])


def test_note_when_categories_exceed_overall(client, ali):
    budget(client, ali, "Overall", 5000)
    budget(client, ali, "Food", 4000)
    budget(client, ali, "Rent", 3000)
    assert any("more than your overall budget" in n for n in summary(client, ali)["notes"])


def test_zero_budget_in_summary(client, ali):
    budget(client, ali, "Entertainment", 0)
    spend(client, ali, 500, "Entertainment")
    cat = summary(client, ali)["categories"][0]
    assert cat["utilization"] is None and cat["level"] == "exceeded" and cat["remaining"] == -500


def test_summary_only_counts_selected_month(client, ali):
    budget(client, ali, "Food", 1000, month=PREV_MONTH)
    spend(client, ali, 700, "Food")  # this month, not last month
    assert summary(client, ali, PREV_MONTH)["total_spent"] == 0
    assert summary(client, ali)["total_spent"] == 700


def test_daily_allowance_for_current_month(client, ali):
    budget(client, ali, "Overall", 30000)
    o = summary(client, ali)["overall"]
    assert o["days_left"] >= 1
    assert o["daily_allowance"] == pytest.approx(30000 / o["days_left"], abs=0.01)
    assert summary(client, ali, PREV_MONTH)["overall"]["days_left"] is None


def test_empty_month(client, ali):
    s = summary(client, ali)
    assert s["overall"]["source"] == "none" and s["alerts"] == [] and s["total_spent"] == 0


# ---------------------------------------------------------------- copy
def test_copy_budgets_skips_existing(client, ali):
    budget(client, ali, "Food", 5000, month=PREV_MONTH)
    budget(client, ali, "Rent", 30000, month=PREV_MONTH)
    budget(client, ali, "Food", 6000)  # already exists in target
    r = client.post("/api/budgets/copy", json={"from_month": PREV_MONTH, "to_month": MONTH}, headers=ali["headers"])
    assert r.status_code == 200
    assert r.json()["copied"] == ["Rent"] and r.json()["skipped"] == ["Food"]
    items = {b["category"]: b["amount"] for b in client.get("/api/budgets", params={"month": MONTH}, headers=ali["headers"]).json()["items"]}
    assert items == {"Food": 6000, "Rent": 30000}


# ---------------------------------------------------------------- isolation
def test_users_cannot_see_or_change_each_others_budgets(client, ali):
    sara = register_and_login(client, "sara@example.com", full_name="Sara")
    bid = budget(client, ali, "Food", 5000).json()["budget"]["id"]
    spend(client, ali, 4000, "Food")
    assert client.get(f"/api/budgets/{bid}", headers=sara["headers"]).status_code == 404
    assert client.put(f"/api/budgets/{bid}", json={"amount": 1}, headers=sara["headers"]).status_code == 404
    assert client.delete(f"/api/budgets/{bid}", headers=sara["headers"]).status_code == 404
    assert client.get("/api/budgets", headers=sara["headers"]).json()["items"] == []
    assert summary(client, sara)["total_spent"] == 0
    # Sara can create her own Food budget for the same month (unique per user)
    assert budget(client, sara, "Food", 3000).status_code == 201
