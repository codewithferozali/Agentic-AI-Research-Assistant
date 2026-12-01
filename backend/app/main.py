import json
import logging
import uuid
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.models.schemas import (
    AgentPlanRequest,
    AgentRunRequest,
    AgentRunResponse,
    ExecutionPlan,
    HealthResponse,
)
from app.services.agent_service import AgentService
from app.tools.file_reader import ALLOWED_EXTENSIONS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="Agentic AI Research Assistant API",
    description="Autonomous multi-step AI research agent with planning, tool execution, error recovery, and structured reporting.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent_service = AgentService()


@app.get("/api/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    cfg = get_settings()
    return HealthResponse(
        status="ok",
        gemini_configured=bool(cfg.gemini_api_key),
        tavily_configured=bool(cfg.tavily_api_key),
        model=cfg.gemini_model,
        tools_available=agent_service.executor.available_tools,
    )


@app.post("/api/files/upload")
async def upload_file(file: UploadFile = File(...)) -> dict:
    cfg = get_settings()
    original_name = Path(file.filename or "document.txt").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    file_id = f"{uuid.uuid4().hex[:8]}_{original_name}"
    dest = cfg.upload_dir / file_id
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 5 MB limit.")

    dest.write_bytes(content)
    logger.info("Uploaded file saved as %s (%d bytes)", file_id, len(content))
    return {"file_id": file_id, "filename": original_name, "size_bytes": len(content)}


@app.post("/api/agent/plan", response_model=ExecutionPlan)
async def create_plan(request: AgentPlanRequest) -> ExecutionPlan:
    try:
        return await agent_service.generate_plan(
            goal=request.goal,
            uploaded_file_id=request.uploaded_file_id,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to generate execution plan")
        raise HTTPException(status_code=500, detail=f"Planning failed: {exc}") from exc


@app.post("/api/agent/run", response_model=AgentRunResponse)
async def run_agent(request: AgentRunRequest) -> AgentRunResponse:
    try:
        return await agent_service.run(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Agent run failed")
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc


@app.post("/api/agent/stream")
async def stream_agent(request: AgentRunRequest) -> StreamingResponse:
    async def event_generator() -> AsyncIterator[str]:
        try:
            async for event in agent_service.run_stream(request):
                event_name = event["event"]
                payload = json.dumps(event["data"], default=str)
                yield f"event: {event_name}\ndata: {payload}\n\n"
        except Exception as exc:
            logger.exception("Streaming agent run failed")
            err_payload = json.dumps({"message": str(exc)})
            yield f"event: error\ndata: {err_payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
