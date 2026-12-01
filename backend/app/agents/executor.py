import logging
from typing import Any, Dict, Optional

from app.models.schemas import FailureInjectionMode, PlanStep, ToolName, ToolResult
from app.tools.base import BaseTool
from app.tools.calculator import CalculatorTool
from app.tools.file_reader import FileReaderTool
from app.tools.web_search import WebSearchTool

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Selects and executes registered tools for each plan step."""

    def __init__(self) -> None:
        self._tools: Dict[ToolName, BaseTool] = {
            "web_search": WebSearchTool(),
            "calculator": CalculatorTool(),
            "file_reader": FileReaderTool(),
        }

    @property
    def available_tools(self) -> list[str]:
        return list(self._tools.keys())

    async def execute_step(
        self,
        step: PlanStep,
        tool_input_override: Optional[Dict[str, Any]] = None,
        simulate_failure: FailureInjectionMode = "none",
        is_first_attempt: bool = True,
    ) -> ToolResult:
        tool = self._tools.get(step.tool)
        if tool is None:
            return ToolResult(
                success=False,
                tool=step.tool,
                error=f"Unknown tool '{step.tool}'.",
                error_type="invalid_input",
                duration_ms=0.0,
            )

        effective_input = dict(tool_input_override if tool_input_override is not None else step.tool_input)

        # Apply deliberately induced failure only on the first attempt of the matching tool
        if is_first_attempt and simulate_failure != "none":
            if simulate_failure in ("web_search_timeout", "empty_search_results") and step.tool == "web_search":
                effective_input["_simulate_failure"] = simulate_failure
            elif simulate_failure == "invalid_calculator_input" and step.tool == "calculator":
                effective_input["expression"] = "invalid_syntax(100 + * 5)"

        logger.info("Executing step=%d tool=%s input=%s", step.step_id, step.tool, effective_input)
        return await tool.execute(effective_input)
