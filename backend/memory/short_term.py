"""Short-term memory storage: a LangGraph checkpointer keyed by user + conversation.

Choice: LangGraph's InMemorySaver.
  * Short-term memory only has to last for the active conversation, so it is kept in
    server memory and is gone after a restart or when the user clears / logs out.
  * Nothing from the chat is written to SQLite. Facts worth keeping are saved
    deliberately through memory_manager (long-term memory) instead. This follows
    "avoid unnecessary conversational storage" and "do not replace persistent memory
    with conversation history".

Isolation: the thread id is always built here from the authenticated user id; a
conversation id sent by the browser is only a label inside that user's space.
"""

import re

from langgraph.checkpoint.memory import InMemorySaver

_CONVERSATION_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_checkpointer = InMemorySaver()


def get_checkpointer() -> InMemorySaver:
    return _checkpointer


def thread_id_for(user_id: int, conversation_id: str) -> str:
    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("A logged-in user is required.")
    if not isinstance(conversation_id, str) or not _CONVERSATION_ID.match(conversation_id):
        raise ValueError("conversation_id must be 8-64 letters, digits, '-' or '_'.")
    return f"user-{user_id}:{conversation_id}"


def thread_config(user_id: int, conversation_id: str) -> dict:
    """The `config` to pass to graph.invoke() so state is saved under this user's thread."""
    return {"configurable": {"thread_id": thread_id_for(user_id, conversation_id)}}


def clear_conversation(user_id: int, conversation_id: str) -> None:
    _checkpointer.delete_thread(thread_id_for(user_id, conversation_id))


def clear_user(user_id: int) -> int:
    """Forget every conversation of one user (used on logout). Returns how many were removed."""
    prefix = f"user-{user_id}:"
    threads = {c.config["configurable"]["thread_id"] for c in _checkpointer.list(None)}
    mine = [t for t in threads if t.startswith(prefix)]
    for thread in mine:
        _checkpointer.delete_thread(thread)
    return len(mine)


def clear_all() -> None:
    """Forget every conversation (used by the tests to start each one clean)."""
    for thread in {c.config["configurable"]["thread_id"] for c in _checkpointer.list(None)}:
        _checkpointer.delete_thread(thread)
