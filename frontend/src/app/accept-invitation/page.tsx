"use client";

import Link from "next/link";
import { Suspense, type FormEvent, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiRequest } from "@/lib/api";

type AcceptResponse = { access_token: string };

export default function AcceptInvitationPage() {
  return <Suspense fallback={<div className="loading-card">Loading invitation…</div>}><InvitationForm /></Suspense>;
}

function InvitationForm() {
  const router = useRouter();
  const search = useSearchParams();
  const token = search.get("token") ?? "";
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<AcceptResponse>("/auth/accept-invitation", {
        method: "POST",
        body: { token, full_name: fullName || null, password },
      });
      window.localStorage.setItem("voicedesk_access_token", result.access_token);
      router.push("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not accept this invitation.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <Link href="/" className="brand auth-brand"><span className="brand-mark">v</span><span>voicedesk<span className="brand-ai">.ai</span></span></Link>
      <section className="auth-card"><div className="auth-kicker">WORKSPACE INVITATION</div><h1>Join a support team</h1><p>Use your invited email and account password. New members should enter their name.</p>
        {!token ? <div className="form-error" role="alert">This invitation link is missing its token.</div> : <form className="form-stack" onSubmit={submit}><label>Your name<input autoComplete="name" maxLength={160} value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Required for new accounts" /></label><label>Password<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 12 characters" /></label>{error && <div className="form-error" role="alert">{error}</div>}<button className="button button-primary form-submit" disabled={busy}>{busy ? "Joining workspace…" : "Accept invitation"} <span>→</span></button></form>}
        <div className="auth-switch">Have an account? <Link href="/login">Sign in</Link></div>
      </section>
    </main>
  );
}
