"""Tool 6: get_expense_history, plus daily/weekly/monthly totals.

All totals are computed by SQLite SUM() over integer paisa, which is exact and
deterministic. The LLM never calculates these numbers.
"""

import sqlite3
from datetime import date, timedelta

from database.models import paisa_to_rupees
from schemas.common import ToolResult, ToolStatus
from schemas.expense import ExpenseFilters, Period, SortOrder
from tools.expense_tool import row_to_expense

# Whitelisted ORDER BY clauses: user input picks a key, never raw SQL
_SORT_SQL = {
    SortOrder.NEWEST: "transaction_date DESC, id DESC",
    SortOrder.OLDEST: "transaction_date ASC, id ASC",
    SortOrder.AMOUNT_DESC: "amount_paisa DESC, id DESC",
    SortOrder.AMOUNT_ASC: "amount_paisa ASC, id ASC",
}


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _where(user_id: int, f: ExpenseFilters) -> tuple[str, list]:
    clauses, params = ["user_id = ?"], [user_id]
    if f.category:
        clauses.append("category = ?")
        params.append(f.category.value)
    if f.transaction_type:
        clauses.append("transaction_type = ?")
        params.append(f.transaction_type.value)
    if f.date_from:
        clauses.append("transaction_date >= ?")
        params.append(f.date_from.isoformat())
    if f.date_to:
        clauses.append("transaction_date <= ?")
        params.append(f.date_to.isoformat())
    if f.search and f.search.strip():
        clauses.append("(description LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\')")
        pattern = f"%{_escape_like(f.search.strip())}%"
        params.extend([pattern, pattern])
    return " AND ".join(clauses), params


def get_expense_history(conn: sqlite3.Connection, user_id: int, filters: ExpenseFilters) -> ToolResult:
    where, params = _where(user_id, filters)
    rows = conn.execute(
        f"SELECT * FROM expenses WHERE {where} ORDER BY {_SORT_SQL[filters.sort]} LIMIT ? OFFSET ?",
        (*params, filters.limit, filters.offset),
    ).fetchall()
    agg = conn.execute(
        f"""SELECT COUNT(*) AS n,
                   COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount_paisa END), 0) AS spent,
                   COALESCE(SUM(CASE WHEN transaction_type = 'income'  THEN amount_paisa END), 0) AS earned
            FROM expenses WHERE {where}""",
        params,
    ).fetchone()
    data = {
        "items": [row_to_expense(r) for r in rows],
        "total_count": agg["n"],
        "total_expenses": float(paisa_to_rupees(agg["spent"])),
        "total_income": float(paisa_to_rupees(agg["earned"])),
        "limit": filters.limit,
        "offset": filters.offset,
    }
    return ToolResult(status=ToolStatus.SUCCESS, message=f"Found {agg['n']} matching transaction(s).", data=data)


# ---------------------------------------------------------------- period totals
_MAX_BUCKETS = {Period.DAILY: 366, Period.WEEKLY: 104, Period.MONTHLY: 60}

# SQL expression giving the first day of the bucket each transaction belongs to.
# Weekly: go back 6 days, then forward to the next Monday = Monday of that week.
_BUCKET_SQL = {
    Period.DAILY: "transaction_date",
    Period.WEEKLY: "date(transaction_date, '-6 days', 'weekday 1')",
    Period.MONTHLY: "strftime('%Y-%m-01', transaction_date)",
}


def _bucket_start(d: date, period: Period) -> date:
    if period == Period.WEEKLY:
        return d - timedelta(days=d.weekday())
    if period == Period.MONTHLY:
        return d.replace(day=1)
    return d


def _next_bucket(d: date, period: Period) -> date:
    if period == Period.DAILY:
        return d + timedelta(days=1)
    if period == Period.WEEKLY:
        return d + timedelta(weeks=1)
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _label(d: date, period: Period) -> str:
    if period == Period.DAILY:
        return d.strftime("%d %b")
    if period == Period.WEEKLY:
        return f"Week of {d.strftime('%d %b')}"
    return d.strftime("%b %Y")


def _default_from(today: date, period: Period) -> date:
    if period == Period.DAILY:
        return today - timedelta(days=29)
    if period == Period.WEEKLY:
        return _bucket_start(today, period) - timedelta(weeks=11)
    start = today.replace(day=1)
    for _ in range(11):
        start = (start - timedelta(days=1)).replace(day=1)
    return start


def get_spending_totals(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ToolResult:
    """Expense totals per day/week/month, including zero buckets (useful for charts)."""
    date_to = date_to or date.today()
    date_from = date_from or _default_from(date_to, period)
    if date_from > date_to:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="date_from must be on or before date_to.")

    starts, cursor = [], _bucket_start(date_from, period)
    while cursor <= date_to:
        starts.append(cursor)
        cursor = _next_bucket(cursor, period)
        if len(starts) > _MAX_BUCKETS[period]:
            return ToolResult(
                status=ToolStatus.VALIDATION_ERROR,
                message=f"Range too long for {period.value} totals (max {_MAX_BUCKETS[period]} buckets).",
            )

    rows = conn.execute(
        f"""SELECT {_BUCKET_SQL[period]} AS bucket, SUM(amount_paisa) AS total, COUNT(*) AS n
            FROM expenses
            WHERE user_id = ? AND transaction_type = 'expense'
              AND transaction_date BETWEEN ? AND ?
            GROUP BY bucket""",
        (user_id, date_from.isoformat(), date_to.isoformat()),
    ).fetchall()
    by_bucket = {r["bucket"]: r for r in rows}

    buckets, grand = [], 0
    for s in starts:
        r = by_bucket.get(s.isoformat())
        total = r["total"] if r else 0
        grand += total
        buckets.append(
            {
                "period_start": s.isoformat(),
                "label": _label(s, period),
                "total": float(paisa_to_rupees(total)),
                "count": r["n"] if r else 0,
            }
        )
    return ToolResult(
        status=ToolStatus.SUCCESS,
        message=f"{period.value.capitalize()} totals from {date_from} to {date_to}.",
        data={
            "period": period.value,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "grand_total": float(paisa_to_rupees(grand)),
            "buckets": buckets,
        },
    )
