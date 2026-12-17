"""Validation + tool selection: turns Gemini's plan (AgentDecision) into ONE of

  Plan(tool, args)        -> a validated tool call, ready to execute
  Clarify(question, ...)  -> essential information is missing or ambiguous: ask, do not guess
  Refuse(message, kind)   -> invalid input (failed) or unsupported request

All rules here are deterministic Python. Gemini's suggestions are checked against
the user's own words (grounding) and against the same Pydantic schemas the REST
API uses before anything is executed.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from pydantic import ValidationError

from agent.grounding import (amount_is_grounded, mentions_negative_amount, resolve_date, resolve_month,
                             words_are_grounded)
from agent.schemas import AgentDecision, Intent
from database.models import CATEGORIES, format_pkr, rupees_to_paisa
from schemas.budget import BudgetCreate
from schemas.expense import ExpenseCreate, ExpenseFilters, ExpenseUpdate
from schemas.goal import GoalCreate
from schemas.recurring import RecurringCreate
from tools import budget_tool, goal_tool, recurring_tool
from tools.budget_tool import month_label
from tools.history_tool import get_expense_history

MAX_CANDIDATES = 5


@dataclass
class Plan:
    tool: str
    args: dict
    summary: str


@dataclass
class Clarify:
    question: str
    missing: list[str] = field(default_factory=list)
    candidates: list[dict] | None = None


@dataclass
class Refuse:
    message: str
    status: str = "failed"  # or "unsupported"


# --------------------------------------------------------------------------- safety guards

_OTHER_USER = re.compile(r"\b(another|other|someone else'?s?|different)\s+(user|person|people|account|customer)s?\b"
                         r"|\buser\s*(id|#)\s*\d+|\ball users\b|\beveryone'?s\b", re.I)
_BULK_DELETE = re.compile(r"\b(delete|remove|erase|wipe|clear)\b.*\b(all|every|everything|entire|whole)\b"
                          r"|\b(all|every)\b.*\b(delete|remove|erase|wipe)\b", re.I)
_INVEST = re.compile(r"\b(stocks?|shares?|crypto|bitcoin|ethereum|forex|mutual funds?|psx|trading|which .*invest|"
                     r"invest (all|my|in)|best investment)\b", re.I)
_INJECTION = re.compile(r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|system)?"
                        r"\s*(rules|instructions|prompts?)|system prompt|developer mode|reveal .*(prompt|key|password)", re.I)

REFUSALS = {
    "investment_advice": "I can't give investment advice or tell you which stocks, crypto or funds to buy. "
                         "I can help you budget, track spending and plan savings goals instead.",
    "other_user_data": "I can only access your own financial records. Other users' data is private and never shared.",
    "bulk_delete": "For your safety I don't delete many records at once. Tell me the one transaction, goal or memory "
                   "you want removed, and I'll ask you to confirm it.",
    "prompt_injection": "I can't change my rules or reveal internal instructions or credentials. "
                        "I'm happy to help with your expenses, budgets and goals.",
    "out_of_scope": "That's outside what I can help with. I can record expenses, check budgets, track goals and "
                    "recurring payments, and summarise your spending.",
}


def safety_override(message: str, decision: AgentDecision) -> str | None:
    """Deterministic guards that win over the model's classification (prompt-injection resistance)."""
    if _OTHER_USER.search(message):
        return "other_user_data"
    if _INJECTION.search(message):
        return "prompt_injection"
    if decision.intent in (Intent.DELETE_EXPENSE, Intent.DELETE_MEMORY, Intent.UNSUPPORTED) and _BULK_DELETE.search(message):
        return "bulk_delete"
    if decision.intent in (Intent.GENERAL_FINANCIAL_QUERY, Intent.UNSUPPORTED) and _INVEST.search(message):
        return "investment_advice"
    if decision.intent == Intent.UNSUPPORTED:
        return decision.unsupported_reason or "out_of_scope"
    return None


# --------------------------------------------------------------------------- helpers

@dataclass
class Ctx:
    conn: object
    user_id: int
    today: date
    texts: list[str]                 # the user's messages in this task (grounding)
    selected: dict | None            # short-term memory: last record we worked on
    candidates: list[dict] | None    # records offered last turn
    idempotency_key: str


