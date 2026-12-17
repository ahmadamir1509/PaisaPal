"""Recurring expense REST endpoints."""

from fastapi import APIRouter, status

from api.deps import DB, CurrentUser
from api.expenses import DeleteRequestResponse, raise_for
from schemas.recurring import (
    RecordOccurrence,
    RecordResponse,
    RecurringCreate,
    RecurringListResponse,
    RecurringOut,
    RecurringUpdate,
    RecurringWriteResponse,
)
from tools import recurring_tool

router = APIRouter(prefix="/recurring", tags=["Recurring expenses"])


@router.get("", response_model=RecurringListResponse)
def list_items(user: CurrentUser, conn: DB, include_inactive: bool = False):
    return recurring_tool.list_recurring(conn, user["id"], include_inactive)


@router.get("/due", response_model=list[RecurringOut], summary="Active items due today or overdue")
def due(user: CurrentUser, conn: DB):
    return recurring_tool.list_due(conn, user["id"])


@router.post("", response_model=RecurringWriteResponse, status_code=status.HTTP_201_CREATED)
def create(body: RecurringCreate, user: CurrentUser, conn: DB):
    result = recurring_tool.create_recurring(conn, user["id"], body)
    raise_for(result)
    return {"status": result.status, "message": result.message, "recurring": result.data}


@router.get("/{recurring_id}", response_model=RecurringOut)
def get_one(recurring_id: int, user: CurrentUser, conn: DB):
    result = recurring_tool.get_recurring(conn, user["id"], recurring_id)
    raise_for(result)
    return result.data


@router.put("/{recurring_id}", response_model=RecurringWriteResponse)
def update(recurring_id: int, body: RecurringUpdate, user: CurrentUser, conn: DB):
    result = recurring_tool.update_recurring(conn, user["id"], recurring_id, body)
    raise_for(result)
    return {"status": result.status, "message": result.message, "recurring": result.data}


@router.post("/{recurring_id}/record", response_model=RecordResponse, status_code=status.HTTP_201_CREATED,
             summary="Confirm the due occurrence as a real expense")
def record(recurring_id: int, user: CurrentUser, conn: DB, body: RecordOccurrence | None = None):
    result = recurring_tool.record_occurrence(conn, user["id"], recurring_id, body or RecordOccurrence())
    raise_for(result)
    return {"status": result.status, "message": result.message, **result.data}


@router.post("/{recurring_id}/skip", response_model=RecordResponse, summary="Skip the due occurrence (nothing recorded)")
def skip(recurring_id: int, user: CurrentUser, conn: DB):
    result = recurring_tool.skip_occurrence(conn, user["id"], recurring_id)
    raise_for(result)
    return {"status": result.status, "message": result.message, **result.data}


@router.delete("/{recurring_id}", response_model=DeleteRequestResponse, status_code=status.HTTP_202_ACCEPTED,
               summary="Request deactivation (needs approval)")
def request_deactivate(recurring_id: int, user: CurrentUser, conn: DB):
    """Does NOT deactivate yet. Returns a pending approval; confirm with POST /api/approvals/{id}/approve."""
    result = recurring_tool.deactivate_recurring(conn, user["id"], recurring_id)
    raise_for(result)
    return {"status": result.status, "message": result.message, "approval": result.data}
