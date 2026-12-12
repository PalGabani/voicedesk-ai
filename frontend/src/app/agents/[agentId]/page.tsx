"use client";

import Link from "next/link";
import { Suspense, type FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Agent, apiRequest, type KnowledgeBase } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

type Version = { id: string; version: number; published_at: string };
type AgentDetail = Agent & {
  greeting: string;
  system_prompt: string;
  fallback_text: string;
  permitted_tools: string[];
  knowledge_base_ids: string[];
  max_call_duration: number;
};

const availableTools = [
  ["search_knowledge_base", "Search selected knowledge"],
  ["get_customer", "Verify a customer"],
  ["get_order_status", "Look up order status"],
  ["create_support_ticket", "Create support tickets"],
  ["check_availability", "Check appointment slots"],
  ["book_appointment", "Book appointments"],
  ["send_email", "Send email confirmations"],
  ["transfer_to_human", "Request human follow-up"],
  ["end_call", "End the conversation"],
];

export default function AgentDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading agent…</div>}><AgentDetailContent /></Suspense>;
}

function AgentDetailContent() {
  const { agentId } = useParams<{ agentId: string }>();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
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
      apiRequest<KnowledgeBase[]>("/knowledge/bases"),
    ])
      .then(([current, history, bases]) => {
        if (!active) return;
        setAgent(current);
        setVersions(history);
        setKnowledgeBases(bases);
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
          language: formData.get("language"),
          voice: formData.get("voice"),
          speaking_rate: Number(formData.get("speaking_rate")),
          max_call_duration: Number(formData.get("max_call_duration")),
          greeting: formData.get("greeting"),
          system_prompt: formData.get("system_prompt"),
          fallback_text: formData.get("fallback_text"),
          business_hours: JSON.parse(String(formData.get("business_hours"))),
          escalation_rules: JSON.parse(String(formData.get("escalation_rules"))),
          permitted_tools: formData.getAll("permitted_tools"),
          knowledge_base_ids: formData.getAll("knowledge_base_ids"),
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
              <label>Language<select name="language" defaultValue={agent.language}><option value="en">English</option></select></label>
              <label>Voice<select name="voice" defaultValue={agent.voice}><option value="marin">Marin</option><option value="pearl">Pearl</option><option value="willow">Willow</option><option value="meridian">Meridian</option><option value="vesper">Vesper</option><option value="gleam">Gleam</option><option value="ripple">Ripple</option><option value="halo">Halo</option></select></label>
              <label>Speaking speed: {agent.speaking_rate.toFixed(1)}×<input name="speaking_rate" type="range" min="0.5" max="2" step="0.1" defaultValue={agent.speaking_rate} /></label>
              <label>Maximum call duration<select name="max_call_duration" defaultValue={agent.max_call_duration}><option value="300">5 minutes</option><option value="900">15 minutes</option><option value="1800">30 minutes</option><option value="3600">60 minutes</option><option value="7200">120 minutes</option></select></label>
              <label>Greeting<textarea name="greeting" rows={3} defaultValue={agent.greeting} /></label>
              <label>System prompt<textarea name="system_prompt" rows={8} required minLength={10} defaultValue={agent.system_prompt} /></label>
              <label>Fallback response<textarea name="fallback_text" rows={3} required defaultValue={agent.fallback_text} /></label>
              <label>Business-hours schedule (JSON)<textarea name="business_hours" rows={6} defaultValue={JSON.stringify(agent.business_hours, null, 2)} /><small className="editor-hint">Use timezone, always_open, and weekday schedules with HH:MM open/close times.</small></label>
              <label>Escalation rules (JSON)<textarea name="escalation_rules" rows={5} defaultValue={JSON.stringify(agent.escalation_rules, null, 2)} /><small className="editor-hint">Supported keys: max_tool_failures, escalate_on_low_confidence, sensitive_keywords.</small></label>
            </div>
            <div className="editor-section"><h3>Knowledge bases</h3>{knowledgeBases.length ? <div className="agent-choice-list">{knowledgeBases.map((base) => <label key={base.id}><input type="checkbox" name="knowledge_base_ids" value={base.id} defaultChecked={agent.knowledge_base_ids.includes(base.id)} /><span>{base.name}</span></label>)}</div> : <div className="empty-inline">No knowledge bases available.</div>}</div>
            <div className="editor-section"><h3>Permitted tools</h3><div className="agent-choice-list">{availableTools.map(([tool, title]) => <label key={tool}><input type="checkbox" name="permitted_tools" value={tool} defaultChecked={agent.permitted_tools.includes(tool)} /><span>{title}<small>{tool}</small></span></label>)}</div></div>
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
