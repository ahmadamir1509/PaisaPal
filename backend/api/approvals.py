"""Approval endpoints: the ONLY way a destructive action is executed."""

from typing import Any

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel

from api.deps import DB, CurrentUser
from api.expenses import raise_for
from schemas.common import ApprovalOut
from services import approval_service

router = APIRouter(prefix="/approvals", tags=["Approvals"])

ApprovalId = Path(pattern=r"^[0-9a-f]{32}$")


class ApprovalResult(BaseModel):
    status: str
    message: str
    data: Any = None


@router.get("", response_model=list[ApprovalOut], summary="Pending approvals of the current user")
def pending(user: CurrentUser, conn: DB):
    return approval_service.list_pending(conn, user["id"])


@router.get("/history", response_model=list[ApprovalOut], summary="Recently decided requests (audit trail)")
def history(user: CurrentUser, conn: DB, limit: int = Query(20, ge=1, le=100)):
    return approval_service.history(conn, user["id"], limit)


@router.get("/{approval_id}", response_model=ApprovalOut, summary="One request and its current status")
def get_one(user: CurrentUser, conn: DB, approval_id: str = ApprovalId):
    found = approval_service.get(conn, user["id"], approval_id)
    if not found:
        raise HTTPException(404, "This approval request was not found.")
    return found


@router.post("/{approval_id}/approve", response_model=ApprovalResult)
def approve(user: CurrentUser, conn: DB, approval_id: str = ApprovalId):
    result = approval_service.approve(conn, user["id"], approval_id)
    raise_for(result)
    return result.model_dump()


@router.post("/{approval_id}/reject", response_model=ApprovalResult)
def reject(user: CurrentUser, conn: DB, approval_id: str = ApprovalId):
    result = approval_service.reject(conn, user["id"], approval_id)
    raise_for(result)
    return result.model_dump()
