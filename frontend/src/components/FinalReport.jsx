import React, { useState } from "react";
import { FileText, Download, ExternalLink } from "lucide-react";

function triggerDownload(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function FinalReport({ report, runResult }) {
  const [viewMode, setViewMode] = useState("structured");

  if (!report) return null;

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <FileText size={18} /> Final Report
        </h2>
        <div className="controls-group">
          <button
            type="button"
            className={`btn btn-secondary`}
            onClick={() => setViewMode(viewMode === "structured" ? "json" : "structured")}
          >
            {viewMode === "structured" ? "View JSON" : "View Structured"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() =>
              triggerDownload("research-report.md", report.markdown_report, "text/markdown")
            }
          >
            <Download size={15} /> Markdown
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              triggerDownload(
                "research-report.json",
                JSON.stringify(runResult || report, null, 2),
                "application/json"
              )
            }
          >
            <Download size={15} /> JSON
          </button>
        </div>
      </div>

      {viewMode === "json" ? (
        <div className="code-block" style={{ maxHeight: "480px", overflowY: "auto" }}>
          {JSON.stringify(runResult || report, null, 2)}
        </div>
      ) : (
        <div>
          <h3>Task Summary</h3>
          <p>{report.task_summary}</p>

          <h3>Key Findings</h3>
          <ul className="report-findings">
            {report.findings.map((finding, idx) => (
              <li key={idx}>{finding}</li>
            ))}
          </ul>

          <h3>Sources</h3>
          {report.sources && report.sources.length > 0 ? (
            <ul>
              {report.sources.map((src, idx) => (
                <li key={idx} style={{ marginBottom: "0.4rem" }}>
                  <a
                    className="source-link"
                    href={src.url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {src.title} <ExternalLink size={12} style={{ verticalAlign: "middle" }} />
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No external web sources cited.</p>
          )}

          <h3>Errors, Recoveries &amp; Limitations</h3>
          {report.errors_and_limitations && report.errors_and_limitations.length > 0 ? (
            <ul>
              {report.errors_and_limitations.map((err, idx) => (
                <li key={idx}>{err}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">None. All steps completed cleanly.</p>
          )}
        </div>
      )}
    </section>
  );
}
