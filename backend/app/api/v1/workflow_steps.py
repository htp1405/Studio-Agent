from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import Connection
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row

from app.database.connection import get_db
from app.schemas.workflow_step import (
    WorkflowStepCreate,
    WorkflowStepResponse,
    WorkflowStepUpdate,
)

router = APIRouter(tags=["Workflow Steps"])

ALLOWED_STEP_UPDATE_FIELDS = frozenset(
    {"agent_id", "step_order", "instruction", "requires_approval"}
)


# ---------- Hàm kiểm tra dùng chung ----------

def get_workflow_or_404(cur, workflow_id: UUID) -> dict:
    cur.execute("SELECT * FROM workflows WHERE id = %s", (workflow_id,))
    workflow = cur.fetchone()
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workflow


def ensure_workflow_editable(cur, workflow_id: UUID) -> None:
    """Không cho sửa step khi có run đang chạy hoặc đang chờ duyệt."""
    cur.execute(
        """
        SELECT 1 FROM workflow_runs
        WHERE workflow_id = %s
          AND status IN ('running', 'waiting_for_approval')
        LIMIT 1
        """,
        (workflow_id,),
    )
    if cur.fetchone() is not None:
        raise HTTPException(
            status_code=409,
            detail="Workflow has an active run; wait for it to finish",
        )


def ensure_agent_in_project(cur, agent_id: UUID, project_id: UUID) -> None:
    cur.execute("SELECT project_id FROM agents WHERE id = %s", (agent_id,))
    agent = cur.fetchone()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent["project_id"] != project_id:
        raise HTTPException(
            status_code=422,
            detail="Agent belongs to a different project",
        )


# ---------- Endpoint ----------

@router.post(
    "/workflows/{workflow_id}/steps",
    response_model=WorkflowStepResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_step(
    workflow_id: UUID,
    data: WorkflowStepCreate,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        workflow = get_workflow_or_404(cur, workflow_id)
        ensure_workflow_editable(cur, workflow_id)
        ensure_agent_in_project(cur, data.agent_id, workflow["project_id"])

        try:
            cur.execute(
                """
                INSERT INTO workflow_steps
                    (workflow_id, agent_id, step_order, instruction, requires_approval)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    workflow_id,
                    data.agent_id,
                    data.step_order,
                    data.instruction,
                    data.requires_approval,
                ),
            )
        except UniqueViolation:
            raise HTTPException(
                status_code=409,
                detail=f"step_order {data.step_order} already exists in this workflow",
            )
        return cur.fetchone()


@router.get(
    "/workflows/{workflow_id}/steps",
    response_model=list[WorkflowStepResponse],
)
def list_steps(workflow_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        get_workflow_or_404(cur, workflow_id)
        cur.execute(
            """
            SELECT * FROM workflow_steps
            WHERE workflow_id = %s
            ORDER BY step_order ASC
            """,
            (workflow_id,),
        )
        return cur.fetchall()


@router.patch("/steps/{step_id}", response_model=WorkflowStepResponse)
def update_step(
    step_id: UUID,
    data: WorkflowStepUpdate,
    conn: Connection = Depends(get_db),
):
    changes = {
        key: value
        for key, value in data.model_dump(exclude_unset=True).items()
        if key in ALLOWED_STEP_UPDATE_FIELDS
    }
    if not changes:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided",
        )
    for field, value in changes.items():
        if value is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null",
            )

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM workflow_steps WHERE id = %s", (step_id,))
        step = cur.fetchone()
        if step is None:
            raise HTTPException(status_code=404, detail="Step not found")

        workflow = get_workflow_or_404(cur, step["workflow_id"])
        ensure_workflow_editable(cur, step["workflow_id"])
        if "agent_id" in changes:
            ensure_agent_in_project(cur, changes["agent_id"], workflow["project_id"])

        assignments = ", ".join(f"{column} = %s" for column in changes)
        values = list(changes.values()) + [step_id]
        try:
            cur.execute(
                f"UPDATE workflow_steps SET {assignments} WHERE id = %s RETURNING *",
                values,
            )
        except UniqueViolation:
            raise HTTPException(
                status_code=409,
                detail=f"step_order {changes['step_order']} already exists in this workflow",
            )
        return cur.fetchone()


@router.delete("/steps/{step_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_step(step_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM workflow_steps WHERE id = %s", (step_id,))
        step = cur.fetchone()
        if step is None:
            raise HTTPException(status_code=404, detail="Step not found")

        ensure_workflow_editable(cur, step["workflow_id"])
        cur.execute("DELETE FROM workflow_steps WHERE id = %s", (step_id,))

    return None