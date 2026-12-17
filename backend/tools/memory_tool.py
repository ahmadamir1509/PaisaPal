"""Tool 5: manage_memory() - store, retrieve, update and delete long-term memory.

A thin, validated entry point over memory/memory_manager.py so that the API and
(from Phase 8) the LangGraph agent go through exactly the same rules:
duplicate prevention, corrections as updates, safety filters, per-user isolation
and approval before deletion.
"""

from memory import memory_manager
from schemas.common import ToolResult, ToolStatus
from schemas.memory import ManageMemoryInput

DESCRIPTION = (
    "Store, retrieve, correct or delete facts the user has chosen to share about their finances "
    "(monthly income, salary day, savings goal %, report preference, categories to watch, short notes). "
    "Saving an existing fact updates it. Deleting needs the user's approval. Never store passwords, "
    "PINs, card, CNIC or account numbers, or chat transcripts."
)


def manage_memory(conn, user_id: int, request: ManageMemoryInput, *, source: str = "agent") -> ToolResult:
    if request.action == "view":
        if request.key:
            found = memory_manager.recall(conn, user_id, request.key)
            if found is None:
                return ToolResult(status=ToolStatus.NOT_FOUND, message=f'Nothing saved for "{request.key}".')
            return ToolResult(status=ToolStatus.SUCCESS, message=f"{found['label']}: {found['display_value']}.", data=found)
        items = memory_manager.list_memories(conn, user_id, request.memory_type)
        return ToolResult(status=ToolStatus.SUCCESS, message=f"{len(items)} saved memories.", data=items)

    if request.action == "save":
        return memory_manager.remember(conn, user_id, request.key, request.value,
                                       memory_type=request.memory_type, source=source)

    memory_id = request.memory_id
    if memory_id is None:  # identify by key
        found = memory_manager.recall(conn, user_id, request.key)
        if found is None:
            return ToolResult(status=ToolStatus.NOT_FOUND, message=f'Nothing saved for "{request.key}".')
        memory_id = found["id"]

    if request.action == "update":
        return memory_manager.correct_memory(conn, user_id, memory_id, request.value, source=source)
    return memory_manager.delete_memory(conn, user_id, memory_id)
