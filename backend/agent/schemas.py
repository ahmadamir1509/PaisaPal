"""Structured output Gemini must return for every user message (the agent's "plan").

Everything here is a SUGGESTION from the model. The agent's Python nodes check it:
amounts and dates must appear in the user's own words, values are validated with the
same Pydantic schemas the REST API uses, and the tools run with the logged-in user's id.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from database.models import Category


class Intent(StrEnum):
    ADD_EXPENSE = "ADD_EXPENSE"
    UPDATE_EXPENSE = "UPDATE_EXPENSE"
    DELETE_EXPENSE = "DELETE_EXPENSE"
    VIEW_EXPENSES = "VIEW_EXPENSES"
    CHECK_BUDGET = "CHECK_BUDGET"
    SET_BUDGET = "SET_BUDGET"
    UPDATE_BUDGET = "UPDATE_BUDGET"
    MANAGE_GOAL = "MANAGE_GOAL"
    MANAGE_RECURRING_EXPENSE = "MANAGE_RECURRING_EXPENSE"
    GENERATE_WEEKLY_REPORT = "GENERATE_WEEKLY_REPORT"
    VIEW_MEMORY = "VIEW_MEMORY"
    UPDATE_MEMORY = "UPDATE_MEMORY"
    DELETE_MEMORY = "DELETE_MEMORY"
    GENERAL_FINANCIAL_QUERY = "GENERAL_FINANCIAL_QUERY"
    UNSUPPORTED = "UNSUPPORTED"  # not one of the 14: refused politely


BudgetCategory = Literal[
    "Overall", "Food", "Groceries", "Transport", "Shopping", "Bills", "Healthcare", "Education",
    "Entertainment", "Rent", "Utilities", "Savings", "Other",
]


class TargetHints(BaseModel):
    """How the user identified an EXISTING record (for updates and deletions)."""

    refers_to_previous: bool = Field(default=False, description="True for 'that', 'it', 'the last one'")
    amount: float | None = Field(default=None, description="Current amount of the record, if mentioned")
    category: Category | None = None
    date_text: str | None = Field(default=None, max_length=40)
    description_contains: str | None = Field(default=None, max_length=60, description="A word from its description")


class GoalPlan(BaseModel):
    action: Literal["create", "view", "contribute", "update", "delete"]
    name: str | None = Field(default=None, max_length=100)
    goal_type: Literal["savings_target", "monthly_savings", "spending_reduction"] | None = None
    target_amount: float | None = None
    target_percent: float | None = None
    category: Category | None = None
    target_date_text: str | None = Field(default=None, max_length=40)
    amount: float | None = Field(default=None, description="Money to add to the goal (contribute)")


class RecurringPlan(BaseModel):
    action: Literal["create", "view", "due", "record", "skip", "stop"]
    name: str | None = Field(default=None, max_length=100)
    amount: float | None = None
    category: Category | None = None
    frequency: Literal["daily", "weekly", "monthly", "yearly"] | None = None
    start_date_text: str | None = Field(default=None, max_length=40)


class MemoryPlan(BaseModel):
    key: str | None = Field(default=None, max_length=60, description="e.g. monthly_income, salary_day, or a short label")
    value: str | None = Field(default=None, max_length=200)


class AgentDecision(BaseModel):
    intent: Intent
    unsupported_reason: Literal["investment_advice", "other_user_data", "bulk_delete", "prompt_injection",
                                "out_of_scope"] | None = None
    # ADD_EXPENSE
    amount: float | None = None
    category: Category | None = None
    description: str | None = Field(default=None, max_length=200)
    transaction_type: Literal["expense", "income"] | None = None
    date_text: str | None = Field(default=None, max_length=40)
    # UPDATE / DELETE an existing expense
    target: TargetHints | None = None
    new_amount: float | None = None
    new_category: Category | None = None
    new_description: str | None = Field(default=None, max_length=200)
    new_date_text: str | None = Field(default=None, max_length=40)
    # budgets and views
    budget_category: BudgetCategory | None = None
    month_text: str | None = Field(default=None, max_length=40, description="e.g. 'this month', 'last month', 'December'")
    period: Literal["daily", "weekly", "monthly"] | None = None
    search_text: str | None = Field(default=None, max_length=60)
    # other areas
    goal: GoalPlan | None = None
    recurring: RecurringPlan | None = None
    memory: MemoryPlan | None = None
    # answering a numbered list
    choice_number: int | None = Field(default=None, ge=1, le=20)
    question: str | None = Field(default=None, max_length=300, description="The general question, restated")
