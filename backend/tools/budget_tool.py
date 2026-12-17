"""Budget tools: set/update/delete budgets and calculate_budget (Tool 4).

All arithmetic is deterministic Python on integer paisa:
    Remaining   = Budget - Spent
    Utilization = Spent / Budget x 100
The LLM never computes these numbers; it only reads them from this tool's output.

Duplicate prevention: the database allows one active budget per
(user, month, category). set_budget(upsert=True) - used by the agent for
"Actually, my grocery budget is Rs. 12,000" - updates the existing row instead
of creating a second one. The REST form uses upsert=False and gets a CONFLICT.
"""

import calendar
import json
import sqlite3
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from database.db import transaction
from database.models import CATEGORIES, OVERALL_BUDGET, format_pkr, paisa_to_rupees
from schemas.budget import BudgetCreate, BudgetUpdate, current_month
from schemas.common import ToolResult, ToolStatus
from services import approval_service

_LEVEL_RANK = {"exceeded": 0, "critical": 1, "warning": 2, "ok": 3}


# ---------------------------------------------------------------- helpers
def _money(paisa: int | None) -> float | None:
    return None if paisa is None else float(paisa_to_rupees(paisa))


def month_label(month: str) -> str:
    return datetime.strptime(month + "-01", "%Y-%m-%d").strftime("%B %Y")


def _month_range(month: str) -> tuple[str, str]:
    year, mon = map(int, month.split("-"))
    last = calendar.monthrange(year, mon)[1]
    return f"{month}-01", f"{month}-{last:02d}"


