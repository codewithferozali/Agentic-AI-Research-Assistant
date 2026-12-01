const API_BASE = "/api";

export async function checkHealth() {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) {
    throw new Error(`Health check failed (${res.status})`);
  }
  return res.json();
}

export async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/files/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `File upload failed (${res.status})`);
  }
  return res.json();
}

export async function generatePlan({ goal, uploadedFileId }) {
  const res = await fetch(`${API_BASE}/agent/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      goal,
      uploaded_file_id: uploadedFileId || null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Plan generation failed (${res.status})`);
  }
  return res.json();
}

/**
 * Streams real-time SSE events from POST /api/agent/stream.
 * @param {Object} params
 * @param {string} params.goal
 * @param {string|null} params.uploadedFileId
 * @param {string} params.simulateFailure
 * @param {(eventName: string, data: any) => void} params.onEvent
 */
export async function streamAgentRun({ goal, uploadedFileId, simulateFailure, onEvent }) {
  const res = await fetch(`${API_BASE}/agent/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      goal,
      uploaded_file_id: uploadedFileId || null,
      simulate_failure: simulateFailure || "none",
    }),
  });

  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Agent stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";

    for (const chunk of chunks) {
      const lines = chunk.split("\n");
      let eventName = "message";
      let dataStr = "";

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }

      if (dataStr) {
        try {
          const parsed = JSON.parse(dataStr);
          onEvent(eventName, parsed);
        } catch {
          onEvent(eventName, dataStr);
        }
      }
    }
  }
}
