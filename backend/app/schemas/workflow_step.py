from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class WorkflowStepCreate(BaseModel):
    agent_id: UUID
    step_order: int = Field(gt=0)
    instruction: str = Field(min_length=1)
    requires_approval: bool = False

    @field_validator("instruction")
    @classmethod
    def instruction_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("instruction must not be blank")
        return value


class WorkflowStepUpdate(BaseModel):
    agent_id: UUID | None = None
    step_order: int | None = Field(default=None, gt=0)
    instruction: str | None = Field(default=None, min_length=1)
    requires_approval: bool | None = None

    @field_validator("instruction")
    @classmethod
    def instruction_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("instruction must not be blank")
        return value


class WorkflowStepResponse(WorkflowStepCreate):
    id: UUID
    workflow_id: UUID
    created_at: datetime