def row_to_budget(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "month": row["month"],
        "category": row["category"],
        "amount": _money(row["amount_paisa"]),
        "alert_thresholds": json.loads(row["alert_thresholds"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _fetch(conn, user_id: int, budget_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM budgets WHERE id = ? AND user_id = ? AND is_active = 1", (budget_id, user_id)
    ).fetchone()


def _find_active(conn, user_id: int, month: str, category: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM budgets WHERE user_id = ? AND month = ? AND category = ? AND is_active = 1",
        (user_id, month, category),
    ).fetchone()


def _name(category: str) -> str:
    return "Overall budget" if category == OVERALL_BUDGET else f"{category} budget"


# ---------------------------------------------------------------- read
def get_budget(conn, user_id: int, budget_id: int) -> ToolResult:
    row = _fetch(conn, user_id, budget_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Budget #{budget_id} was not found.")
    return ToolResult(status=ToolStatus.SUCCESS, message="Budget found.", data=row_to_budget(row))


def list_budgets(conn, user_id: int, month: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM budgets WHERE user_id = ? AND month = ? AND is_active = 1 "
        "ORDER BY category = 'Overall' DESC, category",
        (user_id, month),
    ).fetchall()
    return [row_to_budget(r) for r in rows]


# ---------------------------------------------------------------- write
def set_budget(conn, user_id: int, data: BudgetCreate, *, upsert: bool) -> ToolResult:
    """Create a budget. With upsert=True an existing active budget is corrected instead."""
    amount = int((data.amount * 100).quantize(Decimal("1")))  # 0 is a valid budget
    thresholds = json.dumps(data.alert_thresholds)
    label = f"{_name(data.category)} for {month_label(data.month)}"

    existing = _find_active(conn, user_id, data.month, data.category)
    if existing is not None:
        if not upsert:
            return ToolResult(
                status=ToolStatus.CONFLICT,
                message=f"A {label} already exists ({format_pkr(existing['amount_paisa'])}). Edit it instead.",
                data=row_to_budget(existing),
            )
        if existing["amount_paisa"] == amount and existing["alert_thresholds"] == thresholds:
            return ToolResult(
                status=ToolStatus.SUCCESS,
                message=f"Your {label} is already {format_pkr(amount)}. Nothing changed.",
                data=row_to_budget(existing),
            )
        with transaction(conn):
            conn.execute(
                "UPDATE budgets SET amount_paisa = ?, alert_thresholds = ? WHERE id = ? AND user_id = ?",
                (amount, thresholds, existing["id"], user_id),
            )
        row = _fetch(conn, user_id, existing["id"])
        return ToolResult(
            status=ToolStatus.SUCCESS,
            message=f"Updated your {label} from {format_pkr(existing['amount_paisa'])} to {format_pkr(amount)}.",
            data=row_to_budget(row),
        )

    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO budgets (user_id, month, category, amount_paisa, alert_thresholds) VALUES (?, ?, ?, ?, ?)",
                (user_id, data.month, data.category, amount, thresholds),
            )
    except sqlite3.IntegrityError:  # a parallel request created it first
        return ToolResult(status=ToolStatus.CONFLICT, message=f"A {label} already exists. Edit it instead.")
    row = _fetch(conn, user_id, cur.lastrowid)
    return ToolResult(status=ToolStatus.SUCCESS, message=f"Set your {label} to {format_pkr(amount)}.", data=row_to_budget(row))


def update_budget(conn, user_id: int, budget_id: int, changes: BudgetUpdate) -> ToolResult:
    before = _fetch(conn, user_id, budget_id)
    if before is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Budget #{budget_id} was not found.")
    new: dict = {}
    if changes.amount is not None:
        new["amount_paisa"] = int((changes.amount * 100).quantize(Decimal("1")))
    if changes.alert_thresholds is not None:
        new["alert_thresholds"] = json.dumps(changes.alert_thresholds)
    new = {k: v for k, v in new.items() if before[k] != v}
    if not new:
        return ToolResult(status=ToolStatus.SUCCESS, message="Nothing changed.", data=row_to_budget(before))

    set_sql = ", ".join(f"{col} = ?" for col in new)  # columns from a fixed list above
    with transaction(conn):
        conn.execute(f"UPDATE budgets SET {set_sql} WHERE id = ? AND user_id = ?", (*new.values(), budget_id, user_id))
    after = _fetch(conn, user_id, budget_id)

    parts = []
    if "amount_paisa" in new:
        parts.append(f"amount {format_pkr(before['amount_paisa'])} → {format_pkr(after['amount_paisa'])}")
    if "alert_thresholds" in new:
        parts.append(f"alerts at {', '.join(f'{t}%' for t in json.loads(after['alert_thresholds']))}")
    label = f"{_name(after['category'])} for {month_label(after['month'])}"
    return ToolResult(status=ToolStatus.SUCCESS, message=f"Updated your {label}: {'; '.join(parts)}.", data=row_to_budget(after))


def delete_budget(conn, user_id: int, budget_id: int) -> ToolResult:
    """Request deletion; the budget is removed only after the user approves."""
    row = _fetch(conn, user_id, budget_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Budget #{budget_id} was not found.")
    approval = approval_service.request_approval(
        conn,
        user_id,
        action_type="delete_budget",
        target_id=budget_id,
        summary=f"Delete the {_name(row['category'])} of {format_pkr(row['amount_paisa'])} for {month_label(row['month'])}",
        payload=row_to_budget(row),
    )
    return ToolResult(status=ToolStatus.APPROVAL_REQUIRED, message="Deleting this budget needs your confirmation.", data=approval)


def execute_delete_budget(conn, user_id: int, budget_id: int) -> ToolResult:
    """Called ONLY by approval_service.approve() inside its transaction."""
    row = _fetch(conn, user_id, budget_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Budget #{budget_id} no longer exists.")
    conn.execute("DELETE FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id))
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"Deleted the {_name(row['category'])} for {month_label(row['month'])}.",
        data={"id": budget_id},
    )


def copy_budgets(conn, user_id: int, from_month: str, to_month: str) -> ToolResult:
    """Copy one month's budgets to another, skipping categories that already have one."""
    if from_month == to_month:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="Choose two different months.")
    source = conn.execute(
        "SELECT category, amount_paisa, alert_thresholds FROM budgets WHERE user_id = ? AND month = ? AND is_active = 1",
        (user_id, from_month),
    ).fetchall()
    if not source:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"No budgets found for {month_label(from_month)}.")
    copied, skipped = [], []
    with transaction(conn):
        for b in source:
            if _find_active(conn, user_id, to_month, b["category"]):
                skipped.append(b["category"])
                continue
            conn.execute(
                "INSERT INTO budgets (user_id, month, category, amount_paisa, alert_thresholds) VALUES (?, ?, ?, ?, ?)",
                (user_id, to_month, b["category"], b["amount_paisa"], b["alert_thresholds"]),
            )
            copied.append(b["category"])
    msg = f"Copied {len(copied)} budget(s) from {month_label(from_month)} to {month_label(to_month)}."
    if skipped:
        msg += f" Skipped {len(skipped)} that already existed: {', '.join(skipped)}."
    return ToolResult(status=ToolStatus.SUCCESS, message=msg, data={"copied": copied, "skipped": skipped})


# ---------------------------------------------------------------- Tool 4: calculate_budget
def assess(spent: int, amount: int | None, thresholds: list[int]) -> tuple[float | None, str, int | None]:
    """Return (utilization %, level, highest threshold crossed). Pure function, unit-tested."""
    if amount is None:
        return None, "ok", None
    if amount == 0:  # avoid division by zero: any spending exceeds a zero budget
        return None, ("exceeded" if spent > 0 else "ok"), None
    utilization = (Decimal(spent) * 100 / Decimal(amount)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    crossed = [t for t in thresholds if utilization >= t]
    triggered = max(crossed) if crossed else None
    if spent > amount or (triggered is not None and triggered >= 100):
        level = "exceeded"
    elif triggered is None:
        level = "ok"
    elif triggered >= 90:
        level = "critical"
    else:
        level = "warning"
    return float(utilization), level, triggered


def _alert(name: str, spent: int, amount: int | None, utilization, level: str, triggered) -> dict | None:
    if level == "ok" or amount is None:
        return None
    if amount == 0:
        message = f"{name} is Rs. 0, but {format_pkr(spent)} has been spent."
    elif spent > amount:
        message = f"{name} exceeded by {format_pkr(spent - amount)} ({utilization:g}% of {format_pkr(amount)})."
    elif spent == amount:
        message = f"{name} fully used: {format_pkr(spent)} of {format_pkr(amount)}."
    else:
        message = f"{name}: {utilization:g}% of {format_pkr(amount)} used, {format_pkr(amount - spent)} left."
    return {"level": level, "category": name, "threshold": triggered, "message": message}


def calculate_budget(conn, user_id: int, month: str | None = None) -> ToolResult:
    month = month or current_month()
    start, end = _month_range(month)

    spending = {
        r["category"]: (r["total"], r["n"])
        for r in conn.execute(
            """SELECT category, SUM(amount_paisa) AS total, COUNT(*) AS n FROM expenses
               WHERE user_id = ? AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?
               GROUP BY category""",
            (user_id, start, end),
        )
    }
    total_spent = sum(t for t, _ in spending.values())
    total_txn = sum(n for _, n in spending.values())
    budgets = {
        r["category"]: r
        for r in conn.execute(
            "SELECT * FROM budgets WHERE user_id = ? AND month = ? AND is_active = 1", (user_id, month)
        )
    }

    alerts, categories, unbudgeted = [], [], []
    for cat in CATEGORIES:
        spent, n = spending.get(cat, (0, 0))
        b = budgets.get(cat)
        thresholds = json.loads(b["alert_thresholds"]) if b else []
        amount = b["amount_paisa"] if b else None
        utilization, level, triggered = assess(spent, amount, thresholds)
        status = {
            "budget_id": b["id"] if b else None,
            "category": cat,
            "amount": _money(amount),
            "spent": _money(spent),
            "remaining": _money(amount - spent) if amount is not None else None,
            "utilization": utilization,
            "level": level,
            "triggered_threshold": triggered,
            "alert_thresholds": thresholds,
            "transactions": n,
        }
        if b:
            categories.append(status)
            if a := _alert(_name(cat), spent, amount, utilization, level, triggered):
                alerts.append(a)
        elif spent > 0:
            unbudgeted.append(status)

    # Overall: an explicit 'Overall' budget, otherwise the sum of category budgets
    notes = []
    overall_row = budgets.get(OVERALL_BUDGET)
    category_sum = sum(budgets[c]["amount_paisa"] for c in budgets if c != OVERALL_BUDGET)
    if overall_row is not None:
        source, overall_amount = "overall", overall_row["amount_paisa"]
        overall_thresholds = json.loads(overall_row["alert_thresholds"])
        if category_sum > overall_amount:
            notes.append(
                f"Your category budgets add up to {format_pkr(category_sum)}, "
                f"more than your overall budget of {format_pkr(overall_amount)}."
            )
    elif categories:
        source, overall_amount = "sum_of_categories", category_sum
        overall_thresholds = sorted({t for c in categories for t in c["alert_thresholds"]}) or [75, 90, 100]
        notes.append("No overall budget is set, so the total is the sum of your category budgets.")
    else:
        source, overall_amount, overall_thresholds = "none", None, []

    utilization, level, triggered = assess(total_spent, overall_amount, overall_thresholds)
    if source != "none" and (a := _alert("Overall budget", total_spent, overall_amount, utilization, level, triggered)):
        alerts.insert(0, a)
    if unbudgeted:
        notes.append(f"{len(unbudgeted)} categor{'y has' if len(unbudgeted) == 1 else 'ies have'} spending but no budget.")

    days_left = daily_allowance = None
    if month == current_month():
        today = date.today()
        days_left = calendar.monthrange(today.year, today.month)[1] - today.day + 1  # including today
        if overall_amount is not None:
            remaining = max(overall_amount - total_spent, 0)
            daily_allowance = _money(remaining // days_left)

    alerts.sort(key=lambda a: _LEVEL_RANK[a["level"]])
    summary = {
        "month": month,
        "month_label": month_label(month),
        "total_spent": _money(total_spent),
        "transactions": total_txn,
        "overall": {
            "budget_id": overall_row["id"] if overall_row else None,
            "source": source,
            "amount": _money(overall_amount),
            "spent": _money(total_spent),
            "remaining": _money(overall_amount - total_spent) if overall_amount is not None else None,
            "utilization": utilization,
            "level": level,
            "triggered_threshold": triggered,
            "alert_thresholds": overall_thresholds,
            "days_left": days_left,
            "daily_allowance": daily_allowance,
        },
        "categories": categories,
        "unbudgeted": sorted(unbudgeted, key=lambda c: -c["spent"]),
        "alerts": alerts,
        "notes": notes,
    }
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"Budget status for {month_label(month)}: {format_pkr(total_spent)} spent, {len(alerts)} alert(s).",
        data=summary,
    )
