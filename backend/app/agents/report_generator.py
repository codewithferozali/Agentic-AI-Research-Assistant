import json
import logging
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from app.agents.gemini_utils import generate_content_with_retry
from app.config import get_settings
from app.models.schemas import (
    ExecutionPlan,
    FinalReport,
    RecoveryDecision,
    SourceCitation,
    ToolExecutionRecord,
)

logger = logging.getLogger(__name__)

REPORT_SYSTEM_PROMPT = """You are the Final Report Generator for an Agentic AI Research Assistant.
Synthesize the execution plan, actual tool outputs, and recovery decisions into an accurate, grounded report.

Rules:
- Only cite facts, numbers, and URLs that actually appear in the provided tool outputs.
- Never fabricate sources or hide errors/recoveries.
- Return ONLY valid JSON matching this schema:
{
  "task_summary": "Concise executive summary of what was accomplished.",
  "findings": ["Finding 1 with specific facts/numbers", "Finding 2", "..."],
  "errors_and_limitations": ["Any errors encountered, how they were recovered, or remaining gaps."]
}
"""


class ReportGenerator:
    """Generates structured JSON and Markdown final reports powered by Google Gemini."""

    def __init__(self, client: Optional[genai.Client] = None) -> None:
        self._client = client

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        settings = get_settings()
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env.")
        return genai.Client(api_key=settings.gemini_api_key)

    @staticmethod
    def _extract_sources(tool_logs: List[ToolExecutionRecord]) -> List[SourceCitation]:
        seen_urls: set[str] = set()
        sources: List[SourceCitation] = []
        for record in tool_logs:
            if record.tool == "web_search" and record.output and record.status in ("success", "recovered"):
                for item in record.output.get("results", []):
                    url = item.get("url", "").strip()
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        sources.append(
                            SourceCitation(
                                title=item.get("title", "Source"),
                                url=url,
                                snippet=(item.get("content") or "")[:240],
                            )
                        )
        return sources

    @staticmethod
    def _build_execution_steps_summary(
        plan: ExecutionPlan, tool_logs: List[ToolExecutionRecord]
    ) -> List[Dict[str, Any]]:
        latest_by_step: Dict[int, ToolExecutionRecord] = {}
        for rec in tool_logs:
            latest_by_step[rec.step_id] = rec

        steps_summary = []
        for step in plan.steps:
            rec = latest_by_step.get(step.step_id)
            steps_summary.append(
                {
                    "step_id": step.step_id,
                    "title": step.title,
                    "tool": step.tool,
                    "status": rec.status if rec else "pending",
                    "attempts": rec.attempt if rec else 0,
                    "duration_ms": rec.duration_ms if rec else 0.0,
                }
            )
        return steps_summary

    @staticmethod
    def _render_markdown(
        goal: str,
        task_summary: str,
        execution_steps: List[Dict[str, Any]],
        findings: List[str],
        sources: List[SourceCitation],
        errors_and_limitations: List[str],
    ) -> str:
        lines: List[str] = [
            f"# Research Report: {goal}",
            "",
            "## 1. Task Summary",
            task_summary,
            "",
            "## 2. Execution Steps",
        ]
        for step in execution_steps:
            lines.append(
                f"- **Step {step['step_id']}: {step['title']}** "
                f"(Tool: `{step['tool']}`, Status: `{step['status']}`, "
                f"Attempts: {step['attempts']}, Duration: {step['duration_ms']:.1f} ms)"
            )

        lines.extend(["", "## 3. Key Findings"])
        if findings:
            for item in findings:
                lines.append(f"- {item}")
        else:
            lines.append("- No findings were produced due to tool execution failures.")

        lines.extend(["", "## 4. Sources"])
        if sources:
            for idx, src in enumerate(sources, start=1):
                lines.append(f"{idx}. [{src.title}]({src.url})")
        else:
            lines.append("- No external web sources were cited.")

        lines.extend(["", "## 5. Errors, Recoveries & Limitations"])
        if errors_and_limitations:
            for err in errors_and_limitations:
                lines.append(f"- {err}")
        else:
            lines.append("- None. All steps completed cleanly without errors.")

        return "\n".join(lines)

    async def generate(
        self,
        plan: ExecutionPlan,
        tool_logs: List[ToolExecutionRecord],
        recovery_decisions: List[RecoveryDecision],
    ) -> FinalReport:
        sources = self._extract_sources(tool_logs)
        execution_steps = self._build_execution_steps_summary(plan, tool_logs)

        compact_logs = [
            {
                "step_id": rec.step_id,
                "attempt": rec.attempt,
                "tool": rec.tool,
                "status": rec.status,
                "output": rec.output,
                "error": rec.error,
            }
            for rec in tool_logs
        ]
        compact_recoveries = [
            {
                "step_id": dec.step_id,
                "detected_issue": dec.detected_issue,
                "action_taken": dec.action_taken,
                "recovered": dec.recovered,
                "details": dec.details,
            }
            for dec in recovery_decisions
        ]

        client = self._get_client()
        settings = get_settings()
        payload = {
            "goal": plan.goal,
            "goal_understanding": plan.goal_understanding,
            "tool_logs": compact_logs,
            "recovery_decisions": compact_recoveries,
        }

        try:
            response = await generate_content_with_retry(
                client=client,
                model=settings.gemini_model,
                contents=json.dumps(payload, default=str)[:24000],
                config=types.GenerateContentConfig(
                    system_instruction=REPORT_SYSTEM_PROMPT,
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
                stage="report generation",
            )
            parsed = json.loads(response.text or "{}")
        except RuntimeError:
            raise
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse Gemini report JSON: %s", exc)
            raise RuntimeError(f"Gemini returned invalid JSON for final report: {exc}") from exc
        except Exception as exc:
            logger.exception("Unexpected error during Gemini report generation")
            raise RuntimeError(f"Gemini report generation failed: {exc}") from exc

        task_summary = str(parsed.get("task_summary", plan.goal_understanding))
        findings = [str(f) for f in (parsed.get("findings") or [])]
        errors_and_limitations = [str(e) for e in (parsed.get("errors_and_limitations") or [])]

        # Ensure every actual recovery/failure is explicitly reflected
        for dec in recovery_decisions:
            summary_note = (
                f"Step {dec.step_id}: {dec.detected_issue} -> "
                f"{dec.action_taken} ({'Recovered' if dec.recovered else 'Unresolved'}). {dec.details}"
            )
            if not any(dec.action_taken in existing for existing in errors_and_limitations):
                errors_and_limitations.append(summary_note)

        markdown = self._render_markdown(
            goal=plan.goal,
            task_summary=task_summary,
            execution_steps=execution_steps,
            findings=findings,
            sources=sources,
            errors_and_limitations=errors_and_limitations,
        )

        return FinalReport(
            goal=plan.goal,
            task_summary=task_summary,
            execution_steps=execution_steps,
            findings=findings,
            sources=sources,
            errors_and_limitations=errors_and_limitations,
            markdown_report=markdown,
        )
