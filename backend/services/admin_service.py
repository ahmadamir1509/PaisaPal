"""What an administrator can see and do.

  * Every function here is reachable only through api/admin.py, which requires an active admin session.
  * Records of users are READ-ONLY for the admin: there is no way to change someone's expenses or budgets.
  * Opening a user's records, and every action, is written to admin_log (who, what, whom, when - no amounts).
  * Deleting a user goes through the normal human-approval flow (approval_service).
  * Admin accounts cannot be disabled or deleted here; use scripts/create_admin.py.
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from database.db import transaction
from database.models import paisa_to_rupees, to_iso
from memory import short_term
from schemas.common import ToolResult, ToolStatus
from services import auth_service


def log(conn: sqlite3.Connection, admin_id: int, action: str, target: sqlite3.Row) -> None:
    """Add one line to the activity log. The caller owns the transaction."""
    conn.execute(
        "INSERT INTO admin_log (admin_id, action, target_user_id, target_email) VALUES (?, ?, ?, ?)",
        (admin_id, action, target["id"], target["email"]),
    )


def find(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def overview(conn: sqlite3.Connection) -> dict:
    week_ago = to_iso(datetime.now(timezone.utc) - timedelta(days=7))
    users = conn.execute(
        """SELECT COUNT(*) AS total, COALESCE(SUM(is_active), 0) AS active, COALESCE(SUM(created_at >= ?), 0) AS new_this_week
           FROM users WHERE role = 'user'""",
        (week_ago,),
    ).fetchone()
    money = conn.execute(
        """SELECT COUNT(*) AS transactions, COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount_paisa END), 0) AS spent
           FROM expenses"""
    ).fetchone()
    return {
        "users": users["total"],
        "active": users["active"],
        "disabled": users["total"] - users["active"],
        "new_this_week": users["new_this_week"],
        "transactions": money["transactions"],
        "total_spent": float(paisa_to_rupees(money["spent"])),
    }


_USER_SELECT = """
    SELECT u.id, u.full_name, u.email, u.role, u.is_active, u.created_at,
           (SELECT MAX(COALESCE(s.last_used_at, s.created_at)) FROM sessions s WHERE s.user_id = u.id) AS last_seen,
           (SELECT COUNT(*) FROM expenses e WHERE e.user_id = u.id) AS transactions,
           (SELECT COALESCE(SUM(amount_paisa), 0) FROM expenses e
             WHERE e.user_id = u.id AND e.transaction_type = 'expense') AS spent_paisa
    FROM users u
"""


def _user(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["is_active"] = bool(d["is_active"])
    d["total_spent"] = float(paisa_to_rupees(d.pop("spent_paisa")))
    return d


def list_users(conn: sqlite3.Connection, search: str = "", limit: int = 50, offset: int = 0) -> dict:
    term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    where = "WHERE u.full_name LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\'"
    total = conn.execute(f"SELECT COUNT(*) FROM users u {where}", (term, term)).fetchone()[0]  # noqa: S608 - fixed text
    rows = conn.execute(f"{_USER_SELECT} {where} ORDER BY u.role, u.created_at DESC, u.id DESC LIMIT ? OFFSET ?",
                        (term, term, limit, offset)).fetchall()
    return {"total": total, "items": [_user(r) for r in rows]}


def _rows(conn: sqlite3.Connection, sql: str, user_id: int) -> list[dict]:
    """Run a fixed query for one user; every *_paisa column comes back in rupees."""
    out = []
    for row in conn.execute(sql, (user_id,)).fetchall():
        out.append({k.removesuffix("_paisa"): float(paisa_to_rupees(v)) if k.endswith("_paisa") and v is not None else v
                    for k, v in dict(row).items()})
    return out


def user_records(conn: sqlite3.Connection, admin_id: int, user_id: int) -> dict | None:
    row = conn.execute(f"{_USER_SELECT} WHERE u.id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    if user_id != admin_id:
        with transaction(conn):
            log(conn, admin_id, "viewed_records", row)
    return {
        "user": _user(row),
        "expenses": _rows(conn, """SELECT id, transaction_date, description, category, transaction_type, source, amount_paisa
                                   FROM expenses WHERE user_id = ? ORDER BY transaction_date DESC, id DESC LIMIT 100""", user_id),
        "budgets": _rows(conn, """SELECT id, month, category, amount_paisa FROM budgets
                                  WHERE user_id = ? AND is_active = 1 ORDER BY month DESC, category LIMIT 100""", user_id),
        "goals": _rows(conn, """SELECT id, name, goal_type, status, target_amount_paisa, target_percent, category, current_amount_paisa
                                FROM financial_goals WHERE user_id = ? ORDER BY created_at DESC""", user_id),
        "recurring": _rows(conn, """SELECT id, name, category, frequency, next_due_date, is_active, amount_paisa
                                    FROM recurring_expenses WHERE user_id = ? ORDER BY is_active DESC, next_due_date""", user_id),
        "memory": _rows(conn, "SELECT id, key, value, value_type FROM user_memory WHERE user_id = ? ORDER BY key", user_id),
    }


def set_active(conn: sqlite3.Connection, admin_id: int, target: sqlite3.Row, active: bool) -> None:
    with transaction(conn):
        conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(active), target["id"]))
        if not active:
            auth_service.revoke_all_sessions(conn, target["id"])
        log(conn, admin_id, "enabled_user" if active else "disabled_user", target)
    if not active:
        short_term.clear_user(target["id"])


def execute_delete_user(conn: sqlite3.Connection, admin_id: int, user_id: int) -> ToolResult:
    """Runs only from approval_service.approve(), inside its transaction."""
    admin = find(conn, admin_id)
    if admin is None or admin["role"] != "admin" or not admin["is_active"]:
        return ToolResult(status=ToolStatus.ERROR, message="Only an administrator can delete a user.")
    target = find(conn, user_id)
    if target is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message="This user no longer exists.")
    if target["role"] == "admin":
        return ToolResult(status=ToolStatus.CONFLICT, message="Admin accounts cannot be deleted here.")
    log(conn, admin_id, "deleted_user", target)
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))  # all their rows go with them (ON DELETE CASCADE)
    short_term.clear_user(user_id)
    return ToolResult(status=ToolStatus.SUCCESS, message=f"Deleted {target['full_name']} and all their records.")


def activity(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        """SELECT l.id, l.action, l.target_email, l.created_at, a.full_name AS admin_name
           FROM admin_log l LEFT JOIN users a ON a.id = l.admin_id ORDER BY l.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]
