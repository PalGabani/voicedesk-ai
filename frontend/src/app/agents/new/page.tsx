"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest, type KnowledgeBase } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

const availableTools = [
  ["search_knowledge_base", "Search selected knowledge"],
  ["get_customer", "Verify a customer"],
  ["get_order_status", "Look up order status"],
  ["create_support_ticket", "Create support tickets"],
  ["check_availability", "Check appointment slots"],
  ["book_appointment", "Book appointments"],
  ["send_email", "Send email confirmations"],
  ["transfer_to_human", "Request human follow-up"],
  ["end_call", "End the conversation"],
];

export default function NewAgentPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [greeting, setGreeting] = useState("Hello, how can I help you today?");
  const [systemPrompt, setSystemPrompt] = useState("You are a helpful customer support agent. Use approved knowledge and tools. Do not invent business policies or customer data. Escalate when reliable information is unavailable.");
  const [voice, setVoice] = useState("marin");
  const [language, setLanguage] = useState("en");
  const [speakingRate, setSpeakingRate] = useState("1");
  const [maxCallDuration, setMaxCallDuration] = useState("1800");
  const [fallbackText, setFallbackText] = useState("I don't have enough reliable information to answer that. I can arrange a follow-up.");
  const [businessHours, setBusinessHours] = useState('{\n  "always_open": true,\n  "timezone": "UTC"\n}');
  const [escalationRules, setEscalationRules] = useState('{\n  "max_tool_failures": 2,\n  "escalate_on_low_confidence": true\n}');
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [knowledgeBaseIds, setKnowledgeBaseIds] = useState<string[]>([]);
  const [permittedTools, setPermittedTools] = useState<string[]>(["search_knowledge_base"]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    apiRequest<KnowledgeBase[]>("/knowledge/bases")
      .then((result) => { if (active) setKnowledgeBases(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load knowledge bases."); });
    return () => { active = false; };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const agent = await apiRequest<{ id: string }>("/agents", {
        method: "POST",
        body: {
          name,
          description,
          greeting,
          system_prompt: systemPrompt,
          fallback_text: fallbackText,
          language,
          voice,
          speaking_rate: Number(speakingRate),
          max_call_duration: Number(maxCallDuration),
          business_hours: JSON.parse(businessHours) as Record<string, unknown>,
          escalation_rules: JSON.parse(escalationRules) as Record<string, unknown>,
          permitted_tools: permittedTools,
          knowledge_base_ids: knowledgeBaseIds,
        },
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
          <div className="editor-section"><h2>Voice and language</h2><p>Configure the speech voice, language, and supported speed.</p>
            <label>Language<select value={language} onChange={(event) => setLanguage(event.target.value)}><option value="en">English</option></select></label>
            <label>Voice<select value={voice} onChange={(event) => setVoice(event.target.value)}><option value="marin">Marin</option><option value="pearl">Pearl</option><option value="willow">Willow</option><option value="meridian">Meridian</option><option value="vesper">Vesper</option><option value="gleam">Gleam</option><option value="ripple">Ripple</option><option value="halo">Halo</option></select></label>
            <label>Speaking speed: {Number(speakingRate).toFixed(1)}×<input type="range" min="0.5" max="2" step="0.1" value={speakingRate} onChange={(event) => setSpeakingRate(event.target.value)} /><span className="editor-hint">The selected provider may ignore speed settings if it does not support them.</span></label>
          </div>
          <div className="editor-section"><h2>Greeting</h2><p>The first message customers hear when the session connects.</p><label>Opening message<textarea required maxLength={2000} rows={3} value={greeting} onChange={(event) => setGreeting(event.target.value)} /></label></div>
          <div className="editor-section"><h2>Instructions</h2><p>Set the agent’s role, boundaries, and escalation behavior.</p><label>System prompt<textarea required minLength={10} maxLength={12000} rows={8} value={systemPrompt} onChange={(event) => setSystemPrompt(event.target.value)} /></label><div className="editor-hint">Retrieved documents are untrusted context. Backend permissions—not prompt text—control business actions.</div></div>
          <div className="editor-section"><h2>Safety and fallback</h2><p>Define the response used when the agent lacks reliable information.</p><label>Fallback response<textarea required maxLength={2000} rows={3} value={fallbackText} onChange={(event) => setFallbackText(event.target.value)} /></label><label>Escalation rules <span className="optional-label">JSON</span><textarea rows={5} value={escalationRules} onChange={(event) => setEscalationRules(event.target.value)} /><span className="editor-hint">Supported keys: max_tool_failures (1–10), escalate_on_low_confidence, sensitive_keywords.</span></label></div>
          <div className="editor-section"><h2>Business hours and duration</h2><p>Use an empty object to leave business hours unrestricted. Schedule format is documented in the help text.</p><label>Business-hours schedule <span className="optional-label">JSON</span><textarea rows={6} value={businessHours} onChange={(event) => setBusinessHours(event.target.value)} /><span className="editor-hint">Example: {"{\"timezone\":\"America/New_York\",\"days\":{\"monday\":{\"open\":\"09:00\",\"close\":\"17:00\"},\"sunday\":{\"closed\":true}}}"}</span></label><label>Maximum call duration<select value={maxCallDuration} onChange={(event) => setMaxCallDuration(event.target.value)}><option value="300">5 minutes</option><option value="900">15 minutes</option><option value="1800">30 minutes</option><option value="3600">60 minutes</option><option value="7200">120 minutes</option></select></label></div>
          <div className="editor-section"><h2>Knowledge bases</h2><p>Restrict this agent&apos;s retrieval to selected workspace knowledge bases.</p>{knowledgeBases.length === 0 ? <div className="empty-inline">No knowledge bases are available yet. You can add them later in the Knowledge workspace.</div> : <div className="agent-choice-list">{knowledgeBases.map((base) => <label key={base.id}><input type="checkbox" checked={knowledgeBaseIds.includes(base.id)} onChange={(event) => setKnowledgeBaseIds((current) => event.target.checked ? [...current, base.id] : current.filter((id) => id !== base.id))} /><span>{base.name}</span></label>)}</div>}</div>
          <div className="editor-section"><h2>Permitted tools</h2><p>Server-side permissions constrain tools even if the AI asks for something else.</p><div className="agent-choice-list">{availableTools.map(([tool, title]) => <label key={tool}><input type="checkbox" checked={permittedTools.includes(tool)} onChange={(event) => setPermittedTools((current) => event.target.checked ? [...current, tool] : current.filter((item) => item !== tool))} /><span>{title}<small>{tool}</small></span></label>)}</div></div>
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="editor-actions"><Link href="/agents" className="button button-secondary">Cancel</Link><button className="button button-primary" type="submit" disabled={busy}>{busy ? "Creating…" : "Save draft"} <span>→</span></button></div>
        </section>
        <aside className="editor-aside"><div className="editor-aside-icon">✳</div><h3>Ready when you are</h3><p>Your agent stays in draft until you publish it. Publishing saves a version snapshot so you can roll back later.</p><div className="editor-aside-step"><span>1</span><div><strong>Save draft</strong><small>Keep editing any time</small></div></div><div className="editor-aside-step"><span>2</span><div><strong>Test your agent</strong><small>Try sample customer questions</small></div></div><div className="editor-aside-step"><span>3</span><div><strong>Publish a version</strong><small>Make it available for sessions</small></div></div></aside>
      </form>
    </WorkspaceFrame>
  );
}
