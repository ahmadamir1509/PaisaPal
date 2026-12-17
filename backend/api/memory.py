"""Long-term memory REST endpoints (Memory page)."""

from fastapi import APIRouter, Response, status

from api.deps import DB, CurrentUser
from api.expenses import DeleteRequestResponse, raise_for
from memory import memory_manager
from schemas.common import ToolStatus
from schemas.memory import (
    MemoryContextResponse,
    MemoryCreate,
    MemoryListResponse,
    MemoryOut,
    MemoryUpdate,
    MemoryWriteResponse,
)

router = APIRouter(prefix="/memory", tags=["Memory"])


def _catalog():
    return [
        {"key": s.key, "label": s.label, "memory_type": s.memory_type, "value_type": s.value_type,
         "description": s.description, "example": s.example, "choices": list(s.choices) if s.choices else None,
         "minimum": s.minimum, "maximum": s.maximum}
        for s in memory_manager.CATALOG
    ]


@router.get("", response_model=MemoryListResponse, summary="Everything PaisaPal remembers about you")
def list_memory(user: CurrentUser, conn: DB):
    items = memory_manager.list_memories(conn, user["id"])
    return {"items": items, "catalog": _catalog(), "overview": memory_manager.overview(conn, user["id"]),
            "used": len(items), "limit": memory_manager.MAX_MEMORIES}


@router.get("/context", response_model=MemoryContextResponse, summary="The memory snapshot the assistant will use")
def memory_context(user: CurrentUser, conn: DB):
    ctx = memory_manager.build_context(conn, user["id"])
    return {"context": ctx, "text": memory_manager.context_text(ctx)}


@router.post("", response_model=MemoryWriteResponse, summary="Remember a fact (or correct it if it exists)")
def remember(body: MemoryCreate, user: CurrentUser, conn: DB, response: Response):
    result = memory_manager.remember(conn, user["id"], body.key, body.value, memory_type=body.memory_type)
    raise_for(result)
    created = result.status == ToolStatus.SUCCESS and "previous_value" not in result.data
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"status": result.status, "message": result.message, "memory": result.data}


@router.get("/{memory_id}", response_model=MemoryOut)
def get_one(memory_id: int, user: CurrentUser, conn: DB):
    result = memory_manager.get_memory(conn, user["id"], memory_id)
    raise_for(result)
    return result.data


@router.put("/{memory_id}", response_model=MemoryWriteResponse, summary="Correct a stored memory")
def correct(memory_id: int, body: MemoryUpdate, user: CurrentUser, conn: DB):
    result = memory_manager.correct_memory(conn, user["id"], memory_id, body.value)
    raise_for(result)
    return {"status": result.status, "message": result.message, "memory": result.data}


@router.delete("/{memory_id}", response_model=DeleteRequestResponse, status_code=status.HTTP_202_ACCEPTED)
def request_delete(memory_id: int, user: CurrentUser, conn: DB):
    """Does NOT delete. Returns a pending approval; confirm with POST /api/approvals/{id}/approve."""
    result = memory_manager.delete_memory(conn, user["id"], memory_id)
    raise_for(result)
    return {"status": result.status, "message": result.message, "approval": result.data}
