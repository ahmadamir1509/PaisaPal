"""AI Assistant endpoints: chat with the LangGraph agent and see this session's conversations.

Conversations are short-term memory: kept in server memory only (LangGraph checkpointer),
per user, cleared on logout or restart. They are never written to the database.
"""

import re
import threading
import time
import uuid
from collections import deque
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator

from agent.graph import get_graph, run_turn, sync_approval
from api.deps import DB, CurrentUser
from memory import short_term
from services.gemini_service import get_gemini_service

router = APIRouter(prefix="/agent", tags=["AI Assistant (agent)"])

MAX_MESSAGES_PER_MINUTE = 12
_ID = r"^[A-Za-z0-9_-]{8,64}$"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = Field(default=None, pattern=_ID)
    message_id: str | None = Field(default=None, pattern=_ID, description="Retrying with the same id never records twice")

    @field_validator("message")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Type a message.")
        return v


class ToolCall(BaseModel):
    tool: str
    status: str
    message: str


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    status: Literal["completed", "needs_clarification", "awaiting_approval", "failed", "unsupported"]
    intent: str | None
    tool_calls: list[ToolCall]
    data: Any = None
    model: str | None = None


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    turns: int
    updated_at: str | None


class ConversationDetail(ConversationSummary):
    messages: list[dict]
    open_approval: dict | None = None


_recent: dict[int, deque] = {}
_lock = threading.Lock()


def _throttle(user_id: int) -> None:
    now = time.monotonic()
    with _lock:
        q = _recent.setdefault(user_id, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= MAX_MESSAGES_PER_MINUTE:
            raise HTTPException(429, "You're sending messages very quickly. Please wait a moment and try again.")
        q.append(now)


def reset_throttle() -> None:
    with _lock:
        _recent.clear()


@router.post("/chat", response_model=ChatResponse, summary="Send one message to the PaisaPal agent")
def chat(body: ChatRequest, user: CurrentUser, conn: DB):
    _throttle(user["id"])
    conversation_id = body.conversation_id or uuid.uuid4().hex
    message_id = body.message_id or uuid.uuid4().hex
    return run_turn(conn, user["id"], conversation_id, body.message, message_id, get_gemini_service())


def _summary(user_id: int, conversation_id: str, with_messages: bool = False) -> dict | None:
    snap = get_graph().get_state(short_term.thread_config(user_id, conversation_id))
    if not snap or not snap.values:
        return None
    v = snap.values
    out = {"conversation_id": conversation_id, "title": v.get("title") or "Conversation", "turns": v.get("turns") or 0,
           "updated_at": snap.created_at}
    if with_messages:
        out["messages"] = [{"role": m["role"], "content": m["content"], "status": m.get("status")} for m in v.get("messages", [])]
        out["open_approval"] = v.get("open_approval")
    return out


@router.get("/conversations", response_model=list[ConversationSummary], summary="This session's conversations")
def conversations(user: CurrentUser):
    prefix = f"user-{user['id']}:"
    ids = {c.config["configurable"]["thread_id"] for c in short_term.get_checkpointer().list(None)}
    items = [_summary(user["id"], t.removeprefix(prefix)) for t in ids if t.startswith(prefix)]
    return sorted([i for i in items if i], key=lambda i: i["updated_at"] or "", reverse=True)


def _check_id(conversation_id: str) -> None:
    if not re.match(_ID, conversation_id):
        raise HTTPException(404, "Conversation not found.")


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation(conversation_id: str, user: CurrentUser, conn: DB):
    _check_id(conversation_id)
    if not _summary(user["id"], conversation_id):  # only ever looks inside this user's space
        raise HTTPException(404, "Conversation not found.")
    sync_approval(conn, user["id"], conversation_id)  # adds the real outcome of a decided approval
    return _summary(user["id"], conversation_id, with_messages=True)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def forget_conversation(conversation_id: str, user: CurrentUser) -> Response:
    _check_id(conversation_id)
    short_term.clear_conversation(user["id"], conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
