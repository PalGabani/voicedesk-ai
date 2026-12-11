"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Agent, apiRequest } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAgents = useCallback(async () => {
    try {
      setAgents(await apiRequest<Agent[]>("/agents"));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load agents.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    apiRequest<Agent[]>("/agents")
      .then((result) => {
        if (!active) return;
        setAgents(result);
        setError("");
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load agents.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function changeStatus(agent: Agent) {
    const action = agent.status === "published" ? "pause" : "publish";
    try {
      await apiRequest(`/agents/${agent.id}/${action}`, { method: "POST" });
      await loadAgents();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update agent.");
    }
  }

  return (
    <WorkspaceFrame title="AI Agents">
      <div className="page-heading-row">
        <div><div className="eyebrow">YOUR SUPPORT TEAM</div><h1>AI agents</h1><p>Configure, test, and publish the agents that support your customers.</p></div>
        <Link href="/agents/new" className="button button-primary"><span>＋</span> Create an agent</Link>
      </div>
      {error && <div className="page-alert" role="alert">{error.includes("authentication") ? <>Sign in to manage your workspace. <Link href="/login">Sign in →</Link></> : error}</div>}
      {loading ? <div className="loading-card">Loading agents…</div> : agents.length === 0 ? (
        <section className="empty-card"><span className="empty-mark">✳</span><h2>{error ? "Connect your workspace" : "Build your first AI agent"}</h2><p>{error ? "Sign in with a workspace account to see its agents." : "Start with an agent’s voice, greeting, and support instructions. You can publish a version when it is ready."}</p>{error ? <Link className="button button-secondary" href="/login">Sign in</Link> : <Link className="button button-primary" href="/agents/new">Create your first agent <span>→</span></Link>}</section>
      ) : (
        <section className="agent-grid">
          {agents.map((agent) => (
            <article className="agent-card" key={agent.id}>
              <div className="agent-card-head"><span className="agent-avatar agent-purple">✳</span><span className={`agent-badge ${agent.status}`}>{agent.status.replace("_", " ")}</span></div>
              <h2>{agent.name}</h2><p>{agent.description || "No description yet."}</p>
              <div className="agent-card-meta"><span>{agent.language.toUpperCase()}</span><span>Voice: {agent.voice}</span></div>
              <div className="agent-card-actions"><Link href={`/agents/${agent.id}`} className="button button-secondary">Configure</Link><button className="button button-primary" onClick={() => void changeStatus(agent)} disabled={agent.status === "archived"}>{agent.status === "published" ? "Pause" : "Publish"}</button></div>
            </article>
          ))}
        </section>
      )}
    </WorkspaceFrame>
  );
}
