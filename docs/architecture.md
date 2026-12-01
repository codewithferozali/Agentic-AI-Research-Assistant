# System Architecture — Agentic AI Research Assistant

## 1. High-Level Control Flow

```mermaid
flowchart TD
    U[User Natural-Language Goal] --> FE[React Dashboard]
    FE -->|POST /api/agent/stream SSE| API[FastAPI Backend]
    API --> PL[Goal Understanding & PlannerAgent]
    PL -->|Structured JSON Plan| FE
    PL --> EX[ToolExecutor]

    EX -->|web_search| WS[Tavily Web Search Tool]
    EX -->|calculator| CA[AST Calculator Tool]
    EX -->|file_reader| FR[PDF / Text File Reader]

    WS --> OB[ObserverAgent]
    CA --> OB
    FR --> OB

    OB -->|Success| NX{More Steps?}
    OB -->|Failure & Retries Left| RC[Recovery Strategy: Backoff / Query Reformulation / Expr Repair]
    RC -->|Updated Input| EX
    OB -->|Retries Exhausted| GA[Graceful Step Abort + Log Limitation]
    GA --> NX

    NX -->|Yes| EX
    NX -->|No| RG[ReportGenerator]
    RG -->|Markdown + JSON Report| FE
```

## 2. Core Components

1. **React Frontend (`frontend/`)**
   - Captures natural-language goals, optional document uploads, and optional failure-injection modes.
   - Connects to `POST /api/agent/stream` via `fetch` `ReadableStream` SSE parsing to render the plan, step-by-step progress, tool logs, recovery decisions, and final report in real time.

2. **FastAPI Backend (`backend/app/main.py`)**
   - Exposes `/api/health`, `/api/files/upload`, `/api/agent/plan`, `/api/agent/run`, and `/api/agent/stream`.
   - Enforces Pydantic request validation (`AgentPlanRequest`, `AgentRunRequest`).

3. **PlannerAgent (`backend/app/agents/planner.py`)**
   - Uses Google Gemini (`google-genai`, `gemini-3.8-flash` by default via `GEMINI_MODEL`) with JSON mode (`response_mime_type="application/json"`) to extract `goal_understanding`, `required_information`, a concise `planning_trace`, and bounded `steps` (`MAX_STEPS`).

4. **ToolExecutor & Tools (`backend/app/agents/executor.py`, `backend/app/tools/`)**
   - **WebSearchTool**: Live Tavily Search API integration via `httpx.AsyncClient` with explicit timeouts and HTTP/network error classification.
   - **CalculatorTool**: Safe Python `ast`-based arithmetic evaluator (no `eval()`), supporting standard operators and math functions while rejecting unsafe syntax or division by zero.
   - **FileReaderTool**: Extracts text from uploaded `.txt`, `.md`, `.csv`, `.json`, and `.pdf` (`pypdf`) files with path-traversal protection.

5. **ObserverAgent (`backend/app/agents/observer.py`)**
   - Evaluates every `ToolResult`.
   - On failure (`timeout`, `empty_result`, `invalid_input`, `api_error`), selects a targeted recovery strategy (exponential backoff, LLM/fallback search query reformulation, or expression repair) up to `MAX_RETRIES_PER_STEP`, or aborts the step gracefully without crashing the workflow.

6. **ReportGenerator (`backend/app/agents/report_generator.py`)**
   - Synthesizes tool outputs, source URLs, and recovery decisions into both structured JSON (`FinalReport`) and downloadable Markdown.
