"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiRequest, type Conversation, type Customer, type Ticket } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function CustomerDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading customer…</div>}><CustomerContent /></Suspense>;
}

function CustomerContent() {
  const { customerId } = useParams<{ customerId: string }>();
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<Customer>(`/customers/${customerId}`),
      apiRequest<Conversation[]>("/conversations?limit=100"),
      apiRequest<Ticket[]>("/tickets?limit=100"),
    ])
      .then(([record, allConversations, allTickets]) => {
        if (!active) return;
        setCustomer(record);
        setConversations(allConversations.filter((item) => item.customer_id === record.id));
        setTickets(allTickets.filter((item) => item.customer_id === record.id));
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load customer history."); });
    return () => { active = false; };
  }, [customerId]);

  return (
    <WorkspaceFrame title="Customers">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER PROFILE</div><h1>{customer?.name ?? "Customer"}</h1><p>{customer?.email ?? "Contact details and support history"}</p></div><Link className="button button-secondary" href="/customers">← All customers</Link></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {customer && <>
        <section className="summary-card"><div><span>Email</span><strong>{customer.email}</strong></div><div><span>Phone</span><strong>{customer.phone || "—"}</strong></div><div><span>Tags</span><strong>{customer.tags.join(", ") || "None"}</strong></div><div><span>Customer since</span><strong>{new Date(customer.created_at).toLocaleDateString()}</strong></div></section>
        <div className="detail-columns">
          <section className="panel"><div className="panel-heading"><div><h2>Tickets</h2><p>Support cases for this customer</p></div></div>{tickets.length === 0 ? <div className="empty-inline">No tickets found.</div> : <div className="simple-list">{tickets.map((ticket) => <Link className="simple-list-row" href={`/tickets/${ticket.id}`} key={ticket.id}><span><strong>{ticket.ticket_number} · {ticket.subject}</strong><small>{ticket.status} · {new Date(ticket.created_at).toLocaleDateString()}</small></span><span>→</span></Link>)}</div>}</section>
          <section className="panel"><div className="panel-heading"><div><h2>Conversations</h2><p>Voice sessions associated with this customer</p></div></div>{conversations.length === 0 ? <div className="empty-inline">No conversations found.</div> : <div className="simple-list">{conversations.map((conversation) => <Link className="simple-list-row" href={`/conversations/${conversation.id}`} key={conversation.id}><span><strong>{conversation.status}</strong><small>{new Date(conversation.started_at).toLocaleString()}</small></span><span>→</span></Link>)}</div>}</section>
        </div>
      </>}
    </WorkspaceFrame>
  );
}
