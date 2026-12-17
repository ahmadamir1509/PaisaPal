"""Tool 7: generate_weekly_report() - weekly analytics from actual SQLite records.

Every number here is calculated in Python from the user's own rows. Gemini never
produces report statistics; at most it phrases them.

Week = Monday..Sunday. The report contains: total expenses and income, category-wise
spending, highest category, number of transactions, a 7-day daily breakdown (zero-filled),
comparison with the previous week, this month's budget utilisation and goal progress.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from database.models import format_pkr, paisa_to_rupees
from schemas.common import ToolResult, ToolStatus


def _rupees(paisa: int) -> float:
    return float(paisa_to_rupees(paisa))


def week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def _week_totals(conn, user_id: int, start: date, end: date) -> dict:
    row = conn.execute(
        """SELECT COUNT(*) AS n,
                  COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount_paisa END), 0) AS spent,
                  COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount_paisa END), 0) AS earned
           FROM expenses WHERE user_id = ? AND transaction_date BETWEEN ? AND ?""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchone()
    return {"count": row["n"], "spent": row["spent"], "earned": row["earned"]}


def generate_weekly_report(conn, user_id: int, week_of: date | None = None) -> ToolResult:
    from tools.budget_tool import calculate_budget
    from tools.goal_tool import list_goals

    today = date.today()
    week_of = week_of or today
    if week_of > today:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="A report cannot be made for a future week.")
    start, end = week_bounds(week_of)
    prev_start, prev_end = start - timedelta(days=7), start - timedelta(days=1)

    this_week = _week_totals(conn, user_id, start, end)
    last_week = _week_totals(conn, user_id, prev_start, prev_end)

    cats = conn.execute(
        """SELECT category, SUM(amount_paisa) AS total, COUNT(*) AS n FROM expenses
           WHERE user_id = ? AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?
           GROUP BY category ORDER BY total DESC, category""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    spent = this_week["spent"]
    by_category = [
        {"category": r["category"], "total": _rupees(r["total"]), "count": r["n"],
         "share": float((Decimal(r["total"]) * 100 / Decimal(spent)).quantize(Decimal("0.1"), ROUND_HALF_UP)) if spent else 0.0}
        for r in cats
    ]

    daily_rows = {
        r["d"]: r["total"]
        for r in conn.execute(
            """SELECT transaction_date AS d, SUM(amount_paisa) AS total FROM expenses
               WHERE user_id = ? AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?
               GROUP BY transaction_date""",
            (user_id, start.isoformat(), end.isoformat()),
        )
    }
    daily = []
    for i in range(7):
        d = start + timedelta(days=i)
        daily.append({"date": d.isoformat(), "label": d.strftime("%a"), "total": _rupees(daily_rows.get(d.isoformat(), 0)),
                      "future": d > today})

    prev = last_week["spent"]
    change_pct = (
        float((Decimal(spent - prev) * 100 / Decimal(prev)).quantize(Decimal("0.1"), ROUND_HALF_UP)) if prev else None
    )

    month = (end if end <= today else today).strftime("%Y-%m")
    budget = calculate_budget(conn, user_id, month).data or {}
    overall = budget.get("overall") or {}
    goals = [
        {"name": g["name"], "goal_type": g["goal_type"], "state": g["progress"]["state"], "percent": g["progress"].get("percent")}
        for g in list_goals(conn, user_id, "active")
    ]

    data = {
        "week_start": start.isoformat(),
        "week_end": end.isoformat(),
        "label": f"{start:%d %b} – {end:%d %b %Y}",
        "total_expenses": _rupees(spent),
        "total_income": _rupees(this_week["earned"]),
        "transactions": this_week["count"],
        "by_category": by_category,
        "top_category": by_category[0]["category"] if by_category else None,
        "daily": daily,
        "previous_week": {"week_start": prev_start.isoformat(), "total_expenses": _rupees(prev), "change_percent": change_pct},
        "budget": {"month": month, "source": overall.get("source"), "amount": overall.get("amount"),
                   "spent": overall.get("spent"), "utilization": overall.get("utilization"), "level": overall.get("level"),
                   "alerts": len(budget.get("alerts", []))},
        "goals": goals,
    }
    if this_week["count"] == 0:
        message = f"No transactions recorded for the week {data['label']}."
    else:
        message = f"Week {data['label']}: spent {format_pkr(spent)} in {this_week['count']} transaction(s)."
    return ToolResult(status=ToolStatus.SUCCESS, message=message, data=data)


# --------------------------------------------------------------------------- monthly report + trend

def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def _month_end(first: date) -> date:
    return _add_months(first, 1) - timedelta(days=1)


def _parse_month(month: str | None, today: date) -> date | None:
    if not month:
        return _month_start(today)
    try:
        y, m = (int(x) for x in month.split("-"))
        return date(y, m, 1)
    except ValueError:
        return None


def monthly_trend(conn, user_id: int, months: int = 6, until: date | None = None) -> list[dict]:
    """Expense and income totals for the last `months` calendar months (zero-filled, oldest first)."""
    last = _month_start(until or date.today())
    first = _add_months(last, -(months - 1))
    rows = {
        r["m"]: r
        for r in conn.execute(
            """SELECT substr(transaction_date, 1, 7) AS m,
                      COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount_paisa END), 0) AS spent,
                      COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount_paisa END), 0) AS earned,
                      COUNT(*) AS n
               FROM expenses WHERE user_id = ? AND transaction_date BETWEEN ? AND ?
               GROUP BY m""",
            (user_id, first.isoformat(), _month_end(last).isoformat()),
        )
    }
    out = []
    for i in range(months):
        m = _add_months(first, i)
        key = m.strftime("%Y-%m")
        r = rows.get(key)
        out.append({"month": key, "label": m.strftime("%b %Y"), "expenses": _rupees(r["spent"]) if r else 0.0,
                    "income": _rupees(r["earned"]) if r else 0.0, "transactions": r["n"] if r else 0})
    return out


def _category_totals(conn, user_id: int, start: date, end: date) -> tuple[list[dict], int]:
    cats = conn.execute(
        """SELECT category, SUM(amount_paisa) AS total, COUNT(*) AS n FROM expenses
           WHERE user_id = ? AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?
           GROUP BY category ORDER BY total DESC, category""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    spent = sum(r["total"] for r in cats)
    return [
        {"category": r["category"], "total": _rupees(r["total"]), "count": r["n"],
         "share": float((Decimal(r["total"]) * 100 / Decimal(spent)).quantize(Decimal("0.1"), ROUND_HALF_UP)) if spent else 0.0}
        for r in cats
    ], spent


