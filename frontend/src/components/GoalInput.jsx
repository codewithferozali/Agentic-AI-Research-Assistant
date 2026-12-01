import React from "react";
import { Play, ListChecks, Upload, Sparkles } from "lucide-react";

const SAMPLE_GOALS = [
  "Research the top 3 developments in Artificial Intelligence from the last week and prepare a detailed report.",
  "Find NVIDIA's latest quarterly revenue and previous year's quarterly revenue, calculate the YoY percentage growth, and summarize.",
  "Compare the top 2 open-source LLM frameworks in 2026 and compute the average GitHub star growth if one grew from 45000 to 62000 and the other from 30000 to 48000.",
];

export default function GoalInput({
  goal,
  setGoal,
  simulateFailure,
  setSimulateFailure,
  uploadedFile,
  onFileUpload,
  onPreviewPlan,
  onRunAgent,
  isRunning,
  isPlanning,
}) {
  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Sparkles size={18} /> Research Goal
        </h2>
      </div>

      <textarea
        className="goal-textarea"
        placeholder="Enter a high-level research or analysis goal in natural language..."
        value={goal}
        onChange={(e) => setGoal(e.target.value)}
        disabled={isRunning || isPlanning}
      />

      <div className="chips-row">
        {SAMPLE_GOALS.map((sample, idx) => (
          <button
            key={idx}
            type="button"
            className="chip"
            onClick={() => setGoal(sample)}
            disabled={isRunning || isPlanning}
          >
            Example {idx + 1}
          </button>
        ))}
      </div>

      <div className="controls-row">
        <div className="controls-group">
          <label className="file-label" title="Upload .txt, .md, .csv, .json, or .pdf for File Reader tool">
            <Upload size={14} style={{ marginRight: 6, verticalAlign: "middle" }} />
            {uploadedFile ? `File: ${uploadedFile.filename}` : "Attach Document (Optional)"}
            <input
              type="file"
              accept=".txt,.md,.csv,.json,.pdf"
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onFileUpload(file);
              }}
              disabled={isRunning || isPlanning}
            />
          </label>

          <select
            className="select-input"
            value={simulateFailure}
            onChange={(e) => setSimulateFailure(e.target.value)}
            disabled={isRunning || isPlanning}
            title="Deliberately induce a failure to test Observer retry & recovery"
          >
            <option value="none">Normal Execution (No Induced Failure)</option>
            <option value="web_search_timeout">Demo Failure: Web Search Timeout</option>
            <option value="empty_search_results">Demo Failure: Empty Search Results</option>
            <option value="invalid_calculator_input">Demo Failure: Invalid Calculator Input</option>
          </select>
        </div>

        <div className="controls-group">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onPreviewPlan}
            disabled={isRunning || isPlanning || !goal.trim()}
          >
            <ListChecks size={16} />
            {isPlanning ? "Planning..." : "Preview Plan"}
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onRunAgent}
            disabled={isRunning || isPlanning || !goal.trim()}
          >
            <Play size={16} />
            {isRunning ? "Running Agent..." : "Run Agent"}
          </button>
        </div>
      </div>
    </section>
  );
}
