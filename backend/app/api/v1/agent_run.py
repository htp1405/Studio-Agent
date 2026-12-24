from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from google.genai import errors
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from app.services.agent_runner import ToolLoopError, run_agent as run_agent_with_tools
from app.services.llm import DEFAULT_MODEL

router = APIRouter(prefix="/agents", tags=["Agent Run"])


class AgentRunRequest(BaseModel):
    input: str = Field(min_length=1, max_length=10_000)


@router.post("/{agent_id}/run")
def run_agent(agent_id: UUID, data: AgentRunRequest, request: Request):
    # Lấy agent rồi trả connection ngay, không giữ trong lúc chờ AI
    with request.app.state.pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM agents WHERE id = %s", (agent_id,))
            agent = cur.fetchone()

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    model = agent["model"] or DEFAULT_MODEL
    tool_names = (agent["config"] or {}).get("tools", [])

    try:
        result = run_agent_with_tools(
            data.input,
            agent["system_prompt"],
            model,
            tool_names=tool_names,
            project_id=agent["project_id"],
        )
    except errors.APIError as e:
        raise HTTPException(status_code=502, detail=f"Gemini: {e.message}")
    except ToolLoopError as e:
        raise HTTPException(status_code=502, detail=str(e))

    return {
        "agent_id": agent_id,
        "model": model,
        "output": result.text,
        "tool_calls": result.tool_calls,
    }