def generate_monthly_report(conn, user_id: int, month: str | None = None) -> ToolResult:
    """Monthly report: totals, categories, daily breakdown, 6-month trend, budget vs actual, goals."""
    from tools.budget_tool import calculate_budget
    from tools.goal_tool import list_goals

    today = date.today()
    first = _parse_month(month, today)
    if first is None:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="Month must look like 2026-12.")
    if first > _month_start(today):
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="A report cannot be made for a future month.")
    last = _month_end(first)
    key = first.strftime("%Y-%m")

    totals = _week_totals(conn, user_id, first, last)
    by_category, spent = _category_totals(conn, user_id, first, last)
    prev_first = _add_months(first, -1)
    prev = _week_totals(conn, user_id, prev_first, _month_end(prev_first))["spent"]

    daily_rows = {
        r["d"]: r["total"]
        for r in conn.execute(
            """SELECT transaction_date AS d, SUM(amount_paisa) AS total FROM expenses
               WHERE user_id = ? AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?
               GROUP BY transaction_date""",
            (user_id, first.isoformat(), last.isoformat()),
        )
    }
    daily = []
    d = first
    while d <= last:
        daily.append({"date": d.isoformat(), "label": str(d.day), "total": _rupees(daily_rows.get(d.isoformat(), 0)),
                      "future": d > today})
        d += timedelta(days=1)

    budget = calculate_budget(conn, user_id, key).data or {}
    overall = budget.get("overall") or {}
    comparison = [
        {"category": c["category"], "budget": c["amount"], "spent": c["spent"], "utilization": c["utilization"],
         "level": c["level"]}
        for c in budget.get("categories", []) if c["category"] != "Overall"
    ]
    goals = [
        {"name": g["name"], "goal_type": g["goal_type"], "state": g["progress"]["state"],
         "percent": g["progress"].get("percent")}
        for g in list_goals(conn, user_id, "active")
    ]
    data = {
        "month": key,
        "label": first.strftime("%B %Y"),
        "total_expenses": _rupees(spent),
        "total_income": _rupees(totals["earned"]),
        "transactions": totals["count"],
        "by_category": by_category,
        "top_category": by_category[0]["category"] if by_category else None,
        "daily": daily,
        "previous_month": {"month": prev_first.strftime("%Y-%m"), "total_expenses": _rupees(prev),
                           "change_percent": float((Decimal(spent - prev) * 100 / Decimal(prev)).quantize(Decimal("0.1"), ROUND_HALF_UP)) if prev else None},
        "trend": monthly_trend(conn, user_id, 6, first),
        "budget": {"source": overall.get("source"), "amount": overall.get("amount"), "spent": overall.get("spent"),
                   "remaining": overall.get("remaining"), "utilization": overall.get("utilization"),
                   "level": overall.get("level")},
        "budget_comparison": comparison,
        "alerts": budget.get("alerts", []),
        "goals": goals,
    }
    message = (f"No transactions recorded in {data['label']}." if totals["count"] == 0
               else f"{data['label']}: spent {format_pkr(spent)} in {totals['count']} transaction(s).")
    return ToolResult(status=ToolStatus.SUCCESS, message=message, data=data)


