"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import {
  apiRequest,
  type Appointment,
  type Customer,
} from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function AppointmentsPage() {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [status, setStatus] = useState("booked");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<Appointment[]>("/appointments?limit=100"),
      apiRequest<Customer[]>("/customers?limit=100"),
    ])
      .then(([appointmentList, customerList]) => {
        if (!active) return;
        setAppointments(appointmentList);
        setCustomers(customerList);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load appointments."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function createAppointment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    try {
      const appointment = await apiRequest<Appointment>("/appointments", {
        method: "POST",
        body: {
          customer_id: values.get("customer_id"),
          starts_at: new Date(String(values.get("starts_at"))).toISOString(),
          duration_minutes: Number(values.get("duration_minutes")),
          notes: values.get("notes") ?? "",
        },
      });
      setAppointments((current) => [appointment, ...current]);
      form.reset();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create appointment.");
    } finally {
      setBusy(false);
    }
  }

  async function updateAppointment(appointmentId: string, nextStatus: "cancelled" | "completed") {
    setBusy(true);
    try {
      const updated = await apiRequest<Appointment>(`/appointments/${appointmentId}`, {
        method: "PATCH",
        body: { status: nextStatus },
      });
      setAppointments((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update appointment.");
    } finally {
      setBusy(false);
    }
  }

  const visibleAppointments = appointments.filter((item) => status === "all" || item.status === status);
  const customerName = (customerId: string) => customers.find((customer) => customer.id === customerId)?.name ?? "Unknown customer";

  return (
    <WorkspaceFrame title="Appointments">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER FOLLOW-UPS</div><h1>Appointments</h1><p>Schedule and track customer appointments. Overlapping bookings are rejected.</p></div><Link className="button button-secondary" href="/customers">Customer directory →</Link></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      <section className="panel appointment-create-panel"><div className="panel-heading"><div><h2>Schedule an appointment</h2><p>Appointments use the time zone selected by your browser.</p></div></div>
        {customers.length === 0 ? <div className="empty-inline">Create a customer record before scheduling.</div> : <form className="appointment-create-form" onSubmit={createAppointment}><label>Customer<select name="customer_id" required defaultValue=""><option value="" disabled>Select customer</option>{customers.map((customer) => <option value={customer.id} key={customer.id}>{customer.name} · {customer.email}</option>)}</select></label><label>Start time<input name="starts_at" type="datetime-local" required /></label><label>Duration<select name="duration_minutes" defaultValue="30"><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">60 minutes</option><option value="120">120 minutes</option></select></label><label>Notes<input name="notes" maxLength={2000} placeholder="Optional" /></label><button className="button button-primary" disabled={busy}>{busy ? "Saving…" : "Schedule"} <span>→</span></button></form>}
      </section>
      <section className="panel data-panel"><div className="panel-heading"><div><h2>Appointments</h2><p>{visibleAppointments.length} {status === "all" ? "total" : status} appointments</p></div><select aria-label="Filter appointments" value={status} onChange={(event) => setStatus(event.target.value)}><option value="booked">Booked</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option><option value="all">All</option></select></div>
        {loading ? <div className="loading-card">Loading appointments…</div> : visibleAppointments.length === 0 ? <div className="empty-inline">No appointments match this filter.</div> : <div className="table-scroll"><table><thead><tr><th>START TIME</th><th>CUSTOMER</th><th>DURATION</th><th>STATUS</th><th>NOTES</th><th /></tr></thead><tbody>
          {visibleAppointments.map((appointment) => <tr key={appointment.id}><td>{new Date(appointment.starts_at).toLocaleString()}</td><td><Link className="customer-link" href={`/customers/${appointment.customer_id}`}>{customerName(appointment.customer_id)}</Link></td><td>{appointment.duration_minutes} min</td><td><span className={`status-pill ${appointment.status === "booked" ? "blue" : appointment.status === "completed" ? "green" : "amber"}`}>{appointment.status}</span></td><td>{appointment.notes || "—"}</td><td>{appointment.status === "booked" && <div className="appointment-actions"><button className="text-link remove-member" disabled={busy} onClick={() => void updateAppointment(appointment.id, "completed")}>Complete</button><button className="text-link remove-member" disabled={busy} onClick={() => void updateAppointment(appointment.id, "cancelled")}>Cancel</button></div>}</td></tr>)}
        </tbody></table></div>}
      </section>
    </WorkspaceFrame>
  );
}
