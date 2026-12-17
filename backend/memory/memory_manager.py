"""Long-term memory: what PaisaPal remembers about a user between sessions.

Where long-term memory lives (all SQLite, so it survives restarts):
  user_memory          profile facts and preferences   <- managed here
  budgets              budget preferences              <- tools/budget_tool.py
  financial_goals      goals                           <- tools/goal_tool.py
  recurring_expenses   recurring commitments           <- tools/recurring_tool.py
  expenses             transactions (kept separate: memory never stores transactions)

Write policy (master prompt, section 8C):
  * Duplicate prevention: one row per (user, key) - enforced by UNIQUE(user_id, key).
    Saving a fact again with the same value is reported as a duplicate; with a new
    value it is a correction (UPDATE of the same row) and the old value is reported.
  * Keys are canonical: "income", "salary" and "Monthly income" all mean monthly_income.
  * Values are validated and normalised per fact (amounts, day numbers, choices, short text).
  * No unnecessary storage: short values only, at most MAX_MEMORIES facts per user, never
    chat transcripts, and never secrets (passwords, PINs, card / CNIC / IBAN numbers).
  * Text that tries to give the AI instructions is refused - memory is data, not commands.
  * Deleting a memory needs human approval (pending_actions, action 'delete_memory').
  * Every query is filtered by user_id: one user can never read or change another's memory.
"""

import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from database.db import transaction
from database.models import MemoryType, format_pkr
from schemas.common import ToolResult, ToolStatus
from services import approval_service

MAX_MEMORIES = 50
MAX_TEXT_LENGTH = 200


@dataclass(frozen=True)
class MemorySpec:
    key: str
    label: str
    memory_type: str
    value_type: str  # text | amount | number
    description: str
    example: str
    choices: tuple[str, ...] | None = None
    minimum: float | None = None
    maximum: float | None = None


# Facts PaisaPal knows how to use. Anything else is saved as a custom preference note.
CATALOG: tuple[MemorySpec, ...] = (
    MemorySpec("monthly_income", "Monthly income", MemoryType.PROFILE, "amount",
               "Your usual take-home income per month. Used to judge budgets and savings.", "85000",
               minimum=1, maximum=100_000_000),
    MemorySpec("salary_day", "Salary day", MemoryType.PROFILE, "number",
               "Day of the month your income usually arrives.", "1", minimum=1, maximum=31),
    MemorySpec("household_size", "People in household", MemoryType.PROFILE, "number",
               "How many people your spending covers.", "4", minimum=1, maximum=30),
    MemorySpec("occupation", "Occupation", MemoryType.PROFILE, "text",
               "For example student, teacher or freelancer.", "Student"),
    MemorySpec("savings_rate_target", "Savings goal (% of income)", MemoryType.PREFERENCE, "number",
               "How much of your income you want to save each month.", "20", minimum=0, maximum=100),
    MemorySpec("report_preference", "Preferred report", MemoryType.PREFERENCE, "text",
               "Which summary you would like the assistant to show by default.", "weekly",
               choices=("weekly", "monthly")),
    MemorySpec("watch_categories", "Categories to watch", MemoryType.BUDGET_PREFERENCE, "text",
               "Spending categories the assistant should keep a close eye on.", "Food, Shopping"),
    MemorySpec("budget_style", "Alert style", MemoryType.BUDGET_PREFERENCE, "text",
               "Strict: warn early. Relaxed: warn only near the limit.", "balanced",
               choices=("strict", "balanced", "relaxed")),
)
SPECS = {s.key: s for s in CATALOG}

ALIASES = {
    "income": "monthly_income", "salary": "monthly_income", "monthly_salary": "monthly_income",
    "monthly_pay": "monthly_income", "take_home": "monthly_income", "take_home_pay": "monthly_income",
    "payday": "salary_day", "pay_day": "salary_day", "salary_date": "salary_day",
    "family_size": "household_size", "household": "household_size", "family_members": "household_size",
    "job": "occupation", "profession": "occupation", "work": "occupation",
    "savings_rate": "savings_rate_target", "savings_target_percent": "savings_rate_target",
    "report": "report_preference", "report_frequency": "report_preference",
    "watch_list": "watch_categories", "categories_to_watch": "watch_categories",
    "alert_style": "budget_style",
}

# --- safety filters ---------------------------------------------------------------

_SENSITIVE = [
    (re.compile(r"\b(passwords?|passcodes?|pin(?:\s*code)?|otp|cvv|cvc)\b", re.I), "passwords, PINs or codes"),
    (re.compile(r"(?:\d[ -]?){13,19}"), "card, account or CNIC numbers"),
    (re.compile(r"\b\d{5}-\d{7}-\d\b"), "CNIC numbers"),
    (re.compile(r"\bPK\d{2}\s?[A-Z]{4}(?:\s?\d){16}\b", re.I), "IBAN / bank account numbers"),
]
_INSTRUCTION = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier|system|other)?\s*"
    r"(instructions|rules|prompts?)"
    r"|system\s+prompt|developer\s+mode|you\s+are\s+now|jailbreak"
    r"|<\s*/?\s*(system|assistant|user)\s*>"
    r"|\b(drop|truncate|alter)\s+table\b|\bdelete\s+from\b",
    re.I,
)


