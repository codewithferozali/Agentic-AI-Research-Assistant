import asyncio
import logging
from typing import Any, Tuple

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

logger = logging.getLogger(__name__)

# Exponential backoff schedule (in seconds) for temporary 429 / 503 Gemini errors
GEMINI_RETRY_BACKOFFS: Tuple[float, ...] = (2.0, 4.0, 8.0)


def is_transient_gemini_error(exc: genai_errors.APIError) -> bool:
    """Return True for temporary Gemini overload (503) or rate-limit (429) errors."""
    status_code = getattr(exc, "code", None)
    if status_code in (429, 503):
        return True

    raw_msg = (getattr(exc, "message", None) or str(exc)).lower()
    transient_markers = (
        "high demand",
        "overloaded",
        "rate limit",
        "resource exhausted",
        "temporarily unavailable",
        "try again later",
    )
    return any(marker in raw_msg for marker in transient_markers)


def format_gemini_api_error(
    exc: genai_errors.APIError,
    model_name: str,
    stage: str,
    retries_attempted: int = 0,
) -> str:
    """Format Gemini APIError with clear, user-friendly guidance without exposing secrets."""
    raw_msg = getattr(exc, "message", None) or str(exc)
    lowered = raw_msg.lower()
    status_code = getattr(exc, "code", None)

    if is_transient_gemini_error(exc):
        return (
            f"Gemini model '{model_name}' is temporarily experiencing high demand or rate limiting "
            f"(HTTP {status_code or 'transient'}) during {stage} after {retries_attempted} retry attempt(s): "
            f"{raw_msg}. Please try again in a moment."
        )

    if (
        status_code == 404
        or "no longer available" in lowered
        or "not found" in lowered
        or "is not supported" in lowered
    ):
        return (
            f"Configured Gemini model '{model_name}' is unavailable during {stage}: {raw_msg}. "
            "Update GEMINI_MODEL in backend/.env to an available model (e.g., gemini-3.8-flash)."
        )

    return f"Gemini API error during {stage} (model='{model_name}'): {raw_msg}"


async def generate_content_with_retry(
    client: genai.Client,
    model: str,
    contents: Any,
    config: types.GenerateContentConfig,
    stage: str,
    retry_backoffs: Tuple[float, ...] = GEMINI_RETRY_BACKOFFS,
) -> Any:
    """
    Call Gemini `aio.models.generate_content` with exponential backoff retries (2s, 4s, 8s)
    on temporary overload (503) or rate-limit (429) errors.
    """
    max_retries = len(retry_backoffs)

    for attempt in range(max_retries + 1):
        try:
            return await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except genai_errors.APIError as exc:
            if is_transient_gemini_error(exc) and attempt < max_retries:
                delay = retry_backoffs[attempt]
                status_code = getattr(exc, "code", "unknown")
                logger.warning(
                    "Transient Gemini error (HTTP %s) during %s (model=%s). "
                    "Retrying in %.0fs (retry %d/%d)...",
                    status_code,
                    stage,
                    model,
                    delay,
                    attempt + 1,
                    max_retries,
                )
                await asyncio.sleep(delay)
                continue

            err_msg = format_gemini_api_error(
                exc,
                model_name=model,
                stage=stage,
                retries_attempted=attempt,
            )
            logger.error(err_msg)
            raise RuntimeError(err_msg) from exc
