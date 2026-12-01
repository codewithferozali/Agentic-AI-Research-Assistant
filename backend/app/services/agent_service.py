import logging
import time
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

from app.agents.executor import ToolExecutor
from app.agents.observer import ObserverAgent
from app.agents.planner import PlannerAgent
from app.agents.report_generator import ReportGenerator
from app.config import get_settings
from app.models.schemas import (
    AgentRunRequest,
    AgentRunResponse,
    ExecutionPlan,
    RecoveryDecision,
    ToolExecutionRecord,
)

logger = logging.getLogger(__name__)


class AgentService:
    """Orchestrates the end-to-end Agentic AI Research Assistant workflow."""

    def __init__(
        self,
        planner: Optional[PlannerAgent] = None,
        executor: Optional[ToolExecutor] = None,
        observer: Optional[ObserverAgent] = None,
        report_generator: Optional[ReportGenerator] = None,
    ) -> None:
        self.planner = planner or PlannerAgent()
        self.executor = executor or ToolExecutor()
        self.observer = observer or ObserverAgent()
        self.report_generator = report_generator or ReportGenerator()

    async def generate_plan(
        self,
        goal: str,
        uploaded_file_id: Optional[str] = None,
        max_steps: Optional[int] = None,
    ) -> ExecutionPlan:
        return await self.planner.create_plan(
            goal=goal,
            uploaded_file_id=uploaded_file_id,
            max_steps=max_steps,
        )

    async def run_stream(self, request: AgentRunRequest) -> AsyncIterator[Dict[str, Any]]:
        """Execute the full agentic workflow and yield structured SSE event dicts."""
        settings = get_settings()
        run_id = str(uuid.uuid4())[:8]
        start_time = time.perf_counter()

        yield {
            "event": "run_started",
            "data": {"run_id": run_id, "goal": request.goal},
        }

        # 1. Goal Understanding & AI Planning
        plan = await self.generate_plan(
            goal=request.goal,
            uploaded_file_id=request.uploaded_file_id,
            max_steps=request.max_steps,
        )
        yield {
            "event": "plan_ready",
            "data": plan.model_dump(),
        }

        tool_logs: List[ToolExecutionRecord] = []
        recovery_decisions: List[RecoveryDecision] = []
        total_tool_calls = 0
        steps_succeeded = 0
        steps_failed = 0
        failure_injected_once = False

        # 2. Step-by-Step Execution, Observation & Recovery
        for step in plan.steps:
            if total_tool_calls >= settings.max_tool_calls:
                logger.warning("Run %s reached max_tool_calls=%d", run_id, settings.max_tool_calls)
                break

            yield {
                "event": "step_started",
                "data": step.model_dump(),
            }

            current_input = dict(step.tool_input)
            attempt = 1
            step_completed = False
            had_recovery = False

            while attempt <= settings.max_retries_per_step + 1:
                if total_tool_calls >= settings.max_tool_calls:
                    break

                total_tool_calls += 1
                should_inject = (
                    not failure_injected_once
                    and request.simulate_failure != "none"
                    and attempt == 1
                    and (
                        (request.simulate_failure in ("web_search_timeout", "empty_search_results") and step.tool == "web_search")
                        or (request.simulate_failure == "invalid_calculator_input" and step.tool == "calculator")
                    )
                )
                if should_inject:
                    failure_injected_once = True

                result = await self.executor.execute_step(
                    step=step,
                    tool_input_override=current_input,
                    simulate_failure=request.simulate_failure if should_inject else "none",
                    is_first_attempt=(attempt == 1),
                )

                if result.success:
                    status = "recovered" if had_recovery else "success"
                    record = ToolExecutionRecord(
                        step_id=step.step_id,
                        attempt=attempt,
                        tool=step.tool,
                        tool_input=current_input,
                        status=status,
                        output=result.data,
                        duration_ms=result.duration_ms,
                    )
                    tool_logs.append(record)
                    yield {"event": "tool_result", "data": record.model_dump()}
                    steps_succeeded += 1
                    step_completed = True
                    break

                # Failed attempt -> Observer evaluates & decides recovery
                should_retry, new_input, decision = await self.observer.evaluate_and_recover(
                    step=step,
                    goal=request.goal,
                    current_input=current_input,
                    result=result,
                    attempt=attempt,
                    max_retries=settings.max_retries_per_step,
                )

                record = ToolExecutionRecord(
                    step_id=step.step_id,
                    attempt=attempt,
                    tool=step.tool,
                    tool_input=current_input,
                    status="retrying" if should_retry else "failed",
                    error=result.error,
                    duration_ms=result.duration_ms,
                )
                tool_logs.append(record)
                yield {"event": "tool_result", "data": record.model_dump()}

                if decision is not None:
                    recovery_decisions.append(decision)
                    yield {"event": "recovery_decision", "data": decision.model_dump()}

                if should_retry and new_input is not None:
                    had_recovery = True
                    current_input = new_input
                    attempt += 1
                    continue

                break

            if not step_completed:
                steps_failed += 1

        # 3. Final Report Generation
        report = await self.report_generator.generate(
            plan=plan,
            tool_logs=tool_logs,
            recovery_decisions=recovery_decisions,
        )
        yield {"event": "report_ready", "data": report.model_dump()}

        total_duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        if steps_succeeded == 0 and steps_failed > 0:
            run_status = "failed"
        elif steps_failed > 0:
            run_status = "partial"
        else:
            run_status = "completed"

        response = AgentRunResponse(
            run_id=run_id,
            status=run_status,
            plan=plan,
            tool_logs=tool_logs,
            recovery_decisions=recovery_decisions,
            report=report,
            metrics={
                "total_steps": len(plan.steps),
                "steps_succeeded": steps_succeeded,
                "steps_failed": steps_failed,
                "total_tool_calls": total_tool_calls,
                "recovery_count": len(recovery_decisions),
                "total_duration_ms": total_duration_ms,
            },
        )
        yield {"event": "run_completed", "data": response.model_dump()}

    async def run(self, request: AgentRunRequest) -> AgentRunResponse:
        final_response: Optional[AgentRunResponse] = None
        async for event in self.run_stream(request):
            if event["event"] == "run_completed":
                final_response = AgentRunResponse(**event["data"])
        if final_response is None:
            raise RuntimeError("Agent workflow completed without producing a final response.")
        return final_response
