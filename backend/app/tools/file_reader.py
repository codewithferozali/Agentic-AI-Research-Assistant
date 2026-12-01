import time
from pathlib import Path
from typing import Any, Dict

from pypdf import PdfReader

from app.config import get_settings
from app.models.schemas import ToolResult
from app.tools.base import BaseTool

ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
MAX_CHARS = 12000


class FileReaderTool(BaseTool):
    """Reads and extracts text from uploaded .txt, .md, .csv, .json, or .pdf files."""

    name = "file_reader"
    description = (
        "Read and extract text content from an uploaded document. "
        "Input: {'file_id': str, 'max_chars': int (optional)}"
    )

    async def execute(self, tool_input: Dict[str, Any]) -> ToolResult:
        start = time.perf_counter()
        settings = get_settings()

        file_id = str(tool_input.get("file_id", "")).strip()
        if not file_id:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="file_reader requires a non-empty 'file_id'.",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )

        # Prevent path traversal by resolving against upload_dir
        safe_name = Path(file_id).name
        target_path = (settings.upload_dir / safe_name).resolve()
        upload_root = settings.upload_dir.resolve()
        if not str(target_path).startswith(str(upload_root)) or not target_path.is_file():
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Uploaded file '{safe_name}' was not found.",
                error_type="file_error",
                duration_ms=round(elapsed, 2),
            )

        ext = target_path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )

        try:
            max_chars = int(tool_input.get("max_chars", MAX_CHARS))
            max_chars = max(500, min(max_chars, 30000))
        except (TypeError, ValueError):
            max_chars = MAX_CHARS

        try:
            if ext == ".pdf":
                reader = PdfReader(str(target_path))
                pages_text = [page.extract_text() or "" for page in reader.pages]
                content = "\n\n".join(pages_text).strip()
            else:
                content = target_path.read_text(encoding="utf-8", errors="replace").strip()
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Failed to read file '{safe_name}': {exc}",
                error_type="file_error",
                duration_ms=round(elapsed, 2),
            )

        elapsed = (time.perf_counter() - start) * 1000
        if not content:
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"File '{safe_name}' is empty or contains no extractable text.",
                error_type="empty_result",
                duration_ms=round(elapsed, 2),
            )

        truncated = len(content) > max_chars
        return ToolResult(
            success=True,
            tool=self.name,
            data={
                "file_id": safe_name,
                "char_count": len(content),
                "truncated": truncated,
                "content": content[:max_chars],
            },
            duration_ms=round(elapsed, 2),
        )