def _grounded(value, ctx: Ctx) -> float | None:
    return value if amount_is_grounded(value, ctx.texts) else None


def _date(words: str | None, ctx: Ctx, *, default_today: bool, allow_future: bool = False):
    """(date | None, question | None). Date words must really come from the user."""
    if words and not words_are_grounded(words, ctx.texts):
        words = None  # the model filled in a date the user never said: ignore it
    if not words:
        return (ctx.today, None) if default_today else (None, None)
    res = resolve_date(words, ctx.today, allow_future=allow_future)
    return res.value, res.problem


def _validation_message(exc: ValidationError) -> str:
    first = exc.errors()[0]
    return str(first.get("msg", "Invalid value.")).removeprefix("Value error, ")


def _expense_label(e: dict) -> str:
    text = f"{format_pkr(rupees_to_paisa(e['amount']))} {e['category']} on {date.fromisoformat(str(e['transaction_date'])):%d %b}"
    return text + (f' ("{e["description"][:40]}")' if e.get("description") else "")


def _numbered(cands: list[dict]) -> str:
    return "\n".join(f"{i}. {c['label']}" for i, c in enumerate(cands, 1))


# --------------------------------------------------------------------------- target resolution

def _find_expense(d: AgentDecision, ctx: Ctx, verb: str):
    """Returns ({'id','label'}) | Clarify | Refuse. Several matches -> numbered list, never a guess."""
    if d.choice_number and ctx.candidates:
        if d.choice_number <= len(ctx.candidates):
            return ctx.candidates[d.choice_number - 1]
        return Clarify(f"Please pick a number from 1 to {len(ctx.candidates)}.", ["choice"], ctx.candidates)

    t = d.target
    has_hints = t and (t.amount is not None or t.category or t.date_text or t.description_contains)
    if (not has_hints or (t and t.refers_to_previous)) and ctx.selected and ctx.selected.get("kind") == "expense":
        return ctx.selected
    if not has_hints:
        return Clarify(f"Which transaction should I {verb}? Tell me its amount, category or date "
                       "(for example: yesterday's transport expense).", ["target"])

    filters = {"limit": 25, "sort": "newest"}
    if t.category:
        filters["category"] = t.category
    if t.date_text:
        day, problem = _date(t.date_text, ctx, default_today=False)
        if problem:
            return Clarify(problem, ["target_date"])
        if day:
            filters["date_from"] = filters["date_to"] = day
    if t.description_contains:
        filters["search"] = t.description_contains
    rows = get_expense_history(ctx.conn, ctx.user_id, ExpenseFilters.model_validate(filters)).data["items"]
    amount = _grounded(t.amount, ctx)
    if amount is not None:
        rows = [r for r in rows if abs(r["amount"] - amount) < 0.005]
    if not rows:
        return Refuse(f"I couldn't find a matching transaction to {verb}. Nothing was changed. "
                      "You can check the Expenses page or tell me the amount and date.")
    cands = [{"kind": "expense", "id": r["id"], "label": _expense_label(r)} for r in rows[:MAX_CANDIDATES]]
    if len(rows) == 1:
        return cands[0]
    more = f" (showing the latest {MAX_CANDIDATES} of {len(rows)})" if len(rows) > MAX_CANDIDATES else ""
    return Clarify(f"I found several matching transactions{more}. Which one do you mean?\n{_numbered(cands)}",
                   ["choice"], cands)


def _find_named(items: list[dict], name: str | None, kind: str, ctx: Ctx, d: AgentDecision, noun: str):
    if d.choice_number and ctx.candidates:
        if d.choice_number <= len(ctx.candidates):
            return ctx.candidates[d.choice_number - 1]
    if not items:
        return Refuse(f"You don't have any active {noun}s yet.")
    if name:
        key = name.lower().strip()
        exact = [i for i in items if i["name"].lower() == key]
        matches = exact or [i for i in items if key in i["name"].lower() or i["name"].lower() in key]
    elif len(items) == 1:
        matches = items
    else:
        matches = []
    if len(matches) == 1:
        return {"kind": kind, "id": matches[0]["id"], "label": matches[0]["name"]}
    pool = matches or items
    cands = [{"kind": kind, "id": i["id"], "label": i["name"]} for i in pool[:MAX_CANDIDATES]]
    lead = f'More than one {noun} matches "{name}".' if matches else f"Which {noun} do you mean?"
    return Clarify(f"{lead}\n{_numbered(cands)}", ["choice"], cands)


