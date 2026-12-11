"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { GoogleSignInButton } from "@/components/GoogleSignInButton";

type AuthResponse = { access_token: string };

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<AuthResponse>("/auth/register", {
        method: "POST",
        body: {
          full_name: fullName,
          organization_name: organizationName,
          email,
          password,
        },
      });
      window.localStorage.setItem("voicedesk_access_token", result.access_token);
      router.push("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create the account.");
    } finally {
      setBusy(false);
    }
  }

  async function signInWithGoogle(credential: string) {
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<AuthResponse>("/auth/google", {
        method: "POST",
        body: { credential },
      });
      window.localStorage.setItem("voicedesk_access_token", result.access_token);
      router.push("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to sign in with Google.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <Link href="/" className="brand auth-brand"><span className="brand-mark">v</span><span>voicedesk<span className="brand-ai">.ai</span></span></Link>
      <section className="auth-card">
        <div className="auth-kicker">GET STARTED</div>
        <h1>Create your workspace</h1>
        <p>Set up your AI support team in just a few steps.</p>
        <GoogleSignInButton onCredential={(credential) => void signInWithGoogle(credential)} onError={setError} />
        {process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID && <div className="auth-divider"><span>or continue with email</span></div>}
        <form className="form-stack" onSubmit={submit}>
          <label>Your name<input autoComplete="name" required maxLength={160} value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Jordan Davis" /></label>
          <label>Company name<input autoComplete="organization" required minLength={2} maxLength={160} value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} placeholder="Acme Support" /></label>
          <label>Work email<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
          <label>Password<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 12 characters" /></label>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="button button-primary form-submit" type="submit" disabled={busy}>{busy ? "Creating workspace…" : "Create workspace"} <span>→</span></button>
        </form>
        <div className="auth-switch">Already have an account? <Link href="/login">Sign in</Link></div>
      </section>
      <div className="auth-footnote">By continuing, you agree to VoiceDesk&apos;s terms and privacy policy.</div>
    </main>
  );
}
