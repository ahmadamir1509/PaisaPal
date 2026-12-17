"""The agent's executable tools, plus a verification step for each.

* Every tool is an existing, tested Python function (tools/*.py) - the same code the REST
  API uses, so the agent cannot bypass validation, idempotency or approvals.
* Arguments are plain JSON produced by the agent's planner and re-validated with the
  tool's Pydantic schema here. The user id ALWAYS comes from the authenticated session,
  never from the arguments (the model cannot choose whose data it touches).
* There is no SQL tool. The model can only pick from this fixed list.
* verify() re-reads the database after a write, because an AI reply - or even a tool
  message - is not proof that the row is really there.
"""

from datetime import date
from decimal import Decimal
from typing import Callable

from schemas.budget import BudgetCreate, BudgetUpdate
from schemas.common import ToolResult, ToolStatus
from schemas.expense import ExpenseCreate, ExpenseFilters, ExpenseUpdate, Period
from schemas.goal import GoalContribution, GoalCreate, GoalUpdate
from schemas.memory import ManageMemoryInput
from schemas.recurring import RecordOccurrence, RecurringCreate
from tools import (budget_tool, expense_tool, goal_tool, history_tool, memory_tool, recurring_tool,
                   report_tool)

Tool = Callable[[object, int, dict], ToolResult]


def _ok(message: str, data) -> ToolResult:
    return ToolResult(status=ToolStatus.SUCCESS, message=message, data=data)


# --------------------------------------------------------------------------- tools

def t_add_expense(conn, uid, a):
    return expense_tool.add_expense(conn, uid, ExpenseCreate.model_validate(a["data"]), source="agent",
                                    idempotency_key=a.get("idempotency_key"))


def t_update_expense(conn, uid, a):
    return expense_tool.update_expense(conn, uid, a["expense_id"], ExpenseUpdate.model_validate(a["changes"]))


def t_delete_expense(conn, uid, a):
    return expense_tool.delete_expense(conn, uid, a["expense_id"])  # only creates an approval request


def t_history(conn, uid, a):
    return history_tool.get_expense_history(conn, uid, ExpenseFilters.model_validate(a))


def t_totals(conn, uid, a):
    return history_tool.get_spending_totals(conn, uid, Period(a["period"]))


def t_calculate_budget(conn, uid, a):
    return budget_tool.calculate_budget(conn, uid, a["month"])


def t_set_budget(conn, uid, a):
    return budget_tool.set_budget(conn, uid, BudgetCreate.model_validate(a), upsert=False)


def t_update_budget(conn, uid, a):
    return budget_tool.update_budget(conn, uid, a["budget_id"], BudgetUpdate(amount=a["amount"]))


def t_goals(conn, uid, a):
    action = a["action"]
    if action == "create":
        return goal_tool.create_goal(conn, uid, GoalCreate.model_validate(a["data"]))
    if action == "view":
        goals = goal_tool.list_goals(conn, uid, "active")
        return _ok(f"{len(goals)} active goal(s).", goals)
    if action == "contribute":
        return goal_tool.contribute(conn, uid, a["goal_id"], GoalContribution(amount=a["amount"]))
    if action == "update":
        return goal_tool.update_goal(conn, uid, a["goal_id"], GoalUpdate.model_validate(a["changes"]))
    if action == "delete":
        return goal_tool.delete_goal(conn, uid, a["goal_id"])  # only creates an approval request
    raise ValueError(f"unknown goal action {action}")


def t_recurring(conn, uid, a):
    action = a["action"]
    if action == "create":
        return recurring_tool.create_recurring(conn, uid, RecurringCreate.model_validate(a["data"]))
    if action == "view":
        data = recurring_tool.list_recurring(conn, uid)
        return _ok(f"{len(data['items'])} active recurring expense(s).", data)
    if action == "due":
        due = recurring_tool.list_due(conn, uid)
        return _ok(f"{len(due)} recurring payment(s) due.", due)
    if action == "record":
        return recurring_tool.record_occurrence(conn, uid, a["recurring_id"], RecordOccurrence.model_validate(a.get("data") or {}))
    if action == "skip":
        return recurring_tool.skip_occurrence(conn, uid, a["recurring_id"])
    if action == "stop":
        return recurring_tool.deactivate_recurring(conn, uid, a["recurring_id"])  # approval request
    raise ValueError(f"unknown recurring action {action}")


def t_weekly_report(conn, uid, a):
    return report_tool.generate_weekly_report(conn, uid, date.fromisoformat(a["week_of"]) if a.get("week_of") else None)


def t_memory(conn, uid, a):
    return memory_tool.manage_memory(conn, uid, ManageMemoryInput.model_validate(a), source="agent")


