"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { GoogleSignInButton } from "@/components/GoogleSignInButton";

type AuthResponse = { access_token: string };

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<AuthResponse>("/auth/login", {
        method: "POST",
        body: { email, password },
      });
      window.localStorage.setItem("voicedesk_access_token", result.access_token);
      router.push("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to sign in.");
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
        <div className="auth-kicker">WELCOME BACK</div>
        <h1>Sign in to your workspace</h1>
        <p>Pick up where your support team left off.</p>
        <GoogleSignInButton onCredential={(credential) => void signInWithGoogle(credential)} onError={setError} />
        {process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID && <div className="auth-divider"><span>or continue with email</span></div>}
        <form className="form-stack" onSubmit={submit}>
          <label>Email address<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
          <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Your password" /></label>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="button button-primary form-submit" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"} <span>→</span></button>
        </form>
        <div className="auth-switch">New to VoiceDesk? <Link href="/register">Create an account</Link></div>
      </section>
      <div className="auth-footnote">Secure, AI-powered customer support</div>
    </main>
  );
}
