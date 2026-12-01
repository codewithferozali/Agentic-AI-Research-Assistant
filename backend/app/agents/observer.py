import asyncio
import json
import logging
import re
from typing import Any, Dict, Optional, Tuple

from google import genai
from google.genai import types

from app.agents.gemini_utils import generate_content_with_retry
from app.config import get_settings
from app.models.schemas import PlanStep, RecoveryDecision, ToolResult

logger = logging.getLogger(__name__)


class ObserverAgent:
    """Observes tool outputs, detects errors, and decides retry/recovery strategies."""

    def __init__(self, client: Optional[genai.Client] = None) -> None:
        self._client = client

    def _get_client(self) -> Optional[genai.Client]:
        if self._client is not None:
            return self._client
        settings = get_settings()
        if not settings.gemini_api_key:
            return None
        return genai.Client(api_key=settings.gemini_api_key)

    async def _reformulate_search_query(self, original_query: str, goal: str, error: str) -> str:
        client = self._get_client()
        if client is not None:
            try:
                settings = get_settings()
                response = await generate_content_with_retry(
                    client=client,
                    model=settings.gemini_model,
                    contents=(
                        f"Goal: {goal}\nOriginal query: {original_query}\n"
                        f"Error: {error}\nProvide a cleaner, broader search query."
                    ),
                    config=types.GenerateContentConfig(
                        system_instruction=(
                            "You fix failed web search queries. Return ONLY JSON: "
                            '{"query": "<broader, concise, high-signal search query>"}'
                        ),
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                    stage="query reformulation",
                )
                data = json.loads(response.text or "{}")
                new_query = str(data.get("query", "")).strip()
                if new_query:
                    return new_query
            except (RuntimeError, json.JSONDecodeError, Exception) as exc:
                logger.warning("Gemini query reformulation failed, using deterministic fallback: %s", exc)

        # Deterministic fallback: strip quotes/special chars and keep top keywords
        cleaned = re.sub(r"[^\w\s-]", " ", original_query).strip()
        words = cleaned.split()
        return " ".join(words[:6]) if words else goal[:80]

    async def _repair_calculator_expression(self, bad_expr: str, step: PlanStep, error: str) -> str:
        client = self._get_client()
        if client is not None:
            try:
                settings = get_settings()
                response = await generate_content_with_retry(
                    client=client,
                    model=settings.gemini_model,
                    contents=(
                        f"Step description: {step.description}\n"
                        f"Invalid expression: {bad_expr}\nError: {error}"
                    ),
                    config=types.GenerateContentConfig(
                        system_instruction=(
                            "You fix invalid mathematical expressions for a Python AST calculator. "
                            "Allowed: numbers, +, -, *, /, //, %, **, parentheses, sqrt, abs, round, min, max. "
                            'Return ONLY JSON: {"expression": "<valid expression>"}'
                        ),
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                    stage="expression repair",
                )
                data = json.loads(response.text or "{}")
                fixed = str(data.get("expression", "")).strip()
                if fixed:
                    return fixed
            except (RuntimeError, json.JSONDecodeError, Exception) as exc:
                logger.warning("Gemini expression repair failed, using deterministic fallback: %s", exc)

        # Deterministic fallback: strip non-math characters and duplicate operators
        cleaned = re.sub(r"[^0-9+\-*/().%\s]", "", bad_expr)
        cleaned = re.sub(r"([+\-*/])\s*([+\-*/])+", r"\1", cleaned).strip()
        return cleaned or "0"

    async def evaluate_and_recover(
        self,
        step: PlanStep,
        goal: str,
        current_input: Dict[str, Any],
        result: ToolResult,
        attempt: int,
        max_retries: int,
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[RecoveryDecision]]:
        """
        Inspect a ToolResult.
        Returns (should_retry, new_tool_input, recovery_decision).
        """
        if result.success:
            return False, None, None

        error_msg = result.error or "Unknown tool execution error"
        error_type = result.error_type or "api_error"

        # Retries exhausted -> abort step gracefully
        if attempt > max_retries:
            decision = RecoveryDecision(
                step_id=step.step_id,
                attempt=attempt,
                detected_issue=f"[{error_type}] {error_msg}",
                action_taken="graceful_abort_step",
                recovered=False,
                new_tool_input=None,
                details=(
                    f"Exhausted {max_retries} retry attempts for step {step.step_id} ({step.tool}). "
                    "Continuing workflow and documenting the limitation in the final report."
                ),
            )
            return False, None, decision

        # Recoverable failure strategies by tool and error type
        if step.tool == "web_search":
            if error_type in ("timeout", "api_error"):
                backoff_sec = 0.5 * attempt
                await asyncio.sleep(backoff_sec)
                new_input = {
                    "query": str(current_input.get("query", goal[:100])).strip(),
                    "max_results": min(int(current_input.get("max_results", 5)), 5),
                    "search_depth": "basic",
                }
                decision = RecoveryDecision(
                    step_id=step.step_id,
                    attempt=attempt,
                    detected_issue=f"[{error_type}] {error_msg}",
                    action_taken="retry_with_backoff_and_basic_depth",
                    recovered=True,
                    new_tool_input=new_input,
                    details=(
                        f"Waited {backoff_sec:.1f}s and retried Tavily search with "
                        "search_depth='basic' to mitigate timeout/API error."
                    ),
                )
                return True, new_input, decision

            if error_type in ("empty_result", "invalid_input"):
                orig_query = str(current_input.get("query", goal[:100]))
                refined_query = await self._reformulate_search_query(orig_query, goal, error_msg)
                new_input = {
                    "query": refined_query,
                    "max_results": 5,
                    "search_depth": "basic",
                }
                decision = RecoveryDecision(
                    step_id=step.step_id,
                    attempt=attempt,
                    detected_issue=f"[{error_type}] {error_msg}",
                    action_taken="retry_with_reformulated_query",
                    recovered=True,
                    new_tool_input=new_input,
                    details=f"Reformulated search query from '{orig_query}' to '{refined_query}'.",
                )
                return True, new_input, decision

        if step.tool == "calculator" and error_type == "invalid_input":
            bad_expr = str(current_input.get("expression", ""))
            repaired_expr = await self._repair_calculator_expression(bad_expr, step, error_msg)
            new_input = {"expression": repaired_expr}
            decision = RecoveryDecision(
                step_id=step.step_id,
                attempt=attempt,
                detected_issue=f"[{error_type}] {error_msg}",
                action_taken="repair_calculator_expression",
                recovered=True,
                new_tool_input=new_input,
                details=f"Repaired expression from '{bad_expr}' to '{repaired_expr}'.",
            )
            return True, new_input, decision

        # Non-recoverable error (e.g., missing uploaded file)
        decision = RecoveryDecision(
            step_id=step.step_id,
            attempt=attempt,
            detected_issue=f"[{error_type}] {error_msg}",
            action_taken="graceful_abort_step",
            recovered=False,
            new_tool_input=None,
            details=f"Error '{error_type}' on {step.tool} is non-recoverable; skipping step gracefully.",
        )
        return False, None, decision