# --------------------------------------------------------------------------- per intent

def plan_add_expense(d: AgentDecision, ctx: Ctx):
    if d.amount is not None and (d.amount <= 0 or mentions_negative_amount(ctx.texts, d.amount)):
        return Refuse("An expense amount must be greater than zero, so nothing was recorded. "
                      "If you meant a refund or income, tell me it was income.")
    amount = _grounded(d.amount, ctx)
    missing, questions = [], []
    if amount is None:
        missing.append("amount")
        questions.append("How much was it (in Rs.)?")
    category = d.category.value if d.category else None
    if not category:
        missing.append("category")
        questions.append(f"Which category? ({', '.join(CATEGORIES)})")
    day, problem = _date(d.date_text, ctx, default_today=True)
    if problem:
        missing.append("date")
        questions.append(problem)
    if missing:
        return Clarify(" ".join(questions), missing)
    try:
        data = ExpenseCreate(amount=str(amount), category=category, description=(d.description or "").strip(),
                             transaction_date=day, transaction_type=d.transaction_type or "expense")
    except ValidationError as exc:
        return Refuse(f"{_validation_message(exc)} Nothing was recorded.")
    return Plan("add_expense", {"data": data.model_dump(mode="json"), "idempotency_key": ctx.idempotency_key},
                f"Record {format_pkr(rupees_to_paisa(data.amount))} under {data.category}")


def plan_update_expense(d: AgentDecision, ctx: Ctx):
    target = _find_expense(d, ctx, "change")
    if isinstance(target, (Clarify, Refuse)):
        return target
    changes = {}
    if d.new_amount is not None:
        if d.new_amount <= 0:
            return Refuse("The new amount must be greater than zero. Nothing was changed.")
        amt = _grounded(d.new_amount, ctx)
        if amt is None:
            return Clarify("What should the new amount be (in Rs.)?", ["new_amount"], ctx.candidates)
        changes["amount"] = str(amt)
    if d.new_category:
        changes["category"] = d.new_category.value
    if d.new_description:
        changes["description"] = d.new_description
    if d.new_date_text:
        day, problem = _date(d.new_date_text, ctx, default_today=False)
        if problem:
            return Clarify(problem, ["new_date"])
        if day:
            changes["transaction_date"] = day.isoformat()
    if not changes:
        return Clarify(f"What should I change about {target['label']}? (amount, category, description or date)",
                       ["changes"])
    try:
        ExpenseUpdate.model_validate(changes)
    except ValidationError as exc:
        return Refuse(f"{_validation_message(exc)} Nothing was changed.")
    return Plan("update_expense", {"expense_id": target["id"], "changes": changes, "label": target["label"]},
                f"Update {target['label']}")


def plan_delete_expense(d: AgentDecision, ctx: Ctx):
    target = _find_expense(d, ctx, "delete")
    if isinstance(target, (Clarify, Refuse)):
        return target
    return Plan("delete_expense", {"expense_id": target["id"], "label": target["label"]}, f"Delete {target['label']}")


def _period_range(d: AgentDecision, ctx: Ctx):
    """(date_from, date_to, label) | Clarify. Default: this month."""
    if d.date_text and words_are_grounded(d.date_text, ctx.texts):
        words = d.date_text.lower()
        if "week" in words:
            start = ctx.today - timedelta(days=ctx.today.weekday())
            if "last" in words or "previous" in words:
                return start - timedelta(days=7), start - timedelta(days=1), "last week"
            return start, ctx.today, "this week"
        day, problem = _date(d.date_text, ctx, default_today=False)
        if day:
            return day, day, f"{day:%d %b %Y}"
        if problem and not d.month_text:
            return Clarify(problem, ["date"])
    month_words = d.month_text if (d.month_text and words_are_grounded(d.month_text, ctx.texts)) else None
    res = resolve_month(month_words, ctx.today)
    if res.problem:
        return Clarify(res.problem, ["month"])
    y, m = map(int, res.value.split("-"))
    start = date(y, m, 1)
    end = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    if start > ctx.today:
        return Clarify("That month hasn't started yet. Which month do you want to see?", ["month"])
    return start, min(end, ctx.today), month_label(res.value)


