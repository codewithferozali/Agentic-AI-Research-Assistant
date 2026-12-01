import React from "react";
import { Terminal } from "lucide-react";

export default function ToolLogs({ toolLogs }) {
  if (!toolLogs || toolLogs.length === 0) return null;

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Terminal size={18} /> Tool Execution Logs
        </h2>
        <span className="muted">{toolLogs.length} call(s)</span>
      </div>

      {toolLogs.map((log, idx) => (
        <div key={idx} className="step-item">
          <div className="step-top">
            <strong>
              Step {log.step_id} &middot; Attempt #{log.attempt} &middot; {log.tool}
            </strong>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="muted">{log.duration_ms.toFixed(1)} ms</span>
              <span className={`badge badge-${log.status}`}>{log.status}</span>
            </div>
          </div>

          <div className="code-block">
            <strong>Input:</strong> {JSON.stringify(log.tool_input)}
          </div>

          {log.error && (
            <div className="code-block" style={{ color: "#fca5a5", borderColor: "rgba(239,68,68,0.4)" }}>
              <strong>Error:</strong> {log.error}
            </div>
          )}

          {log.output && (
            <div className="code-block">
              <strong>Output:</strong>{" "}
              {JSON.stringify(log.output, null, 2).slice(0, 800)}
              {JSON.stringify(log.output, null, 2).length > 800 ? "\n... (truncated)" : ""}
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
