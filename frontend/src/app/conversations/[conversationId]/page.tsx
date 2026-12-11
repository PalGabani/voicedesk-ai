"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiRequest, type ConversationDetail } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function ConversationDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading conversation…</div>}><ConversationContent /></Suspense>;
}

function ConversationContent() {
  const { conversationId } = useParams<{ conversationId: string }>();
  const [conversation, setConversation] = useState<ConversationDetail | null>(null);
  const [error, setError] = useState("");
  const [summarizing, setSummarizing] = useState(false);

  useEffect(() => {
    let active = true;
    apiRequest<ConversationDetail>(`/conversations/${conversationId}`)
      .then((result) => { if (active) setConversation(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load this conversation."); });
    return () => { active = false; };
  }, [conversationId]);

  async function summarize() {
    setSummarizing(true);
    try {
      const summary = await apiRequest<{
        summary: string;
        intent: string;
        sentiment: string;
        resolution_status: string;
        escalation_required: boolean;
        escalation_reason: string | null;
        action_items: string[];
      }>(`/conversations/${conversationId}/summarize`, { method: "POST" });
      setConversation((current) => current ? { ...current, ...summary } : current);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not summarize this conversation.");
    } finally {
      setSummarizing(false);
    }
  }

  return (
    <WorkspaceFrame title="Conversations">
      <div className="page-heading-row"><div><div className="eyebrow">CONVERSATION DETAILS</div><h1>{conversation ? conversation.status.replace("_", " ") : "Conversation"}</h1><p>{conversation ? new Date(conversation.started_at).toLocaleString() : "Transcript and tool execution history"}</p></div><div className="page-heading-actions">{conversation?.ended_at && <button className="button button-primary" disabled={summarizing || conversation.messages.length === 0} onClick={() => void summarize()}>{summarizing ? "Summarizing…" : "Generate AI summary"}</button>}<Link className="button button-secondary" href="/conversations">← All conversations</Link></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {conversation && <>
        <section className="summary-card">
          <div><span>Agent</span><strong>{conversation.agent_id.slice(0, 8)}</strong></div>
          <div><span>Duration</span><strong>{Math.floor(conversation.duration_seconds / 60)}m {conversation.duration_seconds % 60}s</strong></div>
          <div><span>First response</span><strong>{conversation.first_response_latency_ms === null ? "—" : `${conversation.first_response_latency_ms} ms`}</strong></div>
          <div><span>Estimated cost</span><strong>${conversation.estimated_cost_usd.toFixed(4)}</strong></div>
          {conversation.escalation_reason && <div className="summary-wide"><span>Escalation reason</span><strong>{conversation.escalation_reason}</strong></div>}
        </section>
        {conversation.summary && <section className="panel conversation-summary"><div className="panel-heading"><div><h2>AI conversation summary</h2><p>{conversation.intent} · {conversation.sentiment} sentiment · {conversation.resolution_status}</p></div>{conversation.escalation_required && <span className="status-pill amber">Escalation recommended</span>}</div><p>{conversation.summary}</p>{conversation.action_items.length > 0 && <ul>{conversation.action_items.map((item) => <li key={item}>{item}</li>)}</ul>}</section>}
        <div className="detail-columns">
          <section className="panel"><div className="panel-heading"><div><h2>Transcript</h2><p>Stored customer and agent messages</p></div></div>
            {conversation.messages.length === 0 ? <div className="empty-inline">No transcript messages were recorded.</div> : <div className="detail-transcript">{conversation.messages.map((message) => <article className={`transcript-line ${message.role === "user" ? "user" : "assistant"}`} key={message.id}><strong>{message.role === "user" ? "Customer" : "Agent"} · {new Date(message.created_at).toLocaleTimeString()}</strong><p>{message.content}</p></article>)}</div>}
          </section>
          <section className="panel"><div className="panel-heading"><div><h2>Tool activity</h2><p>Audited server-side actions</p></div></div>
            {conversation.tool_executions.length === 0 ? <div className="empty-inline">No tools were executed.</div> : <div className="tool-list">{conversation.tool_executions.map((tool) => <article className="tool-row" key={tool.id}><div><strong>{tool.tool_name}</strong><span>{new Date(tool.created_at).toLocaleString()}</span></div><span className={`status-pill ${tool.status === "succeeded" ? "green" : tool.status === "failed" ? "red" : "amber"}`}>{tool.status}</span><pre>{JSON.stringify(tool.result ?? { error: tool.error_message }, null, 2)}</pre></article>)}</div>}
          </section>
        </div>
      </>}
    </WorkspaceFrame>
  );
}
