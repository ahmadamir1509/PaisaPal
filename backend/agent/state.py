"""Short-term memory: the LangGraph state of ONE conversation.

The checkpointer (memory/short_term.py) saves this state after every step, keyed by
a thread id that is built on the server from the logged-in user + conversation id.
So the assistant remembers the current conversation ("delete *that* one", "the second
one", "450" as the answer to "How much?") without the browser re-sending history,
and one user can never load another user's conversation.

Fields follow the master prompt (section 8A): conversation context, recent user
messages, current task, current intent, pending clarification, selected expense or
budget, tool execution results and pending approval.

Only plain JSON-like values are stored (no database connections, no secrets).
"""

from typing import Annotated, Any, Literal, TypedDict

MAX_MESSAGES = 20       # recent messages kept per conversation (older ones are dropped)
MAX_TOOL_RESULTS = 5    # recent tool results kept per conversation
MAX_ATTEMPTS = 3        # bounded tool / recovery attempts per task

Outcome = Literal["completed", "needs_clarification", "awaiting_approval", "failed", "unsupported"]


class ChatMessage(TypedDict, total=False):
    role: Literal["user", "assistant"]
    content: str
    status: str


class SelectedRecord(TypedDict):
    kind: Literal["expense", "budget", "goal", "recurring", "memory"]
    id: int
    label: str


class ToolCallRecord(TypedDict):
    tool: str
    status: str          # ToolStatus value returned by the tool (the real outcome)
    message: str


def keep_recent_messages(existing: list | None, new: list | None) -> list:
    """Reducer: append new messages, keep only the last MAX_MESSAGES."""
    return ((existing or []) + (new or []))[-MAX_MESSAGES:]


def keep_recent_tool_results(existing: list | None, new: list | None) -> list:
    """Reducer: append tool results, keep only the last MAX_TOOL_RESULTS (no raw data rows)."""
    return ((existing or []) + (new or []))[-MAX_TOOL_RESULTS:]


class AgentState(TypedDict, total=False):
    # conversation (persists across turns)
    messages: Annotated[list[ChatMessage], keep_recent_messages]
    title: str | None
    turns: int
    selected_record: SelectedRecord | None     # e.g. the expense the user means by "that one"
    tool_results: Annotated[list[ToolCallRecord], keep_recent_tool_results]
    open_approval: dict | None                 # approval shown to the user and not yet answered

    # current task (persists until the task finishes, e.g. across a clarification)
    current_task: str | None                   # intent of the unfinished task
    decision: dict | None                      # Gemini's plan, merged across clarification turns
    task_texts: list[str]                      # the user's messages that belong to this task (for grounding)
    pending_clarification: dict | None         # {"question", "missing"}
    candidates: list[SelectedRecord] | None    # records offered when a request matched several
    attempts: int                              # bounded retries (max 3) for the current task

    # this turn
    user_message: str
    message_id: str
    memory_context: str
    intent: str | None
    plan: dict | None                          # {"tool", "args", "summary"}
    last_result: dict | None                   # {"status", "message", "data"} from the tool
    turn_tools: list[ToolCallRecord]           # tool calls made during this turn (shown in the chat UI)
    route: str | None                          # internal routing hint
    verified: bool
    status: Outcome | None
    reply: str | None
    data: Any
    model: str | None
