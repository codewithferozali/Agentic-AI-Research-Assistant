import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors as genai_errors
from google.genai import types

from app.agents.gemini_utils import GEMINI_RETRY_BACKOFFS, generate_content_with_retry
from app.agents.report_generator import ReportGenerator
from app.models.schemas import ExecutionPlan, PlanStep, ToolExecutionRecord


def _make_api_error(code: int, message: str) -> genai_errors.APIError:
    return genai_errors.APIError(code, {"error": {"message": message}})


def _make_fake_client(side_effects):
    generate_mock = AsyncMock(side_effect=side_effects)
    return SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_mock))), generate_mock


@pytest.mark.asyncio
async def test_gemini_503_recovers_with_exponential_backoff(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)

    monkeypatch.setattr("app.agents.gemini_utils.asyncio.sleep", fake_sleep)

    ok_response = SimpleNamespace(text='{"status": "ok"}')
    client, gen_mock = _make_fake_client([
        _make_api_error(503, "This model is currently experiencing high demand. Please try again later."),
        _make_api_error(503, "This model is currently experiencing high demand. Please try again later."),
        ok_response,
    ])

    result = await generate_content_with_retry(
        client=client,
        model="gemini-3.8-flash",
        contents="test prompt",
        config=types.GenerateContentConfig(temperature=0.2),
        stage="planning",
    )

    assert result is ok_response
    assert gen_mock.await_count == 3
    assert sleep_calls == [2.0, 4.0]


@pytest.mark.asyncio
async def test_gemini_429_recovers_on_third_retry(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)

    monkeypatch.setattr("app.agents.gemini_utils.asyncio.sleep", fake_sleep)

    ok_response = SimpleNamespace(text='{"status": "ok"}')
    client, gen_mock = _make_fake_client([
        _make_api_error(429, "Rate limit exceeded"),
        _make_api_error(429, "Rate limit exceeded"),
        _make_api_error(429, "Rate limit exceeded"),
        ok_response,
    ])

    result = await generate_content_with_retry(
        client=client,
        model="gemini-3.8-flash",
        contents="test prompt",
        config=types.GenerateContentConfig(temperature=0.2),
        stage="report generation",
    )

    assert result is ok_response
    assert gen_mock.await_count == 4
    assert sleep_calls == list(GEMINI_RETRY_BACKOFFS)  # [2.0, 4.0, 8.0]


@pytest.mark.asyncio
async def test_gemini_503_exhausts_retries_and_raises_clear_error(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)

    monkeypatch.setattr("app.agents.gemini_utils.asyncio.sleep", fake_sleep)

    overload = _make_api_error(503, "This model is currently experiencing high demand. Please try again later.")
    client, gen_mock = _make_fake_client([overload, overload, overload, overload])

    with pytest.raises(RuntimeError) as exc_info:
        await generate_content_with_retry(
            client=client,
            model="gemini-3.8-flash",
            contents="test prompt",
            config=types.GenerateContentConfig(temperature=0.2),
            stage="planning",
        )

    assert gen_mock.await_count == 4
    assert sleep_calls == [2.0, 4.0, 8.0]
    msg = str(exc_info.value)
    assert "high demand" in msg.lower()
    assert "3 retry attempt(s)" in msg


@pytest.mark.asyncio
async def test_gemini_404_does_not_retry(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)

    monkeypatch.setattr("app.agents.gemini_utils.asyncio.sleep", fake_sleep)

    not_found = _make_api_error(404, "models/gemini-2.5-flash is no longer available to new users.")
    client, gen_mock = _make_fake_client([not_found])

    with pytest.raises(RuntimeError) as exc_info:
        await generate_content_with_retry(
            client=client,
            model="gemini-2.5-flash",
            contents="test prompt",
            config=types.GenerateContentConfig(temperature=0.2),
            stage="planning",
        )

    assert gen_mock.await_count == 1
    assert sleep_calls == []
    assert "GEMINI_MODEL" in str(exc_info.value)


@pytest.mark.asyncio
async def test_report_generator_retries_503_without_restarting_workflow(monkeypatch):
    sleep_calls = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)

    monkeypatch.setattr("app.agents.gemini_utils.asyncio.sleep", fake_sleep)

    plan = ExecutionPlan(
        goal="Compute 10 + 5",
        goal_understanding="Add 10 and 5",
        required_information=["sum"],
        planning_trace=["1. Calculate 10 + 5"],
        steps=[
            PlanStep(
                step_id=1,
                title="Add numbers",
                description="Compute 10 + 5",
                tool="calculator",
                tool_input={"expression": "10 + 5"},
                expected_output="15",
            )
        ],
    )
    tool_logs = [
        ToolExecutionRecord(
            step_id=1,
            attempt=1,
            tool="calculator",
            tool_input={"expression": "10 + 5"},
            status="success",
            output={"expression": "10 + 5", "result": 15, "formatted_result": "15"},
            duration_ms=1.2,
        )
    ]

    report_json = json.dumps({
        "task_summary": "Computed 10 + 5 = 15.",
        "findings": ["The sum of 10 and 5 is 15."],
        "errors_and_limitations": [],
    })
    client, gen_mock = _make_fake_client([
        _make_api_error(503, "This model is currently experiencing high demand. Please try again later."),
        SimpleNamespace(text=report_json),
    ])

    generator = ReportGenerator(client=client)
    report = await generator.generate(plan=plan, tool_logs=tool_logs, recovery_decisions=[])

    assert gen_mock.await_count == 2
    assert sleep_calls == [2.0]
    assert "15" in report.task_summary
    assert report.execution_steps[0]["status"] == "success"
