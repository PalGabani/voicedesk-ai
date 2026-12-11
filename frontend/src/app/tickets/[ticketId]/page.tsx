"use client";

import Link from "next/link";
import { type FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiRequest, type TicketDetail } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

const nextStatuses: Record<string, string[]> = {
  open: ["assigned", "in_progress", "resolved"],
  assigned: ["in_progress", "resolved"],
  in_progress: ["resolved"],
  resolved: ["closed", "in_progress"],
  closed: [],
};

export default function TicketDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading ticket…</div>}><TicketContent /></Suspense>;
}

function TicketContent() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadTicket = useCallback(async () => {
    try {
      setTicket(await apiRequest<TicketDetail>(`/tickets/${ticketId}`));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load this ticket.");
    }
  }, [ticketId]);

  useEffect(() => {
    let active = true;
    apiRequest<TicketDetail>(`/tickets/${ticketId}`)
      .then((result) => { if (active) setTicket(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load this ticket."); });
    return () => { active = false; };
  }, [ticketId]);

  async function updateStatus(status: string) {
    setBusy(true);
    try {
      await apiRequest(`/tickets/${ticketId}`, { method: "PATCH", body: { status } });
      await loadTicket();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update ticket status.");
    } finally {
      setBusy(false);
    }
  }

  async function addComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await apiRequest(`/tickets/${ticketId}/comments`, { method: "POST", body: { body: comment, is_internal: true } });
      setComment("");
      await loadTicket();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add an internal note.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="Tickets">
      <div className="page-heading-row"><div><div className="eyebrow">TICKET DETAILS</div><h1>{ticket?.ticket_number ?? "Ticket"}</h1><p>{ticket?.subject ?? "Issue details and internal notes"}</p></div><Link className="button button-secondary" href="/tickets">← All tickets</Link></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {ticket && <>
        <section className="panel ticket-detail-card"><div className="ticket-detail-heading"><div><span className={`priority-label ${ticket.priority}`}>{ticket.priority} priority</span><h2>{ticket.subject}</h2><p>{ticket.description}</p></div><div className="ticket-status-control"><span className="status-pill blue">{ticket.status.replace("_", " ")}</span>{nextStatuses[ticket.status]?.map((status) => <button className="button button-secondary" key={status} disabled={busy} onClick={() => void updateStatus(status)}>Mark {status.replace("_", " ")}</button>)}</div></div>
          <div className="ticket-meta"><span>Category <strong>{ticket.category}</strong></span><span>Source <strong>{ticket.source}</strong></span><span>Created <strong>{new Date(ticket.created_at).toLocaleString()}</strong></span>{ticket.customer_id && <span>Customer <Link href={`/customers/${ticket.customer_id}`}>View profile →</Link></span>}{ticket.conversation_id && <span>Conversation <Link href={`/conversations/${ticket.conversation_id}`}>View transcript →</Link></span>}</div>
        </section>
        <section className="panel note-panel"><div className="panel-heading"><div><h2>Internal notes</h2><p>Visible to workspace members only</p></div></div>
          <form className="note-form" onSubmit={addComment}><textarea required minLength={1} maxLength={6000} rows={3} value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Add an internal update…" /><button className="button button-primary" disabled={busy || !comment.trim()}>Add note <span>→</span></button></form>
          {ticket.comments.length === 0 ? <div className="empty-inline">No internal notes yet.</div> : <div className="note-list">{ticket.comments.map((item) => <article className="note-row" key={item.id}><strong>{item.is_internal ? "Internal note" : "Customer comment"} · {new Date(item.created_at).toLocaleString()}</strong><p>{item.body}</p></article>)}</div>}
        </section>
      </>}
    </WorkspaceFrame>
  );
}
