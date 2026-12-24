import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 100_000
ALLOWED_EXTENSIONS = frozenset({".txt", ".md", ".json"})


class ToolError(Exception):
    """Lỗi do đầu vào của model. Trả lại cho model để nó tự sửa, không làm sập run."""


@dataclass(frozen=True)
class ToolContext:
    project_id: Any  # mỗi project có thư mục file riêng


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[ToolContext, dict[str, Any]], dict[str, Any]]

    def declaration(self) -> dict[str, Any]:
        """Dạng khai báo mà Gemini yêu cầu."""
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }


# ---------- Hộp cát cho file ----------

def storage_root() -> Path:
    configured = settings.STORAGE_DIR.strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "storage"  # Agent_studio/backend


def _project_root(ctx: ToolContext) -> Path:
    root = (storage_root() / str(ctx.project_id)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_path(ctx: ToolContext, raw: Any) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ToolError("path must be a non-empty string")

    candidate = Path(raw.strip())
    if candidate.is_absolute() or candidate.drive or candidate.root:
        raise ToolError("path must be relative, e.g. 'scenes/scene1.md'")

    root = _project_root(ctx)
    full = (root / candidate).resolve()  # resolve() xử lý '..' và symlink
    if not full.is_relative_to(root):
        raise ToolError("path escapes the project storage folder")
    if full.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ToolError(f"extension must be one of: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
    return full


def _relative(ctx: ToolContext, path: Path) -> str:
    return path.relative_to(_project_root(ctx)).as_posix()


# ---------- Các tool ----------

def _write_file(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = _safe_path(ctx, args.get("path"))
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolError("content must be a string")
    data = content.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise ToolError(f"content is larger than {MAX_FILE_BYTES} bytes")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {"status": "ok", "path": _relative(ctx, path), "bytes": len(data)}


def _read_file(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = _safe_path(ctx, args.get("path"))
    if not path.is_file():
        raise ToolError("file not found")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ToolError(f"file is larger than {MAX_FILE_BYTES} bytes")
    return {
        "path": _relative(ctx, path),
        "content": path.read_text(encoding="utf-8", errors="replace"),
    }


def _estimate_duration(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ToolError("text must be a non-empty string")

    wpm = args.get("words_per_minute", 150)
    if isinstance(wpm, bool) or not isinstance(wpm, (int, float)) or not 50 <= wpm <= 400:
        raise ToolError("words_per_minute must be a number between 50 and 400")

    words = len(text.split())
    return {"words": words, "words_per_minute": wpm, "seconds": round(words / wpm * 60, 1)}


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool(
            name="write_file",
            description=(
                "Save text to a file in the project's storage folder "
                "(.txt, .md or .json). Overwrites the file if it exists."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path, e.g. 'scene1.md'"},
                    "content": {"type": "string", "description": "Full file content"},
                },
                "required": ["path", "content"],
            },
            handler=_write_file,
        ),
        Tool(
            name="read_file",
            description="Read a text file previously saved in the project's storage folder.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path, e.g. 'scene1.md'"},
                },
                "required": ["path"],
            },
            handler=_read_file,
        ),
        Tool(
            name="estimate_duration",
            description=(
                "Estimate how many seconds it takes to read the given text aloud. "
                "Returns the word count and the duration."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The narration text"},
                    "words_per_minute": {
                        "type": "number",
                        "description": "Speaking speed, 50-400 (default 150)",
                    },
                },
                "required": ["text"],
            },
            handler=_estimate_duration,
        ),
    )
}


# ---------- Hàm dùng chung ----------

def validate_agent_config(config: dict[str, Any]) -> dict[str, Any]:
    tools = config.get("tools", [])
    if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
        raise ValueError("config.tools must be a list of tool names")
    unknown = sorted(set(tools) - TOOLS.keys())
    if unknown:
        raise ValueError(
            f"Unknown tools: {', '.join(unknown)}. Available: {', '.join(sorted(TOOLS))}"
        )
    return config


def declarations_for(names: list[str]) -> list[dict[str, Any]]:
    try:
        return [TOOLS[name].declaration() for name in names]
    except KeyError as e:
        raise ValueError(f"Unknown tool: {e.args[0]}") from e


def execute_tool(
    name: str, args: dict[str, Any], ctx: ToolContext, allowed: list[str]
) -> dict[str, Any]:
    """Chạy tool, luôn trả về dict. Lỗi được báo trong {"error": ...} để model tự sửa."""
    if name not in allowed or name not in TOOLS:
        return {"error": f"Tool '{name}' is not available"}
    try:
        return TOOLS[name].handler(ctx, args)
    except ToolError as e:
        return {"error": str(e)}
    except Exception:
        logger.exception("Tool %s failed unexpectedly", name)
        return {"error": "Tool failed unexpectedly"}