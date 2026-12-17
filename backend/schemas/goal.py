"""Pydantic schemas for financial goals."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from database.models import Category, GoalType
from schemas.expense import _normalise_category

Money = Annotated[Decimal, Field(gt=0, le=100_000_000, decimal_places=2)]
Percent = Annotated[Decimal, Field(gt=0, le=100, decimal_places=1)]


class GoalStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


def _check_shape(goal_type, target_amount, target_percent, category):
    """Each goal type needs different fields (mirrors the CHECK in schema.sql)."""
    if goal_type == GoalType.SPENDING_REDUCTION:
        if target_percent is None or category is None:
            raise ValueError("A spending-reduction goal needs target_percent and category.")
        if target_amount is not None:
            raise ValueError("A spending-reduction goal uses target_percent, not target_amount.")
    else:
        if target_amount is None:
            raise ValueError("This goal needs a target_amount.")
        if target_percent is not None or category is not None:
            raise ValueError("target_percent and category are only for spending-reduction goals.")


class GoalCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    goal_type: GoalType
    target_amount: Money | None = None
    target_percent: Percent | None = None
    category: Category | None = None
    current_amount: Annotated[Decimal, Field(ge=0, le=100_000_000, decimal_places=2)] = Decimal(0)
    target_date: date | None = None

    _category = field_validator("category", mode="before")(_normalise_category)

    @field_validator("target_date")
    @classmethod
    def not_in_past(cls, v):
        if v is not None and v < date.today():
            raise ValueError("Target date cannot be in the past.")
        return v

    @model_validator(mode="after")
    def shape(self):
        _check_shape(self.goal_type, self.target_amount, self.target_percent, self.category)
        if self.goal_type != GoalType.SAVINGS_TARGET and self.current_amount:
            raise ValueError("Only savings-target goals track a saved amount; progress for this type is calculated.")
        return self


class GoalUpdate(BaseModel):
    """Only the fields sent are changed. goal_type cannot change (create a new goal instead)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    target_amount: Money | None = None
    target_percent: Percent | None = None
    category: Category | None = None
    current_amount: Annotated[Decimal, Field(ge=0, le=100_000_000, decimal_places=2)] | None = None
    target_date: date | None = None
    status: GoalStatus | None = None

    _category = field_validator("category", mode="before")(_normalise_category)

    @model_validator(mode="after")
    def something_to_update(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        for f in self.model_fields_set - {"target_date"}:  # target_date may be cleared with null
            if getattr(self, f) is None:
                raise ValueError(f"{f} cannot be empty.")
        return self


class GoalContribution(BaseModel):
    amount: Money


class GoalProgress(BaseModel):
    state: Literal["in_progress", "on_track", "behind", "achieved", "overdue", "no_baseline"]
    percent: float | None            # 0-100+ (None when it cannot be computed)
    current: float | None            # saved so far / spent this month
    target: float | None             # target amount / allowed spending this month
    remaining: float | None
    months_left: int | None
    monthly_needed: float | None     # savings_target with a target date
    baseline: float | None           # spending_reduction: last month's spending
    period_label: str | None
    explanation: str


class GoalOut(BaseModel):
    id: int
    name: str
    goal_type: str
    target_amount: float | None
    target_percent: float | None
    category: str | None
    current_amount: float
    target_date: date | None
    status: str
    created_at: datetime
    updated_at: datetime
    progress: GoalProgress


class GoalWriteResponse(BaseModel):
    status: str
    message: str
    goal: GoalOut
