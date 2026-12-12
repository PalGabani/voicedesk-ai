"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";
import {
  apiRequest,
  type Agent,
  type AnalyticsOverview,
  type Conversation,
  type Customer,
  type UsageSummary,
} from "@/lib/api";

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function statusTone(status: string): string {
  if (status === "completed" || status === "published") return "green";
  if (status === "failed" || status === "escalated" || status === "archived") return "amber";
  return "blue";
}

export default function Home() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<AnalyticsOverview>("/analytics/overview?days=7"),
      apiRequest<UsageSummary>("/usage"),
      apiRequest<Agent[]>("/agents"),
      apiRequest<Conversation[]>("/conversations?limit=8"),
      apiRequest<Customer[]>("/customers?limit=100"),
    ])
      .then(([metrics, currentUsage, agentList, recentConversations, customerList]) => {
        if (!active) return;
        setOverview(metrics);
        setUsage(currentUsage);
        setAgents(agentList);
        setConversations(recentConversations);
        setCustomers(customerList);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load workspace data.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const maximum = Math.max(1, ...(overview?.daily_activity.map((item) => item.conversations) ?? []));
  const usagePercent = usage
    ? Math.min(100, Math.round(usage.voice_seconds / Math.max(usage.voice_limit_seconds, 1) * 100))
    : 0;
  const customersById = new Map(customers.map((customer) => [customer.id, customer]));
  const agentsById = new Map(agents.map((agent) => [agent.id, agent]));

  return (
    <WorkspaceFrame title="Overview">
      <div className="page-heading-row"><div><div className="eyebrow">WORKSPACE OVERVIEW</div><h1>Overview</h1><p>Current performance from this workspace&apos;s conversation, agent, and usage records.</p></div><Link className="button button-primary" href="/agents/new"><span>＋</span> Create an agent</Link></div>
      {error && <div className="page-alert" role="alert">{error}{error.includes("authentication") && <Link href="/login">Sign in →</Link>}</div>}
      {loading ? <div className="loading-card">Loading workspace metrics…</div> : overview && usage ? <>
        {usage.alert_state !== "normal" && <div className={`page-alert usage-warning ${usage.alert_state === "limit_reached" ? "reached" : ""}`} role="status">{usage.alert_state === "limit_reached" ? "Monthly voice limit reached. New voice sessions are blocked until the next calendar month." : `Voice usage has reached the ${usage.alert_threshold_percent}% alert threshold.`}</div>}
        <section className="analytics-card-grid" aria-label="Workspace metrics">
          <article className="metric-card"><div className="metric-top"><span>Conversations · 7 days</span><span className="metric-icon violet">◷</span></div><div className="metric-value">{overview.total_conversations}</div><div className="metric-foot"><span>{overview.active_conversations} active</span><span>{overview.failed_conversations} failed</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>AI resolution rate</span><span className="metric-icon mint">✓</span></div><div className="metric-value">{overview.ai_resolution_rate_percent === null ? "—" : `${overview.ai_resolution_rate_percent}%`}</div><div className="metric-foot"><span>{overview.analyzed_conversations} analyzed</span><span>completed calls</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Average response latency</span><span className="metric-icon blue">↗</span></div><div className="metric-value">{overview.average_first_response_latency_ms === null ? "—" : `${overview.average_first_response_latency_ms}ms`}</div><div className="metric-foot"><span>measured first responses</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Voice usage · month</span><span className="metric-icon violet">◴</span></div><div className="metric-value">{usagePercent}%</div><div className="metric-foot"><span>{formatDuration(usage.voice_seconds)}</span><span>of {formatDuration(usage.voice_limit_seconds)}</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Estimated cost · month</span><span className="metric-icon amber">◈</span></div><div className="metric-value">${usage.estimated_cost_usd.toFixed(2)}</div><div className="metric-foot"><span>estimate only</span><span>not an invoice</span></div></article>
        </section>
        <div className="detail-columns analytics-columns">
          <section className="panel"><div className="panel-heading"><div><h2>Conversation activity</h2><p>Daily totals and completed conversations · last 7 days</p></div></div>
            <div className="activity-bars">{overview.daily_activity.map((item) => <div className="activity-bar-column" key={item.day}><div className="activity-bar-value">{item.conversations}</div><div className="activity-bar-track"><span style={{ height: `${Math.max(3, item.conversations / maximum * 100)}%` }}><i style={{ height: `${item.completed / Math.max(1, item.conversations) * 100}%` }} /></span></div><small>{new Date(`${item.day}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" })}</small></div>)}</div>
            <div className="analytics-legend"><span><i /> Conversations</span><span className="success-legend"><i /> Completed</span></div>
          </section>
          <section className="panel"><div className="panel-heading"><div><h2>Workspace limits</h2><p>{usage.plan_name} plan</p></div><Link className="text-link" href="/settings">Settings →</Link></div>
            <div className="usage-meter"><span style={{ width: `${usagePercent}%` }} /></div><div className="usage-numbers"><strong>{formatDuration(usage.voice_seconds)}</strong><span>of {formatDuration(usage.voice_limit_seconds)} voice quota</span></div>
            <div className="usage-cost"><span>Active agents</span><strong>{usage.agent_count} / {usage.agent_limit}</strong></div><div className="usage-cost"><span>Concurrent voice sessions</span><strong>Up to {usage.concurrent_session_limit}</strong></div><div className="usage-cost"><span>Escalations · 7 days</span><strong>{overview.escalated_conversations}</strong></div>
          </section>
        </div>
        <section className="panel data-panel"><div className="panel-heading"><div><h2>AI agents</h2><p>{agents.length} configured in this workspace</p></div><Link className="text-link" href="/agents">View all →</Link></div>
          {agents.length === 0 ? <div className="empty-inline">No agents yet. Create one to start configuring your support workflow.</div> : <div className="agent-grid">{agents.slice(0, 6).map((agent) => <article className="agent-card" key={agent.id}><div className="agent-card-head"><span className="agent-badge">{agent.language} · {agent.voice}</span><span className={`status-pill ${statusTone(agent.status)}`}>{agent.status}</span></div><h2>{agent.name}</h2><p>{agent.description || "No description provided."}</p><div className="agent-card-meta"><span>Updated {new Date(agent.updated_at).toLocaleDateString()}</span></div><div className="agent-card-actions"><Link className="button button-secondary" href={`/agents/${agent.id}`}>Open agent →</Link></div></article>)}</div>}
        </section>
        <section className="panel data-panel"><div className="panel-heading"><div><h2>Recent conversations</h2><p>Latest interactions from this workspace</p></div><Link className="text-link" href="/conversations">View all →</Link></div>
          {conversations.length === 0 ? <div className="empty-inline">No conversations have been recorded yet.</div> : <div className="table-scroll"><table><thead><tr><th>CUSTOMER</th><th>AGENT</th><th>STATUS</th><th>INTENT</th><th>STARTED</th></tr></thead><tbody>
            {conversations.map((conversation) => {
              const customer = conversation.customer_id ? customersById.get(conversation.customer_id) : undefined;
              const agent = agentsById.get(conversation.agent_id);
              return <tr key={conversation.id}><td><Link className="customer-link" href={`/conversations/${conversation.id}`}>{customer?.name ?? (conversation.customer_id ? "Customer" : "Unlinked caller")}<span className="table-subtext">{customer?.email ?? (conversation.customer_id ? conversation.customer_id.slice(0, 8) : "No customer record")}</span></Link></td><td>{agent?.name ?? "Unavailable agent"}</td><td><span className={`status-pill ${statusTone(conversation.status)}`}>{conversation.status.replaceAll("_", " ")}</span></td><td>{conversation.intent ?? "—"}</td><td>{new Date(conversation.started_at).toLocaleString()}</td></tr>;
            })}
          </tbody></table></div>}
        </section>
        <div className="analytics-quick-links"><Link href="/customers">Browse customers →</Link><Link href="/tickets">Manage support tickets →</Link><Link href="/analytics">Detailed analytics →</Link></div>
        <footer className="dashboard-footer"><span>VoiceDesk AI <span>·</span> Live workspace data</span><span>Provider costs are estimates</span></footer>
      </> : null}
    </WorkspaceFrame>
  );
}
