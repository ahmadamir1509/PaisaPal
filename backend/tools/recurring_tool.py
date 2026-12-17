"""Tool 9: manage_recurring_expenses - templates for rent, bills, subscriptions.

A recurring expense is NOT a transaction. Nothing is recorded automatically.
When an occurrence is due the user either:
  * records it  -> one real expense (source='recurring') is inserted AND next_due_date
                   moves forward, in a single database transaction;
  * skips it    -> next_due_date moves forward, nothing is recorded.
The unique index (recurring_id, transaction_date) makes it impossible to record
the same occurrence twice, even with a double-click or an agent retry.

Monthly/yearly dates are anchored on start_date, so "31 Jan" gives 28/29 Feb and
then 31 Mar again (no drift to the 28th).
"""

import calendar
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from database.db import transaction
from database.models import format_pkr, paisa_to_rupees, rupees_to_paisa
from schemas.common import ToolResult, ToolStatus
from schemas.recurring import RecordOccurrence, RecurringCreate, RecurringUpdate
from services import approval_service
from tools.expense_tool import row_to_expense

_PER_MONTH = {"daily": Decimal(365) / 12, "weekly": Decimal(52) / 12, "monthly": Decimal(1), "yearly": Decimal(1) / 12}
MAX_MISSED_REPORTED = 99


# ---------------------------------------------------------------- date maths (pure, unit-tested)
def add_months(anchor: date, months: int) -> date:
    y, m = divmod(anchor.month - 1 + months, 12)
    year, month = anchor.year + y, m + 1
    return date(year, month, min(anchor.day, calendar.monthrange(year, month)[1]))


