"""Shared constants and small helpers that mirror the database design.

The CHECK constraints in schema.sql and these Python constants must stay in sync.
tests/test_database.py verifies that they do.
"""

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import StrEnum


class Category(StrEnum):
    FOOD = "Food"
    GROCERIES = "Groceries"
    TRANSPORT = "Transport"
    SHOPPING = "Shopping"
    BILLS = "Bills"
    HEALTHCARE = "Healthcare"
    EDUCATION = "Education"
    ENTERTAINMENT = "Entertainment"
    RENT = "Rent"
    UTILITIES = "Utilities"
    SAVINGS = "Savings"
    OTHER = "Other"


CATEGORIES: tuple[str, ...] = tuple(c.value for c in Category)
OVERALL_BUDGET = "Overall"  # budgets.category value for the whole-month budget


class TransactionType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


class Frequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class GoalType(StrEnum):
    SAVINGS_TARGET = "savings_target"
    MONTHLY_SAVINGS = "monthly_savings"
    SPENDING_REDUCTION = "spending_reduction"


class MemoryType(StrEnum):
    PROFILE = "profile"
    PREFERENCE = "preference"
    BUDGET_PREFERENCE = "budget_preference"


# Well-known memory keys
MEMORY_KEY_MONTHLY_INCOME = "monthly_income"

DEFAULT_ALERT_THRESHOLDS = (75, 90, 100)
MAX_AMOUNT_RUPEES = Decimal("100000000")  # Rs. 10 crore: sanity limit for a personal budget app


# ---------------------------------------------------------------------------
# Money: rupees (what users see) <-> paisa (what the database stores)
# ---------------------------------------------------------------------------
def rupees_to_paisa(amount: Decimal | int | float | str) -> int:
    """Convert a rupee amount to integer paisa. Rs. 850.50 -> 85050.

    Rejects zero, negative, non-numeric and absurdly large values.
    """
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a number.") from exc
    if not value.is_finite():
        raise ValueError("Amount must be a finite number.")
    if value <= 0:
        raise ValueError("Amount must be greater than zero.")
    if value > MAX_AMOUNT_RUPEES:
        raise ValueError("Amount is unrealistically large.")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paisa_to_rupees(paisa: int) -> Decimal:
    """Convert stored paisa back to rupees with exactly two decimals."""
    return (Decimal(paisa) / 100).quantize(Decimal("0.01"))


def format_pkr(paisa: int) -> str:
    """Human-readable amount: 85050 -> 'Rs. 850.50', 100000 -> 'Rs. 1,000'."""
    rupees = paisa_to_rupees(paisa)
    if rupees == rupees.to_integral_value():
        return f"Rs. {int(rupees):,}"
    return f"Rs. {rupees:,.2f}"


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------
def utc_now_iso() -> str:
    """UTC timestamp in the same format SQLite produces: 2026-12-17T10:00:00.123Z."""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def to_iso(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"
