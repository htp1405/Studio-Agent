from app.services.llm import DEFAULT_MODEL, generate_text

result = generate_text(
    prompt="Giới thiệu một quán cà phê ở Sài Gòn",
    system_prompt="Bạn viết kịch bản video bằng tiếng Việt, tối đa 3 câu.",
    model=DEFAULT_MODEL,
)
print(result)