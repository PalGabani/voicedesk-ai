"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest, type AnalyticsOverview, type UsageSummary } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

export default function AnalyticsPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<AnalyticsOverview>("/analytics/overview?days=7"),
      apiRequest<UsageSummary>("/usage"),
    ])
      .then(([metrics, currentUsage]) => {
        if (!active) return;
        setOverview(metrics);
        setUsage(currentUsage);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load analytics."); });
    return () => { active = false; };
  }, []);

  const maximum = Math.max(1, ...(overview?.daily_activity.map((item) => item.conversations) ?? []));
  const usagePercent = usage ? Math.min(100, Math.round(usage.voice_seconds / Math.max(usage.voice_limit_seconds, 1) * 100)) : 0;

  return (
    <WorkspaceFrame title="Analytics">
      <div className="page-heading-row"><div><div className="eyebrow">WORKSPACE PERFORMANCE</div><h1>Analytics & usage</h1><p>Operational metrics calculated from this workspace&apos;s conversation and tool records.</p></div><Link className="button button-secondary" href="/">← Overview</Link></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {!overview || !usage ? <div className="loading-card">Loading analytics…</div> : <>
        {usage.alert_state !== "normal" && <div className={`page-alert usage-warning ${usage.alert_state === "limit_reached" ? "reached" : ""}`} role="status">{usage.alert_state === "limit_reached" ? "Monthly voice limit reached. New voice sessions are blocked until the next calendar month." : `Voice usage has reached the ${usage.alert_threshold_percent}% alert threshold. Review the workspace plan before the quota is exhausted.`}</div>}
        <section className="analytics-card-grid">
          <article className="metric-card"><div className="metric-top"><span>Conversations · 7 days</span><span className="metric-icon violet">◷</span></div><div className="metric-value">{overview.total_conversations}</div><div className="metric-foot"><span>{overview.active_conversations} active</span><span>{overview.failed_conversations} failed</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Completed</span><span className="metric-icon mint">✓</span></div><div className="metric-value">{overview.completed_conversations}</div><div className="metric-foot"><span>{overview.escalated_conversations} escalated</span><span>recorded outcomes</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>AI resolution rate</span><span className="metric-icon mint">✳</span></div><div className="metric-value">{overview.ai_resolution_rate_percent === null ? "—" : `${overview.ai_resolution_rate_percent}%`}</div><div className="metric-foot"><span>{overview.analyzed_conversations} analyzed</span><span>summarized calls</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Average duration</span><span className="metric-icon blue">◴</span></div><div className="metric-value">{formatDuration(overview.average_duration_seconds)}</div><div className="metric-foot"><span>First response</span><span>{overview.average_first_response_latency_ms === null ? "No data" : `${overview.average_first_response_latency_ms} ms`}</span></div></article>
          <article className="metric-card"><div className="metric-top"><span>Estimated cost · month</span><span className="metric-icon amber">◈</span></div><div className="metric-value">${usage.estimated_cost_usd.toFixed(2)}</div><div className="metric-foot"><span>Usage estimate</span><span>not an invoice</span></div></article>
        </section>
        <div className="detail-columns analytics-columns">
          <section className="panel"><div className="panel-heading"><div><h2>Conversation activity</h2><p>Started in the last seven days</p></div></div>
            <div className="activity-bars">{overview.daily_activity.map((item) => <div className="activity-bar-column" key={item.day}><div className="activity-bar-value">{item.conversations}</div><div className="activity-bar-track"><span style={{ height: `${Math.max(3, item.conversations / maximum * 100)}%` }}><i style={{ height: `${item.completed / Math.max(1, item.conversations) * 100}%` }} /></span></div><small>{new Date(`${item.day}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" })}</small></div>)}</div>
            <div className="analytics-legend"><span><i /> Conversations</span><span className="success-legend"><i /> Completed</span></div>
          </section>
          <section className="panel usage-panel"><div className="panel-heading"><div><h2>Monthly voice usage</h2><p>{usage.plan_name} plan · {new Date(`${usage.month}T12:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" })}</p></div><strong>{usagePercent}%</strong></div>
            <div className="usage-meter"><span style={{ width: `${usagePercent}%` }} /></div><div className="usage-numbers"><strong>{formatDuration(usage.voice_seconds)}</strong><span>of {formatDuration(usage.voice_limit_seconds)}</span></div><div className="usage-cost"><span>Active agents</span><strong>{usage.agent_count} / {usage.agent_limit}</strong></div><div className="usage-cost"><span>Concurrent voice sessions</span><strong>Up to {usage.concurrent_session_limit}</strong></div><div className="usage-cost"><span>Tool executions</span><strong>{overview.successful_tool_executions} / {overview.tool_executions} successful</strong></div><div className="usage-cost"><span>Estimated provider cost</span><strong>${usage.estimated_cost_usd.toFixed(4)}</strong></div>
          </section>
        </div>
        <section className="panel top-intents-panel"><div className="panel-heading"><div><h2>Top conversation intents</h2><p>Only intents from generated conversation summaries are included.</p></div></div>{overview.top_intents.length === 0 ? <div className="empty-inline">Generate summaries to see intent trends.</div> : <div className="simple-list">{overview.top_intents.map((item) => <div className="simple-list-row" key={item.intent}><span><strong>{item.intent}</strong><small>Classified from saved conversation analysis</small></span><span className="status-pill blue">{item.conversations}</span></div>)}</div>}{overview.model_usage.length > 0 && <div className="model-usage-list">{overview.model_usage.map((item) => <div key={item.model}><span>{item.model}</span><strong>{formatDuration(item.voice_seconds)}</strong></div>)}</div>}</section>
        <section className="analytics-quick-links"><Link href="/conversations">Review conversations →</Link><Link href="/tickets">Manage support tickets →</Link><Link href="/customers">Browse customers →</Link></section>
      </>}
    </WorkspaceFrame>
  );
}
