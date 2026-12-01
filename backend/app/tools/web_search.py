import logging
import time
from typing import Any, Dict

import httpx

from app.config import get_settings
from app.models.schemas import ToolResult
from app.tools.base import BaseTool

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class WebSearchTool(BaseTool):
    """Real web search tool powered by the Tavily Search API."""

    name = "web_search"
    description = (
        "Search the web for up-to-date information using Tavily. "
        "Input: {'query': str, 'max_results': int (optional, 1-10), 'search_depth': 'basic'|'advanced' (optional)}"
    )

    async def execute(self, tool_input: Dict[str, Any]) -> ToolResult:
        start = time.perf_counter()
        settings = get_settings()

        # Optional deliberately induced failure for testing/demo recovery
        induced_failure = tool_input.get("_simulate_failure")
        if induced_failure == "web_search_timeout":
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="Simulated Tavily API timeout after 15.0s (deliberately induced failure).",
                error_type="timeout",
                duration_ms=round(elapsed, 2),
            )
        if induced_failure == "empty_search_results":
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="Web search returned 0 results (deliberately induced empty result).",
                error_type="empty_result",
                duration_ms=round(elapsed, 2),
            )

        query = str(tool_input.get("query", "")).strip()
        if not query:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="Web search query cannot be empty.",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )

        if not settings.tavily_api_key:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="TAVILY_API_KEY is not configured in backend environment.",
                error_type="api_error",
                duration_ms=round(elapsed, 2),
            )

        try:
            max_results = int(tool_input.get("max_results", 5))
            max_results = max(1, min(max_results, 10))
        except (TypeError, ValueError):
            max_results = 5

        search_depth = tool_input.get("search_depth", "basic")
        if search_depth not in ("basic", "advanced"):
            search_depth = "basic"

        payload = {
            "api_key": settings.tavily_api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
            "include_answer": True,
        }

        try:
            async with httpx.AsyncClient(timeout=settings.tool_timeout_seconds) as client:
                response = await client.post(TAVILY_SEARCH_URL, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.warning("Tavily search timeout for query=%r: %s", query, exc)
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Web search timed out after {settings.tool_timeout_seconds}s.",
                error_type="timeout",
                duration_ms=round(elapsed, 2),
            )
        except httpx.HTTPStatusError as exc:
            elapsed = (time.perf_counter() - start) * 1000
            status_code = exc.response.status_code
            logger.warning("Tavily HTTP %s for query=%r", status_code, query)
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Tavily API returned HTTP {status_code}: {exc.response.text[:200]}",
                error_type="api_error",
                duration_ms=round(elapsed, 2),
            )
        except httpx.RequestError as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.warning("Tavily network error for query=%r: %s", query, exc)
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Network error contacting Tavily API: {exc}",
                error_type="api_error",
                duration_ms=round(elapsed, 2),
            )

        raw_results = data.get("results") or []
        results = [
            {
                "title": item.get("title", "Untitled"),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": item.get("score"),
            }
            for item in raw_results
        ]

        elapsed = (time.perf_counter() - start) * 1000
        if not results:
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"No search results found for query: '{query}'.",
                error_type="empty_result",
                duration_ms=round(elapsed, 2),
            )

        return ToolResult(
            success=True,
            tool=self.name,
            data={
                "query": query,
                "answer": data.get("answer"),
                "results": results,
                "result_count": len(results),
            },
            duration_ms=round(elapsed, 2),
        )
