"""Pydantic schemas for monthly budgets and budget calculations."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from database.models import CATEGORIES, DEFAULT_ALERT_THRESHOLDS, OVERALL_BUDGET

BUDGET_CATEGORIES = (OVERALL_BUDGET, *CATEGORIES)
_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")

BudgetAmount = Annotated[
    Decimal,
    Field(ge=0, le=100_000_000, decimal_places=2, description="Monthly limit in rupees. 0 is allowed."),
]


def current_month() -> str:
    return date.today().strftime("%Y-%m")


def validate_month(value: str) -> str:
    match = _MONTH_RE.match(value.strip()) if isinstance(value, str) else None
    if not match or not 2000 <= int(match.group(1)) <= 2100:
        raise ValueError("Month must look like YYYY-MM, e.g. 2026-12.")
    return value.strip()


def normalise_budget_category(value):
    if isinstance(value, str):
        for c in BUDGET_CATEGORIES:
            if c.lower() == value.strip().lower():
                return c
        raise ValueError(f"Category must be one of: {', '.join(BUDGET_CATEGORIES)}.")
    return value


def validate_thresholds(value: list[int] | None) -> list[int] | None:
    if value is None:
        return value
    cleaned = sorted(set(value))
    if not 1 <= len(cleaned) <= 5:
        raise ValueError("Provide between 1 and 5 alert thresholds.")
    if any(t < 1 or t > 200 for t in cleaned):
        raise ValueError("Alert thresholds must be between 1 and 200 percent.")
    return cleaned


class BudgetCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    month: str = Field(default_factory=current_month, examples=["2026-12"])
    category: str = Field(description="'Overall' for the whole month, or one of the 12 expense categories")
    amount: BudgetAmount
    alert_thresholds: list[int] = Field(default_factory=lambda: list(DEFAULT_ALERT_THRESHOLDS))

    _month = field_validator("month")(validate_month)
    _category = field_validator("category", mode="before")(normalise_budget_category)
    _thresholds = field_validator("alert_thresholds")(validate_thresholds)


class BudgetUpdate(BaseModel):
    amount: BudgetAmount | None = None
    alert_thresholds: list[int] | None = None

    _thresholds = field_validator("alert_thresholds")(validate_thresholds)

    @model_validator(mode="after")
    def something_to_update(self):
        if not self.model_fields_set or any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("Provide an amount or alert thresholds to update (values cannot be empty).")
        return self


class BudgetCopyRequest(BaseModel):
    from_month: str
    to_month: str

    _from = field_validator("from_month")(validate_month)
    _to = field_validator("to_month")(validate_month)


class BudgetOut(BaseModel):
    id: int
    month: str
    category: str
    amount: float
    alert_thresholds: list[int]
    created_at: datetime
    updated_at: datetime


class BudgetWriteResponse(BaseModel):
    status: str
    message: str
    budget: BudgetOut


# ---------------------------------------------------------------- calculation output
Level = Literal["ok", "warning", "critical", "exceeded"]


class CategoryStatus(BaseModel):
    budget_id: int | None
    category: str
    amount: float | None            # None = no budget set for this category
    spent: float
    remaining: float | None
    utilization: float | None       # percent; None when the budget is 0 or missing
    level: Level
    triggered_threshold: int | None
    alert_thresholds: list[int]
    transactions: int


class OverallStatus(BaseModel):
    budget_id: int | None
    source: Literal["overall", "sum_of_categories", "none"]
    amount: float | None
    spent: float
    remaining: float | None
    utilization: float | None
    level: Level
    triggered_threshold: int | None
    alert_thresholds: list[int]
    days_left: int | None           # only for the current month
    daily_allowance: float | None   # remaining / days left (current month only)


class BudgetAlert(BaseModel):
    level: Level
    category: str
    threshold: int | None
    message: str


class BudgetSummary(BaseModel):
    month: str
    month_label: str
    total_spent: float
    transactions: int
    overall: OverallStatus
    categories: list[CategoryStatus]
    unbudgeted: list[CategoryStatus]
    alerts: list[BudgetAlert]
    notes: list[str]
