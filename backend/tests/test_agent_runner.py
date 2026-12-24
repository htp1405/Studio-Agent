import json
from types import SimpleNamespace as NS

import pytest

from app.core.config import settings
from app.services import agent_runner
from app.services.agent_runner import MAX_TOOL_ROUNDS, ToolLoopError, run_agent


class FakeInteractions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0)  # hết kịch bản -> IndexError, báo lỗi logic


class FakeClient:
    def __init__(self, responses):
        self.interactions = FakeInteractions(responses)


def fc(name, args, call_id="c1"):
    return NS(type="function_call", name=name, arguments=args, id=call_id)


def reply(*steps, id="i1", text=""):
    return NS(id=id, steps=list(steps), output_text=text)


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    return tmp_path


def use_client(monkeypatch, responses):
    client = FakeClient(responses)
    monkeypatch.setattr(agent_runner, "get_client", lambda: client)
    return client.interactions


def test_agent_without_tools_uses_plain_generation(monkeypatch):
    monkeypatch.setattr(agent_runner, "generate_text", lambda prompt, system, model: "plain")
    monkeypatch.setattr(agent_runner, "get_client", lambda: pytest.fail("must not be used"))

    result = run_agent("hi", None, "m")

    assert result.text == "plain"
    assert result.tool_calls == []


def test_tool_call_is_executed_and_result_sent_back(monkeypatch, storage):
    api = use_client(
        monkeypatch,
        [
            reply(fc("write_file", {"path": "kichban.md", "content": "Cảnh 1"}, "call-7"), id="i1"),
            reply(id="i2", text="Đã lưu xong"),
        ],
    )

    result = run_agent(
        "Viết kịch bản", "Bạn là biên kịch", "m", tool_names=["write_file"], project_id="p1"
    )

    assert result.text == "Đã lưu xong"
    assert (storage / "p1" / "kichban.md").read_text(encoding="utf-8") == "Cảnh 1"
    assert result.tool_calls[0]["tool"] == "write_file"
    assert result.tool_calls[0]["result"]["status"] == "ok"

    first, second = api.requests
    assert first["input"] == "Viết kịch bản"
    assert first["tools"][0]["name"] == "write_file"
    # Lượt 2: gửi lại tools + system_instruction, nối bằng previous_interaction_id
    assert second["previous_interaction_id"] == "i1"
    assert second["tools"] == first["tools"]
    assert second["system_instruction"] == "Bạn là biên kịch"
    sent = second["input"][0]
    assert (sent["type"], sent["name"], sent["call_id"]) == ("function_result", "write_file", "call-7")
    assert json.loads(sent["result"][0]["text"])["status"] == "ok"


def test_parallel_calls_are_answered_in_one_request(monkeypatch):
    api = use_client(
        monkeypatch,
        [
            reply(
                fc("estimate_duration", {"text": "một hai ba"}, "a"),
                fc("estimate_duration", {"text": "bốn năm"}, "b"),
            ),
            reply(id="i2", text="xong"),
        ],
    )

    result = run_agent("x", None, "m", tool_names=["estimate_duration"], project_id="p1")

    assert len(api.requests) == 2
    assert [r["call_id"] for r in api.requests[1]["input"]] == ["a", "b"]
    assert [c["result"]["words"] for c in result.tool_calls] == [3, 2]


def test_model_calling_unknown_tool_gets_error_result(monkeypatch):
    api = use_client(
        monkeypatch,
        [reply(fc("delete_everything", {}, "x")), reply(id="i2", text="Xin lỗi, không làm được")],
    )

    result = run_agent("x", None, "m", tool_names=["read_file"], project_id="p1")

    assert result.text == "Xin lỗi, không làm được"
    sent = json.loads(api.requests[1]["input"][0]["result"][0]["text"])
    assert "not available" in sent["error"]


def test_tool_loop_stops_after_max_rounds(monkeypatch):
    api = use_client(
        monkeypatch,
        [
            reply(fc("estimate_duration", {"text": "a b c"}, f"c{n}"), id=f"i{n}")
            for n in range(MAX_TOOL_ROUNDS + 1)
        ],
    )

    with pytest.raises(ToolLoopError):
        run_agent("x", None, "m", tool_names=["estimate_duration"], project_id="p1")

    assert len(api.requests) == MAX_TOOL_ROUNDS + 1


def test_long_values_are_shortened_in_log(monkeypatch, storage):
    use_client(
        monkeypatch,
        [reply(fc("write_file", {"path": "long.txt", "content": "x" * 1000})), reply(text="ok")],
    )

    result = run_agent("x", None, "m", tool_names=["write_file"], project_id="p1")

    logged = result.tool_calls[0]["arguments"]["content"]
    assert logged.startswith("x" * 200) and len(logged) < 1000
    # Nhưng file thật vẫn đủ 1000 ký tự
    assert len((storage / "p1" / "long.txt").read_text()) == 1000


def test_tools_require_project_id():
    with pytest.raises(ValueError, match="project_id"):
        run_agent("x", None, "m", tool_names=["read_file"])