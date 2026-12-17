"""Expense tools: add_expense, update_expense, delete_expense (Tools 1–3).

Used by the REST API now and by the LangGraph agent from Phase 8. Rules every
function follows:
  * user_id comes from the authenticated session, never from the caller's data;
  * every query is filtered by user_id (ownership check), and another user's
    record looks exactly like a missing record (no information leak);
  * input is already validated by Pydantic, and the database CHECKs are a second wall;
  * the result is a ToolResult built from what the DATABASE actually did.

delete_expense never deletes. It only creates a pending approval. The real
deletion (execute_delete_expense) is reachable only through
services/approval_service.approve(), after the user explicitly approves.
"""

import sqlite3

from database.db import transaction
from database.models import format_pkr, paisa_to_rupees, rupees_to_paisa
from schemas.common import ToolResult, ToolStatus
from schemas.expense import ExpenseCreate, ExpenseUpdate
from services import approval_service

# Fields a caller may change, mapped to their database column
_UPDATABLE = {
    "amount": "amount_paisa",
    "category": "category",
    "description": "description",
    "transaction_date": "transaction_date",
    "transaction_type": "transaction_type",
}


def row_to_expense(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "amount": float(paisa_to_rupees(row["amount_paisa"])),
        "category": row["category"],
        "description": row["description"],
        "transaction_date": row["transaction_date"],
        "transaction_type": row["transaction_type"],
        "source": row["source"],
        "recurring_id": row["recurring_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _describe(row: sqlite3.Row) -> str:
    text = f"{format_pkr(row['amount_paisa'])} on {row['category']} ({row['transaction_date']})"
    if row["description"]:
        text += f' "{row["description"][:60]}"'
    return text


def _fetch_row(conn: sqlite3.Connection, user_id: int, expense_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id)
    ).fetchone()


def get_expense(conn: sqlite3.Connection, user_id: int, expense_id: int) -> ToolResult:
    row = _fetch_row(conn, user_id, expense_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Expense #{expense_id} was not found.")
    return ToolResult(status=ToolStatus.SUCCESS, message="Expense found.", data=row_to_expense(row))


# ---------------------------------------------------------------- Tool 1
def add_expense(
    conn: sqlite3.Connection,
    user_id: int,
    data: ExpenseCreate,
    *,
    source: str = "manual",
    idempotency_key: str | None = None,
) -> ToolResult:
    """Insert a validated expense. A repeated idempotency key returns the original row."""
    values = (
        user_id,
        rupees_to_paisa(data.amount),
        data.category.value,
        data.description,
        data.transaction_date.isoformat(),
        data.transaction_type.value,
        source,
        idempotency_key,
    )
    try:
        with transaction(conn):
            cur = conn.execute(
                """INSERT INTO expenses (user_id, amount_paisa, category, description,
                                         transaction_date, transaction_type, source, idempotency_key)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
    except sqlite3.IntegrityError as exc:
        if idempotency_key and "idempotency_key" in str(exc):
            return _replay(conn, user_id, idempotency_key, values)
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The expense was rejected by data validation.")

    row = _fetch_row(conn, user_id, cur.lastrowid)  # read back: proof it was stored
    kind = "income" if row["transaction_type"] == "income" else "expense"
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"Recorded {kind} of {format_pkr(row['amount_paisa'])} under {row['category']} on {row['transaction_date']}.",
        data=row_to_expense(row),
    )


def _replay(conn, user_id, key, values) -> ToolResult:
    row = conn.execute(
        "SELECT * FROM expenses WHERE user_id = ? AND idempotency_key = ?", (user_id, key)
    ).fetchone()
    same = row is not None and (
        row["amount_paisa"], row["category"], row["description"], row["transaction_date"], row["transaction_type"]
    ) == values[1:6]
    if not same:
        return ToolResult(
            status=ToolStatus.CONFLICT,
            message="This request key was already used for a different expense.",
        )
    return ToolResult(
        status=ToolStatus.DUPLICATE,
        message=f"This expense was already recorded (#{row['id']}); no duplicate was created.",
        data=row_to_expense(row),
    )


# ---------------------------------------------------------------- Tool 2
def update_expense(conn: sqlite3.Connection, user_id: int, expense_id: int, changes: ExpenseUpdate) -> ToolResult:
    before = _fetch_row(conn, user_id, expense_id)
    if before is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Expense #{expense_id} was not found.")

    new_values: dict[str, object] = {}
    for field in changes.model_fields_set:
        value = getattr(changes, field)
        if field == "amount":
            value = rupees_to_paisa(value)
        elif field == "description":
            value = value or ""
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        elif hasattr(value, "value"):
            value = value.value
        column = _UPDATABLE[field]
        if before[column] != value:
            new_values[column] = value

    if not new_values:
        return ToolResult(status=ToolStatus.SUCCESS, message="Nothing changed.", data=row_to_expense(before))

    # Column names come from the fixed _UPDATABLE whitelist; values are parameters.
    set_sql = ", ".join(f"{col} = ?" for col in new_values)
    try:
        with transaction(conn):
            cur = conn.execute(
                f"UPDATE expenses SET {set_sql} WHERE id = ? AND user_id = ?",
                (*new_values.values(), expense_id, user_id),
            )
    except sqlite3.IntegrityError:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="The update was rejected by data validation.")
    if cur.rowcount != 1:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Expense #{expense_id} was not found.")

    after = _fetch_row(conn, user_id, expense_id)
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"Updated expense #{expense_id}: {_change_summary(before, after, new_values)}.",
        data=row_to_expense(after),
    )


def _change_summary(before, after, changed: dict) -> str:
    parts = []
    for col in changed:
        if col == "amount_paisa":
            parts.append(f"amount {format_pkr(before[col])} → {format_pkr(after[col])}")
        else:
            label = col.replace("_", " ")
            parts.append(f"{label} '{before[col]}' → '{after[col]}'")
    return ", ".join(parts)


# ---------------------------------------------------------------- Tool 3
def delete_expense(conn: sqlite3.Connection, user_id: int, expense_id: int) -> ToolResult:
    """Request deletion. Returns APPROVAL_REQUIRED; nothing is deleted yet."""
    row = _fetch_row(conn, user_id, expense_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Expense #{expense_id} was not found.")
    approval = approval_service.request_approval(
        conn,
        user_id,
        action_type="delete_expense",
        target_id=expense_id,
        summary=f"Delete expense #{expense_id}: {_describe(row)}",
        payload=row_to_expense(row),
    )
    return ToolResult(
        status=ToolStatus.APPROVAL_REQUIRED,
        message=f"Deleting expense #{expense_id} needs your confirmation.",
        data=approval,
    )


def execute_delete_expense(conn: sqlite3.Connection, user_id: int, expense_id: int) -> ToolResult:
    """Called ONLY by approval_service.approve(), inside its transaction. Do not commit here."""
    row = _fetch_row(conn, user_id, expense_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Expense #{expense_id} no longer exists.")
    cur = conn.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    if cur.rowcount != 1:
        return ToolResult(status=ToolStatus.ERROR, message="The expense could not be deleted.")
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"Deleted expense #{expense_id} ({_describe(row)}).",
        data={"id": expense_id},
    )