def dashboard_summary(conn, user_id: int) -> dict:
    """Everything the Dashboard shows, from real records (one request instead of many)."""
    from memory.memory_manager import get_monthly_income_paisa
    from tools.budget_tool import calculate_budget
    from tools.goal_tool import list_goals
    from tools.recurring_tool import list_due

    today = date.today()
    first = _month_start(today)
    key = first.strftime("%Y-%m")
    totals = _week_totals(conn, user_id, first, _month_end(first))
    by_category, spent = _category_totals(conn, user_id, first, _month_end(first))
    budget = calculate_budget(conn, user_id, key).data or {}
    overall = budget.get("overall") or {}
    income = get_monthly_income_paisa(conn, user_id)
    recent = conn.execute(
        """SELECT id, amount_paisa, category, description, transaction_date, transaction_type FROM expenses
           WHERE user_id = ? ORDER BY transaction_date DESC, id DESC LIMIT 6""",
        (user_id,),
    ).fetchall()
    goals = list_goals(conn, user_id, "active")
    return {
        "month": key,
        "month_label": first.strftime("%B %Y"),
        "monthly_income": _rupees(income) if income is not None else None,  # from long-term memory, if provided
        "income_recorded": _rupees(totals["earned"]),
        "total_expenses": _rupees(spent),
        "transactions": totals["count"],
        "budget": {"source": overall.get("source"), "amount": overall.get("amount"),
                   "remaining": overall.get("remaining"), "utilization": overall.get("utilization"),
                   "level": overall.get("level"), "daily_allowance": overall.get("daily_allowance"),
                   "days_left": overall.get("days_left")},
        "alerts": budget.get("alerts", []),
        "by_category": by_category,
        "trend": monthly_trend(conn, user_id, 6, today),
        "recent": [{"id": r["id"], "amount": _rupees(r["amount_paisa"]), "category": r["category"],
                    "description": r["description"], "transaction_date": r["transaction_date"],
                    "transaction_type": r["transaction_type"]} for r in recent],
        "goals": [{"id": g["id"], "name": g["name"], "goal_type": g["goal_type"], "progress": g["progress"]}
                  for g in goals[:4]],
        "goals_total": len(goals),
        "due_recurring": len(list_due(conn, user_id, today)),
    }
