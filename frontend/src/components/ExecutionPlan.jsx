import React from "react";
import { Compass } from "lucide-react";

export default function ExecutionPlan({ plan }) {
  if (!plan) return null;

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Compass size={18} /> Execution Plan
        </h2>
        <span className="badge badge-running">{plan.steps?.length || 0} Steps</span>
      </div>

      <p style={{ marginTop: 0 }}>
        <strong>Goal Understanding:</strong> {plan.goal_understanding}
      </p>

      {plan.planning_trace?.length > 0 && (
        <div style={{ marginBottom: "1rem" }}>
          <strong style={{ fontSize: "0.85rem" }}>Planning Trace:</strong>
          <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.2rem", fontSize: "0.86rem", color: "#cbd5e1" }}>
            {plan.planning_trace.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div>
        {plan.steps.map((step) => (
          <div key={step.step_id} className="step-item">
            <div className="step-top">
              <strong>
                Step {step.step_id}: {step.title}
              </strong>
              <span className="badge badge-pending">{step.tool}</span>
            </div>
            <div className="step-meta">{step.description}</div>
            <div className="code-block">{JSON.stringify(step.tool_input)}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
