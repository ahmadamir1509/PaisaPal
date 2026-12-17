"""Tool 8: manage_financial_goals - create, retrieve, update, contribute, delete (with approval).

Progress is calculated deterministically:
  savings_target     "Save Rs. 50,000 for a laptop"   current_amount (contributions) vs target_amount;
                     with a target date: monthly_needed = remaining / months left.
  monthly_savings    "Save Rs. 10,000 every month"    this month's expenses recorded under the
                     'Savings' category vs target_amount.
  spending_reduction "Reduce shopping by 20%"         this month's spending in the category vs
                     last month's spending x (1 - percent / 100).
"""

import calendar
import sqlite3
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from database.db import transaction
from database.models import GoalType, format_pkr, paisa_to_rupees, rupees_to_paisa
from schemas.common import ToolResult, ToolStatus
from schemas.goal import GoalContribution, GoalCreate, GoalUpdate, _check_shape
from services import approval_service

_TYPE_LABEL = {
    "savings_target": "Savings target",
    "monthly_savings": "Monthly savings",
    "spending_reduction": "Spending reduction",
}


def _money(paisa):
    return None if paisa is None else float(paisa_to_rupees(paisa))


def _pct(part: int, whole: int) -> float:
    return float((Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _month_bounds(d: date) -> tuple[str, str]:
    last = calendar.monthrange(d.year, d.month)[1]
    return d.replace(day=1).isoformat(), d.replace(day=last).isoformat()


def _spent(conn, user_id: int, category: str, d: date) -> int:
    start, end = _month_bounds(d)
    return conn.execute(
        "SELECT COALESCE(SUM(amount_paisa), 0) FROM expenses WHERE user_id = ? AND category = ? "
        "AND transaction_type = 'expense' AND transaction_date BETWEEN ? AND ?",
        (user_id, category, start, end),
    ).fetchone()[0]


def _months_until(target: date, today: date) -> int:
    """Whole months left including the current one (at least 1)."""
    return max((target.year - today.year) * 12 + target.month - today.month + 1, 1)


# ---------------------------------------------------------------- progress
def compute_progress(conn, user_id: int, row: sqlite3.Row, today: date | None = None) -> dict:
    today = today or date.today()
    base = dict(percent=None, current=None, target=None, remaining=None, months_left=None,
                monthly_needed=None, baseline=None, period_label=None)
    gtype = row["goal_type"]

    if gtype == GoalType.SAVINGS_TARGET:
        current, target = row["current_amount_paisa"], row["target_amount_paisa"]
        remaining = max(target - current, 0)
        out = {**base, "percent": _pct(current, target), "current": _money(current), "target": _money(target),
               "remaining": _money(remaining)}
        if current >= target:
            return {**out, "state": "achieved", "explanation": f"Target of {format_pkr(target)} reached."}
        if row["target_date"]:
            due = date.fromisoformat(row["target_date"])
            if due < today:
                return {**out, "state": "overdue",
                        "explanation": f"The target date {due:%d %b %Y} has passed with {format_pkr(remaining)} still to save."}
            months = _months_until(due, today)
            needed = -(-remaining // months)  # ceiling division in paisa
            return {**out, "state": "in_progress", "months_left": months, "monthly_needed": _money(needed),
                    "explanation": f"Save about {format_pkr(needed)} per month for {months} month(s) to reach it by {due:%d %b %Y}."}
        return {**out, "state": "in_progress", "explanation": f"{format_pkr(remaining)} still to save."}

    if gtype == GoalType.MONTHLY_SAVINGS:
        saved, target = _spent(conn, user_id, "Savings", today), row["target_amount_paisa"]
        label = today.strftime("%B %Y")
        state = "achieved" if saved >= target else "in_progress"
        return {**base, "state": state, "percent": _pct(saved, target), "current": _money(saved), "target": _money(target),
                "remaining": _money(max(target - saved, 0)), "period_label": label,
                "explanation": f"{format_pkr(saved)} recorded under Savings in {label} (target {format_pkr(target)})."}

    # spending_reduction
    category, percent = row["category"], Decimal(str(row["target_percent"]))
    last_month = date.fromordinal(today.replace(day=1).toordinal() - 1)  # last day of previous month
    baseline, current = _spent(conn, user_id, category, last_month), _spent(conn, user_id, category, today)
    label = today.strftime("%B %Y")
    if baseline == 0:
        return {**base, "state": "no_baseline", "current": _money(current), "baseline": 0.0, "period_label": label,
                "explanation": f"No {category} spending last month to compare against yet."}
    allowed = int((Decimal(baseline) * (100 - percent) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    state = "on_track" if current <= allowed else "behind"
    return {**base, "state": state, "percent": _pct(current, allowed) if allowed else None,
            "current": _money(current), "target": _money(allowed), "remaining": _money(allowed - current),
            "baseline": _money(baseline), "period_label": label,
            "explanation": (f"To cut {category} by {percent.normalize():f}%, keep {label} under {format_pkr(allowed)} "
                            f"(last month: {format_pkr(baseline)}). Spent so far: {format_pkr(current)}.")}


def row_to_goal(conn, user_id: int, row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "goal_type": row["goal_type"],
        "target_amount": _money(row["target_amount_paisa"]),
        "target_percent": row["target_percent"],
        "category": row["category"],
        "current_amount": _money(row["current_amount_paisa"]),
        "target_date": row["target_date"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "progress": compute_progress(conn, user_id, row),
    }


def _fetch(conn, user_id: int, goal_id: int):
    return conn.execute("SELECT * FROM financial_goals WHERE id = ? AND user_id = ?", (goal_id, user_id)).fetchone()


def _not_found(goal_id: int) -> ToolResult:
    return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Goal #{goal_id} was not found.")


def _duplicate_name(name: str) -> ToolResult:
    return ToolResult(status=ToolStatus.CONFLICT, message=f'You already have an active goal called "{name}".')


# ---------------------------------------------------------------- read
def list_goals(conn, user_id: int, status: str | None = None) -> list[dict]:
    sql, params = "SELECT * FROM financial_goals WHERE user_id = ?", [user_id]
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY status = 'active' DESC, created_at DESC"
    return [row_to_goal(conn, user_id, r) for r in conn.execute(sql, params).fetchall()]


def get_goal(conn, user_id: int, goal_id: int) -> ToolResult:
    row = _fetch(conn, user_id, goal_id)
    if row is None:
        return _not_found(goal_id)
    return ToolResult(status=ToolStatus.SUCCESS, message="Goal found.", data=row_to_goal(conn, user_id, row))


# ---------------------------------------------------------------- write
def create_goal(conn, user_id: int, data: GoalCreate) -> ToolResult:
    try:
        with transaction(conn):
            cur = conn.execute(
                """INSERT INTO financial_goals (user_id, name, goal_type, target_amount_paisa, target_percent,
                                                category, current_amount_paisa, target_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    user_id,
                    data.name,
                    data.goal_type.value,
                    rupees_to_paisa(data.target_amount) if data.target_amount else None,
                    float(data.target_percent) if data.target_percent else None,
                    data.category.value if data.category else None,
                    int(data.current_amount * 100),
                    data.target_date.isoformat() if data.target_date else None,
                ),
            )
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            return _duplicate_name(data.name)
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The goal was rejected by data validation.")
    goal = row_to_goal(conn, user_id, _fetch(conn, user_id, cur.lastrowid))
    return ToolResult(status=ToolStatus.SUCCESS, message=f'Created goal "{data.name}". {goal["progress"]["explanation"]}', data=goal)


_COLUMNS = {
    "name": "name",
    "target_amount": "target_amount_paisa",
    "target_percent": "target_percent",
    "category": "category",
    "current_amount": "current_amount_paisa",
    "target_date": "target_date",
    "status": "status",
}


def update_goal(conn, user_id: int, goal_id: int, changes: GoalUpdate) -> ToolResult:
    before = _fetch(conn, user_id, goal_id)
    if before is None:
        return _not_found(goal_id)

    values = {}
    for field in changes.model_fields_set:
        v = getattr(changes, field)
        if field in ("target_amount", "current_amount") and v is not None:
            v = int((v * 100).quantize(Decimal("1")))
        elif field == "target_percent":
            v = float(v)
        elif hasattr(v, "isoformat"):
            v = v.isoformat()
        elif hasattr(v, "value"):
            v = v.value
        values[_COLUMNS[field]] = v

    # Validate the goal's final shape (e.g. a savings goal cannot get a target_percent)
    merged = {**dict(before), **values}
    try:
        _check_shape(
            merged["goal_type"],
            merged["target_amount_paisa"],
            merged["target_percent"],
            merged["category"],
        )
    except ValueError as exc:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=str(exc))
    if "current_amount_paisa" in values and before["goal_type"] != GoalType.SAVINGS_TARGET:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="Progress for this goal type is calculated, not entered.")

    values = {k: v for k, v in values.items() if before[k] != v}
    if not values:
        return ToolResult(status=ToolStatus.SUCCESS, message="Nothing changed.", data=row_to_goal(conn, user_id, before))

    set_sql = ", ".join(f"{col} = ?" for col in values)  # columns from the fixed _COLUMNS map
    try:
        with transaction(conn):
            conn.execute(f"UPDATE financial_goals SET {set_sql} WHERE id = ? AND user_id = ?", (*values.values(), goal_id, user_id))
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            return _duplicate_name(values.get("name", before["name"]))
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The update was rejected by data validation.")
    after = row_to_goal(conn, user_id, _fetch(conn, user_id, goal_id))
    changed = ", ".join(k.replace("_paisa", "").replace("_", " ") for k in values)
    return ToolResult(status=ToolStatus.SUCCESS, message=f'Updated goal "{after["name"]}" ({changed}).', data=after)


def contribute(conn, user_id: int, goal_id: int, data: GoalContribution) -> ToolResult:
    """Add money saved towards a savings-target goal. Completes the goal when the target is reached."""
    row = _fetch(conn, user_id, goal_id)
    if row is None:
        return _not_found(goal_id)
    if row["goal_type"] != GoalType.SAVINGS_TARGET:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="Only savings-target goals accept contributions.")
    if row["status"] != "active":
        return ToolResult(status=ToolStatus.CONFLICT, message=f'Goal "{row["name"]}" is {row["status"]}.')
    add = rupees_to_paisa(data.amount)
    new_total = row["current_amount_paisa"] + add
    reached = new_total >= row["target_amount_paisa"]
    with transaction(conn):
        conn.execute(
            "UPDATE financial_goals SET current_amount_paisa = ?, status = ? WHERE id = ? AND user_id = ?",
            (new_total, "completed" if reached else "active", goal_id, user_id),
        )
    goal = row_to_goal(conn, user_id, _fetch(conn, user_id, goal_id))
    msg = f'Added {format_pkr(add)} to "{row["name"]}". Saved {format_pkr(new_total)} of {format_pkr(row["target_amount_paisa"])}.'
    if reached:
        msg += " Goal reached and marked completed!"
    return ToolResult(status=ToolStatus.SUCCESS, message=msg, data=goal)


def delete_goal(conn, user_id: int, goal_id: int) -> ToolResult:
    row = _fetch(conn, user_id, goal_id)
    if row is None:
        return _not_found(goal_id)
    approval = approval_service.request_approval(
        conn, user_id, action_type="delete_goal", target_id=goal_id,
        summary=f'Delete goal "{row["name"]}" ({_TYPE_LABEL[row["goal_type"]]}) and its saved progress',
        payload={"name": row["name"], "goal_type": row["goal_type"]},
    )
    return ToolResult(status=ToolStatus.APPROVAL_REQUIRED, message="Deleting this goal needs your confirmation.", data=approval)


def execute_delete_goal(conn, user_id: int, goal_id: int) -> ToolResult:
    """Called ONLY by approval_service.approve() inside its transaction."""
    row = _fetch(conn, user_id, goal_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Goal #{goal_id} no longer exists.")
    conn.execute("DELETE FROM financial_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    return ToolResult(status=ToolStatus.SUCCESS, message=f'Deleted goal "{row["name"]}".', data={"id": goal_id})
