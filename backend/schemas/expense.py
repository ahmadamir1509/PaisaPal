"""Pydantic schemas for expenses.

These validate every expense BEFORE it reaches the database, whether it comes
from the Expenses form or (from Phase 8) from Gemini's extraction.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from database.models import CATEGORIES, Category, TransactionType

Amount = Annotated[
    Decimal,
    Field(gt=0, le=100_000_000, decimal_places=2, description="Amount in rupees (PKR), e.g. 850 or 850.50"),
]


def _normalise_category(value):
    """Accept 'groceries' or 'GROCERIES' and return the canonical 'Groceries'."""
    if isinstance(value, str):
        for c in CATEGORIES:
            if c.lower() == value.strip().lower():
                return c
    return value


def _not_in_future(value: date | None) -> date | None:
    if value is not None and value > date.today():
        raise ValueError("Transaction date cannot be in the future.")
    return value


class ExpenseCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    amount: Amount
    category: Category
    description: str = Field(default="", max_length=500)
    transaction_date: date = Field(default_factory=date.today)
    transaction_type: TransactionType = TransactionType.EXPENSE

    _category = field_validator("category", mode="before")(_normalise_category)
    _date = field_validator("transaction_date")(_not_in_future)


class ExpenseUpdate(BaseModel):
    """Only the fields that are sent are changed."""

    model_config = ConfigDict(str_strip_whitespace=True)

    amount: Amount | None = None
    category: Category | None = None
    description: str | None = Field(default=None, max_length=500)
    transaction_date: date | None = None
    transaction_type: TransactionType | None = None

    _category = field_validator("category", mode="before")(_normalise_category)
    _date = field_validator("transaction_date")(_not_in_future)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        for name in self.model_fields_set:
            if name != "description" and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty.")
        return self


class ExpenseOut(BaseModel):
    id: int
    amount: float  # rupees, computed from stored paisa
    category: str
    description: str
    transaction_date: date
    transaction_type: str
    source: str
    recurring_id: int | None
    created_at: datetime
    updated_at: datetime


class SortOrder(StrEnum):
    NEWEST = "newest"
    OLDEST = "oldest"
    AMOUNT_DESC = "amount_desc"
    AMOUNT_ASC = "amount_asc"


class ExpenseFilters(BaseModel):
    category: Category | None = None
    transaction_type: TransactionType | None = None
    date_from: date | None = None
    date_to: date | None = None
    search: str | None = Field(default=None, max_length=100)
    sort: SortOrder = SortOrder.NEWEST
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)

    _category = field_validator("category", mode="before")(_normalise_category)

    @model_validator(mode="after")
    def date_range_valid(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be on or before date_to.")
        return self


class ExpenseListResponse(BaseModel):
    items: list[ExpenseOut]
    total_count: int        # rows matching the filters (not just this page)
    total_expenses: float   # sum of 'expense' rows matching the filters
    total_income: float     # sum of 'income' rows matching the filters
    limit: int
    offset: int


class Period(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class PeriodTotal(BaseModel):
    period_start: date
    label: str
    total: float
    count: int


class TotalsResponse(BaseModel):
    period: Period
    date_from: date
    date_to: date
    grand_total: float
    buckets: list[PeriodTotal]


class ExpenseWriteResponse(BaseModel):
    status: str
    message: str
    expense: ExpenseOut
