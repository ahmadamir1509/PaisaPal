"""Human-in-the-loop approvals for destructive actions.

Flow:
  1. A tool (e.g. delete_expense) calls request_approval(). This stores a row in
     pending_actions with a random id, a human-readable summary and an expiry time.
  2. The frontend shows the summary in a confirmation dialog.
  3. Only an explicit user call to POST /api/approvals/{id}/approve runs approve().
     approve() checks ownership, status and expiry, then runs the matching executor
     inside ONE database transaction.

Binding to the exact action: when the approval is requested, a fingerprint (SHA-256) of the
target record, as it was shown to the user, is stored with it. On approve, the record is read
again inside the same transaction; if it changed in the meantime (e.g. its amount was edited),
nothing runs and the user is asked to review it again. An approval can be used once only.

An LLM message saying "the user agreed" can never reach approve(); only the
approval endpoint, called by the logged-in user, can.
"""

import hashlib
import json
import secrets
import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from config.settings import get_settings
from database.db import transaction
from database.models import to_iso, utc_now_iso
from schemas.common import ToolResult, ToolStatus

Executor = Callable[[sqlite3.Connection, int, int], ToolResult]


def _executors() -> dict[str, Executor]:
    # Imported here to avoid a circular import (the tools import this module).
    from tools.budget_tool import execute_delete_budget
    from tools.expense_tool import execute_delete_expense
    from tools.goal_tool import execute_delete_goal
    from memory.memory_manager import execute_delete_memory
    from services.admin_service import execute_delete_user
    from tools.recurring_tool import execute_deactivate_recurring

    return {
        "delete_expense": execute_delete_expense,
        "delete_budget": execute_delete_budget,
        "delete_goal": execute_delete_goal,
        "deactivate_recurring": execute_deactivate_recurring,
        "delete_memory": execute_delete_memory,
        "delete_user": execute_delete_user,  # admins only (api/admin.py); the role is checked again when it runs
    }


# Which table holds the record each action works on (used for the fingerprint).
TARGET_TABLES = {
    "delete_expense": "expenses",
    "delete_budget": "budgets",
    "delete_goal": "financial_goals",
    "delete_recurring": "recurring_expenses",
    "deactivate_recurring": "recurring_expenses",
    "delete_memory": "user_memory",
}


def fingerprint(conn: sqlite3.Connection, user_id: int, action_type: str, target_id: int) -> str | None:
    """SHA-256 of the user's target row (all columns, including updated_at). None if it does not exist."""
    if action_type == "delete_user":  # an admin acting on another account, so there is no owner to match
        row = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
    elif table := TARGET_TABLES.get(action_type):
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ? AND user_id = ?", (target_id, user_id)).fetchone()  # noqa: S608 - table from fixed map
    else:
        return None
    if row is None:
        return None
    return hashlib.sha256(json.dumps(dict(row), sort_keys=True, default=str).encode()).hexdigest()


def _public(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "action_type": row["action_type"],
        "target_id": row["target_id"],
        "summary": row["summary"],
        "status": row["status"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
    }


def expire_stale(conn: sqlite3.Connection, user_id: int) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE pending_actions SET status = 'expired', resolved_at = ? "
            "WHERE user_id = ? AND status = 'pending' AND expires_at <= ?",
            (utc_now_iso(), user_id, utc_now_iso()),
        )


def request_approval(
    conn: sqlite3.Connection, user_id: int, *, action_type: str, target_id: int, summary: str, payload: dict
) -> dict:
    expire_stale(conn, user_id)
    current = fingerprint(conn, user_id, action_type, target_id)
    existing = conn.execute(
        "SELECT * FROM pending_actions WHERE user_id = ? AND action_type = ? AND target_id = ? AND status = 'pending'",
        (user_id, action_type, target_id),
    ).fetchone()
    if existing:
        if json.loads(existing["payload"]).get("fingerprint") == current:
            return _public(existing)  # asking twice does not create two approvals for the same action
        _resolve(conn, existing["id"], "expired")  # the record changed: the old summary is out of date

    payload = {**payload, "fingerprint": current}

    approval_id = secrets.token_hex(16)
    expires = datetime.now(timezone.utc) + timedelta(minutes=get_settings().approval_ttl_minutes)
    with transaction(conn):
        conn.execute(
            "INSERT INTO pending_actions (id, user_id, action_type, target_id, summary, payload, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (approval_id, user_id, action_type, target_id, summary[:500], json.dumps(payload, default=str), to_iso(expires)),
        )
    row = conn.execute("SELECT * FROM pending_actions WHERE id = ?", (approval_id,)).fetchone()
    return _public(row)


