"""Long-term memory request/response shapes.

The value always arrives as text (or a number) and is checked and normalised by
memory/memory_manager.py, because the rules depend on which fact it is
(an income is an amount, a salary day is 1-31, a note is short text).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from database.models import MemoryType

MemoryTypeLiteral = Literal["profile", "preference", "budget_preference"]


def _to_text(v):
    if isinstance(v, bool):  # bool is a subclass of int; keep it explicit
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v) if isinstance(v, float) else str(v)
    return v


class MemoryCreate(BaseModel):
    """Remember one fact. Saving a key that already exists is a correction (update), never a duplicate."""

    key: str = Field(min_length=1, max_length=60, description="A known key such as monthly_income, or a short label")
    value: str = Field(min_length=1, max_length=200)
    memory_type: MemoryTypeLiteral | None = Field(default=None, description="Only used for custom keys")

    @field_validator("value", mode="before")
    @classmethod
    def coerce_value(cls, v):
        return _to_text(v)

    @field_validator("key", "value")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Cannot be empty.")
        return v


class MemoryUpdate(BaseModel):
    """Correct the value of a stored memory. The key cannot change: delete and re-add instead."""

    value: str = Field(min_length=1, max_length=200)

    @field_validator("value", mode="before")
    @classmethod
    def coerce_value(cls, v):
        return _to_text(v)

    @field_validator("value")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Cannot be empty.")
        return v


class MemoryOut(BaseModel):
    id: int
    key: str
    label: str
    memory_type: MemoryType
    value: str
    display_value: str
    value_type: str
    source: Literal["user", "agent"]
    is_custom: bool
    created_at: datetime
    updated_at: datetime


class MemoryWriteResponse(BaseModel):
    status: str
    message: str
    memory: MemoryOut


class MemorySpecOut(BaseModel):
    key: str
    label: str
    memory_type: MemoryType
    value_type: str
    description: str
    example: str
    choices: list[str] | None = None
    minimum: float | None = None
    maximum: float | None = None


class MemoryOverview(BaseModel):
    """Other long-term memory that lives in its own table (managed on its own page)."""

    budgets_this_month: int
    active_goals: int
    active_recurring: int
    expenses_recorded: int


class MemoryListResponse(BaseModel):
    items: list[MemoryOut]
    catalog: list[MemorySpecOut]
    overview: MemoryOverview
    used: int
    limit: int


class MemoryContextResponse(BaseModel):
    context: dict
    text: str


class ManageMemoryInput(BaseModel):
    """Input schema for Tool 5 manage_memory() (used by the agent from Phase 8)."""

    action: Literal["view", "save", "update", "delete"]
    key: str | None = Field(default=None, max_length=60)
    value: str | None = Field(default=None, max_length=200)
    memory_id: int | None = Field(default=None, gt=0)
    memory_type: MemoryTypeLiteral | None = None

    @field_validator("value", mode="before")
    @classmethod
    def coerce_value(cls, v):
        return None if v is None else _to_text(v)

    @model_validator(mode="after")
    def _needs(self):
        if self.action == "save" and (not self.key or not self.value):
            raise ValueError("save needs key and value.")
        if self.action == "update" and (self.value is None or (self.memory_id is None and not self.key)):
            raise ValueError("update needs value and memory_id or key.")
        if self.action == "delete" and self.memory_id is None and not self.key:
            raise ValueError("delete needs memory_id or key.")
        return self
