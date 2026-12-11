"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { apiRequest, type Customer, type Ticket } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function TicketsPage() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  async function loadTickets() {
    try {
      const results = await apiRequest<Ticket[]>("/tickets?limit=100");
      setTickets(results);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load tickets.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([apiRequest<Ticket[]>("/tickets?limit=100"), apiRequest<Customer[]>("/customers?limit=100")])
      .then(([ticketResults, customerResults]) => {
        if (!active) return;
        setTickets(ticketResults);
        setCustomers(customerResults);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load support data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function createTicket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    setBusy(true);
    try {
      await apiRequest<Ticket>("/tickets", {
        method: "POST",
        body: {
          subject: formData.get("subject"),
          description: formData.get("description"),
          category: formData.get("category"),
          priority: formData.get("priority"),
          customer_id: formData.get("customer_id") || null,
        },
      });
      form.reset();
      await loadTickets();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create ticket.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="Tickets">
      <div className="page-heading-row"><div><div className="eyebrow">SUPPORT WORKFLOW</div><h1>Tickets</h1><p>Track customer issues, internal notes, and resolution status.</p></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      <section className="panel ticket-create-panel"><div className="panel-heading"><div><h2>Create a ticket</h2><p>Record a customer issue for your support team.</p></div></div>
        <form className="ticket-create-form" onSubmit={createTicket}>
          <label>Subject<input name="subject" required minLength={3} maxLength={240} placeholder="Brief issue summary" /></label>
          <label>Description<textarea name="description" required minLength={3} maxLength={10000} rows={3} placeholder="Describe the issue and any troubleshooting completed" /></label>
          <div className="ticket-form-row"><label>Category<input name="category" required minLength={2} maxLength={80} defaultValue="general" /></label><label>Priority<select name="priority" defaultValue="normal"><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select></label><label>Customer<select name="customer_id" defaultValue=""><option value="">Unlinked</option>{customers.map((customer) => <option value={customer.id} key={customer.id}>{customer.name} · {customer.email}</option>)}</select></label><button className="button button-primary" disabled={busy}>{busy ? "Creating…" : "Create ticket"} <span>→</span></button></div>
        </form>
      </section>
      <section className="panel data-panel"><div className="panel-heading"><div><h2>All tickets</h2><p>{tickets.length} tickets in this workspace</p></div></div>
        {loading ? <div className="loading-card">Loading tickets…</div> : tickets.length === 0 ? <div className="empty-inline">No tickets yet. Create one above or ask a published voice agent to file a support request.</div> : <div className="table-scroll"><table><thead><tr><th>TICKET</th><th>CATEGORY</th><th>PRIORITY</th><th>STATUS</th><th>UPDATED</th><th /></tr></thead><tbody>
          {tickets.map((ticket) => <tr key={ticket.id}><td><strong>{ticket.ticket_number}</strong><small className="table-subtext">{ticket.subject}</small></td><td>{ticket.category}</td><td><span className={`priority-label ${ticket.priority}`}>{ticket.priority}</span></td><td><span className="status-pill blue">{ticket.status.replace("_", " ")}</span></td><td>{new Date(ticket.updated_at).toLocaleString()}</td><td><Link className="text-link" href={`/tickets/${ticket.id}`}>Open →</Link></td></tr>)}
        </tbody></table></div>}
      </section>
    </WorkspaceFrame>
  );
}
