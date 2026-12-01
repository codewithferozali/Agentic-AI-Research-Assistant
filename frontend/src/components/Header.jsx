import React from "react";
import { Bot } from "lucide-react";

export default function Header({ health }) {
  const isHealthy = health && health.status === "ok";

  return (
    <header className="app-header">
      <div className="brand">
        <div className="brand-icon">
          <Bot size={22} />
        </div>
        <div>
          <h1>Agentic AI Research Assistant</h1>
          <p>Autonomous Planning, Tool Orchestration, Error Recovery &amp; Reporting</p>
        </div>
      </div>

      <div className="health-pill" title="Backend & API Status">
        <span className={`dot ${isHealthy ? "ok" : "err"}`} />
        {isHealthy ? (
          <span>
            API Online &middot; {health.model} &middot;{" "}
            {health.gemini_configured && health.tavily_configured ? "Keys Ready" : "Missing Keys"}
          </span>
        ) : (
          <span>Backend Disconnected</span>
        )}
      </div>
    </header>
  );
}