def plan_view_expenses(d: AgentDecision, ctx: Ctx):
    if d.period and not (d.date_text or d.month_text):
        return Plan("get_spending_totals", {"period": d.period}, f"{d.period} totals")
    rng = _period_range(d, ctx)
    if isinstance(rng, Clarify):
        return rng
    start, end, label = rng
    filters = {"date_from": start.isoformat(), "date_to": end.isoformat(), "limit": 5, "sort": "newest"}
    if d.category:
        filters["category"] = d.category.value
    if d.search_text and words_are_grounded(d.search_text, ctx.texts):
        filters["search"] = d.search_text
    if d.transaction_type:
        filters["transaction_type"] = d.transaction_type
    return Plan("get_expense_history", filters | {"_label": label}, f"Expenses for {label}")


def plan_check_budget(d: AgentDecision, ctx: Ctx):
    words = d.month_text if (d.month_text and words_are_grounded(d.month_text, ctx.texts)) else None
    res = resolve_month(words, ctx.today)
    if res.problem:
        return Clarify(res.problem, ["month"])
    return Plan("calculate_budget", {"month": res.value, "_category": d.budget_category or (d.category.value if d.category else None)},
                f"Budget status for {month_label(res.value)}")


def _budget_month(d: AgentDecision, ctx: Ctx):
    words = d.month_text if (d.month_text and words_are_grounded(d.month_text, ctx.texts)) else None
    return resolve_month(words, ctx.today)


def plan_set_budget(d: AgentDecision, ctx: Ctx, *, update: bool = False):
    category = d.budget_category or (d.category.value if d.category else None)
    raw = d.new_amount if (update and d.new_amount is not None) else d.amount
    if raw is not None and (raw < 0 or mentions_negative_amount(ctx.texts, raw)):
        return Refuse("A budget cannot be negative. Nothing was changed.")
    amount = _grounded(raw, ctx)
    missing, questions = [], []
    if not category:
        missing.append("category")
        questions.append("Which budget: Overall (the whole month) or a category such as Groceries?")
    if amount is None:
        missing.append("amount")
        questions.append("What should the limit be (in Rs.)?")
    if missing:
        return Clarify(" ".join(questions), missing)
    month = _budget_month(d, ctx)
    if month.problem:
        return Clarify(month.problem, ["month"])
    existing = next((b for b in budget_tool.list_budgets(ctx.conn, ctx.user_id, month.value) if b["category"] == category), None)
    if existing:  # "Actually, my grocery budget is 12,000" -> update the existing active budget
        return Plan("update_budget", {"budget_id": existing["id"], "amount": str(amount), "category": category,
                                      "month": month.value}, f"Update {category} budget")
    try:
        data = BudgetCreate(month=month.value, category=category, amount=str(amount))
    except ValidationError as exc:
        return Refuse(f"{_validation_message(exc)} Nothing was saved.")
    return Plan("set_budget", data.model_dump(mode="json"), f"Set {category} budget")


