import httpx
import pytest

from app.config import get_settings
from app.tools.calculator import CalculatorTool
from app.tools.file_reader import FileReaderTool
from app.tools.web_search import WebSearchTool


@pytest.mark.asyncio
async def test_calculator_valid_expressions():
    calc = CalculatorTool()
    res1 = await calc.execute({"expression": "(1250 - 980) / 980 * 100"})
    assert res1.success is True
    assert res1.data is not None
    assert abs(res1.data["result"] - 27.55102) < 1e-4

    res2 = await calc.execute({"expression": "sqrt(144) + 2**3"})
    assert res2.success is True
    assert res2.data["result"] == 20


@pytest.mark.asyncio
async def test_calculator_invalid_inputs():
    calc = CalculatorTool()

    empty = await calc.execute({"expression": ""})
    assert empty.success is False
    assert empty.error_type == "invalid_input"

    div_zero = await calc.execute({"expression": "10 / 0"})
    assert div_zero.success is False
    assert div_zero.error_type == "invalid_input"
    assert "Division by zero" in (div_zero.error or "")

    unsafe = await calc.execute({"expression": "__import__('os').system('echo hi')"})
    assert unsafe.success is False
    assert unsafe.error_type == "invalid_input"


@pytest.mark.asyncio
async def test_web_search_empty_query():
    tool = WebSearchTool()
    res = await tool.execute({"query": "   "})
    assert res.success is False
    assert res.error_type == "invalid_input"


@pytest.mark.asyncio
async def test_web_search_timeout_handling(monkeypatch):
    class TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            raise httpx.TimeoutException("Request timed out")

    monkeypatch.setattr("app.tools.web_search.httpx.AsyncClient", TimeoutClient)
    tool = WebSearchTool()
    res = await tool.execute({"query": "AI developments"})
    assert res.success is False
    assert res.error_type == "timeout"
    assert "timed out" in (res.error or "").lower()


@pytest.mark.asyncio
async def test_web_search_induced_failure_modes():
    tool = WebSearchTool()
    res_timeout = await tool.execute({"query": "AI", "_simulate_failure": "web_search_timeout"})
    assert res_timeout.success is False
    assert res_timeout.error_type == "timeout"

    res_empty = await tool.execute({"query": "AI", "_simulate_failure": "empty_search_results"})
    assert res_empty.success is False
    assert res_empty.error_type == "empty_result"


@pytest.mark.asyncio
async def test_file_reader_reads_and_validates():
    settings = get_settings()
    sample_file = settings.upload_dir / "test_sample.txt"
    sample_file.write_text("Quarterly AI revenue grew from $120M to $156M.", encoding="utf-8")

    try:
        reader = FileReaderTool()
        ok = await reader.execute({"file_id": "test_sample.txt"})
        assert ok.success is True
        assert "156M" in ok.data["content"]

        missing = await reader.execute({"file_id": "does_not_exist.txt"})
        assert missing.success is False
        assert missing.error_type == "file_error"
    finally:
        sample_file.unlink(missing_ok=True)
