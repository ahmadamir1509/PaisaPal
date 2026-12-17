"""Shapes for Gemini structured outputs and the /api/ai endpoints.

Gemini is asked to reply in exactly these shapes; the reply is validated with
Pydantic before it is used (services/gemini_service.generate_structured).
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from database.models import Category


class CategorySuggestion(BaseModel):
    """Gemini's answer for automatic expense categorisation."""

    category: Category = Field(description="Exactly one of the allowed categories")
    confidence: Literal["high", "medium", "low"]
    reason: str = Field(max_length=200, description="A few words explaining the choice")


class ExpenseExtraction(BaseModel):
    """What Gemini extracted from a natural-language expense message (used by the agent in Phase 8).

    Missing information MUST stay null: the agent asks the user instead of guessing.
    """

    amount: float | None = Field(default=None, gt=0, description="Amount in PKR, null if the user did not say it")
    category: Category | None = Field(default=None, description="Best category, null if unclear")
    description: str | None = Field(default=None, max_length=200)
    transaction_type: Literal["expense", "income"] = "expense"
    date_text: str | None = Field(default=None, max_length=40,
                                  description="The date words exactly as the user wrote them (e.g. 'yesterday'), null if none")
    missing_fields: list[Literal["amount", "category", "description", "date"]] = Field(default_factory=list)


class CategorizeRequest(BaseModel):
    description: str = Field(min_length=2, max_length=300)

    @field_validator("description")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Describe the expense in a few words.")
        return v


class CategorizeResponse(BaseModel):
    category: Category
    confidence: Literal["high", "medium", "low"]
    reason: str
    source: Literal["gemini", "cache"]
    model: str


class AiStatus(BaseModel):
    configured: bool
    model: str | None
    fallback_model: str | None
    calls: int
    failures: int
    last_ok_at: str | None
    last_error: str | None
    last_error_at: str | None


class AiCheckResponse(BaseModel):
    ok: bool
    model: str
    latency_ms: int
    message: str
