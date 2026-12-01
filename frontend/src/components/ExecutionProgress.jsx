import React from "react";
import { Activity, CheckCircle2, AlertTriangle, RefreshCw, XCircle, Clock } from "lucide-react";

function StatusBadge({ status }) {
  const icons = {
    pending: <Clock size={12} />,
    running: <RefreshCw size={12} />,
    retrying: <RefreshCw size={12} />,
    success: <CheckCircle2 size={12} />,
    recovered: <AlertTriangle size={12} />,
    failed: <XCircle size={12} />,
  };

  return (
    <span className={`badge badge-${status}`}>
      {icons[status] || null}
      {status}
    </span>
  );
}

export default function ExecutionProgress({ plan, stepStatuses, isRunning, metrics }) {
  if (!plan) return null;

  const total = plan.steps.length || 1;
  const completedCount = plan.steps.filter((s) => {
    const st = stepStatuses[s.step_id];
    return st === "success" || st === "recovered" || st === "failed";
  }).length;
  const percent = Math.round((completedCount / total) * 100);

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Activity size={18} /> Execution Progress
        </h2>
        <span className="muted">
          {completedCount}/{total} steps ({percent}%)
          {metrics?.total_duration_ms ? ` · ${(metrics.total_duration_ms / 1000).toFixed(2)}s` : ""}
        </span>
      </div>

      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${isRunning && percent === 0 ? 8 : percent}%` }} />
      </div>

      <div>
        {plan.steps.map((step) => {
          const status = stepStatuses[step.step_id] || "pending";
          return (
            <div key={step.step_id} className="step-item">
              <div className="step-top">
                <span>
                  <strong>Step {step.step_id}:</strong> {step.title}{" "}
                  <span className="muted">({step.tool})</span>
                </span>
                <StatusBadge status={status} />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
