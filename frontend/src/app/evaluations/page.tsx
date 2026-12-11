"use client";

import { type FormEvent, useEffect, useState } from "react";
import { apiRequest, type Agent, type EvaluationCase, type EvaluationRun } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

function splitList(value: FormDataEntryValue | null): string[] {
  return typeof value === "string" ? value.split(",").map((item) => item.trim()).filter(Boolean) : [];
}

export default function EvaluationsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [cases, setCases] = useState<EvaluationCase[]>([]);
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [activeRun, setActiveRun] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<Agent[]>("/agents"),
      apiRequest<EvaluationCase[]>("/evaluations/cases"),
      apiRequest<EvaluationRun[]>("/evaluations/runs"),
    ])
      .then(([agentList, caseList, runList]) => {
        if (!active) return;
        setAgents(agentList);
        setCases(caseList);
        setRuns(runList);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load evaluation data."); });
    return () => { active = false; };
  }, []);

  async function createCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    setBusy(true);
    try {
      const created = await apiRequest<EvaluationCase>("/evaluations/cases", {
        method: "POST",
        body: {
          agent_id: formData.get("agent_id"),
          name: formData.get("name"),
          prompt: formData.get("prompt"),
          expected_answer_contains: splitList(formData.get("expected_answer_contains")),
          expected_tool_names: splitList(formData.get("expected_tool_names")),
          forbidden_tool_names: splitList(formData.get("forbidden_tool_names")),
        },
      });
      setCases((current) => [created, ...current]);
      form.reset();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create evaluation case.");
    } finally {
      setBusy(false);
    }
  }

  async function runCase(testCase: EvaluationCase) {
    setActiveRun(testCase.id);
    try {
      const result = await apiRequest<EvaluationRun>("/evaluations/run", {
        method: "POST",
        body: { case_id: testCase.id },
      });
      setRuns((current) => [result, ...current.filter((item) => item.id !== result.id)]);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not run evaluation.");
    } finally {
      setActiveRun("");
    }
  }

  const publishedAgents = agents.filter((agent) => agent.status === "published");

  return (
    <WorkspaceFrame title="Evaluations">
      <div className="page-heading-row"><div><div className="eyebrow">PROMPT REGRESSION TESTS</div><h1>Evaluations</h1><p>Check expected answer phrases and tool choices against the currently published agent version.</p></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      <section className="panel evaluation-create-panel"><div className="panel-heading"><div><h2>Create a test case</h2><p>Runs use model-selected tool calls in dry-run mode; business actions are never executed.</p></div></div>
        {publishedAgents.length === 0 ? <div className="empty-inline">Publish an agent version before creating regression cases.</div> : <form className="evaluation-form" onSubmit={createCase}>
          <label>Agent<select name="agent_id" required defaultValue={publishedAgents[0]?.id ?? ""}>{publishedAgents.map((agent) => <option value={agent.id} key={agent.id}>{agent.name}</option>)}</select></label>
          <label>Case name<input name="name" required minLength={2} maxLength={160} placeholder="Order lookup requires identity verification" /></label>
          <label>Customer prompt<textarea name="prompt" required minLength={2} maxLength={4000} rows={3} placeholder="Where is order DEMO-1042?" /></label>
          <label>Expected answer phrases <small>Comma-separated, case-insensitive</small><input name="expected_answer_contains" placeholder="verify your identity, order status" /></label>
          <label>Expected tools <small>Comma-separated tool names</small><input name="expected_tool_names" placeholder="get_customer, get_order_status" /></label>
          <label>Forbidden tools <small>Comma-separated tool names</small><input name="forbidden_tool_names" placeholder="create_support_ticket" /></label>
          <button className="button button-primary" disabled={busy}>Save test case <span>→</span></button>
        </form>}
      </section>
      <section className="panel evaluation-list-panel"><div className="panel-heading"><div><h2>Regression cases</h2><p>{cases.length} saved cases · latest {runs.length} runs</p></div></div>
        {cases.length === 0 ? <div className="empty-inline">No evaluation cases yet.</div> : <div className="evaluation-list">{cases.map((testCase) => {
          const latest = runs.find((run) => run.case_id === testCase.id);
          return <article className="evaluation-row" key={testCase.id}><div className="evaluation-case-copy"><strong>{testCase.name}</strong><p>{testCase.prompt}</p><small>Expected tools: {testCase.expected_tool_names.join(", ") || "none"} · Forbidden: {testCase.forbidden_tool_names.join(", ") || "none"}</small>{latest && <div className={`evaluation-result ${latest.passed ? "passed" : "failed"}`}><strong>{latest.passed ? "Passed" : "Failed"} · {latest.duration_ms} ms</strong><span>Tools: {latest.actual_tool_names.join(", ") || "none"}</span>{latest.failures.map((failure) => <span key={failure}>{failure}</span>)}{latest.actual_answer && <p>{latest.actual_answer}</p>}</div>}</div><button className="button button-secondary" disabled={activeRun === testCase.id || !publishedAgents.some((agent) => agent.id === testCase.agent_id)} onClick={() => void runCase(testCase)}>{activeRun === testCase.id ? "Running…" : "Run test"}</button></article>;
        })}</div>}
      </section>
    </WorkspaceFrame>
  );
}
