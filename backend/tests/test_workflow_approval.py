from uuid import uuid4

import pytest


# ---------- Hàm hỗ trợ ----------

@pytest.fixture
def other_project(client):
    res = client.post("/api/v1/projects", json={"name": "pytest-other"})
    assert res.status_code == 201, res.text
    data = res.json()
    yield data
    client.delete(f"/api/v1/projects/{data['id']}")


def make_agent(client, project_id, name="Agent"):
    res = client.post(
        f"/api/v1/agents/projects/{project_id}",
        json={"name": name, "role": "tester"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def make_workflow(client, project_id):
    res = client.post(
        f"/api/v1/workflows/projects/{project_id}",
        json={"name": "pytest-steps"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def add_step(client, workflow_id, agent_id, order, **extra):
    body = {
        "agent_id": agent_id,
        "step_order": order,
        "instruction": f"Việc {order}",
        **extra,
    }
    return client.post(f"/api/v1/workflows/{workflow_id}/steps", json=body)


# ---------- Tạo và liệt kê ----------

def test_create_and_list_steps_in_order(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])

    # Cố ý tạo step 2 trước step 1
    assert add_step(client, workflow_id, agent_id, 2, requires_approval=True).status_code == 201
    first = add_step(client, workflow_id, agent_id, 1)
    assert first.status_code == 201
    assert first.json()["requires_approval"] is False  # mặc định

    res = client.get(f"/api/v1/workflows/{workflow_id}/steps")

    assert res.status_code == 200
    steps = res.json()
    assert [s["step_order"] for s in steps] == [1, 2]
    assert steps[1]["requires_approval"] is True


def test_create_step_unknown_workflow_returns_404(client, project):
    agent_id = make_agent(client, project["id"])
    assert add_step(client, uuid4(), agent_id, 1).status_code == 404


def test_create_step_unknown_agent_returns_404(client, project):
    workflow_id = make_workflow(client, project["id"])
    assert add_step(client, workflow_id, str(uuid4()), 1).status_code == 404


def test_create_step_with_agent_from_other_project_returns_422(
    client, project, other_project
):
    foreign_agent = make_agent(client, other_project["id"])
    workflow_id = make_workflow(client, project["id"])

    res = add_step(client, workflow_id, foreign_agent, 1)

    assert res.status_code == 422
    assert "different project" in res.json()["detail"]


def test_duplicate_step_order_returns_409(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    assert add_step(client, workflow_id, agent_id, 1).status_code == 201

    res = add_step(client, workflow_id, agent_id, 1)

    assert res.status_code == 409
    assert "already exists" in res.json()["detail"]


# ---------- Sửa ----------

def test_update_step(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    step = add_step(client, workflow_id, agent_id, 1).json()

    res = client.patch(
        f"/api/v1/steps/{step['id']}",
        json={"instruction": "Việc mới", "requires_approval": True},
    )

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["instruction"] == "Việc mới"
    assert body["requires_approval"] is True
    assert body["step_order"] == 1  # trường không gửi thì giữ nguyên


def test_update_step_rejects_empty_and_null(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    step = add_step(client, workflow_id, agent_id, 1).json()
    url = f"/api/v1/steps/{step['id']}"

    assert client.patch(url, json={}).status_code == 422
    assert client.patch(url, json={"instruction": None}).status_code == 422


def test_update_step_to_taken_order_returns_409(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    add_step(client, workflow_id, agent_id, 1)
    second = add_step(client, workflow_id, agent_id, 2).json()

    res = client.patch(f"/api/v1/steps/{second['id']}", json={"step_order": 1})

    assert res.status_code == 409


def test_update_step_agent_from_other_project_returns_422(
    client, project, other_project
):
    agent_id = make_agent(client, project["id"])
    foreign_agent = make_agent(client, other_project["id"])
    workflow_id = make_workflow(client, project["id"])
    step = add_step(client, workflow_id, agent_id, 1).json()

    res = client.patch(f"/api/v1/steps/{step['id']}", json={"agent_id": foreign_agent})

    assert res.status_code == 422


# ---------- Xoá ----------

def test_delete_step(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    step = add_step(client, workflow_id, agent_id, 1).json()

    assert client.delete(f"/api/v1/steps/{step['id']}").status_code == 204
    assert client.get(f"/api/v1/workflows/{workflow_id}/steps").json() == []
    assert client.delete(f"/api/v1/steps/{step['id']}").status_code == 404


# ---------- Khoá khi có run đang hoạt động ----------

def test_cannot_edit_steps_while_run_is_active(client, project):
    agent_id = make_agent(client, project["id"])
    workflow_id = make_workflow(client, project["id"])
    step = add_step(client, workflow_id, agent_id, 1).json()

    with client.app.state.pool.connection() as conn:
        conn.execute(
            "INSERT INTO workflow_runs (workflow_id, status) VALUES (%s, 'waiting_for_approval')",
            (workflow_id,),
        )

    assert add_step(client, workflow_id, agent_id, 2).status_code == 409
    assert client.patch(
        f"/api/v1/steps/{step['id']}", json={"instruction": "x"}
    ).status_code == 409
    assert client.delete(f"/api/v1/steps/{step['id']}").status_code == 409