"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { apiRequest, type Customer } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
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

  return (
    <WorkspaceFrame title="Customers">
      <div className="page-heading-row"><div><div className="eyebrow">CUSTOMER DIRECTORY</div><h1>Customers</h1><p>Search customer records and review their support history.</p></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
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
