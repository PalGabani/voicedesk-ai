"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest, type Conversation } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function ConversationsPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    apiRequest<Conversation[]>("/conversations?limit=100")
      .then((result) => {
        if (active) setConversations(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load conversations.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  return (
    <WorkspaceFrame title="Conversations">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER INTERACTIONS</div><h1>Conversations</h1><p>Review call outcomes, transcripts, and server-side tool activity.</p></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      <section className="panel data-panel">
        <div className="panel-heading"><div><h2>Recent sessions</h2><p>{conversations.length} conversations in this workspace</p></div></div>
        {loading ? <div className="loading-card">Loading conversations…</div> : conversations.length === 0 ? <div className="empty-inline">No conversations yet. Publish an agent and start a browser voice session.</div> : (
          <div className="table-scroll"><table><thead><tr><th>STARTED</th><th>AGENT</th><th>STATUS</th><th>DURATION</th><th>COST</th><th /></tr></thead><tbody>
            {conversations.map((conversation) => <tr key={conversation.id}>
              <td>{new Date(conversation.started_at).toLocaleString()}</td>
              <td>{conversation.agent_id.slice(0, 8)}</td>
              <td><span className={`status-pill ${conversation.status === "completed" ? "green" : conversation.status === "escalated" ? "amber" : conversation.status === "failed" ? "red" : "blue"}`}>{conversation.status.replace("_", " ")}</span></td>
              <td>{Math.floor(conversation.duration_seconds / 60)}m {conversation.duration_seconds % 60}s</td>
              <td>${conversation.estimated_cost_usd.toFixed(4)}</td>
              <td><Link className="text-link" href={`/conversations/${conversation.id}`}>Details →</Link></td>
            </tr>)}
          </tbody></table></div>
        )}
      </section>
    </WorkspaceFrame>
  );
}