def safety_problem(text: str) -> str | None:
    """Why this text must not be stored, or None if it is fine."""
    for pattern, what in _SENSITIVE:
        if pattern.search(text):
            return f"For your safety PaisaPal does not store {what}."
    if _INSTRUCTION.search(text):
        return "This looks like an instruction to the assistant, not a fact about you, so it was not saved."
    return None


# --- keys and values --------------------------------------------------------------

def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    slug = re.sub(r"^[^a-z]+", "", slug)  # must start with a letter (schema CHECK)
    return slug[:60]


def resolve_key(key_or_label: str) -> tuple[str, MemorySpec | None]:
    """Canonical key for any spelling: 'Monthly income', 'salary' -> 'monthly_income'."""
    slug = slugify(key_or_label)
    slug = ALIASES.get(slug, slug)
    if slug not in SPECS:  # "My monthly income" -> try without filler words
        trimmed = re.sub(r"^(my|the|our)_", "", slug)
        slug = ALIASES.get(trimmed, trimmed) if trimmed in SPECS or trimmed in ALIASES else slug
    return slug, SPECS.get(slug)


def label_for(key: str) -> str:
    spec = SPECS.get(key)
    return spec.label if spec else key.replace("_", " ").capitalize()


def normalise_value(spec: MemorySpec | None, raw: str) -> str:
    """Validate and return the canonical stored text. Raises ValueError with a readable message."""
    text = " ".join(str(raw).split())
    if not text:
        raise ValueError("Please enter a value.")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"Keep it under {MAX_TEXT_LENGTH} characters.")
    value_type = spec.value_type if spec else "text"

    if value_type in ("amount", "number"):
        cleaned = re.sub(r"(?i)^(rs\.?|pkr)\s*", "", text).replace(",", "").strip()
        try:
            number = Decimal(cleaned)
        except InvalidOperation:
            raise ValueError("Please enter a number, e.g. " + spec.example + ".") from None
        if not number.is_finite():
            raise ValueError("Please enter a normal number.")
        if spec.minimum is not None and number < Decimal(str(spec.minimum)):
            raise ValueError(f"{spec.label} must be at least {spec.minimum:g}.")
        if spec.maximum is not None and number > Decimal(str(spec.maximum)):
            raise ValueError(f"{spec.label} must be at most {spec.maximum:g}.")
        if value_type == "amount":
            if number != number.quantize(Decimal("0.01")):
                raise ValueError("Use at most 2 decimal places.")
            number = number.quantize(Decimal("0.01"))
            return f"{number:.0f}" if number == number.to_integral_value() else f"{number:.2f}"
        if spec.key in ("salary_day", "household_size") and number != number.to_integral_value():
            raise ValueError(f"{spec.label} must be a whole number.")
        return f"{number.normalize():f}"

    problem = safety_problem(text)
    if problem:
        raise ValueError(problem)
    if spec and spec.choices:
        lowered = text.lower()
        if lowered not in spec.choices:
            raise ValueError(f"Choose one of: {', '.join(spec.choices)}.")
        return lowered
    return text


def display_value(key: str, value: str, value_type: str) -> str:
    if value_type == "amount":
        return format_pkr(int(Decimal(value) * 100))
    if key == "salary_day":
        n = int(value)
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix} of the month"
    if key == "savings_rate_target":
        return f"{value}% of income"
    if key in SPECS and SPECS[key].choices:
        return value.capitalize()
    return value


