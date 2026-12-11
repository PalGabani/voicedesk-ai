"use client";

import { useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/api";

type VoiceAgent = {
  id: string;
  name: string;
  status: string;
  max_call_duration: number;
};
type VoiceState = "idle" | "connecting" | "live" | "ending" | "ended" | "failed";
type TranscriptLine = { role: "user" | "assistant"; text: string };
type VoiceSession = { conversation_id: string; session_token: string; max_call_duration: number };

function waitForIceGathering(peer: RTCPeerConnection): Promise<void> {
  if (peer.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const finish = () => {
      window.clearTimeout(timeout);
      peer.removeEventListener("icegatheringstatechange", checkState);
      resolve();
    };
    const checkState = () => {
      if (peer.iceGatheringState === "complete") {
        finish();
      }
    };
    const timeout = window.setTimeout(finish, 5000);
    peer.addEventListener("icegatheringstatechange", checkState);
  });
}

export function VoicePlayground({ agent }: { agent: VoiceAgent }) {
  const [voiceState, setVoiceState] = useState<VoiceState>("idle");
  const [consent, setConsent] = useState(false);
  const [transcript, setTranscript] = useState<TranscriptLine[]>([]);
  const [userDraft, setUserDraft] = useState("");
  const [assistantDraft, setAssistantDraft] = useState("");
  const [pendingAction, setPendingAction] = useState<{ action_token: string; summary: string; delegation_id: string } | null>(null);
  const [error, setError] = useState("");
  const peerRef = useRef<RTCPeerConnection | null>(null);
  const mediaRef = useRef<MediaStream | null>(null);
  const channelRef = useRef<RTCDataChannel | null>(null);
  const remoteAudioRef = useRef<HTMLAudioElement | null>(null);
  const sessionRef = useRef<VoiceSession | null>(null);
  const userTextRef = useRef("");
  const assistantTextRef = useRef("");
  const userItemRef = useRef("");
  const delegatingRef = useRef(false);
  const endingRef = useRef(false);
  const endTimerRef = useRef<number | null>(null);

  function voiceRequestHeaders(): Record<string, string> {
    const session = sessionRef.current;
    return session ? { "X-Voice-Session-Token": session.session_token } : {};
  }

  function sendLiveEvent(event: Record<string, unknown>) {
    const channel = channelRef.current;
    if (channel?.readyState === "open") channel.send(JSON.stringify(event));
  }

  async function persistTranscript(role: "user" | "assistant", content: string, eventId: string) {
    const session = sessionRef.current;
    if (!session || !content.trim()) return;
    await apiRequest(`/voice/sessions/${session.conversation_id}/messages`, {
      method: "POST",
      headers: voiceRequestHeaders(),
      body: { role, content: content.trim(), provider_event_id: eventId },
    });
  }

  function flushUserDraft() {
    const text = userTextRef.current.trim();
    const eventId = userItemRef.current || `user-${Date.now()}`;
    if (!text) return;
    setTranscript((current) => [...current, { role: "user", text }]);
    userTextRef.current = "";
    userItemRef.current = "";
    setUserDraft("");
    void persistTranscript("user", text, `voice-user:${eventId}`).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Could not save the transcript.");
    });
  }

  function flushAssistantDraft() {
    const text = assistantTextRef.current.trim();
    if (!text) return;
    const eventId = `voice-assistant:${Date.now()}`;
    setTranscript((current) => [...current, { role: "assistant", text }]);
    assistantTextRef.current = "";
    setAssistantDraft("");
    void persistTranscript("assistant", text, eventId).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Could not save the transcript.");
    });
  }

  async function stopLocalConnection() {
    if (endTimerRef.current !== null) window.clearTimeout(endTimerRef.current);
    endTimerRef.current = null;
    channelRef.current?.close();
    channelRef.current = null;
    peerRef.current?.close();
    peerRef.current = null;
    mediaRef.current?.getTracks().forEach((track) => track.stop());
    mediaRef.current = null;
    if (remoteAudioRef.current) remoteAudioRef.current.srcObject = null;
  }

  async function endCall(outcome: "completed" | "abandoned" | "failed" = "completed") {
    if (endingRef.current) return;
    endingRef.current = true;
    setVoiceState("ending");
    flushAssistantDraft();
    await stopLocalConnection();
    const session = sessionRef.current;
    if (session) {
      try {
        await apiRequest(`/voice/sessions/${session.conversation_id}/end`, {
          method: "POST",
          headers: voiceRequestHeaders(),
          body: { outcome },
        });
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "The session could not be finalized.");
      }
    }
    setVoiceState(outcome === "failed" ? "failed" : "ended");
  }

  async function handleProviderEvent(raw: string) {
    let event: Record<string, unknown>;
    try {
      event = JSON.parse(raw) as Record<string, unknown>;
    } catch (reason) {
      if (reason instanceof SyntaxError) {
        setError("The voice provider sent an unreadable event.");
        return;
      }
      throw reason;
    }

    if (event.type === "session.started") {
      setVoiceState("live");
      sendLiveEvent({ type: "response.create" });
      const session = sessionRef.current;
      if (session) {
        endTimerRef.current = window.setTimeout(
          () => void endCall("completed"),
          session.max_call_duration * 1000,
        );
      }
    } else if (event.type === "session.input_transcript.delta") {
      const itemId = typeof event.item_id === "string" ? event.item_id : "";
      if (itemId && userItemRef.current && itemId !== userItemRef.current) flushUserDraft();
      if (itemId) userItemRef.current = itemId;
      const delta = typeof event.delta === "string" ? event.delta : "";
      userTextRef.current += delta;
      setUserDraft(userTextRef.current);
    } else if (event.type === "session.output_transcript.delta") {
      if (!delegatingRef.current) flushUserDraft();
      const delta = typeof event.delta === "string" ? event.delta : "";
      assistantTextRef.current += delta;
      setAssistantDraft(assistantTextRef.current);
    } else if (event.type === "session.delegation.created") {
      const delegation = event.delegation as { id?: unknown; target?: unknown } | undefined;
      if (!delegation || delegation.target !== "client" || typeof delegation.id !== "string") return;
      const utterance = userTextRef.current.trim();
      if (!utterance) {
        setError("The voice request could not be transcribed. Please repeat it.");
        return;
      }
      delegatingRef.current = true;
      setTranscript((current) => [...current, { role: "user", text: utterance }]);
      void persistTranscript("user", utterance, `voice-user:${userItemRef.current || delegation.id}`).catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Could not save the transcript.");
      });
      userTextRef.current = "";
      userItemRef.current = "";
      setUserDraft("");
      const session = sessionRef.current;
      if (!session) return;
      try {
        const result = await apiRequest<{
          content: string;
          pending_action: { action_token: string; summary: string; delegation_id: string } | null;
          end_session: boolean;
        }>(`/voice/sessions/${session.conversation_id}/delegations`, {
          method: "POST",
          headers: voiceRequestHeaders(),
          body: { delegation_id: delegation.id, latest_utterance: utterance },
        });
        sendLiveEvent({
          type: "session.commentary.append",
          event_id: `delegation-result-${delegation.id}`,
          delegation_id: delegation.id,
          content: result.content,
        });
        if (result.pending_action) setPendingAction(result.pending_action);
        if (result.end_session) {
          window.setTimeout(() => void endCall("completed"), 2500);
        }
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "The support request could not be processed.");
        sendLiveEvent({
          type: "session.commentary.append",
          event_id: `delegation-error-${delegation.id}`,
          delegation_id: delegation.id,
          content: "I couldn't complete that request safely. Please try again or ask for a human support follow-up.",
        });
      } finally {
        delegatingRef.current = false;
      }
    } else if (event.type === "session.input_audio_buffer.speech_started") {
      flushAssistantDraft();
    } else if (event.type === "error") {
      const message = event.message;
      setError(typeof message === "string" ? message : "The voice provider reported an error.");
    }
  }

  async function startCall() {
    if (!consent) {
      setError("Consent is required before starting the AI voice session.");
      return;
    }
    setError("");
    setTranscript([]);
    setVoiceState("connecting");
    endingRef.current = false;
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaRef.current = media;
      const session = await apiRequest<VoiceSession>("/voice/sessions", {
        method: "POST",
        body: { agent_id: agent.id, consent_given: true },
      });
      sessionRef.current = session;
      const peer = new RTCPeerConnection();
      peerRef.current = peer;
      media.getTracks().forEach((track) => peer.addTrack(track, media));
      peer.ontrack = (event) => {
        if (remoteAudioRef.current) {
          remoteAudioRef.current.srcObject = event.streams[0];
          void remoteAudioRef.current.play().catch(() => {
            setError("The browser blocked audio playback. Allow audio for this site and try again.");
          });
        }
      };
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === "failed" || peer.connectionState === "disconnected") {
          setError("The voice connection was interrupted.");
          void endCall("failed");
        }
      };
      const channel = peer.createDataChannel("oai-events");
      channelRef.current = channel;
      channel.onmessage = (event) => {
        if (typeof event.data !== "string") {
          setError("The voice provider sent an unsupported event format.");
          return;
        }
        void handleProviderEvent(event.data).catch((reason: unknown) => {
          setError(reason instanceof Error ? reason.message : "Could not process a voice event.");
        });
      };
      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      await waitForIceGathering(peer);
      const sdp = peer.localDescription?.sdp;
      if (!sdp) throw new Error("The browser could not create a WebRTC offer.");
      const answer = await apiRequest<{ answer_sdp: string }>(
        `/voice/sessions/${session.conversation_id}/connect`,
        {
          method: "POST",
          headers: voiceRequestHeaders(),
          body: { sdp },
        },
      );
      await peer.setRemoteDescription({ type: "answer", sdp: answer.answer_sdp });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start the voice session.");
      await stopLocalConnection();
      if (sessionRef.current) {
        try {
          await apiRequest(`/voice/sessions/${sessionRef.current.conversation_id}/end`, {
            method: "POST",
            headers: voiceRequestHeaders(),
            body: { outcome: "failed" },
          });
        } catch (finalizeReason: unknown) {
          const message = finalizeReason instanceof Error ? finalizeReason.message : "unknown finalization error";
          setError((current) => `${current} Session finalization also failed: ${message}`);
        }
      }
      setVoiceState("failed");
    }
  }

  async function confirmAction() {
    const session = sessionRef.current;
    if (!session || !pendingAction) return;
    setError("");
    try {
      const result = await apiRequest<{ delegation_id: string; content: string }>(
        `/voice/sessions/${session.conversation_id}/confirm`,
        {
          method: "POST",
          headers: voiceRequestHeaders(),
          body: { action_token: pendingAction.action_token },
        },
      );
      sendLiveEvent({
        type: "session.commentary.append",
        event_id: `confirmed-${result.delegation_id}`,
        delegation_id: result.delegation_id,
        content: result.content,
      });
      setPendingAction(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The requested action could not be confirmed.");
    }
  }

  useEffect(() => () => {
    void stopLocalConnection();
  }, []);

  return (
    <section className="voice-playground">
      <div className="voice-stage">
        <div className={`voice-orb ${voiceState}`}><span>✳</span></div>
        <div className="voice-status"><i className={voiceState === "live" ? "online" : ""} />{voiceState === "live" ? "Listening and ready" : voiceState === "connecting" ? "Connecting securely…" : voiceState === "ending" ? "Ending session…" : voiceState === "ended" ? "Session ended" : voiceState === "failed" ? "Connection failed" : "Ready to talk"}</div>
        <h2>{agent.name}</h2><p>Speak naturally. You can interrupt the assistant at any time.</p>
        <audio ref={remoteAudioRef} autoPlay />
        <div className="voice-actions">
          {voiceState === "idle" || voiceState === "ended" || voiceState === "failed" ? <button className="button button-primary voice-start" onClick={() => void startCall()} disabled={!consent || agent.status !== "published"}><span>●</span> Start voice session</button> : <button className="button button-danger" onClick={() => void endCall("completed")} disabled={voiceState === "ending"}>■ End session</button>}
        </div>
        {pendingAction && <div className="voice-confirm"><div><strong>Confirm action</strong><span>{pendingAction.summary}</span></div><button className="button button-primary" onClick={() => void confirmAction()}>Confirm and continue</button></div>}
      </div>
      <aside className="voice-transcript-panel"><div className="voice-transcript-heading"><div><h3>Live transcript</h3><span>Session text is stored in this workspace</span></div><span className="transcript-indicator"><i /> LIVE</span></div>
        <div className="voice-transcript">
          {transcript.length === 0 && !userDraft && !assistantDraft && <div className="transcript-empty">Your conversation will appear here as you speak.</div>}
          {transcript.map((line, index) => <div className={`transcript-line ${line.role}`} key={`${line.role}-${index}`}><strong>{line.role === "user" ? "Customer" : "Agent"}</strong><p>{line.text}</p></div>)}
          {userDraft && <div className="transcript-line user"><strong>Customer</strong><p>{userDraft}</p></div>}
          {assistantDraft && <div className="transcript-line assistant"><strong>Agent</strong><p>{assistantDraft}</p></div>}
        </div>
        <label className="consent-box"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} disabled={voiceState === "connecting" || voiceState === "live"} /><span><strong>AI voice and transcript consent</strong><small>Audio is streamed to the configured voice provider. VoiceDesk stores the transcript, not the audio recording.</small></span></label>
        {agent.status !== "published" && <div className="page-alert">Publish this agent before starting a voice session.</div>}
        {error && <div className="form-error voice-error" role="alert">{error}</div>}
      </aside>
    </section>
  );
}