def list_pending(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    expire_stale(conn, user_id)
    rows = conn.execute(
        "SELECT * FROM pending_actions WHERE user_id = ? AND status = 'pending' ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()
    return [_public(r) for r in rows]


class _ExecutorFailed(Exception):
    def __init__(self, result: ToolResult, mark: str | None = "failed"):
        self.result = result
        self.mark = mark  # status to record for this approval, or None to leave it as it is


def approve(conn: sqlite3.Connection, user_id: int, approval_id: str) -> ToolResult:
    row = conn.execute(
        "SELECT * FROM pending_actions WHERE id = ? AND user_id = ?", (approval_id, user_id)
    ).fetchone()
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message="This approval request was not found.")
    if row["status"] != "pending":
        return ToolResult(status=ToolStatus.CONFLICT, message=f"This request was already {row['status']}.")
    if row["expires_at"] <= utc_now_iso():
        _resolve(conn, approval_id, "expired")
        return ToolResult(status=ToolStatus.CONFLICT, message="This approval expired. Please request the action again.")

    executor = _executors().get(row["action_type"])
    if executor is None:
        return ToolResult(status=ToolStatus.ERROR, message="This action type cannot be executed yet.")

    try:
        with transaction(conn):
            # Claim the request atomically, so a double-click cannot execute it twice.
            claimed = conn.execute(
                "UPDATE pending_actions SET status = 'approved' WHERE id = ? AND status = 'pending'", (approval_id,)
            ).rowcount
            if claimed != 1:
                raise _ExecutorFailed(ToolResult(status=ToolStatus.CONFLICT, message="This request was already handled."), None)
            expected = json.loads(row["payload"]).get("fingerprint")
            now = fingerprint(conn, user_id, row["action_type"], row["target_id"])
            if expected and now is not None and now != expected:  # gone entirely -> the executor reports not found
                raise _ExecutorFailed(ToolResult(
                    status=ToolStatus.CONFLICT,
                    message="This record changed after you were asked, so nothing was done. "
                            "Please review it and ask again."))
            result = executor(conn, user_id, row["target_id"])
            if result.status != ToolStatus.SUCCESS:
                raise _ExecutorFailed(result)  # rolls back everything in this block
            conn.execute(
                "UPDATE pending_actions SET status = 'executed', resolved_at = ? WHERE id = ?",
                (utc_now_iso(), approval_id),
            )
    except _ExecutorFailed as failure:
        if failure.mark:
            _resolve(conn, approval_id, failure.mark)
        return failure.result
    return result


def get(conn: sqlite3.Connection, user_id: int, approval_id: str) -> dict | None:
    """One approval of this user, with its current status (expired ones are marked first)."""
    expire_stale(conn, user_id)
    row = conn.execute("SELECT * FROM pending_actions WHERE id = ? AND user_id = ?", (approval_id, user_id)).fetchone()
    return _public(row) | {"resolved_at": row["resolved_at"]} if row else None


def history(conn: sqlite3.Connection, user_id: int, limit: int = 20) -> list[dict]:
    """Recent decided requests (approved and done, cancelled, expired, failed): an audit trail for the user."""
    expire_stale(conn, user_id)
    rows = conn.execute(
        "SELECT * FROM pending_actions WHERE user_id = ? AND status != 'pending' "
        "ORDER BY COALESCE(resolved_at, created_at) DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [_public(r) | {"resolved_at": r["resolved_at"]} for r in rows]


def reject(conn: sqlite3.Connection, user_id: int, approval_id: str) -> ToolResult:
    row = conn.execute(
        "SELECT * FROM pending_actions WHERE id = ? AND user_id = ?", (approval_id, user_id)
    ).fetchone()
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message="This approval request was not found.")
    if row["status"] != "pending":
        return ToolResult(status=ToolStatus.CONFLICT, message=f"This request was already {row['status']}.")
    _resolve(conn, approval_id, "rejected")
    return ToolResult(status=ToolStatus.SUCCESS, message="Cancelled. Nothing was changed.")


def _resolve(conn: sqlite3.Connection, approval_id: str, status: str) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE pending_actions SET status = ?, resolved_at = ? WHERE id = ? AND status IN ('pending', 'approved')",
            (status, utc_now_iso(), approval_id),
        )
