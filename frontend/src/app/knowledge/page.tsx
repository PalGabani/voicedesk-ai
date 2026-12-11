"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { KnowledgeBase, KnowledgeDocument, apiRequest } from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function KnowledgePage() {
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [selectedBase, setSelectedBase] = useState("");
  const [baseName, setBaseName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const loadedBases = await apiRequest<KnowledgeBase[]>("/knowledge/bases");
      setBases(loadedBases);
      const selected = loadedBases.some((base) => base.id === selectedBase) ? selectedBase : loadedBases[0]?.id ?? "";
      setSelectedBase(selected);
      const query = selected ? `?knowledge_base_id=${encodeURIComponent(selected)}` : "";
      setDocuments(await apiRequest<KnowledgeDocument[]>(`/knowledge/documents${query}`));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load knowledge sources.");
    } finally {
      setLoading(false);
    }
  }, [selectedBase]);

  useEffect(() => {
    let active = true;
    apiRequest<KnowledgeBase[]>("/knowledge/bases")
      .then(async (loadedBases) => {
        const selected = loadedBases.some((base) => base.id === selectedBase) ? selectedBase : loadedBases[0]?.id ?? "";
        const query = selected ? `?knowledge_base_id=${encodeURIComponent(selected)}` : "";
        const loadedDocuments = await apiRequest<KnowledgeDocument[]>(`/knowledge/documents${query}`);
        return { loadedBases, loadedDocuments, selected };
      })
      .then(({ loadedBases, loadedDocuments, selected }) => {
        if (!active) return;
        setBases(loadedBases);
        setSelectedBase(selected);
        setDocuments(loadedDocuments);
        setError("");
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load knowledge sources.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [selectedBase]);

  async function createBase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const created = await apiRequest<KnowledgeBase>("/knowledge/bases", { method: "POST", body: { name: baseName } });
      setBaseName("");
      setSelectedBase(created.id);
      setBases((current) => [created, ...current]);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create a knowledge base.");
    } finally {
      setBusy(false);
    }
  }

  async function uploadFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBase || !file) return;
    const form = event.currentTarget;
    setBusy(true);
    const body = new FormData();
    body.set("file", file);
    try {
      await apiRequest<KnowledgeDocument>(`/knowledge/documents?knowledge_base_id=${encodeURIComponent(selectedBase)}`, { method: "POST", body });
      setFile(null);
      form.reset();
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not upload the document.");
    } finally {
      setBusy(false);
    }
  }

  async function ingestWebsite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBase) return;
    setBusy(true);
    try {
      await apiRequest<KnowledgeDocument>("/knowledge/websites", {
        method: "POST",
        body: { knowledge_base_id: selectedBase, url: websiteUrl },
      });
      setWebsiteUrl("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not ingest the website.");
    } finally {
      setBusy(false);
    }
  }

  async function removeDocument(documentId: string) {
    try {
      await apiRequest<void>(`/knowledge/documents/${documentId}`, { method: "DELETE" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete the source.");
    }
  }

  return (
    <WorkspaceFrame title="Knowledge">
      <div className="page-heading-row"><div><div className="eyebrow">GROUNDED ANSWERS</div><h1>Knowledge base</h1><p>Give your agents trusted, tenant-scoped information to answer customer questions.</p></div></div>
      {error && <div className="page-alert" role="alert">{error.includes("authentication") ? <>Sign in to manage your workspace. <Link href="/login">Sign in →</Link></> : error}</div>}
      <section className="knowledge-toolbar">
        <div><label className="compact-label" htmlFor="knowledge-base">KNOWLEDGE BASE</label>
          {bases.length ? <select id="knowledge-base" value={selectedBase} onChange={(event) => setSelectedBase(event.target.value)}>{bases.map((base) => <option key={base.id} value={base.id}>{base.name}</option>)}</select> : <span className="muted-copy">Create a knowledge base to begin</span>}
        </div>
        <form className="inline-form" onSubmit={createBase}><input aria-label="New knowledge base name" required minLength={2} maxLength={120} value={baseName} onChange={(event) => setBaseName(event.target.value)} placeholder="New knowledge base name" /><button className="button button-secondary" disabled={busy}>＋ Add base</button></form>
      </section>
      <div className="knowledge-source-grid">
        <form className="source-card" onSubmit={uploadFile}>
          <div className="source-card-icon violet">⇧</div><h2>Upload a document</h2><p>Import PDF, DOCX, Markdown, TXT, or CSV. Files are indexed within this workspace.</p>
          <label className="file-drop"><span>Choose a file</span><small>{file ? file.name : "Up to 15 MB"}</small><input type="file" accept=".pdf,.docx,.md,.txt,.csv" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
          <button className="button button-primary source-submit" disabled={busy || !selectedBase || !file}>{busy ? "Processing…" : "Upload and index"} <span>→</span></button>
        </form>
        <form className="source-card" onSubmit={ingestWebsite}>
          <div className="source-card-icon blue">↗</div><h2>Import a website</h2><p>Fetch a public web page and extract its readable text for retrieval.</p>
          <label>Website URL<input type="url" required value={websiteUrl} onChange={(event) => setWebsiteUrl(event.target.value)} placeholder="https://help.example.com/returns" /></label>
          <div className="editor-hint">Only public HTTP(S) pages are accepted. Private hosts and redirects are blocked.</div>
          <button className="button button-secondary source-submit" disabled={busy || !selectedBase}>{busy ? "Importing…" : "Import page"} <span>→</span></button>
        </form>
      </div>
      <section className="panel document-panel">
        <div className="panel-heading"><div><h2>Sources</h2><p>Documents currently available for retrieval</p></div><span className="source-count">{documents.length} sources</span></div>
        {loading ? <div className="loading-card">Loading sources…</div> : documents.length === 0 ? <div className="empty-inline">No sources yet. Add a document or public website to get started.</div> : (
          <div className="document-list">{documents.map((document) => (
            <div className="document-row" key={document.id}><span className={`document-type ${document.status}`}>{document.source_type === "website" ? "↗" : "▤"}</span><div className="document-name"><strong>{document.file_name}</strong><span>{document.status === "ready" ? `${document.chunk_count} indexed chunks · ${document.source_type}` : document.error_message ?? document.status}</span></div><span className={`document-status ${document.status}`}>{document.status}</span><button className="delete-source" onClick={() => void removeDocument(document.id)} aria-label={`Delete ${document.file_name}`}>Remove</button></div>
          ))}</div>
        )}
      </section>
    </WorkspaceFrame>
  );
}
