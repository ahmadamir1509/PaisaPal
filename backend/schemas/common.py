"""Shared response shapes.

ToolResult is the single, structured format every tool returns. The API layer
and (from Phase 8) the LangGraph agent read `status` to decide what happened, so
nobody has to guess from free text whether an operation succeeded.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class ToolStatus(StrEnum):
    SUCCESS = "success"                  # the operation ran and the database confirmed it
    DUPLICATE = "duplicate"              # same request seen before; original record returned
    NOT_FOUND = "not_found"              # record missing OR owned by someone else
    VALIDATION_ERROR = "validation_error"
    APPROVAL_REQUIRED = "approval_required"  # destructive action parked until the user approves
    CONFLICT = "conflict"
    ERROR = "error"


class ToolResult(BaseModel):
    status: ToolStatus
    message: str
    data: Any = None

    @property
    def ok(self) -> bool:
        return self.status in (ToolStatus.SUCCESS, ToolStatus.DUPLICATE)


class ApprovalOut(BaseModel):
    id: str
    action_type: str
    target_id: int
    summary: str
    status: str
    created_at: datetime
    expires_at: datetime
    resolved_at: datetime | None = None
