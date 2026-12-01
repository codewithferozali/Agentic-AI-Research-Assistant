import json
import logging
from typing import Optional

from google import genai
from google.genai import types

from app.agents.gemini_utils import generate_content_with_retry
from app.config import get_settings
from app.models.schemas import ExecutionPlan, PlanStep

logger = logging.getLogger(__name__)

PLANNER_SYSTEM_PROMPT = """You are the Planning Module of an Agentic AI Research Assistant.
Your job is to understand the user's natural-language goal, identify required information, and decompose the goal into a bounded sequence of actionable steps.

Available tools:
1. "web_search": Search the live web via Tavily.
   tool_input schema: {"query": "<concise search query>", "max_results": 5, "search_depth": "basic"}
2. "calculator": Evaluate mathematical expressions safely.
   tool_input schema: {"expression": "<valid arithmetic expression e.g. (120 - 95) / 95 * 100>"}
3. "file_reader": Read an uploaded document (ONLY use if uploaded_file_id is provided).
   tool_input schema: {"file_id": "<uploaded_file_id>"}

Rules:
- Return ONLY valid JSON matching this exact structure:
{
  "goal_understanding": "Clear 1-2 sentence summary of what the user wants to achieve.",
  "required_information": ["item 1", "item 2"],
  "planning_trace": [
    "Step 1 reasoning: ...",
    "Step 2 reasoning: ..."
  ],
  "steps": [
    {
      "step_id": 1,
      "title": "Short step title",
      "description": "What this step accomplishes",
      "tool": "web_search",
      "tool_input": {"query": "...", "max_results": 5, "search_depth": "basic"},
      "expected_output": "What information this step should yield"
    }
  ]
}
- Keep steps focused and bounded (between 1 and {max_steps} steps).
- Use "web_search" for up-to-date facts, news, or research.
- Use "calculator" whenever the goal involves arithmetic, percentages, totals, averages, or comparisons.
- Do NOT invent fake file_ids; only use "file_reader" when uploaded_file_id is provided.
- Keep planning_trace concise and transparent (no private chain-of-thought).
"""


class PlannerAgent:
    """Goal Understanding and AI Planning module powered by Google Gemini."""

    def __init__(self, client: Optional[genai.Client] = None) -> None:
        self._client = client

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        settings = get_settings()
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env.")
        return genai.Client(api_key=settings.gemini_api_key)

    async def create_plan(
        self,
        goal: str,
        uploaded_file_id: Optional[str] = None,
        max_steps: Optional[int] = None,
    ) -> ExecutionPlan:
        settings = get_settings()
        step_limit = max_steps or settings.max_steps
        client = self._get_client()

        user_prompt = f"User Goal: {goal}"
        if uploaded_file_id:
            user_prompt += f"\nUploaded File ID available for file_reader: {uploaded_file_id}"

        logger.info(
            "Generating execution plan with %s for goal=%r (max_steps=%d)",
            settings.gemini_model,
            goal,
            step_limit,
        )
        try:
            response = await generate_content_with_retry(
                client=client,
                model=settings.gemini_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=PLANNER_SYSTEM_PROMPT.replace("{max_steps}", str(step_limit)),
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
                stage="planning",
            )
        except RuntimeError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error during Gemini planning")
            raise RuntimeError(f"Gemini planning request failed: {exc}") from exc

        raw_content = response.text or "{}"
        try:
            parsed = json.loads(raw_content)
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse Gemini planner JSON: %s", raw_content[:300])
            raise RuntimeError(f"Gemini returned invalid JSON for execution plan: {exc}") from exc

        raw_steps = parsed.get("steps") or []
        bounded_steps = []
        for idx, step in enumerate(raw_steps[:step_limit], start=1):
            tool_name = step.get("tool", "web_search")
            if tool_name not in ("web_search", "calculator", "file_reader"):
                tool_name = "web_search"
            bounded_steps.append(
                PlanStep(
                    step_id=idx,
                    title=str(step.get("title", f"Step {idx}")),
                    description=str(step.get("description", "")),
                    tool=tool_name,
                    tool_input=dict(step.get("tool_input") or {}),
                    expected_output=str(step.get("expected_output", "")),
                )
            )

        if not bounded_steps:
            bounded_steps.append(
                PlanStep(
                    step_id=1,
                    title="Initial Web Research",
                    description="Search the web for information relevant to the user goal.",
                    tool="web_search",
                    tool_input={"query": goal[:120], "max_results": 5, "search_depth": "basic"},
                    expected_output="Relevant web sources and summaries.",
                )
            )

        return ExecutionPlan(
            goal=goal,
            goal_understanding=str(parsed.get("goal_understanding", goal)),
            required_information=[str(x) for x in (parsed.get("required_information") or [])],
            planning_trace=[str(x) for x in (parsed.get("planning_trace") or [])],
            steps=bounded_steps,
        )
