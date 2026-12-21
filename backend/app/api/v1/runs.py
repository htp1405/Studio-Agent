from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection
from psycopg.rows import dict_row

from app.database.connection import get_db
from app.schemas.workflow_run import WorkflowRunResponse

router = APIRouter(tags=["Runs"])


@router.get(
    "/workflows/{workflow_id}/runs",
    response_model=list[WorkflowRunResponse],
)
def list_workflow_runs(
    workflow_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM workflows WHERE id = %s", (workflow_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Workflow not found")

        cur.execute(
            """
            SELECT *
            FROM workflow_runs
            WHERE workflow_id = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (workflow_id, limit),
        )
        return cur.fetchall()


@router.get("/runs/{run_id}", response_model=WorkflowRunResponse)
def get_run(run_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM workflow_runs WHERE id = %s", (run_id,))
        run = cur.fetchone()

    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    return run

