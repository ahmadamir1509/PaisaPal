"""Final replies, written by Python from VERIFIED tool results.

Numbers in replies come from tool data (calculated in Python from SQLite), never from
Gemini. The only Gemini-worded replies are answers to general questions, and those are
given the real figures as facts.
"""

from datetime import date

from decimal import ROUND_HALF_UP, Decimal

from database.models import format_pkr


def rs(amount) -> str:
    """Formats any figure for display, including 0 and negatives (e.g. a change or a deficit)."""
    if amount is None:
        return "Rs. 0"
    paisa = int((Decimal(str(amount)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return ("-" if paisa < 0 else "") + format_pkr(abs(paisa))


def _day(iso: str) -> str:
    d = date.fromisoformat(str(iso))
    return "today" if d == date.today() else f"{d:%d %b %Y}".lstrip("0")


def expense_added(e: dict, duplicate: bool) -> str:
    kind = "income" if e["transaction_type"] == "income" else "expense"
    if duplicate:
        return f"That {kind} was already recorded ({rs(e['amount'])} under {e['category']}), so I didn't add it twice."
    desc = f' ("{e["description"]}")' if e.get("description") else ""
    return f"Your {kind} of {rs(e['amount'])} has been recorded under {e['category']}{desc}, dated {_day(e['transaction_date'])}."


def expense_list(data: dict, label: str, category: str | None, txn_type: str | None) -> str:
    scope = f"{category} " if category else ""
    if data["total_count"] == 0:
        return f"You have no {scope}transactions recorded for {label}."
    if txn_type == "income":
        head = f"For {label} you received {rs(data['total_income'])} in {scope}income ({data['total_count']} transaction(s))."
    else:
        what = f"on {category}" if category else "in total"
        head = f"For {label} you spent {rs(data['total_expenses'])} {what} across {data['total_count']} transaction(s)."
        if data["total_income"] and not category:
            head += f" Income: {rs(data['total_income'])}."
    lines = [f"- {_day(i['transaction_date'])}: {rs(i['amount'])} {i['category']}"
             + (f" ({i['description'][:40]})" if i.get("description") else "") for i in data["items"]]
    more = " Latest:" if data["total_count"] > len(lines) else ""
    return head + more + "\n" + "\n".join(lines)


def totals(data: dict) -> str:
    buckets = [b for b in data["buckets"] if b["total"]][-6:]
    if not buckets:
        return f"No spending recorded between {data['date_from']} and {data['date_to']}."
    lines = "\n".join(f"- {b['label']}: {rs(b['total'])} ({b['count']} transaction(s))" for b in buckets)
    return f"Your {data['period']} spending (total {rs(data['grand_total'])} from {_day(data['date_from'])}):\n{lines}"


def _income_share(spent, income_paisa: int | None) -> str:
    """Share of the remembered monthly income already spent, computed in Python."""
    if not income_paisa or income_paisa <= 0:
        return ""
    spent_paisa = int((Decimal(str(spent or 0)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    pct = (Decimal(spent_paisa) * 100 / Decimal(income_paisa)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f" That is {pct}% of your monthly income of {format_pkr(income_paisa)}."


def budget_status(data: dict, category: str | None, income_paisa: int | None = None) -> str:
    month = data["month_label"]
    if category and category != "Overall":
        c = next((x for x in data["categories"] + data["unbudgeted"] if x["category"] == category), None)
        if not c or c["amount"] is None:
            spent = c["spent"] if c else 0
            return f"You have no {category} budget for {month}. You've spent {rs(spent)} on {category} so far."
        return _line(category, c, month)
    o = data["overall"]
    if o["source"] == "none":
        msg = f"You haven't set any budget for {month} yet. You've spent {rs(data['total_spent'])} so far."
        msg += _income_share(data["total_spent"], income_paisa)
        return msg + " You can say, for example: set my overall budget to Rs. 60,000."
    text = _line("overall" if o["source"] == "overall" else "total (sum of category budgets)", o, month)
    text += _income_share(data["total_spent"], income_paisa)
    if o.get("daily_allowance") is not None and o["remaining"] and o["remaining"] > 0:
        text += f" That's about {rs(o['daily_allowance'])} a day for the {o['days_left']} day(s) left."
    alerts = data.get("alerts") or []
    if alerts:
        text += "\nAlerts:\n" + "\n".join(f"- {a['message']}" for a in alerts[:5])
    return text


def _line(name: str, c: dict, month: str) -> str:
    if c["amount"] == 0:
        return f"Your {name} budget for {month} is Rs. 0; you've spent {rs(c['spent'])}."
    remaining = c["remaining"]
    state = f"{rs(remaining)} left" if remaining >= 0 else f"over by {rs(-remaining)}"
    return (f"Your {name} budget for {month} is {rs(c['amount'])}. You've spent {rs(c['spent'])} "
            f"({c['utilization']:g}% used), {state}.")


def weekly_report(d: dict) -> str:
    if d["transactions"] == 0:
        return f"No transactions recorded for the week {d['label']}."
    parts = [f"Weekly report {d['label']}: you spent {rs(d['total_expenses'])} in {d['transactions']} transaction(s)."]
    if d["top_category"]:
        top = d["by_category"][0]
        parts.append(f"Highest category: {top['category']} ({rs(top['total'])}, {top['share']:g}%).")
    prev = d["previous_week"]
    if prev["change_percent"] is not None:
        direction = "more" if prev["change_percent"] > 0 else "less"
        parts.append(f"That's {abs(prev['change_percent']):g}% {direction} than the previous week ({rs(prev['total_expenses'])}).")
    elif prev["total_expenses"] == 0:
        parts.append("Nothing was recorded the week before, so there is no comparison yet.")
    b = d["budget"]
    if b.get("utilization") is not None:
        parts.append(f"Monthly budget used: {b['utilization']:g}%.")
    cats = ", ".join(f"{c['category']} {rs(c['total'])}" for c in d["by_category"][:5])
    return " ".join(parts) + (f"\nBy category: {cats}." if cats else "")


def goals_list(goals: list[dict]) -> str:
    if not goals:
        return "You have no active goals. You can say, for example: save Rs. 50,000 for a laptop."
    lines = [f"- {g['name']}: {g['progress']['explanation']}" for g in goals]
    return "Your active goals:\n" + "\n".join(lines)


def recurring_list(data, due_only: bool) -> str:
    items = data if due_only else data["items"]
    if not items:
        return "Nothing is due right now." if due_only else "You have no recurring expenses yet."
    lines = [f"- {i['name']}: {rs(i['amount'])} {i['frequency']}, next due {_day(i['next_due_date'])}" for i in items]
    head = "Due now (say 'record <name>' to confirm a payment):" if due_only else \
        f"Your recurring expenses (about {rs(data['monthly_total'])} a month):"
    return head + "\n" + "\n".join(lines)


def memory_view(data) -> str:
    if isinstance(data, dict):
        return f"I remember: {data['label']} is {data['display_value']}."
    if not data:
        return "I don't have any saved facts about you yet. You can tell me, for example, your monthly income."
    return "Here's what I remember about you:\n" + "\n".join(f"- {m['label']}: {m['display_value']}" for m in data)
