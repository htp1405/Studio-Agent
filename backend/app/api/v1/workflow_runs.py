from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.services.workflow_executor import load_plan, run_in_background

router = APIRouter(prefix="/workflows", tags=["Workflow Run"])


class WorkflowRunRequest(BaseModel):
    input: str = Field(min_length=1, max_length=10_000)


@router.post("/{workflow_id}/run", status_code=202)
def run_workflow(
    workflow_id: UUID,
    data: WorkflowRunRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    pool = request.app.state.pool

    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM workflows WHERE id = %s", (workflow_id,))
            workflow = cur.fetchone()
            if workflow is None:
                raise HTTPException(404, "Workflow not found")

            try:
                plan = load_plan(cur, workflow)
            except ValueError as e:
                raise HTTPException(422, str(e))

            cur.execute(
                """
                INSERT INTO workflow_runs (workflow_id, status, input_data, started_at)
                VALUES (%s, 'running', %s, NOW())
                RETURNING id
                """,
                (workflow_id, Jsonb({"input": data.input})),
            )
            run_id = cur.fetchone()["id"]

    # Chỉ "đăng ký" việc cần làm. Nó chạy SAU khi response đã được gửi đi.
    background_tasks.add_task(run_in_background, pool, run_id, plan, data.input, [], "")
    return {"run_id": run_id, "status": "running"}