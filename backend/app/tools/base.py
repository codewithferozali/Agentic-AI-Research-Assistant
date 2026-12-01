from abc import ABC, abstractmethod
from typing import Any, Dict

from app.models.schemas import ToolName, ToolResult


class BaseTool(ABC):
    """Abstract interface for all agent tools."""

    name: ToolName
    description: str

    @abstractmethod
    async def execute(self, tool_input: Dict[str, Any]) -> ToolResult:
        """Execute the tool with validated inputs and return a structured ToolResult."""
        raise NotImplementedError
