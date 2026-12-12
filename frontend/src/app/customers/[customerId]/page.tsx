"use client";

import Link from "next/link";
import { Suspense, type FormEvent, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiRequest, type Appointment, type Conversation, type Customer, type Ticket } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function CustomerDetailPage() {
  return <Suspense fallback={<div className="loading-card">Loading customer…</div>}><CustomerContent /></Suspense>;
}

function CustomerContent() {
  const { customerId } = useParams<{ customerId: string }>();
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<Customer>(`/customers/${customerId}`),
      apiRequest<Conversation[]>("/conversations?limit=100"),
      apiRequest<Ticket[]>("/tickets?limit=100"),
      apiRequest<Appointment[]>(`/appointments?customer_id=${encodeURIComponent(customerId)}&limit=100`),
    ])
      .then(([record, allConversations, allTickets, customerAppointments]) => {
        if (!active) return;
        setCustomer(record);
        setConversations(allConversations.filter((item) => item.customer_id === record.id));
        setTickets(allTickets.filter((item) => item.customer_id === record.id));
        setAppointments(customerAppointments);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load customer history."); });
    return () => { active = false; };
  }, [customerId]);

  async function updateCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    setBusy(true);
    try {
      const updated = await apiRequest<Customer>(`/customers/${customerId}`, {
        method: "PATCH",
        body: {
          name: formData.get("name"),
          email: formData.get("email"),
          phone: formData.get("phone"),
          external_id: formData.get("external_id") || null,
          tags: String(formData.get("tags") ?? "").split(",").map((tag) => tag.trim()).filter(Boolean),
        },
      });
      setCustomer(updated);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update customer.");
    } finally {
      setBusy(false);
    }
  }

  async function scheduleAppointment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    try {
      const appointment = await apiRequest<Appointment>("/appointments", {
        method: "POST",
        body: {
          customer_id: customerId,
          starts_at: new Date(String(values.get("starts_at"))).toISOString(),
          duration_minutes: Number(values.get("duration_minutes")),
          notes: values.get("notes") ?? "",
        },
      });
      setAppointments((current) => [appointment, ...current]);
      form.reset();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not schedule appointment.");
    } finally {
      setBusy(false);
    }
  }

  async function cancelAppointment(appointmentId: string) {
    setBusy(true);
    try {
      const updated = await apiRequest<Appointment>(`/appointments/${appointmentId}`, {
        method: "PATCH",
        body: { status: "cancelled" },
      });
      setAppointments((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not cancel appointment.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="Customers">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER PROFILE</div><h1>{customer?.name ?? "Customer"}</h1><p>{customer?.email ?? "Contact details and support history"}</p></div><Link className="button button-secondary" href="/customers">← All customers</Link></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {customer && <>
        <section className="summary-card"><div><span>Email</span><strong>{customer.email}</strong></div><div><span>Phone</span><strong>{customer.phone || "—"}</strong></div><div><span>Tags</span><strong>{customer.tags.join(", ") || "None"}</strong></div><div><span>Customer since</span><strong>{new Date(customer.created_at).toLocaleDateString()}</strong></div></section>
        <div className="detail-columns">
          <section className="panel"><div className="panel-heading"><div><h2>Customer profile</h2><p>Update contact details and CRM tags</p></div></div><form className="customer-profile-form" onSubmit={updateCustomer}><label>Name<input name="name" required maxLength={160} defaultValue={customer.name} /></label><label>Email<input name="email" type="email" required defaultValue={customer.email} /></label><label>Phone<input name="phone" maxLength={40} defaultValue={customer.phone} /></label><label>External ID<input name="external_id" maxLength={120} defaultValue={customer.external_id ?? ""} /></label><label>Tags <small>Comma-separated</small><input name="tags" defaultValue={customer.tags.join(", ")} /></label><button className="button button-primary" disabled={busy}>Save profile</button></form></section>
          <section className="panel"><div className="panel-heading"><div><h2>Appointments</h2><p>Scheduled customer follow-ups</p></div></div><form className="appointment-create-form" onSubmit={scheduleAppointment}><label>Start time<input name="starts_at" type="datetime-local" required /></label><label>Duration<select name="duration_minutes" defaultValue="30"><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">60 minutes</option></select></label><label>Notes<input name="notes" maxLength={2000} /></label><button className="button button-primary" disabled={busy}>Schedule</button></form>{appointments.length === 0 ? <div className="empty-inline">No appointments scheduled.</div> : <div className="simple-list">{appointments.map((appointment) => <div className="simple-list-row" key={appointment.id}><span><strong>{new Date(appointment.starts_at).toLocaleString()} · {appointment.duration_minutes} min</strong><small>{appointment.notes || appointment.status}</small></span>{appointment.status === "booked" ? <button className="text-link remove-member" disabled={busy} onClick={() => void cancelAppointment(appointment.id)}>Cancel</button> : <span className="status-pill blue">{appointment.status}</span>}</div>)}</div>}</section>
          <section className="panel"><div className="panel-heading"><div><h2>Tickets</h2><p>Support cases for this customer</p></div></div>{tickets.length === 0 ? <div className="empty-inline">No tickets found.</div> : <div className="simple-list">{tickets.map((ticket) => <Link className="simple-list-row" href={`/tickets/${ticket.id}`} key={ticket.id}><span><strong>{ticket.ticket_number} · {ticket.subject}</strong><small>{ticket.status} · {new Date(ticket.created_at).toLocaleDateString()}</small></span><span>→</span></Link>)}</div>}</section>
          <section className="panel"><div className="panel-heading"><div><h2>Conversations</h2><p>Voice sessions associated with this customer</p></div></div>{conversations.length === 0 ? <div className="empty-inline">No conversations found.</div> : <div className="simple-list">{conversations.map((conversation) => <Link className="simple-list-row" href={`/conversations/${conversation.id}`} key={conversation.id}><span><strong>{conversation.status}</strong><small>{new Date(conversation.started_at).toLocaleString()}</small></span><span>→</span></Link>)}</div>}</section>
        </div>
      </>}
    </WorkspaceFrame>
  );
}
