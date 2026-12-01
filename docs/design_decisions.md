# Design Decisions, Limitations & Future Improvements

## 1. Key Design Decisions

- **Bounded Plan-Execute-Observe Loop over Unbounded ReAct:** Rather than allowing an open-ended ReAct loop that can spiral in cost or latency, the `PlannerAgent` produces a bounded `ExecutionPlan` (`MAX_STEPS=8`), and `AgentService` enforces `MAX_TOOL_CALLS=12` and `MAX_RETRIES_PER_STEP=2`. This guarantees termination and makes the plan inspectable in the UI before and during execution.
- **Explicit Observer & Typed Error Taxonomy:** Tools return a structured `ToolResult` with typed `error_type` values (`timeout`, `empty_result`, `invalid_input`, `api_error`, `file_error`). Separating error classification from orchestration lets `ObserverAgent` apply tool-specific recovery strategies (backoff on timeouts, query reformulation on empty searches, expression repair on invalid math syntax) and log every `RecoveryDecision`.
- **Safe AST-Based Calculator:** Instead of `eval()`, `CalculatorTool` parses expressions via Python's `ast` module and whitelists only numeric constants, arithmetic operators, and safe `math` functions, preventing code-injection risks.
- **Real-Time SSE Streaming:** `POST /api/agent/stream` emits granular Server-Sent Events (`plan_ready`, `step_started`, `tool_result`, `recovery_decision`, `report_ready`, `run_completed`) so the React dashboard displays genuine live progress rather than blocking on a single long HTTP request.
- **Controlled Failure Injection for Verification:** `AgentRunRequest.simulate_failure` allows deterministic demonstration of timeout, empty-result, and invalid-input recovery in both automated tests and the UI without corrupting normal tool behavior.

## 2. Current Limitations

- **Single-Pass Planning:** The plan is generated upfront and steps are not dynamically inserted/removed mid-run (beyond retrying/modifying inputs for failed steps).
- **In-Memory Execution State:** Run history is streamed to the client and returned in the response, rather than persisted in a database for later retrieval.
- **Google Gemini SDK (`google-genai`) Integration:** `PlannerAgent`, `ObserverAgent`, and `ReportGenerator` use `google.genai.Client` (`client.aio.models.generate_content`) with structured JSON output and explicit `APIError` handling.
- **Basic File Chunking:** `FileReaderTool` truncates extracted document text at 12,000 characters by default rather than indexing large PDFs with embeddings/RAG.

## 3. Future Improvements

1. **Adaptive Re-Planning:** Allow `ObserverAgent` to trigger a partial re-plan when a critical step fails or when search results reveal a new sub-question.
2. **Multi-Provider LLM Abstraction:** Support OpenAI, Google Gemini, and local Ollama models behind a unified `LLMClient` interface.
3. **Persistence & Run History:** Store runs, tool logs, and reports in SQLite/PostgreSQL so users can revisit past research sessions.
4. **Vector-Backed Document Q&A:** Chunk and embed large uploaded PDFs so `file_reader` can retrieve the most relevant passages instead of truncating.
