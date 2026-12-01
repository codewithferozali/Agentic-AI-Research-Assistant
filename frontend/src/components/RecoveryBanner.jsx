import React from "react";
import { ShieldAlert } from "lucide-react";

export default function RecoveryBanner({ recoveryDecisions }) {
  if (!recoveryDecisions || recoveryDecisions.length === 0) return null;

  return (
    <section className="card recovery-card">
      <div className="card-header">
        <h2 className="card-title">
          <ShieldAlert size={18} color="#fbbf24" /> Error Recovery Details
        </h2>
        <span className="badge badge-recovered">{recoveryDecisions.length} Event(s)</span>
      </div>

      {recoveryDecisions.map((dec, idx) => (
        <div key={idx} className="step-item" style={{ background: "rgba(15, 23, 42, 0.7)" }}>
          <div className="step-top">
            <strong>
              Step {dec.step_id} (Attempt #{dec.attempt}) &rarr; {dec.action_taken}
            </strong>
            <span className={`badge ${dec.recovered ? "badge-recovered" : "badge-failed"}`}>
              {dec.recovered ? "Recovered" : "Aborted Gracefully"}
            </span>
          </div>
          <div className="step-meta" style={{ color: "#fcd34d" }}>
            <strong>Detected Issue:</strong> {dec.detected_issue}
          </div>
          <div className="step-meta">{dec.details}</div>
          {dec.new_tool_input && (
            <div className="code-block">
              <strong>Updated Input:</strong> {JSON.stringify(dec.new_tool_input)}
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
