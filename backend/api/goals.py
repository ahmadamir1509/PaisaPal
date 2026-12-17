"""Financial goal REST endpoints."""

from fastapi import APIRouter, status

from api.deps import DB, CurrentUser
from api.expenses import DeleteRequestResponse, raise_for
from schemas.goal import GoalContribution, GoalCreate, GoalOut, GoalStatus, GoalUpdate, GoalWriteResponse
from tools import goal_tool

router = APIRouter(prefix="/goals", tags=["Financial goals"])


def _write(result):
    raise_for(result)
    return {"status": result.status, "message": result.message, "goal": result.data}


@router.get("", response_model=list[GoalOut], summary="List goals with calculated progress")
def list_goals(user: CurrentUser, conn: DB, status: GoalStatus | None = None):
    return goal_tool.list_goals(conn, user["id"], status.value if status else None)


@router.post("", response_model=GoalWriteResponse, status_code=status.HTTP_201_CREATED)
def create(body: GoalCreate, user: CurrentUser, conn: DB):
    return _write(goal_tool.create_goal(conn, user["id"], body))


@router.get("/{goal_id}", response_model=GoalOut)
def get_one(goal_id: int, user: CurrentUser, conn: DB):
    result = goal_tool.get_goal(conn, user["id"], goal_id)
    raise_for(result)
    return result.data


@router.put("/{goal_id}", response_model=GoalWriteResponse)
def update(goal_id: int, body: GoalUpdate, user: CurrentUser, conn: DB):
    return _write(goal_tool.update_goal(conn, user["id"], goal_id, body))


@router.post("/{goal_id}/contribute", response_model=GoalWriteResponse, summary="Add money saved (savings-target goals)")
def contribute(goal_id: int, body: GoalContribution, user: CurrentUser, conn: DB):
    return _write(goal_tool.contribute(conn, user["id"], goal_id, body))


@router.delete("/{goal_id}", response_model=DeleteRequestResponse, status_code=status.HTTP_202_ACCEPTED)
def request_delete(goal_id: int, user: CurrentUser, conn: DB):
    """Does NOT delete. Returns a pending approval; confirm with POST /api/approvals/{id}/approve."""
    result = goal_tool.delete_goal(conn, user["id"], goal_id)
    raise_for(result)
    return {"status": result.status, "message": result.message, "approval": result.data}
