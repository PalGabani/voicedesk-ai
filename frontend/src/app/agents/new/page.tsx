"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function NewAgentPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [greeting, setGreeting] = useState("Hello, how can I help you today?");
  const [systemPrompt, setSystemPrompt] = useState("You are a helpful customer support agent. Use approved knowledge and tools. Do not invent business policies or customer data. Escalate when reliable information is unavailable.");
  const [voice, setVoice] = useState("marin");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const agent = await apiRequest<{ id: string }>("/agents", {
        method: "POST",
        body: { name, description, greeting, system_prompt: systemPrompt, voice },
      });
      router.push(`/agents/${agent.id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create agent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="AI Agents">
      <div className="page-heading-row"><div><div className="eyebrow">AGENT BUILDER</div><h1>Create an agent</h1><p>Start with the support basics. You can publish an immutable version after testing.</p></div><Link href="/agents" className="button button-secondary">Cancel</Link></div>
      <form className="editor-layout" onSubmit={submit}>
        <section className="editor-card">
          <div className="editor-section"><h2>Basics</h2><p>Give your agent a name and a clear purpose.</p>
            <div className="form-stack">
              <label>Agent name<input required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} placeholder="Customer Care" /></label>
              <label>Description <span className="optional-label">Optional</span><input maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Answers common questions and helps with orders" /></label>
            </div>
          </div>
          <div className="editor-section"><h2>Voice</h2><p>Choose an available OpenAI Realtime voice.</p>
            <label>Voice<select value={voice} onChange={(event) => setVoice(event.target.value)}><option value="marin">Marin</option><option value="pearl">Pearl</option><option value="willow">Willow</option><option value="meridian">Meridian</option><option value="vesper">Vesper</option><option value="gleam">Gleam</option><option value="ripple">Ripple</option><option value="halo">Halo</option></select></label>
          </div>
          <div className="editor-section"><h2>Greeting</h2><p>The first message customers hear when the session connects.</p><label>Opening message<textarea required maxLength={2000} rows={3} value={greeting} onChange={(event) => setGreeting(event.target.value)} /></label></div>
          <div className="editor-section"><h2>Instructions</h2><p>Set the agent’s role, boundaries, and escalation behavior.</p><label>System prompt<textarea required minLength={10} maxLength={12000} rows={8} value={systemPrompt} onChange={(event) => setSystemPrompt(event.target.value)} /></label><div className="editor-hint">Retrieved documents are untrusted context. Backend permissions—not prompt text—control business actions.</div></div>
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="editor-actions"><Link href="/agents" className="button button-secondary">Cancel</Link><button className="button button-primary" type="submit" disabled={busy}>{busy ? "Creating…" : "Save draft"} <span>→</span></button></div>
        </section>
        <aside className="editor-aside"><div className="editor-aside-icon">✳</div><h3>Ready when you are</h3><p>Your agent stays in draft until you publish it. Publishing saves a version snapshot so you can roll back later.</p><div className="editor-aside-step"><span>1</span><div><strong>Save draft</strong><small>Keep editing any time</small></div></div><div className="editor-aside-step"><span>2</span><div><strong>Test your agent</strong><small>Try sample customer questions</small></div></div><div className="editor-aside-step"><span>3</span><div><strong>Publish a version</strong><small>Make it available for sessions</small></div></div></aside>
      </form>
    </WorkspaceFrame>
  );
}
