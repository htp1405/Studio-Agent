"""Thử function calling với SDK + model thật.

Chạy từ thư mục backend:  python -m scripts.smoke_tools
"""
import json

from google import genai

from app.core.config import settings
from app.services.llm import DEFAULT_MODEL

ADD = {
    "type": "function",
    "name": "add_numbers",
    "description": "Cộng hai số.",
    "parameters": {
        "type": "object",
        "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"],
    },
}
SYSTEM = "Bạn là trợ lý. Luôn dùng tool khi cần tính toán."

client = genai.Client(api_key=settings.GEMINI_API_KEY)

# Lượt 1: model quyết định gọi tool
first = client.interactions.create(
    model=DEFAULT_MODEL,
    input="Hãy cộng 17 và 25 bằng tool.",
    system_instruction=SYSTEM,
    tools=[ADD],
)
print("Các step lượt 1:", [s.type for s in first.steps])

call = next((s for s in first.steps if s.type == "function_call"), None)
if call is None:
    print("Model KHÔNG gọi tool. Thử đổi model hoặc kiểm tra model có hỗ trợ function calling.")
    raise SystemExit(1)
print("Model gọi:", call.name, dict(call.arguments), "| id =", call.id)

# Mình tự chạy hàm, rồi gửi kết quả lại
result = {"sum": call.arguments["a"] + call.arguments["b"]}
second = client.interactions.create(
    model=DEFAULT_MODEL,
    input=[
        {
            "type": "function_result",
            "name": call.name,
            "call_id": call.id,
            "result": [{"type": "text", "text": json.dumps(result)}],
        }
    ],
    system_instruction=SYSTEM,
    tools=[ADD],
    previous_interaction_id=first.id,
)
print("Câu trả lời cuối:", second.output_text)