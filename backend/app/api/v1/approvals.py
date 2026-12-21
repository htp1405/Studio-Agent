from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from psycopg.rows import dict_row

from app.schemas.approval import ApprovalDecision, ApprovalResponse
from app.services.workflow_executor import load_plan, run_in_background

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("", response_model=list[ApprovalResponse])
def list_approvals(
    request: Request,
    status: Literal["pending", "approved", "rejected"] = "pending",
):
    pool = request.app.state.pool
    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM approval_requests
                WHERE status = %s
                ORDER BY created_at DESC
                """,
                (status,),
            )
            return cur.fetchall()


@router.post("/{approval_id}/decide")
def decide_approval(
    approval_id: UUID,
    data: ApprovalDecision,
    request: Request,
    background_tasks: BackgroundTasks,
    response: Response,
):
    pool = request.app.state.pool

    # 1. Ghi quyết định. FOR UPDATE khoá dòng để 2 người không bấm duyệt cùng lúc
    with pool.connection() as conn:
        with conn.transaction():
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT * FROM approval_requests WHERE id = %s FOR UPDATE",
                    (approval_id,),
                )
                approval = cur.fetchone()
                if approval is None:
                    raise HTTPException(404, "Approval not found")
                if approval["status"] != "pending":
                    raise HTTPException(409, "Approval already decided")

                run_id = approval["workflow_run_id"]
                if data.decision == "rejected":
                    cur.execute(
                        """
                        UPDATE approval_requests
                        SET status = %s, decision_note = %s, decided_at = NOW()
                        WHERE id = %s
                        """,
                        (data.decision, data.note, approval_id),
                    )
                    cur.execute(
                        """
                        UPDATE workflow_runs
                        SET status = 'cancelled', completed_at = NOW(),
                            error_message = %s
                        WHERE id = %s
                        """,
                        (data.note or "Rejected by reviewer", run_id),
                    )
                    return {"run_id": run_id, "status": "cancelled"}

                cur.execute("SELECT * FROM workflow_runs WHERE id = %s", (run_id,))
                run = cur.fetchone()
                if run is None:
                    raise HTTPException(404, "Workflow run not found")

                steps = (run.get("output_data") or {}).get("steps")
                if not steps:
                    raise HTTPException(
                        422, "Cannot resume workflow run without previous step outputs"
                    )

                cur.execute(
                    "SELECT * FROM workflows WHERE id = %s", (run["workflow_id"],)
                )
                workflow = cur.fetchone()
                if workflow is None:
                    raise HTTPException(404, "Workflow not found")
                try:
                    full_plan = load_plan(cur, workflow)
                except ValueError as e:
                    raise HTTPException(422, str(e))

                cur.execute(
                    """
                    UPDATE approval_requests
                    SET status = %s, decision_note = %s, decided_at = NOW()
                    WHERE id = %s
                    """,
                    (data.decision, data.note, approval_id),
                )
                cur.execute(
                    "UPDATE workflow_runs SET status = 'running' WHERE id = %s",
                    (run_id,),
                )

    # 2. Transaction đã commit. Đăng ký phần chạy tiếp vào nền rồi trả lời ngay.
    last_order = steps[-1]["step_order"]
    remaining = [s for s in full_plan if s["step_order"] > last_order]

    background_tasks.add_task(
        run_in_background,
        pool,
        run_id,
        remaining,
        run["input_data"]["input"],
        steps,
        steps[-1]["output"],
    )
    response.status_code = 202
    return {"run_id": run_id, "status": "running"}