def next_occurrence(start: date, current_due: date, frequency: str) -> date:
    if frequency == "daily":
        return current_due + timedelta(days=1)
    if frequency == "weekly":
        return current_due + timedelta(weeks=1)
    months_between = (current_due.year - start.year) * 12 + current_due.month - start.month
    if frequency == "monthly":
        return add_months(start, months_between + 1)
    return add_months(start, (months_between // 12 + 1) * 12)  # yearly


def count_missed(start: date, due: date, frequency: str, today: date) -> int:
    """Occurrences from `due` up to and including today."""
    n, d = 0, due
    while d <= today and n < MAX_MISSED_REPORTED:
        n += 1
        d = next_occurrence(start, d, frequency)
    return n


# ---------------------------------------------------------------- shaping
def row_to_recurring(row: sqlite3.Row, today: date | None = None) -> dict:
    today = today or date.today()
    start, due = date.fromisoformat(row["start_date"]), date.fromisoformat(row["next_due_date"])
    active = bool(row["is_active"])
    if not active:
        state = "inactive"
    elif due < today:
        state = "overdue"
    elif due == today:
        state = "due_today"
    else:
        state = "upcoming"
    monthly = (Decimal(row["amount_paisa"]) * _PER_MONTH[row["frequency"]]).quantize(Decimal("1"))
    return {
        "id": row["id"],
        "name": row["name"],
        "amount": float(paisa_to_rupees(row["amount_paisa"])),
        "category": row["category"],
        "frequency": row["frequency"],
        "start_date": row["start_date"],
        "next_due_date": row["next_due_date"],
        "is_active": active,
        "due_state": state,
        "days_until_due": (due - today).days,
        "missed_occurrences": count_missed(start, due, row["frequency"], today) if active else 0,
        "monthly_equivalent": float(paisa_to_rupees(int(monthly))),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _fetch(conn, user_id: int, rid: int):
    return conn.execute("SELECT * FROM recurring_expenses WHERE id = ? AND user_id = ?", (rid, user_id)).fetchone()


def _not_found(rid: int) -> ToolResult:
    return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Recurring expense #{rid} was not found.")


def _dup(name: str) -> ToolResult:
    return ToolResult(status=ToolStatus.CONFLICT, message=f'You already have an active recurring expense called "{name}".')


# ---------------------------------------------------------------- read
def list_recurring(conn, user_id: int, include_inactive: bool = False) -> dict:
    sql = "SELECT * FROM recurring_expenses WHERE user_id = ?"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY is_active DESC, next_due_date, name"
    items = [row_to_recurring(r) for r in conn.execute(sql, (user_id,)).fetchall()]
    monthly_total = sum(Decimal(str(i["monthly_equivalent"])) for i in items if i["is_active"])
    return {"items": items, "monthly_total": float(monthly_total)}


def list_due(conn, user_id: int, today: date | None = None) -> list[dict]:
    today = today or date.today()
    rows = conn.execute(
        "SELECT * FROM recurring_expenses WHERE user_id = ? AND is_active = 1 AND next_due_date <= ? ORDER BY next_due_date",
        (user_id, today.isoformat()),
    ).fetchall()
    return [row_to_recurring(r, today) for r in rows]


def get_recurring(conn, user_id: int, rid: int) -> ToolResult:
    row = _fetch(conn, user_id, rid)
    if row is None:
        return _not_found(rid)
    return ToolResult(status=ToolStatus.SUCCESS, message="Recurring expense found.", data=row_to_recurring(row))


# ---------------------------------------------------------------- write
def create_recurring(conn, user_id: int, data: RecurringCreate) -> ToolResult:
    try:
        with transaction(conn):
            cur = conn.execute(
                """INSERT INTO recurring_expenses (user_id, name, amount_paisa, category, frequency, start_date, next_due_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (user_id, data.name, rupees_to_paisa(data.amount), data.category.value, data.frequency.value,
                 data.start_date.isoformat(), data.next_due_date.isoformat()),
            )
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            return _dup(data.name)
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The recurring expense was rejected by data validation.")
    item = row_to_recurring(_fetch(conn, user_id, cur.lastrowid))
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=(f'Added recurring "{data.name}": {format_pkr(rupees_to_paisa(data.amount))} {data.frequency.value}, '
                 f"next due {data.next_due_date:%d %b %Y}. It will not be recorded until you confirm it."),
        data=item,
    )


_COLUMNS = {"name": "name", "amount": "amount_paisa", "category": "category", "frequency": "frequency",
            "next_due_date": "next_due_date", "is_active": "is_active"}


def update_recurring(conn, user_id: int, rid: int, changes: RecurringUpdate) -> ToolResult:
    before = _fetch(conn, user_id, rid)
    if before is None:
        return _not_found(rid)
    values = {}
    for field in changes.model_fields_set:
        v = getattr(changes, field)
        if field == "amount":
            v = rupees_to_paisa(v)
        elif field == "is_active":
            v = 1
        elif hasattr(v, "isoformat"):
            v = v.isoformat()
        elif hasattr(v, "value"):
            v = v.value
        values[_COLUMNS[field]] = v
    if values.get("next_due_date", before["next_due_date"]) < before["start_date"]:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="next_due_date cannot be before the start date.")
    values = {k: v for k, v in values.items() if before[k] != v}
    if not values:
        return ToolResult(status=ToolStatus.SUCCESS, message="Nothing changed.", data=row_to_recurring(before))

    set_sql = ", ".join(f"{col} = ?" for col in values)  # whitelisted columns
    try:
        with transaction(conn):
            conn.execute(f"UPDATE recurring_expenses SET {set_sql} WHERE id = ? AND user_id = ?", (*values.values(), rid, user_id))
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            return _dup(values.get("name", before["name"]))
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The update was rejected by data validation.")
    after = row_to_recurring(_fetch(conn, user_id, rid))
    verb = "Re-activated" if values.get("is_active") == 1 else "Updated"
    return ToolResult(status=ToolStatus.SUCCESS, message=f'{verb} recurring "{after["name"]}".', data=after)


def _check_due(row, today: date) -> ToolResult | None:
    if not row["is_active"]:
        return ToolResult(status=ToolStatus.CONFLICT, message=f'"{row["name"]}" is inactive.')
    due = date.fromisoformat(row["next_due_date"])
    if due > today:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR,
                          message=f'"{row["name"]}" is not due yet (next due {due:%d %b %Y}).')
    return None


def record_occurrence(conn, user_id: int, rid: int, data: RecordOccurrence, today: date | None = None) -> ToolResult:
    """User-confirmed: record the current due occurrence as a real expense, then advance the due date."""
    today = today or date.today()
    row = _fetch(conn, user_id, rid)
    if row is None:
        return _not_found(rid)
    if problem := _check_due(row, today):
        return problem
    due = date.fromisoformat(row["next_due_date"])
    amount = rupees_to_paisa(data.amount) if data.amount is not None else row["amount_paisa"]
    description = data.description or row["name"]
    nxt = next_occurrence(date.fromisoformat(row["start_date"]), due, row["frequency"])
    try:
        with transaction(conn):  # both steps succeed or neither does
            cur = conn.execute(
                """INSERT INTO expenses (user_id, amount_paisa, category, description, transaction_date,
                                         transaction_type, source, recurring_id)
                   VALUES (?, ?, ?, ?, ?, 'expense', 'recurring', ?)""",
                (user_id, amount, row["category"], description, due.isoformat(), rid),
            )
            moved = conn.execute(
                "UPDATE recurring_expenses SET next_due_date = ? WHERE id = ? AND user_id = ? AND next_due_date = ?",
                (nxt.isoformat(), rid, user_id, due.isoformat()),
            ).rowcount
            if moved != 1:
                raise sqlite3.IntegrityError("UNIQUE: occurrence already handled")
    except sqlite3.IntegrityError:
        return ToolResult(status=ToolStatus.CONFLICT,
                          message=f'"{row["name"]}" for {due:%d %b %Y} was already recorded. No duplicate was created.')
    expense = row_to_expense(conn.execute("SELECT * FROM expenses WHERE id = ?", (cur.lastrowid,)).fetchone())
    item = row_to_recurring(_fetch(conn, user_id, rid), today)
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f'Recorded "{row["name"]}" ({format_pkr(amount)}) for {due:%d %b %Y}. Next due {nxt:%d %b %Y}.',
        data={"recurring": item, "expense": expense},
    )


def skip_occurrence(conn, user_id: int, rid: int, today: date | None = None) -> ToolResult:
    today = today or date.today()
    row = _fetch(conn, user_id, rid)
    if row is None:
        return _not_found(rid)
    if problem := _check_due(row, today):
        return problem
    due = date.fromisoformat(row["next_due_date"])
    nxt = next_occurrence(date.fromisoformat(row["start_date"]), due, row["frequency"])
    with transaction(conn):
        moved = conn.execute(
            "UPDATE recurring_expenses SET next_due_date = ? WHERE id = ? AND user_id = ? AND next_due_date = ?",
            (nxt.isoformat(), rid, user_id, due.isoformat()),
        ).rowcount
    if moved != 1:
        return ToolResult(status=ToolStatus.CONFLICT, message="This occurrence was already handled.")
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f'Skipped "{row["name"]}" for {due:%d %b %Y} (nothing recorded). Next due {nxt:%d %b %Y}.',
        data={"recurring": row_to_recurring(_fetch(conn, user_id, rid), today), "expense": None},
    )


def deactivate_recurring(conn, user_id: int, rid: int) -> ToolResult:
    row = _fetch(conn, user_id, rid)
    if row is None:
        return _not_found(rid)
    if not row["is_active"]:
        return ToolResult(status=ToolStatus.CONFLICT, message=f'"{row["name"]}" is already inactive.')
    approval = approval_service.request_approval(
        conn, user_id, action_type="deactivate_recurring", target_id=rid,
        summary=(f'Stop recurring "{row["name"]}" ({format_pkr(row["amount_paisa"])} {row["frequency"]}). '
                 "Expenses already recorded are kept."),
        payload={"name": row["name"]},
    )
    return ToolResult(status=ToolStatus.APPROVAL_REQUIRED, message="Stopping this recurring expense needs your confirmation.", data=approval)


def execute_deactivate_recurring(conn, user_id: int, rid: int) -> ToolResult:
    """Called ONLY by approval_service.approve() inside its transaction."""
    row = _fetch(conn, user_id, rid)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Recurring expense #{rid} no longer exists.")
    conn.execute("UPDATE recurring_expenses SET is_active = 0 WHERE id = ? AND user_id = ?", (rid, user_id))
    return ToolResult(status=ToolStatus.SUCCESS, message=f'Stopped recurring "{row["name"]}". Past expenses are kept.', data={"id": rid})
