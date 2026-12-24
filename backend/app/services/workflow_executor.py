import logging

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.services.agent_runner import run_agent
from app.services.llm import DEFAULT_MODEL

logger = logging.getLogger(__name__)


class RunFailed(Exception):
    """Run đã được ghi 'failed' trong DB."""


def build_prompt(instruction: str, original_input: str, previous_output: str) -> str:
    if not previous_output:
        return f"Nhiệm vụ của bạn:\n{instruction}\n\nYêu cầu gốc:\n{original_input}"
    return (
        f"Nhiệm vụ của bạn:\n{instruction}\n\n"
        f"Yêu cầu gốc:\n{original_input}\n\n"
        f"Kết quả bước trước:\n{previous_output}"
    )


def load_plan(cur, workflow: dict) -> list[dict]:
    """Đọc các step của workflow theo step_order. Sai dữ liệu thì raise ValueError."""
    cur.execute(
        "SELECT COUNT(*) AS total FROM workflow_steps WHERE workflow_id = %s",
        (workflow["id"],),
    )
    total_steps = cur.fetchone()["total"]
    
    if total_steps == 0:
        raise ValueError("Workflow has no steps")

    cur.execute(
        """
        SELECT
            s.step_order,
            s.instruction,
            s.requires_approval,
            a.id AS agent_id,
            a.project_id,
            a.config,
            a.name,
            a.model,
            a.system_prompt
        FROM workflow_steps s
        JOIN agents a ON a.id = s.agent_id
        WHERE s.workflow_id = %s
          AND a.project_id = %s
        ORDER BY s.step_order ASC
        """,
        (workflow["id"], workflow["project_id"]),
    )
    plan = cur.fetchall()
    if len(plan) != total_steps:
        raise ValueError("Some steps use agents outside this project")
    return plan


# ---------- Ghi trạng thái run ----------

def _save_progress(pool: ConnectionPool, run_id, steps: list[dict]) -> None:
    """Ghi các step đã xong vào DB để GET /runs/{id} thấy tiến độ."""
    with pool.connection() as conn:
        conn.execute(
            "UPDATE workflow_runs SET output_data = %s WHERE id = %s",
            (Jsonb({"steps": steps}), run_id),
        )


def _mark_failed(pool: ConnectionPool, run_id, message: str, steps: list[dict]) -> None:
    with pool.connection() as conn:
        conn.execute(
            """
            UPDATE workflow_runs
            SET status = 'failed', error_message = %s,
                output_data = %s, completed_at = NOW()
            WHERE id = %s
            """,
            (message, Jsonb({"steps": steps}), run_id),
        )


def _pause_for_approval(pool, run_id, step, steps, output) -> dict:
    """Ghi run = waiting_for_approval và tạo approval_request (cùng 1 transaction)."""
    stage = f"step_{step['step_order']}"
    payload = {
        "step_order": step["step_order"],
        "agent": step["name"],
        "output": output,
    }
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute(
                """
                UPDATE workflow_runs
                SET status = 'waiting_for_approval', output_data = %s
                WHERE id = %s
                """,
                (Jsonb({"steps": steps}), run_id),
            )
            cur = conn.execute(
                """
                INSERT INTO approval_requests (workflow_run_id, stage, payload)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (run_id, stage, Jsonb(payload)),
            )
            approval_id = cur.fetchone()[0]

    return {
        "run_id": run_id,
        "status": "waiting_for_approval",
        "approval_id": approval_id,
        "steps": steps,
    }


# ---------- Chạy các step ----------

def run_steps(
    pool: ConnectionPool,
    run_id,
    plan: list[dict],
    original_input: str,
    steps: list[dict],
    output: str,
) -> dict:
    """Chạy lần lượt các step trong plan.

    Trả về dict có status = 'completed' hoặc 'waiting_for_approval'.
    Nếu lỗi: ghi 'failed' vào DB rồi raise RunFailed.
    """
    try:
        for step in plan:
            prompt = build_prompt(step["instruction"], original_input, output)
            tool_names = (step["config"] or {}).get("tools", [])
            result = run_agent(
                prompt,
                step["system_prompt"],
                step["model"] or DEFAULT_MODEL,
                tool_names=tool_names,
                project_id=step["project_id"],
            )
            output = result.text
            if not output:
                raise ValueError(f"{step['name']} returned no text")

            steps.append(
                {
                    "step_order": step["step_order"],
                    "agent": step["name"],
                    "instruction": step["instruction"],
                    "output": output,
                    "tool_calls": result.tool_calls,
                }
            )
            # MỚI: ghi ngay sau mỗi step, không đợi đến cuối
            _save_progress(pool, run_id, steps)

            if step["requires_approval"]:
                return _pause_for_approval(pool, run_id, step, steps, output)
    except Exception as e:
        _mark_failed(pool, run_id, str(e), steps)
        raise RunFailed(f"Run {run_id} failed: {e}") from e

    with pool.connection() as conn:
        conn.execute(
            """
            UPDATE workflow_runs
            SET status = 'completed', output_data = %s, completed_at = NOW()
            WHERE id = %s
            """,
            (Jsonb({"result": output, "steps": steps}), run_id),
        )
    return {"run_id": run_id, "status": "completed", "result": output, "steps": steps}


def run_in_background(
    pool: ConnectionPool,
    run_id,
    plan: list[dict],
    original_input: str,
    steps: list[dict],
    output: str,
) -> None:
    """MỚI: vỏ bọc để chạy bằng BackgroundTasks.

    Không có ai đợi kết quả hay bắt lỗi, nên hàm này tự nuốt mọi exception
    (sau khi chắc chắn DB đã ghi 'failed') để lỗi không biến mất lặng lẽ.
    """
    try:
        run_steps(pool, run_id, plan, original_input, steps, output)
    except RunFailed:
        logger.warning("Run %s failed (đã ghi vào DB)", run_id)
    except Exception as e:
        logger.exception("Run %s: lỗi ngoài dự kiến", run_id)
        try:
            _mark_failed(pool, run_id, f"Internal error: {e}", steps)
        except Exception:
            logger.exception("Run %s: không ghi được trạng thái failed", run_id)


def recover_orphaned_runs(pool: ConnectionPool) -> int:
    """MỚI: gọi lúc server khởi động. Mọi run còn 'running' đều là run mồ côi
    của lần tắt trước (vì tiến trình nền đã chết theo server). Trả về số run đã sửa."""
    with pool.connection() as conn:
        cur = conn.execute(
            """
            UPDATE workflow_runs
            SET status = 'failed',
                error_message = 'Server restarted while running',
                completed_at = NOW()
            WHERE status = 'running'
            """
        )
        return cur.rowcount