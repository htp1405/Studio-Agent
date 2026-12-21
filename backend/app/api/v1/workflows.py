from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.database.connection import get_db
from app.schemas.workflow import WorkflowCreate, WorkflowResponse, WorkflowUpdate

router = APIRouter(prefix="/workflows", tags=["Workflows"])

ALLOWED_WORKFLOW_UPDATE_FIELDS = frozenset(
    {"name", "description", "graph_config", "status"}
)


@router.post(
    "/projects/{project_id}",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workflow(
    project_id: UUID,
    data: WorkflowCreate,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM projects WHERE id = %s", (project_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Project not found")

        cur.execute(
            """
            INSERT INTO workflows (project_id, name, description, graph_config, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *
            """,
            (project_id, data.name, data.description, Jsonb(data.graph_config), data.status),
        )
        return cur.fetchone()


@router.get("/projects/{project_id}", response_model=list[WorkflowResponse])
def get_project_workflows(
    project_id: UUID,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM projects WHERE id = %s", (project_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Project not found")

        cur.execute(
            "SELECT * FROM workflows WHERE project_id = %s ORDER BY created_at DESC",
            (project_id,),
        )
        return cur.fetchall()


@router.get("/{workflow_id}", response_model=WorkflowResponse)
def get_workflow(workflow_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM workflows WHERE id = %s", (workflow_id,))
        workflow = cur.fetchone()

    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    return workflow


@router.patch("/{workflow_id}", response_model=WorkflowResponse)
def update_workflow(
    workflow_id: UUID,
    data: WorkflowUpdate,
    conn: Connection = Depends(get_db),
):
    changes = {
        key: value
        for key, value in data.model_dump(exclude_unset=True).items()
        if key in ALLOWED_WORKFLOW_UPDATE_FIELDS
    }
    if not changes:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided",
        )
    for field in ("name", "graph_config", "status"):
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null",
            )

    # Adapt supplied JSON object explicitly for psycopg's JSONB type.
    if "graph_config" in changes and changes["graph_config"] is not None:
        changes["graph_config"] = Jsonb(changes["graph_config"])

    assignments = ", ".join(f"{column} = %s" for column in changes)
    values = list(changes.values()) + [workflow_id]

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"UPDATE workflows SET {assignments}, updated_at = NOW() WHERE id = %s RETURNING *",
            values,
        )
        workflow = cur.fetchone()

    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    return workflow


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM workflows WHERE id = %s RETURNING id",
            (workflow_id,),
        )
        deleted = cur.fetchone()

    if deleted is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    return None
