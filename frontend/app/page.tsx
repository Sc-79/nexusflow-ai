"use client";

import React, { useState } from "react";
import {
  Play,
  ShieldCheck,
  ShieldAlert,
  RefreshCw,
  CheckCircle2,
  Clock,
  Cpu,
  Terminal,
  Sparkles,
  Send,
  XCircle,
  Activity,
  Layers,
} from "lucide-react";

interface TraceItem {
  node: string;
  model: string;
  latency_ms: number;
  status: string;
  summary: string;
}

interface ProposedAction {
  action_type: string;
  target: string;
  payload: string;
  risk_level: string;
}

interface WorkflowState {
  user_request: string;
  workflow_category: string;
  requires_external_action: boolean;
  steps: string[];
  worker_findings: string;
  proposed_action: ProposedAction | null;
  human_approval: string;
  human_feedback: string;
  executed_action_result: Record<string, string> | null;
  final_report: string;
  execution_trace: TraceItem[];
}

const API_BASE = "http://localhost:8000";

const PRESET_SCENARIOS = [
  {
    label: "SLA Breach & Escalation Ticket",
    prompt:
      "Calculate our SLA compliance if 482 out of 500 enterprise API requests met the 200ms target, compare against a 98.5% SLA threshold, and create a high-priority incident ticket for platform-ops@company.com with the exact deficit.",
  },
  {
    label: "Live Market Brief & Exec Email",
    prompt:
      "Search for the latest 2026 trends in open-source LLM inference engines, summarize the top 3 takeaways, and draft an executive briefing email to vp-engineering@company.com.",
  },
  {
    label: "Pure Financial Compute (No Action)",
    prompt:
      "If cloud inference costs dropped from $0.85 to $0.22 per million tokens across 420 million monthly tokens, calculate exact monthly and annual savings in USD using Python.",
  },
];

