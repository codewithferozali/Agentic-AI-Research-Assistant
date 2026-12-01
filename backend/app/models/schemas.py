from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

ToolName = Literal["web_search", "calculator", "file_reader"]
StepStatus = Literal["pending", "running", "retrying", "success", "failed", "recovered"]
FailureInjectionMode = Literal[
    "none",
    "web_search_timeout",
    "invalid_calculator_input",
    "empty_search_results",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentPlanRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=2000, description="Natural-language research goal")
    uploaded_file_id: Optional[str] = Field(
        default=None,
        description="Optional identifier of an uploaded document available to file_reader",
    )

    @field_validator("goal")
    @classmethod
    def goal_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Goal cannot be empty or whitespace.")
        return cleaned


class AgentRunRequest(AgentPlanRequest):
    simulate_failure: FailureInjectionMode = Field(
        default="none",
        description="Optional deliberately induced failure mode to demonstrate recovery.",
    )
    max_steps: Optional[int] = Field(default=None, ge=1, le=12)


class PlanStep(BaseModel):
    step_id: int = Field(..., ge=1)
    title: str
    description: str
    tool: ToolName
    tool_input: Dict[str, Any]
    expected_output: str


class ExecutionPlan(BaseModel):
    goal: str
    goal_understanding: str
    required_information: List[str] = Field(default_factory=list)
    planning_trace: List[str] = Field(default_factory=list)
    steps: List[PlanStep] = Field(default_factory=list)


class ToolResult(BaseModel):
    success: bool
    tool: ToolName
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_type: Optional[str] = None  # timeout | invalid_input | empty_result | api_error | file_error
    duration_ms: float = 0.0


class ToolExecutionRecord(BaseModel):
    step_id: int
    attempt: int
    tool: ToolName
    tool_input: Dict[str, Any]
    status: StepStatus
    output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: float
    timestamp: str = Field(default_factory=utc_now_iso)


class RecoveryDecision(BaseModel):
    step_id: int
    attempt: int
    detected_issue: str
    action_taken: str
    recovered: bool
    new_tool_input: Optional[Dict[str, Any]] = None
    details: str
    timestamp: str = Field(default_factory=utc_now_iso)


class SourceCitation(BaseModel):
    title: str
    url: str
    snippet: Optional[str] = None


class FinalReport(BaseModel):
    goal: str
    task_summary: str
    execution_steps: List[Dict[str, Any]] = Field(default_factory=list)
    findings: List[str] = Field(default_factory=list)
    sources: List[SourceCitation] = Field(default_factory=list)
    errors_and_limitations: List[str] = Field(default_factory=list)
    markdown_report: str
    generated_at: str = Field(default_factory=utc_now_iso)


class AgentRunResponse(BaseModel):
    run_id: str
    status: Literal["completed", "partial", "failed"]
    plan: ExecutionPlan
    tool_logs: List[ToolExecutionRecord] = Field(default_factory=list)
    recovery_decisions: List[RecoveryDecision] = Field(default_factory=list)
    report: FinalReport
    metrics: Dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    gemini_configured: bool
    tavily_configured: bool
    model: str
    tools_available: List[str]
