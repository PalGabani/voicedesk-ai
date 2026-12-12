"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { apiRequest, type Customer } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const suffix = query ? `?search=${encodeURIComponent(query)}` : "";
    apiRequest<Customer[]>(`/customers${suffix}`)
      .then((result) => { if (active) setCustomers(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load customers."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [query]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setQuery(search.trim());
  }

  async function createCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    try {
      const customer = await apiRequest<Customer>("/customers", {
        method: "POST",
        body: {
          name: values.get("name"),
          email: values.get("email"),
          phone: values.get("phone"),
          external_id: values.get("external_id") || null,
          tags: String(values.get("tags") ?? "").split(",").map((tag) => tag.trim()).filter(Boolean),
        },
      });
      setCustomers((current) => [customer, ...current]);
      form.reset();
      setCreating(false);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create customer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="Customers">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER DIRECTORY</div><h1>Customers</h1><p>Search customer records and review their support history.</p></div><button className="button button-primary" onClick={() => setCreating((current) => !current)}>{creating ? "Cancel" : "＋ Add customer"}</button></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {creating && <section className="panel customer-create-panel"><div className="panel-heading"><div><h2>Add customer</h2><p>Create a tenant-scoped customer record.</p></div></div><form className="customer-create-form" onSubmit={createCustomer}><label>Name<input name="name" required maxLength={160} /></label><label>Email<input name="email" type="email" required /></label><label>Phone<input name="phone" maxLength={40} /></label><label>External ID<input name="external_id" maxLength={120} /></label><label>Tags <small>Comma-separated</small><input name="tags" placeholder="vip, wholesale" /></label><button className="button button-primary" disabled={busy}>{busy ? "Saving…" : "Create customer"}</button></form></section>}
      <section className="panel data-panel">
        <div className="panel-heading"><div><h2>Customer records</h2><p>{customers.length} results</p></div><form className="inline-form" onSubmit={submitSearch}><input aria-label="Search customers" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, email, or phone" /><button className="button button-secondary">Search</button></form></div>
        {loading ? <div className="loading-card">Loading customers…</div> : customers.length === 0 ? <div className="empty-inline">No customer records found.</div> : (
          <div className="table-scroll"><table><thead><tr><th>CUSTOMER</th><th>EMAIL</th><th>PHONE</th><th>TAGS</th><th>ADDED</th><th /></tr></thead><tbody>
            {customers.map((customer) => <tr key={customer.id}><td><Link className="customer-link" href={`/customers/${customer.id}`}>{customer.name}</Link></td><td>{customer.email}</td><td>{customer.phone || "—"}</td><td>{customer.tags.join(", ") || "—"}</td><td>{new Date(customer.created_at).toLocaleDateString()}</td><td><Link className="text-link" href={`/customers/${customer.id}`}>History →</Link></td></tr>)}
          </tbody></table></div>
        )}
      </section>
    </WorkspaceFrame>
  );
}
