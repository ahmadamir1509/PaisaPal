"""Expense REST endpoints. Thin layer: validate -> call tool -> map ToolResult to HTTP."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Response, status
from pydantic import BaseModel

from api.deps import DB, CurrentUser
from schemas.common import ApprovalOut, ToolResult, ToolStatus
from schemas.expense import (
    ExpenseCreate,
    ExpenseFilters,
    ExpenseListResponse,
    ExpenseOut,
    ExpenseUpdate,
    ExpenseWriteResponse,
    Period,
    TotalsResponse,
)
from tools import expense_tool, history_tool

router = APIRouter(prefix="/expenses", tags=["Expenses"])

_HTTP_FOR = {
    ToolStatus.NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ToolStatus.VALIDATION_ERROR: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ToolStatus.CONFLICT: status.HTTP_409_CONFLICT,
    ToolStatus.ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def raise_for(result: ToolResult) -> None:
    if result.status in _HTTP_FOR:
        raise HTTPException(_HTTP_FOR[result.status], result.message)


class DeleteRequestResponse(BaseModel):
    status: str
    message: str
    approval: ApprovalOut


@router.get("", response_model=ExpenseListResponse, summary="List / search / filter expenses")
def list_expenses(user: CurrentUser, conn: DB, filters: Annotated[ExpenseFilters, Query()]):
    result = history_tool.get_expense_history(conn, user["id"], filters)
    raise_for(result)
    return result.data


@router.get("/totals", response_model=TotalsResponse, summary="Daily, weekly or monthly spending totals")
def totals(
    user: CurrentUser,
    conn: DB,
    period: Period = Period.DAILY,
    date_from: date | None = None,
    date_to: date | None = None,
):
    result = history_tool.get_spending_totals(conn, user["id"], period, date_from, date_to)
    raise_for(result)
    return result.data


@router.get("/{expense_id}", response_model=ExpenseOut)
def get_one(expense_id: int, user: CurrentUser, conn: DB):
    result = expense_tool.get_expense(conn, user["id"], expense_id)
    raise_for(result)
    return result.data


@router.post("", response_model=ExpenseWriteResponse, status_code=status.HTTP_201_CREATED)
def create(
    body: ExpenseCreate,
    user: CurrentUser,
    conn: DB,
    response: Response,
    idempotency_key: Annotated[str | None, Header(min_length=8, max_length=100)] = None,
):
    """Send the same `Idempotency-Key` header again (e.g. on a retry) and no duplicate is created."""
    result = expense_tool.add_expense(conn, user["id"], body, source="manual", idempotency_key=idempotency_key)
    raise_for(result)
    if result.status == ToolStatus.DUPLICATE:
        response.status_code = status.HTTP_200_OK
    return {"status": result.status, "message": result.message, "expense": result.data}


@router.put("/{expense_id}", response_model=ExpenseWriteResponse)
def update(expense_id: int, body: ExpenseUpdate, user: CurrentUser, conn: DB):
    result = expense_tool.update_expense(conn, user["id"], expense_id, body)
    raise_for(result)
    return {"status": result.status, "message": result.message, "expense": result.data}


@router.delete(
    "/{expense_id}",
    response_model=DeleteRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request deletion (needs approval)",
)
def request_delete(expense_id: int, user: CurrentUser, conn: DB):
    """Does NOT delete. Returns a pending approval; confirm with POST /api/approvals/{id}/approve."""
    result = expense_tool.delete_expense(conn, user["id"], expense_id)
    raise_for(result)
    return {"status": result.status, "message": result.message, "approval": result.data}
