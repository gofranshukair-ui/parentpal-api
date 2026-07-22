import json
import time
from typing import Any

from openai import OpenAI

from app.core.config import Settings, get_settings


class OpenAIServiceError(Exception):
    """Raised when the OpenAI API call fails."""


def get_openai_client(settings: Settings | None = None) -> OpenAI:
    settings = settings or get_settings()
    if not settings.openai_api_key:
        raise OpenAIServiceError("OpenAI API key is not configured")
    return OpenAI(api_key=settings.openai_api_key)


def estimate_cost_usd(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    settings: Settings | None = None,
) -> float:
    settings = settings or get_settings()
    input_cost = (prompt_tokens / 1_000_000) * settings.openai_input_cost_per_1m_tokens
    output_cost = (completion_tokens / 1_000_000) * settings.openai_output_cost_per_1m_tokens
    return round(input_cost + output_cost, 6)


def generate_guidance_completion(
    *,
    system_prompt: str,
    user_prompt: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    client = get_openai_client(settings)

    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.4,
        )
    except Exception as exc:
        raise OpenAIServiceError("OpenAI request failed") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    content = response.choices[0].message.content
    if not content:
        raise OpenAIServiceError("OpenAI returned an empty response")

    try:
        parsed = json.loads(content)
    except json.JSONError as exc:
        raise OpenAIServiceError("OpenAI returned invalid JSON") from exc

    usage = response.usage
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    total_tokens = usage.total_tokens if usage else prompt_tokens + completion_tokens

    return {
        "parsed": parsed,
        "model": response.model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": latency_ms,
        "estimated_cost_usd": estimate_cost_usd(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            settings=settings,
        ),
    }
