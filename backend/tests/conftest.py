import os

import pytest
from fastapi.testclient import TestClient

# Muốn tách khỏi DB dev: đặt biến môi trường TEST_DATABASE_URL.
# Biến môi trường được pydantic-settings ưu tiên hơn file .env.
if os.getenv("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from app.main import app  # noqa: E402  (phải import sau khi đặt biến môi trường)
from app.services.agent_runner import AgentResult  # noqa: E402


class FakeLLM:
    """Thay cho workflow_executor.run_agent: không gọi Gemini, trả về OUT1, OUT2, OUT3...

    - calls: lưu prompt của từng lần gọi để test kiểm tra
    - tool_names: lưu danh sách tool được truyền vào từng lần gọi
    - project_ids: lưu project_id (chuỗi) của từng lần gọi
    - fail_on_call: lần gọi thứ mấy thì ném lỗi (None = không lỗi)
    """

    def __init__(self):
        self.calls: list[str] = []
        self.tool_names: list[list[str]] = []
        self.project_ids: list[str | None] = []
        self.fail_on_call: int | None = None
        self.on_call = None

    def __call__(self, prompt, system_prompt, model, tool_names=(), project_id=None):
        self.calls.append(prompt)
        self.tool_names.append(list(tool_names or []))
        self.project_ids.append(str(project_id) if project_id is not None else None)
        n = len(self.calls)
        if self.on_call:
            self.on_call(n)
        if self.fail_on_call == n:
            raise RuntimeError("Gemini down")
        return AgentResult(text=f"OUT{n}")


@pytest.fixture(scope="module")
def client():
    # `with` làm FastAPI chạy lifespan -> tạo connection pool
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    # Thay đúng chỗ executor đang gọi (cả agent có tool lẫn không có tool)
    monkeypatch.setattr("app.services.workflow_executor.run_agent", fake)
    return fake


@pytest.fixture
def project(client):
    res = client.post("/api/v1/projects", json={"name": "pytest-project"})
    assert res.status_code == 201, res.text
    data = res.json()
    yield data
    # Xoá project -> ON DELETE CASCADE xoá luôn agents, workflows, runs, approvals
    client.delete(f"/api/v1/projects/{data['id']}")