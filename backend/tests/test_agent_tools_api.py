def make_agent(client, project_id, config=None):
    body = {"name": "Writer", "role": "writer"}
    if config is not None:
        body["config"] = config
    return client.post(f"/api/v1/agents/projects/{project_id}", json=body)


def test_list_tools(client):
    res = client.get("/api/v1/tools")

    assert res.status_code == 200
    assert {t["name"] for t in res.json()} == {"write_file", "read_file", "estimate_duration"}


def test_create_agent_with_unknown_tool_returns_422(client, project):
    assert make_agent(client, project["id"], {"tools": ["nope"]}).status_code == 422


def test_create_agent_with_valid_tools(client, project):
    res = make_agent(client, project["id"], {"tools": ["write_file", "read_file"]})

    assert res.status_code == 201, res.text
    assert res.json()["config"] == {"tools": ["write_file", "read_file"]}


def test_update_agent_with_unknown_tool_returns_422(client, project):
    agent = make_agent(client, project["id"]).json()

    res = client.put(
        f"/api/v1/agents/{agent['id']}",
        json={"name": "Writer", "role": "writer", "config": {"tools": ["nope"]}},
    )

    assert res.status_code == 422


def _run_one_step_workflow(client, project, agent_id):
    wf = client.post(f"/api/v1/workflows/projects/{project['id']}", json={"name": "w"}).json()
    step = client.post(
        f"/api/v1/workflows/{wf['id']}/steps",
        json={"agent_id": agent_id, "step_order": 1, "instruction": "Viết"},
    )
    assert step.status_code == 201, step.text
    run_id = client.post(f"/api/v1/workflows/{wf['id']}/run", json={"input": "x"}).json()["run_id"]
    return client.get(f"/api/v1/runs/{run_id}").json()


def test_workflow_passes_agent_tools_to_runner(client, project, fake_llm):
    agent = make_agent(client, project["id"], {"tools": ["write_file", "read_file"]}).json()

    run = _run_one_step_workflow(client, project, agent["id"])

    assert run["status"] == "completed"
    assert fake_llm.tool_names == [["write_file", "read_file"]]
    assert fake_llm.project_ids == [project["id"]]
    assert run["output_data"]["steps"][0]["tool_calls"] == []


def test_workflow_agent_without_tools_gets_empty_list(client, project, fake_llm):
    agent = make_agent(client, project["id"]).json()

    _run_one_step_workflow(client, project, agent["id"])

    assert fake_llm.tool_names == [[]]