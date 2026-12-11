"use client";

import Link from "next/link";
import { Suspense, type FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Agent, apiRequest } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

type Version = { id: string; version: number; published_at: string };
type AgentDetail = Agent & {
  greeting: string;
  system_prompt: string;
  fallback_text: string;
  permitted_tools: string[];
  max_call_duration: number;
};

export default function AgentDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading agent…</div>}><AgentDetailContent /></Suspense>;
}

function AgentDetailContent() {
  const { agentId } = useParams<{ agentId: string }>();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [current, history] = await Promise.all([
        apiRequest<AgentDetail>(`/agents/${agentId}`),
        apiRequest<Version[]>(`/agents/${agentId}/versions`),
      ]);
      setAgent(current);
      setVersions(history);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load this agent.");
    }
  }, [agentId]);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<AgentDetail>(`/agents/${agentId}`),
      apiRequest<Version[]>(`/agents/${agentId}/versions`),
    ])
      .then(([current, history]) => {
        if (!active) return;
        setAgent(current);
        setVersions(history);
        setError("");
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this agent.");
      });
    return () => { active = false; };
  }, [agentId]);

  async function perform(action: string) {
    setBusy(true);
    try {
      await apiRequest(`/agents/${agentId}/${action}`, { method: "POST" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update this agent.");
    } finally {
      setBusy(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agent) return;
    setBusy(true);
    try {
      const form = event.currentTarget;
      const formData = new FormData(form);
      const updated = await apiRequest<AgentDetail>(`/agents/${agentId}`, {
        method: "PATCH",
        body: {
          name: formData.get("name"),
          description: formData.get("description"),
          greeting: formData.get("greeting"),
          system_prompt: formData.get("system_prompt"),
        },
      });
      setAgent(updated);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save this agent.");
    } finally {
      setBusy(false);
    }
  }

  async function test(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setReply("");
    try {
      const result = await apiRequest<{ reply: string }>(`/agents/${agentId}/test`, {
        method: "POST",
        body: { messages: [{ role: "user", content: question }] },
      });
      setReply(result.reply);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not test this agent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="AI Agents">
      <div className="page-heading-row"><div><div className="eyebrow">AGENT CONFIGURATION</div><h1>{agent?.name ?? "Agent details"}</h1><p>Review and edit the draft. Published versions remain immutable snapshots.</p></div><div className="page-heading-actions">{agent?.status === "published" && <Link href={`/agents/${agentId}/playground`} className="button button-primary">Open voice playground <span>→</span></Link>}<Link href="/agents" className="button button-secondary">← All agents</Link></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {agent && <div className="agent-detail-grid">
        <form className="editor-card" onSubmit={save}>
          <div className="editor-section"><h2>Draft configuration</h2><p>Changes create a draft; publish again to make a new version live.</p>
            <div className="form-stack">
              <label>Agent name<input name="name" required minLength={2} maxLength={120} defaultValue={agent.name} /></label>
              <label>Description<input name="description" maxLength={500} defaultValue={agent.description} /></label>
              <label>Greeting<textarea name="greeting" rows={3} defaultValue={agent.greeting} /></label>
              <label>System prompt<textarea name="system_prompt" rows={8} required minLength={10} defaultValue={agent.system_prompt} /></label>
            </div>
            <div className="agent-settings-summary"><span>Language <strong>{agent.language}</strong></span><span>Voice <strong>{agent.voice}</strong></span><span>Max duration <strong>{Math.round(agent.max_call_duration / 60)} min</strong></span><span>Tools <strong>{agent.permitted_tools.join(", ")}</strong></span></div>
            <div className="editor-actions"><button className="button button-secondary" type="submit" disabled={busy}>Save draft</button><button className="button button-primary" type="button" onClick={() => void perform("publish")} disabled={busy || agent.status === "archived"}>Publish version <span>→</span></button></div>
          </div>
        </form>
        <div className="agent-side-stack">
          <section className="editor-card compact-editor-card"><div className="panel-heading"><div><h2>Playground</h2><p>Test an answer using the configured prompt.</p></div></div><form className="form-stack" onSubmit={test}><label>Customer message<textarea rows={3} required minLength={1} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="How long do I have to return an item?" /></label><button className="button button-primary" disabled={busy || !question}>Send test message <span>→</span></button></form>{reply && <div className="playground-reply"><strong>Agent response</strong><p>{reply}</p></div>}</section>
          <section className="editor-card compact-editor-card"><div className="panel-heading"><div><h2>Published versions</h2><p>Immutable configuration snapshots</p></div><span className={`agent-badge ${agent.status}`}>{agent.status}</span></div>{versions.length ? <div className="version-list">{versions.map((version) => <div className="version-row" key={version.id}><div><strong>Version {version.version}</strong><small>{new Date(version.published_at).toLocaleString()}</small></div><button className="text-link" onClick={() => void perform(`versions/${version.id}/rollback`)}>Roll back</button></div>)}</div> : <div className="empty-inline">No versions published yet.</div>}<div className="agent-lifecycle-actions">{agent.status === "published" && <button className="button button-secondary" onClick={() => void perform("pause")} disabled={busy}>Pause agent</button>}<button className="button button-secondary" onClick={() => void perform("archive")} disabled={busy || agent.status === "archived"}>Archive</button></div></section>
        </div>
      </div>}
    </WorkspaceFrame>
  );
}
