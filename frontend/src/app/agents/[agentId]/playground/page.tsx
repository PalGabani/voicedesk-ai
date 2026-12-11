"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { VoicePlayground } from "@/components/VoicePlayground";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

type VoiceAgent = {
  id: string;
  name: string;
  status: string;
  max_call_duration: number;
};

export default function PlaygroundPage() {
  return <Suspense fallback={<div className="loading-card">Loading voice playground…</div>}><PlaygroundContent /></Suspense>;
}

function PlaygroundContent() {
  const { agentId } = useParams<{ agentId: string }>();
  const [agent, setAgent] = useState<VoiceAgent | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiRequest<VoiceAgent>(`/agents/${agentId}`)
      .then((result) => {
        if (active) setAgent(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this agent.");
      });
    return () => { active = false; };
  }, [agentId]);

  return (
    <WorkspaceFrame title="AI Agents">
      <div className="page-heading-row"><div><div className="eyebrow">BROWSER VOICE PLAYGROUND</div><h1>Test your agent</h1><p>Use a real browser microphone session with consent and server-side tool execution.</p></div><Link href={`/agents/${agentId}`} className="button button-secondary">← Agent settings</Link></div>
      {error && <div className="page-alert" role="alert">{error} <Link href="/login">Sign in →</Link></div>}
      {agent && <VoicePlayground agent={agent} />}
    </WorkspaceFrame>
  );
}