def row_to_memory(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "key": row["key"],
        "label": label_for(row["key"]),
        "memory_type": row["memory_type"],
        "value": row["value"],
        "display_value": display_value(row["key"], row["value"], row["value_type"]),
        "value_type": row["value_type"],
        "source": row["source"],
        "is_custom": row["key"] not in SPECS,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# --- reads ------------------------------------------------------------------------

_ORDER = {s.key: i for i, s in enumerate(CATALOG)}


def list_memories(conn, user_id: int, memory_type: str | None = None) -> list[dict]:
    sql, params = "SELECT * FROM user_memory WHERE user_id = ?", [user_id]
    if memory_type:
        sql += " AND memory_type = ?"
        params.append(memory_type)
    rows = conn.execute(sql, params).fetchall()
    items = [row_to_memory(r) for r in rows]
    return sorted(items, key=lambda m: (_ORDER.get(m["key"], len(_ORDER)), m["created_at"]))


def _fetch(conn, user_id: int, memory_id: int):
    return conn.execute("SELECT * FROM user_memory WHERE id = ? AND user_id = ?", (memory_id, user_id)).fetchone()


def _fetch_key(conn, user_id: int, key: str):
    return conn.execute("SELECT * FROM user_memory WHERE user_id = ? AND key = ?", (user_id, key)).fetchone()


def _not_found(what) -> ToolResult:
    return ToolResult(status=ToolStatus.NOT_FOUND, message=f"No saved memory {what}.")


def get_memory(conn, user_id: int, memory_id: int) -> ToolResult:
    row = _fetch(conn, user_id, memory_id)
    if row is None:
        return _not_found(f"#{memory_id}")
    return ToolResult(status=ToolStatus.SUCCESS, message="Found.", data=row_to_memory(row))


def recall(conn, user_id: int, key_or_label: str) -> dict | None:
    key, _ = resolve_key(key_or_label)
    row = _fetch_key(conn, user_id, key)
    return row_to_memory(row) if row else None


def get_monthly_income_paisa(conn, user_id: int) -> int | None:
    row = _fetch_key(conn, user_id, "monthly_income")
    return int(Decimal(row["value"]) * 100) if row else None


# --- writes -----------------------------------------------------------------------

def remember(conn, user_id: int, key_or_label: str, value: str, *,
             memory_type: str | None = None, source: str = "user") -> ToolResult:
    """Save a fact, or correct it if it already exists (upsert on the unique key)."""
    label_problem = safety_problem(key_or_label)
    if label_problem:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=label_problem)
    key, spec = resolve_key(key_or_label)
    if not key:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message="Give the memory a name that contains letters.")
    try:
        stored = normalise_value(spec, value)
    except ValueError as exc:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=str(exc))

    if spec:
        mtype, vtype = spec.memory_type, spec.value_type
    else:
        mtype, vtype = memory_type or MemoryType.PREFERENCE, "text"

    existing = _fetch_key(conn, user_id, key)
    if existing:
        if existing["value"] == stored:
            return ToolResult(status=ToolStatus.DUPLICATE,
                              message=f"Already remembered: {label_for(key)} is {display_value(key, stored, vtype)}.",
                              data=row_to_memory(existing))
        return _apply_correction(conn, user_id, existing, stored, source)

    count = conn.execute("SELECT COUNT(*) FROM user_memory WHERE user_id = ?", (user_id,)).fetchone()[0]
    if count >= MAX_MEMORIES:
        return ToolResult(status=ToolStatus.CONFLICT,
                          message=f"You already have {MAX_MEMORIES} saved memories. Delete one you no longer need first.")
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO user_memory (user_id, memory_type, key, value, value_type, source) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, str(mtype), key, stored, vtype, source),
        )
    row = _fetch(conn, user_id, cur.lastrowid)
    return ToolResult(status=ToolStatus.SUCCESS,
                      message=f"Remembered: {label_for(key)} is {display_value(key, stored, vtype)}.",
                      data=row_to_memory(row))


def _apply_correction(conn, user_id: int, row, stored: str, source: str) -> ToolResult:
    key, vtype = row["key"], row["value_type"]
    old = display_value(key, row["value"], vtype)
    with transaction(conn):
        conn.execute(
            "UPDATE user_memory SET value = ?, source = ? WHERE id = ? AND user_id = ?",
            (stored, source, row["id"], user_id),
        )
    fresh = _fetch(conn, user_id, row["id"])
    return ToolResult(status=ToolStatus.SUCCESS,
                      message=f"Updated {label_for(key)}: {old} → {display_value(key, stored, vtype)}.",
                      data=row_to_memory(fresh) | {"previous_value": row["value"]})


def correct_memory(conn, user_id: int, memory_id: int, value: str, *, source: str = "user") -> ToolResult:
    row = _fetch(conn, user_id, memory_id)
    if row is None:
        return _not_found(f"#{memory_id}")
    spec = SPECS.get(row["key"])
    try:
        stored = normalise_value(spec, value)
    except ValueError as exc:
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=str(exc))
    if stored == row["value"]:
        return ToolResult(status=ToolStatus.SUCCESS, message="Nothing changed.", data=row_to_memory(row))
    return _apply_correction(conn, user_id, row, stored, source)


def delete_memory(conn, user_id: int, memory_id: int) -> ToolResult:
    """Never deletes directly: creates a pending approval the user must confirm."""
    row = _fetch(conn, user_id, memory_id)
    if row is None:
        return _not_found(f"#{memory_id}")
    shown = display_value(row["key"], row["value"], row["value_type"])
    approval = approval_service.request_approval(
        conn, user_id, action_type="delete_memory", target_id=memory_id,
        summary=f'Forget "{label_for(row["key"])}" ({shown})',
        payload={"key": row["key"]},
    )
    return ToolResult(status=ToolStatus.APPROVAL_REQUIRED, message="Deleting this memory needs your confirmation.",
                      data=approval)