def t_gather_facts(conn, uid, a):
    """For general questions: real figures the answer may use (nothing is invented)."""
    from memory.memory_manager import build_context, context_text

    ctx = build_context(conn, uid)
    month = history_tool.get_expense_history(
        conn, uid, ExpenseFilters(date_from=date.today().replace(day=1), date_to=date.today(), limit=1)).data
    facts = context_text(ctx) + (
        f"\n- This month so far: spent Rs. {month['total_expenses']:,.0f}, income Rs. {month['total_income']:,.0f}, "
        f"{month['total_count']} transaction(s)."
    )
    return _ok("Collected facts.", {"facts": facts})


TOOLS: dict[str, Tool] = {
    "add_expense": t_add_expense,
    "update_expense": t_update_expense,
    "delete_expense": t_delete_expense,
    "get_expense_history": t_history,
    "get_spending_totals": t_totals,
    "calculate_budget": t_calculate_budget,
    "set_budget": t_set_budget,
    "update_budget": t_update_budget,
    "manage_financial_goals": t_goals,
    "manage_recurring_expenses": t_recurring,
    "generate_weekly_report": t_weekly_report,
    "manage_memory": t_memory,
    "gather_facts": t_gather_facts,
}

READ_ONLY = {"get_expense_history", "get_spending_totals", "calculate_budget", "generate_weekly_report", "gather_facts"}


def run_tool(conn, user_id: int, name: str, args: dict) -> ToolResult:
    if name not in TOOLS:  # the planner only produces names from this list; refuse anything else
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=f"Unknown tool {name}.")
    try:
        return TOOLS[name](conn, user_id, args)
    except ValueError as exc:  # pydantic.ValidationError is a ValueError
        return ToolResult(status=ToolStatus.VALIDATION_ERROR, message=_first_error(exc))
    except Exception as exc:  # noqa: BLE001 - reported as a failed attempt, never as success
        return ToolResult(status=ToolStatus.ERROR, message=f"The {name} tool failed ({type(exc).__name__}).")


def _first_error(exc: ValueError) -> str:
    errors = getattr(exc, "errors", None)
    if callable(errors):
        first = errors()[0]
        msg = str(first.get("msg", "invalid value")).removeprefix("Value error, ")
        field = ".".join(str(p) for p in first.get("loc", ()) if p != "data")
        return f"{field}: {msg}" if field else msg
    return str(exc)


# --------------------------------------------------------------------------- verification

def _money_eq(a, b) -> bool:
    return Decimal(str(a)).quantize(Decimal("0.01")) == Decimal(str(b)).quantize(Decimal("0.01"))


def verify(conn, user_id: int, name: str, args: dict, result: ToolResult) -> tuple[bool, str]:
    """Re-read the database to confirm a write really happened. Returns (ok, note)."""
    if name in READ_ONLY or result.status not in (ToolStatus.SUCCESS, ToolStatus.DUPLICATE, ToolStatus.APPROVAL_REQUIRED):
        return True, "nothing to verify"
    data = result.data if isinstance(result.data, dict) else {}

    if result.status == ToolStatus.APPROVAL_REQUIRED:
        row = conn.execute("SELECT status FROM pending_actions WHERE id = ? AND user_id = ?",
                           (data.get("id"), user_id)).fetchone()
        return (row is not None and row["status"] == "pending"), "approval request stored"

    if name in ("add_expense", "update_expense"):
        found = expense_tool.get_expense(conn, user_id, data.get("id", 0))
        if not found.ok:
            return False, "expense not found after saving"
        want = args["data"] if name == "add_expense" else args["changes"]
        if "amount" in want and not _money_eq(found.data["amount"], want["amount"]):
            return False, "stored amount differs"
        if "category" in want and found.data["category"] != want["category"]:
            return False, "stored category differs"
        return True, "expense re-read from database"

    if name in ("set_budget", "update_budget"):
        found = budget_tool.get_budget(conn, user_id, data.get("id", 0))
        return (found.ok and _money_eq(found.data["amount"], args["amount"])), "budget re-read from database"

    if name == "manage_financial_goals" and args["action"] in ("create", "contribute", "update"):
        goal = data.get("goal", data)
        found = goal_tool.get_goal(conn, user_id, goal.get("id", 0))
        return found.ok, "goal re-read from database"

    if name == "manage_recurring_expenses" and args["action"] in ("create", "record", "skip"):
        item = data.get("recurring", data)
        found = recurring_tool.get_recurring(conn, user_id, item.get("id", 0))
        if args["action"] == "record":
            exp = data.get("expense") or {}
            return (found.ok and expense_tool.get_expense(conn, user_id, exp.get("id", 0)).ok), "expense re-read"
        return found.ok, "recurring item re-read from database"

    if name == "manage_memory" and args["action"] in ("save", "update"):
        row = conn.execute("SELECT 1 FROM user_memory WHERE id = ? AND user_id = ?", (data.get("id"), user_id)).fetchone()
        return row is not None, "memory re-read from database"

    return True, "nothing to verify"
