"""Budget REST endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import AfterValidator, BaseModel

from api.deps import DB, CurrentUser
from api.expenses import DeleteRequestResponse, raise_for
from schemas.budget import (
    BudgetCopyRequest,
    BudgetCreate,
    BudgetOut,
    BudgetSummary,
    BudgetUpdate,
    BudgetWriteResponse,
    current_month,
    validate_month,
)
from schemas.common import ToolStatus
from tools import budget_tool

router = APIRouter(prefix="/budgets", tags=["Budgets"])

Month = Annotated[str, Query(description="YYYY-MM; defaults to the current month"), AfterValidator(validate_month)]


class BudgetListResponse(BaseModel):
    month: str
    items: list[BudgetOut]


class CopyResponse(BaseModel):
    status: str
    message: str
    copied: list[str]
    skipped: list[str]


@router.get("", response_model=BudgetListResponse)
def list_budgets(user: CurrentUser, conn: DB, month: Month = None):
    month = month or current_month()
    return {"month": month, "items": budget_tool.list_budgets(conn, user["id"], month)}


@router.get("/summary", response_model=BudgetSummary, summary="Spending vs budgets, remaining, utilization and alerts")
def summary(user: CurrentUser, conn: DB, month: Month = None):
    result = budget_tool.calculate_budget(conn, user["id"], month or current_month())
    raise_for(result)
    return result.data


@router.post("", response_model=BudgetWriteResponse, status_code=status.HTTP_201_CREATED)
def create(body: BudgetCreate, user: CurrentUser, conn: DB):
    """Creates a budget. If one already exists for that month and category, returns 409 (edit it instead)."""
    result = budget_tool.set_budget(conn, user["id"], body, upsert=False)
    raise_for(result)
    return {"status": result.status, "message": result.message, "budget": result.data}


@router.post("/copy", response_model=CopyResponse, summary="Copy budgets from one month to another")
def copy(body: BudgetCopyRequest, user: CurrentUser, conn: DB):
    result = budget_tool.copy_budgets(conn, user["id"], body.from_month, body.to_month)
    raise_for(result)
    return {"status": result.status, "message": result.message, **result.data}


@router.get("/{budget_id}", response_model=BudgetOut)
def get_one(budget_id: int, user: CurrentUser, conn: DB):
    result = budget_tool.get_budget(conn, user["id"], budget_id)
    raise_for(result)
    return result.data


@router.put("/{budget_id}", response_model=BudgetWriteResponse)
def update(budget_id: int, body: BudgetUpdate, user: CurrentUser, conn: DB):
    result = budget_tool.update_budget(conn, user["id"], budget_id, body)
    raise_for(result)
    return {"status": result.status, "message": result.message, "budget": result.data}


@router.delete("/{budget_id}", response_model=DeleteRequestResponse, status_code=status.HTTP_202_ACCEPTED)
def request_delete(budget_id: int, user: CurrentUser, conn: DB):
    """Does NOT delete. Returns a pending approval; confirm with POST /api/approvals/{id}/approve."""
    result = budget_tool.delete_budget(conn, user["id"], budget_id)
    raise_for(result)
    if result.status != ToolStatus.APPROVAL_REQUIRED:
        raise HTTPException(500, "Unexpected result.")
    return {"status": result.status, "message": result.message, "approval": result.data}
