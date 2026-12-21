import httpx
import psycopg

from app.core.config import settings

BASE = "http://localhost:8000"
API = f"{BASE}/api/v1"


def check(name: str, ok: bool, detail: str = ""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        raise SystemExit(1)


def main():
    c = httpx.Client(timeout=120)

    # 1. Health
    r = c.get(f"{BASE}/health")
    check("health", r.status_code == 200, r.text)

    # 2. Project
    r = c.post(f"{API}/projects", json={"name": "smoke test"})
    check("create project", r.status_code == 201, r.text)
    project_id = r.json()["id"]

    try:
        # 3. Hai agent
        agent_ids = {}
        for name, prompt in [
            ("Researcher", "Bạn là người nghiên cứu, trả lời ngắn gọn."),
            ("Writer", "Bạn là biên kịch, trả lời ngắn gọn."),
        ]:
            r = c.post(
                f"{API}/agents/projects/{project_id}",
                json={"name": name, "role": name.lower(), "system_prompt": prompt},
            )
            check(f"create agent {name}", r.status_code == 201, r.text)
            agent_ids[name] = r.json()["id"]

        # 4. Workflow
        r = c.post(f"{API}/workflows/projects/{project_id}", json={"name": "wf test"})
        check("create workflow", r.status_code == 201, r.text)
        workflow_id = r.json()["id"]

        # 5. Insert step cố tình LỘN THỨ TỰ (order 2 trước, order 1 sau)
        with psycopg.connect(settings.DATABASE_URL, autocommit=True) as conn:
            for order, name, ins in [
                (2, "Writer", "Viết kịch bản 2 cảnh từ ý tưởng trên"),
                (1, "Researcher", "Nêu 2 ý tưởng video"),
            ]:
                conn.execute(
                    """
                    INSERT INTO workflow_steps
                        (workflow_id, agent_id, step_order, instruction)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (workflow_id, agent_ids[name], order, ins),
                )

        # 6. Chạy workflow (gọi Gemini thật)
        r = c.post(f"{API}/workflows/{workflow_id}/run", json={"input": "video về mèo"})
        check("run workflow", r.status_code == 200, r.text[:300])
        body = r.json()

        orders = [s["step_order"] for s in body["steps"]]
        check("đúng thứ tự 1 -> 2", orders == [1, 2], str(orders))
        check("agent đúng thứ tự",
              [s["agent"] for s in body["steps"]] == ["Researcher", "Writer"])
        check("có instruction", body["steps"][0]["instruction"] == "Nêu 2 ý tưởng video")
        check("có result", bool(body["result"].strip()))

        # 7. Run được lưu DB
        with psycopg.connect(settings.DATABASE_URL) as conn:
            row = conn.execute(
                "SELECT status FROM workflow_runs WHERE id = %s", (body["run_id"],)
            ).fetchone()
        check("run lưu DB với status completed", row and row[0] == "completed")

        # 8. Lỗi đúng như mong đợi: workflow không có step
        r = c.post(f"{API}/workflows/projects/{project_id}", json={"name": "wf rỗng"})
        empty_id = r.json()["id"]
        r = c.post(f"{API}/workflows/{empty_id}/run", json={"input": "x"})
        check("workflow rỗng trả 422", r.status_code == 422, r.text)

    finally:
        # Dọn dữ liệu (ON DELETE CASCADE xoá agent, workflow, steps, runs)
        r = c.delete(f"{API}/projects/{project_id}")
        print(f"cleanup project: {r.status_code}")

    print("\nTẤT CẢ ĐỀU PASS")


if __name__ == "__main__":
    main()