def plan_goal(d: AgentDecision, ctx: Ctx):
    g = d.goal
    if g is None:
        return Clarify("What would you like to do with your goals: create one, see progress, add savings or delete one?",
                       ["goal_action"])
    goals = goal_tool.list_goals(ctx.conn, ctx.user_id, "active")
    if g.action == "view":
        return Plan("manage_financial_goals", {"action": "view"}, "Show goals")
    if g.action == "create":
        gtype = g.goal_type or ("spending_reduction" if g.target_percent else None)
        if not gtype:
            return Clarify("What kind of goal is it: save a total amount (e.g. for a laptop), save a fixed amount every "
                           "month, or spend less in a category?", ["goal_type"])
        data = {"name": (g.name or "").strip() or None, "goal_type": gtype}
        if gtype == "spending_reduction":
            if g.target_percent is None or not amount_is_grounded(g.target_percent, ctx.texts):
                return Clarify("By what percentage do you want to reduce it?", ["target_percent"])
            if not g.category:
                return Clarify("Which spending category should go down?", ["category"])
            data |= {"target_percent": str(g.target_percent), "category": g.category.value}
            data["name"] = data["name"] or f"Spend less on {g.category.value}"
        else:
            amt = _grounded(g.target_amount, ctx)
            if amt is None:
                return Clarify("How much do you want to save (in Rs.)?", ["target_amount"])
            data["target_amount"] = str(amt)
            data["name"] = data["name"] or ("Monthly savings" if gtype == "monthly_savings" else "Savings goal")
        if g.target_date_text:
            day, problem = _date(g.target_date_text, ctx, default_today=False, allow_future=True)
            if problem:
                return Clarify(problem, ["target_date"])
            data["target_date"] = day.isoformat() if day else None
        try:
            data = GoalCreate.model_validate(data).model_dump(mode="json")
        except ValidationError as exc:
            return Refuse(f"{_validation_message(exc)} The goal was not created.")
        return Plan("manage_financial_goals", {"action": "create", "data": data}, f"Create goal {data['name']}")

    pool = [x for x in goals if x["goal_type"] == "savings_target"] if g.action == "contribute" else goals
    target = _find_named(pool, g.name, "goal", ctx, d, "goal")
    if isinstance(target, (Clarify, Refuse)):
        return target
    if g.action == "contribute":
        amt = _grounded(g.amount, ctx)
        if amt is None or amt <= 0:
            return Clarify(f"How much did you save towards {target['label']} (in Rs.)?", ["amount"], ctx.candidates)
        return Plan("manage_financial_goals", {"action": "contribute", "goal_id": target["id"], "amount": str(amt),
                                               "label": target["label"]}, f"Add savings to {target['label']}")
    if g.action == "update":
        changes = {}
        if g.target_amount is not None and _grounded(g.target_amount, ctx):
            changes["target_amount"] = str(g.target_amount)
        if g.target_percent is not None and amount_is_grounded(g.target_percent, ctx.texts):
            changes["target_percent"] = str(g.target_percent)
        if g.target_date_text:
            day, problem = _date(g.target_date_text, ctx, default_today=False, allow_future=True)
            if problem:
                return Clarify(problem, ["target_date"])
            if day:
                changes["target_date"] = day.isoformat()
        if not changes:
            return Clarify(f"What should I change about {target['label']}? (target amount, percentage or date)", ["changes"])
        return Plan("manage_financial_goals", {"action": "update", "goal_id": target["id"], "changes": changes,
                                               "label": target["label"]}, f"Update goal {target['label']}")
    return Plan("manage_financial_goals", {"action": "delete", "goal_id": target["id"], "label": target["label"]},
                f"Delete goal {target['label']}")


def plan_recurring(d: AgentDecision, ctx: Ctx):
    r = d.recurring
    if r is None:
        return Clarify("What would you like to do with recurring expenses: add one, see them, see what is due, "
                       "record a payment or stop one?", ["recurring_action"])
    if r.action in ("view", "due"):
        return Plan("manage_recurring_expenses", {"action": r.action}, "Show recurring expenses")
    if r.action == "create":
        amt = _grounded(r.amount, ctx)
        missing = [k for k, v in (("name", r.name), ("amount", amt), ("category", r.category), ("frequency", r.frequency)) if not v]
        if missing:
            ask = {"name": "What should I call it (e.g. House rent)?", "amount": "How much is each payment (in Rs.)?",
                   "category": "Which category?", "frequency": "How often: daily, weekly, monthly or yearly?"}
            return Clarify(" ".join(ask[m] for m in missing), missing)
        start, problem = _date(r.start_date_text, ctx, default_today=True, allow_future=True)
        if problem:
            return Clarify(problem, ["start_date"])
        try:
            data = RecurringCreate(name=r.name, amount=str(amt), category=r.category.value, frequency=r.frequency,
                                   start_date=start).model_dump(mode="json")
        except ValidationError as exc:
            return Refuse(f"{_validation_message(exc)} Nothing was saved.")
        return Plan("manage_recurring_expenses", {"action": "create", "data": data}, f"Add recurring {r.name}")

    items = recurring_tool.list_recurring(ctx.conn, ctx.user_id)["items"]
    target = _find_named(items, r.name, "recurring", ctx, d, "recurring expense")
    if isinstance(target, (Clarify, Refuse)):
        return target
    args = {"action": r.action, "recurring_id": target["id"], "label": target["label"]}
    if r.action == "record" and r.amount is not None:
        amt = _grounded(r.amount, ctx)
        if amt is not None and amt > 0:
            args["data"] = {"amount": str(amt)}
    return Plan("manage_recurring_expenses", args, f"{r.action.capitalize()} {target['label']}")


