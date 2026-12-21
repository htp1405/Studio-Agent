from google import genai

from app.core.config import settings

DEFAULT_MODEL = "gemini-3.5-flash-lite"
_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.GEMINI_API_KEY.strip():
            raise RuntimeError("GEMINI_API_KEY is not configured")
        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


def generate_text(prompt: str, system_prompt: str | None, model: str) -> str:
    return _get_client().interactions.create(
        model=model,
        input=prompt,
        system_instruction=system_prompt or "",
    ).output_text or ""