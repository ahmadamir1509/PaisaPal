"""Administrator endpoints. Every route needs an active session of an account with role 'admin' (else 403)."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.deps import DB, AdminUser
from schemas.common import ApprovalOut
from services import admin_service, approval_service

router = APIRouter(prefix="/admin", tags=["Administration"])


class StatusChange(BaseModel):
    is_active: bool


def _manageable(conn, user_id: int):
    """The target account. Admin accounts are off limits here, so an admin cannot lock themselves out."""
    target = admin_service.find(conn, user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    if target["role"] == "admin":
        raise HTTPException(409, "Admin accounts are managed with scripts/create_admin.py, not here.")
    return target


@router.get("/overview")
def overview(admin: AdminUser, conn: DB) -> dict:
    return admin_service.overview(conn)


@router.get("/users")
def users(admin: AdminUser, conn: DB, search: str = Query("", max_length=100),
          limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)) -> dict:
    return admin_service.list_users(conn, search, limit, offset)


@router.get("/users/{user_id}", summary="One user's records, read-only (the visit is logged)")
def user_records(user_id: int, admin: AdminUser, conn: DB) -> dict:
    found = admin_service.user_records(conn, admin["id"], user_id)
    if found is None:
        raise HTTPException(404, "User not found.")
    return found


@router.put("/users/{user_id}/status", summary="Disable (logs the user out at once) or enable an account")
def set_status(user_id: int, body: StatusChange, admin: AdminUser, conn: DB) -> dict:
    target = _manageable(conn, user_id)
    admin_service.set_active(conn, admin["id"], target, body.is_active)
    return {"id": user_id, "is_active": body.is_active}


@router.delete("/users/{user_id}", response_model=ApprovalOut, status_code=202, summary="Ask to delete a user (needs Confirm)")
def delete_user(user_id: int, admin: AdminUser, conn: DB) -> dict:
    target = _manageable(conn, user_id)
    return approval_service.request_approval(
        conn, admin["id"], action_type="delete_user", target_id=user_id, payload={},
        summary=f"Delete the account of {target['full_name']} ({target['email']}) and all of its records",
    )


@router.get("/activity")
def activity(admin: AdminUser, conn: DB, limit: int = Query(30, ge=1, le=200)) -> list[dict]:
    return admin_service.activity(conn, limit)
