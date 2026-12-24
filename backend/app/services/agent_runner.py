import json
import logging
from dataclasses import dataclass, field
from typing import Any

from app.services.llm import generate_text, get_client
from app.services.tools import ToolContext, declarations_for, execute_tool

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5   # mỗi vòng = 1 lần gọi Gemini, chặn vòng lặp vô tận
LOG_VALUE_LIMIT = 200


class ToolLoopError(Exception):
    """Model cứ gọi tool mãi, vượt quá MAX_TOOL_ROUNDS."""


@dataclass
class AgentResult:
    text: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _preview(data: dict[str, Any]) -> dict[str, Any]:
    """Rút gọn chuỗi dài để nhật ký tool không làm phình output_data."""
    out = {}
    for key, value in data.items():
        if isinstance(value, str) and len(value) > LOG_VALUE_LIMIT:
            value = f"{value[:LOG_VALUE_LIMIT]}… (+{len(value) - LOG_VALUE_LIMIT} ký tự)"
        out[key] = value
    return out


def run_agent(
    prompt: str,
    system_prompt: str | None,
    model: str,
    tool_names: list[str] | tuple = (),
    project_id: Any = None,
) -> AgentResult:
    names = list(tool_names or [])

    # Agent không có tool: giữ nguyên đường đi cũ
    if not names:
        return AgentResult(text=generate_text(prompt, system_prompt, model))

    if project_id is None:
        raise ValueError("project_id is required when an agent uses tools")

    tools = declarations_for(names)
    ctx = ToolContext(project_id=project_id)
    system = system_prompt or ""
    client = get_client()

    interaction = client.interactions.create(
        model=model, input=prompt, system_instruction=system, tools=tools
    )

    tool_calls: list[dict[str, Any]] = []
    rounds = 0
    while True:
        calls = [s for s in (interaction.steps or []) if s.type == "function_call"]
        if not calls:
            break
        if rounds >= MAX_TOOL_ROUNDS:
            raise ToolLoopError(f"Agent kept calling tools after {MAX_TOOL_ROUNDS} rounds")
        rounds += 1

        results = []
        for call in calls:
            args = dict(call.arguments or {})
            result = execute_tool(call.name, args, ctx, allowed=names)
            tool_calls.append(
                {"tool": call.name, "arguments": _preview(args), "result": _preview(result)}
            )
            results.append(
                {
                    "type": "function_result",
                    "name": call.name,
                    "call_id": call.id,
                    "result": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                }
            )

        # tools và system_instruction phải gửi lại ở mỗi lượt
        interaction = client.interactions.create(
            model=model,
            input=results,
            system_instruction=system,
            tools=tools,
            previous_interaction_id=interaction.id,
        )

    return AgentResult(text=interaction.output_text or "", tool_calls=tool_calls)