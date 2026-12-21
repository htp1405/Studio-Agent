from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = None


class ApprovalResponse(BaseModel):
    id: UUID
    workflow_run_id: UUID
    stage: str
    status: Literal["pending", "approved", "rejected"]
    payload: dict[str, Any] | None
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None