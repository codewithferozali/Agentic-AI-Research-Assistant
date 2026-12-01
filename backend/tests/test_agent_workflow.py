from typing import Any, Dict, Optional
from unittest.mock import AsyncMock

import pytest

from app.agents.executor import ToolExecutor
from app.agents.observer import ObserverAgent
from app.models.schemas import (
    AgentRunRequest,
    ExecutionPlan,
    FinalReport,
    PlanStep,
    ToolResult,
)
from app.services.agent_service import AgentService


class StubPlanner:
    def __init__(self, plan: ExecutionPlan) -> None:
        self._plan = plan

    async def create_plan(self, goal: str, uploaded_file_id: Optional[str] = None, max_steps: Optional[int] = None) -> ExecutionPlan:
        return self._plan


class StubReportGenerator:
    async def generate(self, plan, tool_logs, recovery_decisions) -> FinalReport:
        findings = [f"Step {r.step_id} ({r.tool}) -> {r.status}" for r in tool_logs if r.status in ("success", "recovered")]
        errors = [f"Step {d.step_id}: {d.action_taken}" for d in recovery_decisions]
        return FinalReport(
            goal=plan.goal,
            task_summary=f"Completed {len(findings)} steps for goal: {plan.goal}",
            execution_steps=[],
            findings=findings,
            sources=[],
            errors_and_limitations=errors,
            markdown_report=f"# Report\n\n{findings}",
        )


@pytest.mark.asyncio
async def test_multi_step_workflow_with_recovery(monkeypatch):
    """Tests a multi-step plan (web_search + calculator) with induced web_search_timeout and automatic recovery."""
    plan = ExecutionPlan(
        goal="Find AI market growth and calculate percentage increase from 100 to 135",
        goal_understanding="Search AI market growth and compute percentage increase.",
        required_information=["AI market growth", "Percentage increase"],
        planning_trace=["1. Search web for AI market growth", "2. Calculate (135-100)/100*100"],
        steps=[
            PlanStep(
                step_id=1,
                title="Search AI growth",
                description="Query web for AI market growth",
                tool="web_search",
                tool_input={"query": "AI market growth 2026", "max_results": 3},
                expected_output="Web articles",
            ),
            PlanStep(
                step_id=2,
                title="Calculate percentage increase",
                description="Compute (135 - 100) / 100 * 100",
                tool="calculator",
                tool_input={"expression": "(135 - 100) / 100 * 100"},
                expected_output="35%",
            ),
        ],
    )

    executor = ToolExecutor()

    async def fake_web_search(tool_input: Dict[str, Any]) -> ToolResult:
        if tool_input.get("_simulate_failure") == "web_search_timeout":
            return ToolResult(
                success=False,
                tool="web_search",
                error="Simulated timeout",
                error_type="timeout",
                duration_ms=5.0,
            )
        return ToolResult(
            success=True,
            tool="web_search",
            data={"query": tool_input["query"], "results": [{"title": "AI Report", "url": "https://example.com", "content": "Growing fast"}], "result_count": 1},
            duration_ms=10.0,
        )

    monkeypatch.setattr(executor._tools["web_search"], "execute", fake_web_search)

    observer = ObserverAgent(client=None)
    monkeypatch.setattr(observer, "_get_client", lambda: None)

    service = AgentService(
        planner=StubPlanner(plan),
        executor=executor,
        observer=observer,
        report_generator=StubReportGenerator(),
    )

    response = await service.run(
        AgentRunRequest(goal=plan.goal, simulate_failure="web_search_timeout")
    )

    assert response.status == "completed"
    assert response.metrics["steps_succeeded"] == 2
    assert response.metrics["recovery_count"] == 1
    assert response.recovery_decisions[0].recovered is True
    assert response.recovery_decisions[0].action_taken == "retry_with_backoff_and_basic_depth"
    assert any(log.tool == "calculator" and log.output["result"] == 35 for log in response.tool_logs)


@pytest.mark.asyncio
async def test_invalid_calculator_recovery(monkeypatch):
    """Tests recovery when calculator receives invalid syntax on first attempt."""
    plan = ExecutionPlan(
        goal="Calculate 25 * 4",
        goal_understanding="Compute 25 * 4",
        required_information=["Product"],
        planning_trace=["1. Run calculator"],
        steps=[
            PlanStep(
                step_id=1,
                title="Multiply",
                description="Multiply 25 by 4",
                tool="calculator",
                tool_input={"expression": "25 * 4"},
                expected_output="100",
            )
        ],
    )

    observer = ObserverAgent(client=None)
    monkeypatch.setattr(observer, "_get_client", lambda: None)
    monkeypatch.setattr(observer, "_repair_calculator_expression", AsyncMock(return_value="25 * 4"))

    service = AgentService(
        planner=StubPlanner(plan),
        executor=ToolExecutor(),
        observer=observer,
        report_generator=StubReportGenerator(),
    )

    response = await service.run(
        AgentRunRequest(goal=plan.goal, simulate_failure="invalid_calculator_input")
    )

    assert response.status == "completed"
    assert response.metrics["recovery_count"] == 1
    assert response.recovery_decisions[0].action_taken == "repair_calculator_expression"
    assert response.tool_logs[-1].status == "recovered"
    assert response.tool_logs[-1].output["result"] == 100
