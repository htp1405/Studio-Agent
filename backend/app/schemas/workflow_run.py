from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel


class WorkflowRunResponse(BaseModel):
    id: UUID
    workflow_id: UUID
    status: Literal[
        "pending",
        "running",
        "waiting_for_approval",
        "completed",
        "failed",
        "cancelled",
    ]
    input_data: dict[str, Any]
    output_data: dict[str, Any] | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime