# Agentic AI Research Assistant

An autonomous multi-step AI Research Assistant built with **React**, **FastAPI**, **Google Gemini (`google-genai`)**, and **Tavily Search**. Given a natural-language goal, the agent understands the objective, generates a bounded execution plan, selects and runs real tools (`web_search`, `calculator`, `file_reader`), detects failures, executes retry/recovery strategies, and produces structured **Markdown** and **JSON** reports with real-time **Server-Sent Events (SSE)** streaming.

## Project Structure

```text
agentic-ai-research-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app & SSE/REST endpoints
│   │   ├── config.py                # Pydantic settings (.env loader)
│   │   ├── agents/
│   │   │   ├── planner.py           # Goal understanding & AI planning
│   │   │   ├── executor.py          # Tool selection & execution
│   │   │   ├── observer.py          # Error detection & retry/recovery
│   │   │   └── report_generator.py  # Markdown & JSON report synthesis
│   │   ├── tools/
│   │   │   ├── web_search.py        # Tavily Search API integration
│   │   │   ├── calculator.py        # Safe AST-based math evaluator
│   │   │   └── file_reader.py       # Uploaded TXT/MD/CSV/JSON/PDF reader
│   │   ├── models/schemas.py        # Pydantic contracts
│   │   └── services/agent_service.py# End-to-end orchestrator
│   ├── tests/                       # Pytest unit, workflow, and API tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/              # Dashboard UI components
│   │   ├── services/api.js          # REST + SSE client
│   │   ├── App.jsx
│   │   └── index.css
│   ├── vite.config.js
│   └── package.json
└── docs/
    ├── architecture.md              # Architecture diagram & control flow
    ├── design_decisions.md          # 1-page design write-up
    └── sample_transcripts.md        # Sample execution & recovery logs
```

## Setup & Installation

### 1. Backend Setup (FastAPI + Python)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env` and add your valid API keys:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash
TAVILY_API_KEY=tvly-...
```

Start the FastAPI server:

```powershell
.venv\Scripts\uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## Running Tests

```powershell
backend\.venv\Scripts\pytest backend\tests -v
```

Frontend production build check:

```powershell
cd frontend
npm run build
```

## API Endpoints

- `GET /api/health` — Backend health, model, and API key readiness
- `POST /api/files/upload` — Upload `.txt`, `.md`, `.csv`, `.json`, or `.pdf` for `file_reader`
- `POST /api/agent/plan` — Generate an `ExecutionPlan` without executing tools
- `POST /api/agent/run` — Execute the full workflow and return `AgentRunResponse`
- `POST /api/agent/stream` — Execute the full workflow and stream real-time SSE events

## Documentation

- [Architecture & Control Flow](docs/architecture.md)
- [Design Decisions & Limitations](docs/design_decisions.md)
- [Sample Execution Transcripts](docs/sample_transcripts.md)
