from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from app.services.tools import validate_agent_config


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    role: str = Field(min_length=1, max_length=100)
    model: str | None = None
    system_prompt: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "role")
    @classmethod
    def values_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value

    @field_validator("config")
    @classmethod
    def config_must_be_valid(cls, value: dict[str, Any]) -> dict[str, Any]:
        return validate_agent_config(value)


class AgentUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    role: str = Field(min_length=1, max_length=100)
    model: str | None = None
    system_prompt: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "role")
    @classmethod
    def values_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value
    @field_validator("config")
    @classmethod
    def config_must_be_valid(cls, value: dict[str, Any]) -> dict[str, Any]:
        return validate_agent_config(value)

class AgentResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    role: str
    model: str | None
    system_prompt: str | None
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime
