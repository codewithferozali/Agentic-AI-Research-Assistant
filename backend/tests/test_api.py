from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["model"] == "gemini-3.8-flash"
    assert "gemini_configured" in data
    assert "web_search" in data["tools_available"]
    assert "calculator" in data["tools_available"]
    assert "file_reader" in data["tools_available"]


def test_unavailable_gemini_model_error_message():
    from google.genai import errors as genai_errors
    from app.agents.gemini_utils import format_gemini_api_error

    err = genai_errors.APIError(
        404,
        {"error": {"message": "models/gemini-2.5-flash is no longer available to new users."}},
    )
    formatted = format_gemini_api_error(err, "gemini-2.5-flash", "planning")
    assert "gemini-2.5-flash" in formatted
    assert "unavailable" in formatted
    assert "GEMINI_MODEL" in formatted


def test_missing_gemini_key_handled_gracefully(monkeypatch):
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "")
    res = client.post("/api/agent/plan", json={"goal": "Research AI developments"})
    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["detail"]


def test_empty_goal_rejected():
    res = client.post("/api/agent/plan", json={"goal": "   "})
    assert res.status_code == 422

    res_run = client.post("/api/agent/run", json={"goal": ""})
    assert res_run.status_code == 422