export default function NexusFlowDashboard() {
  const [requestText, setRequestText] = useState(PRESET_SCENARIOS[0].prompt);
  const [customApiKey, setCustomApiKey] = useState("");
  const [threadId, setThreadId] = useState<string | null>(null);
  const [status, setStatus] = useState<"IDLE" | "RUNNING" | "PAUSED" | "COMPLETED" | "ERROR">("IDLE");
  const [activeNode, setActiveNode] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [feedbackInput, setFeedbackInput] = useState<string>("");
  const [workflowState, setWorkflowState] = useState<WorkflowState | null>(null);

  const consumeSSEStream = async (response: Response) => {
    if (!response.body) throw new Error("No readable stream returned from server.");
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        if (!block.trim()) continue;
        const lines = block.split("\n");
        let eventName = "message";
        let dataLine = "";

        for (const line of lines) {
          if (line.startsWith("event:")) eventName = line.replace("event:", "").trim();
          if (line.startsWith("data:")) dataLine = line.replace("data:", "").trim();
        }

        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);

        if (parsed.thread_id) setThreadId(parsed.thread_id);

        if (eventName === "node_update") {
          setActiveNode(parsed.node);
          setWorkflowState(parsed.state);
        } else if (eventName === "paused_for_approval") {
          setStatus("PAUSED");
          setActiveNode("action_executor (Awaiting Human Gate)");
          setWorkflowState(parsed.state);
        } else if (eventName === "completed") {
          setStatus("COMPLETED");
          setActiveNode("Done");
          setWorkflowState(parsed.state);
        } else if (eventName === "error") {
          setStatus("ERROR");
          setErrorMsg(parsed.message || "Unknown orchestration error");
        }
      }
    }
  };

  const handleStartWorkflow = async () => {
    if (!requestText.trim()) return;
    setStatus("RUNNING");
    setErrorMsg("");
    setWorkflowState(null);
    setActiveNode("router_planner");

    try {
      const res = await fetch(`${API_BASE}/api/workflow/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_request: requestText,
          api_key: customApiKey.trim() || null,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Server responded with ${res.status}`);
      }

      await consumeSSEStream(res);
    } catch (err: unknown) {
      setStatus("ERROR");
      setErrorMsg(err instanceof Error ? err.message : "Failed to connect to FastAPI backend.");
    }
  };

  const handleHumanDecision = async (decision: "APPROVED" | "REJECTED" | "REVISE") => {
    if (!threadId) return;
    setStatus("RUNNING");
    setErrorMsg("");

    try {
      const res = await fetch(`${API_BASE}/api/workflow/resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          thread_id: threadId,
          decision,
          feedback: feedbackInput,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Resume failed with ${res.status}`);
      }

      setFeedbackInput("");
      await consumeSSEStream(res);
    } catch (err: unknown) {
      setStatus("ERROR");
      setErrorMsg(err instanceof Error ? err.message : "Failed to resume workflow.");
    }
  };

  const pipelineNodes = [
    { id: "router_planner", label: "Router & Planner", sub: "Intent & HITL Gating" },
    { id: "worker_executor", label: "Autonomous Worker", sub: "Search & Python Sandbox" },
    { id: "action_drafter", label: "Action Drafter", sub: "Payload & Risk Scoring" },
    { id: "supervisor_critic", label: "Supervisor & Critic", sub: "Audit & Executive Brief" },
  ];

  const completedNodes = new Set(
    (workflowState?.execution_trace || []).map((t) => t.node.toLowerCase())
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 font-sans selection:bg-indigo-500/30">
      {/* Top Navbar */}
      <header className="border-b border-slate-800/80 bg-slate-900/70 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Layers className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold tracking-tight text-white">NexusFlow</h1>
                <span className="text-[11px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                  Enterprise Orchestrator
                </span>
              </div>
              <p className="text-xs text-slate-400">
                LangGraph Cyclic State Machine • Real-Time SSE Telemetry • Human-in-the-Loop
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <input
              type="password"
              value={customApiKey}
              onChange={(e) => setCustomApiKey(e.target.value)}
              placeholder="Optional Groq API Key (gsk_...)"
              className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-indigo-500 w-56"
            />
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs">
              <span
                className={`h-2 w-2 rounded-full ${
                  status === "RUNNING"
                    ? "bg-amber-400 animate-ping"
                    : status === "PAUSED"
                    ? "bg-rose-400 animate-pulse"
                    : status === "COMPLETED"
                    ? "bg-emerald-400"
                    : "bg-slate-500"
                }`}
              />
              <span className="font-medium text-slate-300">{status}</span>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-6">
        {/* Visual Pipeline Stepper */}
        <section className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-5">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-2">
              <Activity className="h-4 w-4 text-indigo-400" /> Live Agent Topology
            </span>
            {threadId && (
              <span className="text-xs font-mono text-slate-500">Thread: {threadId.slice(0, 8)}...</span>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {pipelineNodes.map((node, idx) => {
              const isDone = Array.from(completedNodes).some((n) =>
                n.includes(node.label.toLowerCase().split(" ")[0])
              );
              const isCurrent = activeNode.toLowerCase().includes(node.id.split("_")[0]);
              return (
                <div
                  key={node.id}
                  className={`rounded-xl border p-4 transition-all ${
                    isCurrent && status === "RUNNING"
                      ? "bg-indigo-950/50 border-indigo-500 shadow-md shadow-indigo-500/10"
                      : isDone
                      ? "bg-emerald-950/20 border-emerald-500/40"
                      : "bg-slate-950/60 border-slate-800/80"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-mono text-slate-500">0{idx + 1}</span>
                    {isDone ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    ) : isCurrent && status === "RUNNING" ? (
                      <RefreshCw className="h-4 w-4 text-indigo-400 animate-spin" />
                    ) : (
                      <Clock className="h-4 w-4 text-slate-600" />
                    )}
                  </div>
                  <div className="font-semibold text-sm text-slate-100">{node.label}</div>
                  <div className="text-xs text-slate-400 mt-0.5">{node.sub}</div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Command Input + Preset Scenarios */}
        <section className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-cyan-400" /> Enterprise Workflow Directive
            </label>
            <div className="flex flex-wrap gap-2">
              {PRESET_SCENARIOS.map((preset) => (
                <button
                  key={preset.label}
                  onClick={() => setRequestText(preset.prompt)}
                  className="text-xs px-3 py-1 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition"
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>

          <textarea
            rows={3}
            value={requestText}
            onChange={(e) => setRequestText(e.target.value)}
            placeholder="Describe a complex operational workflow (e.g., analyze metrics, search market data, and draft an escalation ticket)..."
            className="w-full bg-slate-950 border border-slate-800 rounded-xl p-4 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-indigo-500"
          />

          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500">
              High-impact actions automatically trigger a Human-in-the-Loop approval checkpoint.
            </span>
            <button
              onClick={handleStartWorkflow}
              disabled={status === "RUNNING"}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-semibold text-sm shadow-lg shadow-indigo-600/25 transition cursor-pointer"
            >
              <Play className="h-4 w-4" />
              {status === "RUNNING" ? "Orchestrating Agents..." : "Execute Workflow"}
            </button>
          </div>

          {errorMsg && (
            <div className="p-3 rounded-xl bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
              <strong>Error:</strong> {errorMsg}
            </div>
          )}
        </section>

        {/* Human-in-the-Loop Approval Gate Banner */}
        {status === "PAUSED" && workflowState?.proposed_action && (
          <section className="bg-amber-950/30 border-2 border-amber-500/60 rounded-2xl p-6 space-y-4 shadow-xl shadow-amber-950/20">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2.5">
                <ShieldAlert className="h-6 w-6 text-amber-400" />
                <div>
                  <h2 className="text-base font-bold text-amber-200">
                    Human-in-the-Loop Approval Required
                  </h2>
                  <p className="text-xs text-amber-300/80">
                    Graph execution paused before <code className="font-mono">action_executor</code>. Review proposed payload below.
                  </p>
                </div>
              </div>
              <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                RISK: {workflowState.proposed_action.risk_level}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-slate-950/80 border border-slate-800 rounded-xl p-4 text-xs">
              <div>
                <span className="text-slate-400 uppercase font-semibold">Action Type</span>
                <p className="text-slate-100 font-mono mt-1">
                  {workflowState.proposed_action.action_type}
                </p>
              </div>
              <div>
                <span className="text-slate-400 uppercase font-semibold">Target Destination</span>
                <p className="text-cyan-300 font-mono mt-1">
                  {workflowState.proposed_action.target}
                </p>
              </div>
              <div className="md:col-span-2">
                <span className="text-slate-400 uppercase font-semibold">Drafted Payload</span>
                <pre className="mt-1.5 p-3 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 whitespace-pre-wrap font-sans leading-relaxed">
                  {workflowState.proposed_action.payload}
                </pre>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-3 pt-1">
              <input
                type="text"
                value={feedbackInput}
                onChange={(e) => setFeedbackInput(e.target.value)}
                placeholder="Optional revision instructions (e.g., 'Make tone more urgent' or 'Change target team')..."
                className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-4 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-amber-400"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => handleHumanDecision("APPROVED")}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition cursor-pointer"
                >
                  <ShieldCheck className="h-4 w-4" /> Approve & Dispatch
                </button>
                <button
                  onClick={() => handleHumanDecision("REVISE")}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold transition cursor-pointer"
                >
                  <Send className="h-4 w-4" /> Revise Draft
                </button>
                <button
                  onClick={() => handleHumanDecision("REJECTED")}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold transition cursor-pointer"
                >
                  <XCircle className="h-4 w-4" /> Reject Action
                </button>
              </div>
            </div>
          </section>
        )}

        {/* Two-Column Observability & Executive Output */}
        {workflowState && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Real-Time Telemetry Trace */}
            <section className="lg:col-span-5 bg-slate-900/60 border border-slate-800/80 rounded-2xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-2">
                  <Terminal className="h-4 w-4 text-emerald-400" /> Execution Telemetry
                </h3>
                <span className="text-xs text-slate-500">
                  {workflowState.execution_trace.length} events
                </span>
              </div>

              <div className="space-y-3">
                {workflowState.execution_trace.map((item, i) => (
                  <div
                    key={i}
                    className="p-3.5 rounded-xl bg-slate-950/90 border border-slate-800/90 space-y-1.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-indigo-300">{item.node}</span>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-900 text-emerald-400 border border-slate-800">
                        {item.latency_ms} ms
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed">{item.summary}</p>
                    <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1">
                      <span className="flex items-center gap-1">
                        <Cpu className="h-3 w-3" /> {item.model}
                      </span>
                      <span className="uppercase font-semibold text-slate-400">{item.status}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Right: Executive Report & Action Audit */}
            <section className="lg:col-span-7 space-y-6">
              {workflowState.executed_action_result && (
                <div className="bg-emerald-950/25 border border-emerald-500/40 rounded-2xl p-5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-300 mb-2">
                    Enterprise Action Audit Receipt
                  </h3>
                  <pre className="text-xs font-mono text-emerald-100 bg-slate-950/80 p-3.5 rounded-xl border border-emerald-500/20 overflow-x-auto">
                    {JSON.stringify(workflowState.executed_action_result, null, 2)}
                  </pre>
                </div>
              )}

              <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-6 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {workflowState.final_report
                      ? "Supervisor Executive Report"
                      : "Live Worker Analysis"}
                  </h3>
                  {workflowState.workflow_category && (
                    <span className="text-xs px-2.5 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                      {workflowState.workflow_category}
                    </span>
                  )}
                </div>

                <div className="text-sm text-slate-200 whitespace-pre-wrap leading-relaxed bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
                  {workflowState.final_report ||
                    workflowState.worker_findings ||
                    "Synthesizing operational intelligence..."}
                </div>
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