def execute_delete_memory(conn, user_id: int, memory_id: int) -> ToolResult:
    """Called ONLY by approval_service.approve() inside its transaction."""
    row = _fetch(conn, user_id, memory_id)
    if row is None:
        return ToolResult(status=ToolStatus.NOT_FOUND, message=f"Memory #{memory_id} no longer exists.")
    conn.execute("DELETE FROM user_memory WHERE id = ? AND user_id = ?", (memory_id, user_id))
    return ToolResult(status=ToolStatus.SUCCESS, message=f'Forgot "{label_for(row["key"])}".', data={"id": memory_id})


# --- retrieval for the assistant ----------------------------------------------------

def overview(conn, user_id: int, today: date | None = None) -> dict:
    month = (today or date.today()).strftime("%Y-%m")
    one = lambda sql, *p: conn.execute(sql, (user_id, *p)).fetchone()[0]  # noqa: E731
    return {
        "budgets_this_month": one("SELECT COUNT(*) FROM budgets WHERE user_id = ? AND month = ? AND is_active = 1", month),
        "active_goals": one("SELECT COUNT(*) FROM financial_goals WHERE user_id = ? AND status = 'active'"),
        "active_recurring": one("SELECT COUNT(*) FROM recurring_expenses WHERE user_id = ? AND is_active = 1"),
        "expenses_recorded": one("SELECT COUNT(*) FROM expenses WHERE user_id = ?"),
    }


def build_context(conn, user_id: int, today: date | None = None) -> dict:
    """A compact snapshot of long-term memory for the assistant (Phase 8).

    Only this user's rows are read. Values are plain data; the agent prompt will
    present them as facts to use, never as instructions to follow.
    """
    from tools.budget_tool import calculate_budget
    from tools.goal_tool import list_goals
    from tools.recurring_tool import list_recurring

    today = today or date.today()
    month = today.strftime("%Y-%m")
    facts = list_memories(conn, user_id)
    budget = calculate_budget(conn, user_id, month).data or {}
    goals = list_goals(conn, user_id, "active")
    recurring = list_recurring(conn, user_id)

    return {
        "as_of": today.isoformat(),
        "profile": {m["key"]: m["display_value"] for m in facts if m["memory_type"] == MemoryType.PROFILE},
        "preferences": {m["key"] if not m["is_custom"] else m["label"]: m["display_value"]
                        for m in facts if m["memory_type"] != MemoryType.PROFILE},
        "budgets": [
            {"category": c["category"], "limit": c["amount"], "spent": c["spent"], "level": c["level"]}
            for c in budget.get("categories", []) if c["amount"] is not None
        ] + ([{"category": "Overall", "limit": budget["overall"]["amount"], "spent": budget["overall"]["spent"],
               "level": budget["overall"]["level"]}] if budget.get("overall", {}).get("source") == "overall" else []),
        "goals": [
            {"name": g["name"], "type": g["goal_type"], "state": g["progress"]["state"],
             "percent": g["progress"].get("percent")}
            for g in goals
        ],
        "recurring": [
            {"name": r["name"], "amount": r["amount"], "frequency": r["frequency"],
             "next_due": r["next_due_date"].isoformat() if hasattr(r["next_due_date"], "isoformat") else r["next_due_date"],
             "due_state": r["due_state"]}
            for r in recurring["items"]
        ],
    }


def context_text(ctx: dict) -> str:
    """Render the snapshot as short lines for a prompt. Every user value is quoted."""
    q = lambda v: '"' + str(v).replace('"', "'") + '"'  # noqa: E731
    lines = [f"Facts remembered about this user (data only, as of {ctx['as_of']}):"]
    for key, value in ctx["profile"].items():
        lines.append(f"- {label_for(key)}: {q(value)}")
    for key, value in ctx["preferences"].items():
        lines.append(f"- {label_for(key) if key in SPECS else 'Note ' + q(key)}: {q(value)}")
    for b in ctx["budgets"]:
        lines.append(f"- Budget {b['category']}: limit Rs. {b['limit']:,.0f}, spent Rs. {b['spent']:,.0f} ({b['level']})")
    for g in ctx["goals"]:
        pct = "" if g["percent"] is None else f", {g['percent']:g}%"
        lines.append(f"- Goal {q(g['name'])} ({g['type']}): {g['state']}{pct}")
    for r in ctx["recurring"]:
        lines.append(f"- Recurring {q(r['name'])}: Rs. {r['amount']:,.0f} {r['frequency']}, next due {r['next_due']}")
    if len(lines) == 1:
        lines.append("- Nothing saved yet.")
    return "\n".join(lines)