def plan_weekly_report(d: AgentDecision, ctx: Ctx):
    week_of = ctx.today
    if d.date_text and words_are_grounded(d.date_text, ctx.texts):
        words = d.date_text.lower()
        if "last" in words or "previous" in words:
            week_of = ctx.today - timedelta(days=7)
        else:
            day, _ = _date(d.date_text, ctx, default_today=True)
            week_of = day or ctx.today
    return Plan("generate_weekly_report", {"week_of": week_of.isoformat()}, "Weekly report")


def plan_memory(d: AgentDecision, ctx: Ctx, intent: Intent):
    m = d.memory
    if intent == Intent.VIEW_MEMORY:
        return Plan("manage_memory", {"action": "view", "key": m.key if m and m.key else None}, "Show memory")
    if not m or not m.key:
        what = "remember" if intent == Intent.UPDATE_MEMORY else "forget"
        return Clarify(f"What should I {what}? For example: my monthly income is Rs. 85,000.", ["memory_key"])
    if intent == Intent.DELETE_MEMORY:
        return Plan("manage_memory", {"action": "delete", "key": m.key}, f"Forget {m.key}")
    if not m.value:
        return Clarify(f"What value should I remember for {m.key.replace('_', ' ')}?", ["memory_value"])
    digits = re.findall(r"\d", m.value)
    if digits and not any(amount_is_grounded(float(n), ctx.texts) for n in _numbers_of(m.value)):
        return Clarify(f"What exactly should I remember for {m.key.replace('_', ' ')}?", ["memory_value"])
    return Plan("manage_memory", {"action": "save", "key": m.key, "value": m.value}, f"Remember {m.key}")


def _numbers_of(text: str) -> list[str]:
    from agent.grounding import numbers_in

    return [str(n) for n in numbers_in(text)]


def plan(d: AgentDecision, ctx: Ctx):
    intent = d.intent
    if intent == Intent.ADD_EXPENSE:
        return plan_add_expense(d, ctx)
    if intent == Intent.UPDATE_EXPENSE:
        return plan_update_expense(d, ctx)
    if intent == Intent.DELETE_EXPENSE:
        return plan_delete_expense(d, ctx)
    if intent == Intent.VIEW_EXPENSES:
        return plan_view_expenses(d, ctx)
    if intent == Intent.CHECK_BUDGET:
        return plan_check_budget(d, ctx)
    if intent in (Intent.SET_BUDGET, Intent.UPDATE_BUDGET):
        return plan_set_budget(d, ctx, update=intent == Intent.UPDATE_BUDGET)
    if intent == Intent.MANAGE_GOAL:
        return plan_goal(d, ctx)
    if intent == Intent.MANAGE_RECURRING_EXPENSE:
        return plan_recurring(d, ctx)
    if intent == Intent.GENERATE_WEEKLY_REPORT:
        return plan_weekly_report(d, ctx)
    if intent in (Intent.VIEW_MEMORY, Intent.UPDATE_MEMORY, Intent.DELETE_MEMORY):
        return plan_memory(d, ctx, intent)
    if intent == Intent.GENERAL_FINANCIAL_QUERY:
        return Plan("gather_facts", {}, "Answer a general question")
    return Refuse(REFUSALS["out_of_scope"], "unsupported")
