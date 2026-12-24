import pytest

from app.core.config import settings
from app.services.tools import (
    MAX_FILE_BYTES,
    ToolContext,
    execute_tool,
    validate_agent_config,
)

ALL = ["write_file", "read_file", "estimate_duration"]
A = ToolContext(project_id="project-a")
B = ToolContext(project_id="project-b")


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    return tmp_path


def call(name, args, ctx=A, allowed=ALL):
    return execute_tool(name, args, ctx, allowed)


def test_write_then_read_roundtrip(storage):
    written = call("write_file", {"path": "canh1.md", "content": "Cảnh 1"})

    assert written == {"status": "ok", "path": "canh1.md", "bytes": len("Cảnh 1".encode())}
    assert call("read_file", {"path": "canh1.md"})["content"] == "Cảnh 1"
    assert (storage / "project-a" / "canh1.md").exists()


def test_nested_folder_is_allowed(storage):
    result = call("write_file", {"path": "kich-ban/canh1.md", "content": "x"})

    assert result["status"] == "ok"
    assert (storage / "project-a" / "kich-ban" / "canh1.md").exists()


def test_path_escape_is_blocked(storage):
    for bad in ("../evil.txt", "sub/../../evil.txt"):
        result = call("write_file", {"path": bad, "content": "x"})
        assert "error" in result, bad
    assert not (storage / "evil.txt").exists()


def test_absolute_path_is_blocked(storage):
    result = call("write_file", {"path": str(storage / "evil.txt"), "content": "x"})

    assert "relative" in result["error"]
    assert not (storage / "evil.txt").exists()


def test_disallowed_extension_is_blocked():
    assert "extension" in call("write_file", {"path": "run.exe", "content": "x"})["error"]


def test_too_large_file_is_blocked():
    result = call("write_file", {"path": "big.txt", "content": "a" * (MAX_FILE_BYTES + 1)})

    assert "larger" in result["error"]


def test_projects_cannot_read_each_others_files():
    call("write_file", {"path": "secret.txt", "content": "bí mật"}, ctx=A)

    assert call("read_file", {"path": "secret.txt"}, ctx=B) == {"error": "file not found"}


def test_tool_not_enabled_for_agent_is_refused():
    result = call("write_file", {"path": "a.txt", "content": "x"}, allowed=["read_file"])

    assert "not available" in result["error"]


def test_unknown_tool_is_refused():
    assert "not available" in call("rm_rf", {})["error"]


def test_estimate_duration_default_rate():
    text = " ".join(["từ"] * 300)

    # 300 từ / 150 từ mỗi phút = 2 phút = 120 giây
    assert call("estimate_duration", {"text": text}) == {
        "words": 300,
        "words_per_minute": 150,
        "seconds": 120.0,
    }


def test_estimate_duration_custom_rate():
    text = " ".join(["từ"] * 300)

    # 300 / 200 * 60 = 90 giây
    assert call("estimate_duration", {"text": text, "words_per_minute": 200})["seconds"] == 90.0


def test_estimate_duration_rejects_bad_rate():
    for bad in (0, 1000, "nhanh", True):
        assert "error" in call("estimate_duration", {"text": "a b", "words_per_minute": bad}), bad


def test_missing_arguments_return_error_not_exception():
    assert "error" in call("write_file", {})
    assert "error" in call("read_file", {})
    assert "error" in call("estimate_duration", {})


def test_validate_agent_config():
    assert validate_agent_config({}) == {}
    assert validate_agent_config({"tools": ["write_file"]}) == {"tools": ["write_file"]}
    with pytest.raises(ValueError, match="Unknown tools"):
        validate_agent_config({"tools": ["nope"]})
    with pytest.raises(ValueError, match="list of tool names"):
        validate_agent_config({"tools": "write_file"})