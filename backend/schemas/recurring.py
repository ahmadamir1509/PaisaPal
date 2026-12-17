"""Pydantic schemas for recurring expenses (templates, not transactions)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from database.models import Category, Frequency
from schemas.expense import Amount, _normalise_category


class RecurringCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    amount: Amount
    category: Category
    frequency: Frequency
    start_date: date = Field(default_factory=date.today)
    next_due_date: date | None = Field(default=None, description="Defaults to start_date")

    _category = field_validator("category", mode="before")(_normalise_category)

    @model_validator(mode="after")
    def dates(self):
        if self.next_due_date is None:
            self.next_due_date = self.start_date
        if self.next_due_date < self.start_date:
            raise ValueError("next_due_date cannot be before start_date.")
        return self


class RecurringUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    amount: Amount | None = None
    category: Category | None = None
    frequency: Frequency | None = None
    next_due_date: date | None = None
    is_active: Literal[True] | None = Field(default=None, description="Re-activate only; deactivation needs approval")

    _category = field_validator("category", mode="before")(_normalise_category)

    @model_validator(mode="after")
    def something_to_update(self):
        if not self.model_fields_set or any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("Provide at least one field to update (values cannot be empty).")
        return self


class RecordOccurrence(BaseModel):
    """Confirm the current due occurrence as a real expense."""

    model_config = ConfigDict(str_strip_whitespace=True)

    amount: Amount | None = Field(default=None, description="Override for this occurrence (e.g. a variable bill)")
    description: str | None = Field(default=None, max_length=500)


class RecurringOut(BaseModel):
    id: int
    name: str
    amount: float
    category: str
    frequency: str
    start_date: date
    next_due_date: date
    is_active: bool
    due_state: Literal["overdue", "due_today", "upcoming", "inactive"]
    days_until_due: int
    missed_occurrences: int  # how many due dates have passed without being recorded or skipped
    monthly_equivalent: float
    created_at: datetime
    updated_at: datetime


class RecurringWriteResponse(BaseModel):
    status: str
    message: str
    recurring: RecurringOut


class RecordResponse(BaseModel):
    status: str
    message: str
    recurring: RecurringOut
    expense: dict | None = None


class RecurringListResponse(BaseModel):
    items: list[RecurringOut]
    monthly_total: float  # active items converted to a per-month amount

