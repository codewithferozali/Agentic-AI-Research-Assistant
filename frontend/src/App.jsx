import React, { useEffect, useState } from "react";
import Header from "./components/Header.jsx";
import GoalInput from "./components/GoalInput.jsx";
import ExecutionPlan from "./components/ExecutionPlan.jsx";
import ExecutionProgress from "./components/ExecutionProgress.jsx";
import ToolLogs from "./components/ToolLogs.jsx";
import RecoveryBanner from "./components/RecoveryBanner.jsx";
import FinalReport from "./components/FinalReport.jsx";
import { checkHealth, generatePlan, streamAgentRun, uploadFile } from "./services/api.js";

export default function App() {
  const [health, setHealth] = useState(null);
  const [goal, setGoal] = useState(
    "Research the top 3 developments in Artificial Intelligence from the last week and prepare a detailed report."
  );
  const [simulateFailure, setSimulateFailure] = useState("none");
  const [uploadedFile, setUploadedFile] = useState(null);

  const [isPlanning, setIsPlanning] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState(null);

  const [plan, setPlan] = useState(null);
  const [stepStatuses, setStepStatuses] = useState({});
  const [toolLogs, setToolLogs] = useState([]);
  const [recoveryDecisions, setRecoveryDecisions] = useState([]);
  const [report, setReport] = useState(null);
  const [runResult, setRunResult] = useState(null);

  useEffect(() => {
    checkHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const resetExecutionState = () => {
    setError(null);
    setStepStatuses({});
    setToolLogs([]);
    setRecoveryDecisions([]);
    setReport(null);
    setRunResult(null);
  };

  const handleFileUpload = async (file) => {
    setError(null);
    try {
      const uploaded = await uploadFile(file);
      setUploadedFile(uploaded);
    } catch (err) {
      setError(err.message);
    }
  };

  const handlePreviewPlan = async () => {
    resetExecutionState();
    setPlan(null);
    setIsPlanning(true);
    try {
      const generated = await generatePlan({
        goal,
        uploadedFileId: uploadedFile?.file_id,
      });
      setPlan(generated);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsPlanning(false);
    }
  };

  const handleRunAgent = async () => {
    resetExecutionState();
    setPlan(null);
    setIsRunning(true);

    try {
      await streamAgentRun({
        goal,
        uploadedFileId: uploadedFile?.file_id,
        simulateFailure,
        onEvent: (eventName, data) => {
          if (eventName === "plan_ready") {
            setPlan(data);
            const initial = {};
            (data.steps || []).forEach((s) => {
              initial[s.step_id] = "pending";
            });
            setStepStatuses(initial);
          } else if (eventName === "step_started") {
            setStepStatuses((prev) => ({ ...prev, [data.step_id]: "running" }));
          } else if (eventName === "tool_result") {
            setToolLogs((prev) => [...prev, data]);
            setStepStatuses((prev) => ({ ...prev, [data.step_id]: data.status }));
          } else if (eventName === "recovery_decision") {
            setRecoveryDecisions((prev) => [...prev, data]);
          } else if (eventName === "report_ready") {
            setReport(data);
          } else if (eventName === "run_completed") {
            setRunResult(data);
          } else if (eventName === "error") {
            setError(data.message || "Agent execution error.");
          }
        },
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="app-container">
      <Header health={health} />

      {error && (
        <div className="error-banner" role="alert">
          <strong>Error:</strong> {error}
          {(error.toLowerCase().includes("high demand") ||
            error.toLowerCase().includes("rate limiting")) && (
            <div style={{ marginTop: "0.35rem", fontSize: "0.85rem", opacity: 0.9 }}>
              Automatic exponential-backoff retries (2s, 4s, 8s) were exhausted. Any completed
              plan and tool execution logs above have been preserved.
            </div>
          )}
        </div>
      )}

      <GoalInput
        goal={goal}
        setGoal={setGoal}
        simulateFailure={simulateFailure}
        setSimulateFailure={setSimulateFailure}
        uploadedFile={uploadedFile}
        onFileUpload={handleFileUpload}
        onPreviewPlan={handlePreviewPlan}
        onRunAgent={handleRunAgent}
        isRunning={isRunning}
        isPlanning={isPlanning}
      />

      {plan && (
        <div className="dashboard-grid">
          <ExecutionPlan plan={plan} />
          <ExecutionProgress
            plan={plan}
            stepStatuses={stepStatuses}
            isRunning={isRunning}
            metrics={runResult?.metrics}
          />
        </div>
      )}

      <RecoveryBanner recoveryDecisions={recoveryDecisions} />
      <ToolLogs toolLogs={toolLogs} />
      <FinalReport report={report} runResult={runResult} />
    </div>
  );
}
