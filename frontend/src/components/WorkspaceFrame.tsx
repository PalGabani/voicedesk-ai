"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useState } from "react";
import { apiRequest, type WorkspaceSummary } from "@/lib/api";

const links = [
  ["Overview", "/", "◫"],
  ["Overview", "/", "◫"],
  ["AI Agents", "/agents", "✳"],
  ["Knowledge", "/knowledge", "▤"],
  ["Conversations", "/conversations", "◷"],
  ["Customers", "/customers", "♙"],
  ["Appointments", "/appointments", "◷"],
  ["Tickets", "/tickets", "▧"],
  ["Analytics", "/analytics", "◈"],
  ["Evaluations", "/evaluations", "⌁"],
  ["Settings", "/settings", "⚙"],
];

export function WorkspaceFrame({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [workspaceError, setWorkspaceError] = useState("");
  const [switchingWorkspace, setSwitchingWorkspace] = useState(false);
  const activeWorkspace = workspaces.find((workspace) => workspace.is_current);

  useEffect(() => {
    let active = true;
    apiRequest<WorkspaceSummary[]>("/organizations/mine")
      .then((items) => { if (active) setWorkspaces(items); })
      .catch((reason: unknown) => {
        if (active) setWorkspaceError(reason instanceof Error ? reason.message : "Could not load workspaces.");
      });
    return () => { active = false; };
  }, []);

  async function switchWorkspace(organizationId: string) {
    if (!organizationId || switchingWorkspace) return;
    setSwitchingWorkspace(true);
    setWorkspaceError("");
    try {
      const response = await apiRequest<{ access_token: string }>("/auth/switch-organization", {
        method: "POST",
        body: { organization_id: organizationId },
      });
      window.localStorage.setItem("voicedesk_access_token", response.access_token);
      window.location.reload();
    } catch (reason) {
      setWorkspaceError(reason instanceof Error ? reason.message : "Could not switch workspaces.");
      setSwitchingWorkspace(false);
    }
  }

  return (
    <div className="workspace-shell">
      <aside className="workspace-sidebar">
        <Link className="brand" href="/"><span className="brand-mark">v</span><span>voicedesk<span className="brand-ai">.ai</span></span></Link>
        <div className="workspace-switcher">
          <span className="workspace-avatar">{activeWorkspace?.name.slice(0, 1).toUpperCase() ?? "W"}</span>
          <select className="workspace-select" aria-label="Current workspace" value={activeWorkspace?.id ?? ""} disabled={switchingWorkspace || workspaces.length < 2} onChange={(event) => void switchWorkspace(event.target.value)}>
            {workspaces.length === 0 ? <option value="">Loading workspaces…</option> : workspaces.map((workspace) => <option value={workspace.id} key={workspace.id}>{workspace.name} · {workspace.role.replaceAll("_", " ")}</option>)}
          </select>
        </div>
        <div className="nav-heading">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          {links.map(([label, href, icon]) => (
            <Link className={`nav-link${label === title ? " active" : ""}`} href={href} key={label}>
              <span className="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="workspace-sidebar-foot">
          <span className="system-indicator"><i /> All systems operational</span>
          <Link href="/settings">Manage workspace members</Link>
        </div>
      </aside>
      <main className="workspace-main">
        <header className="workspace-topbar">
          <div className="breadcrumbs"><Link href="/">Workspace</Link><span className="crumb-slash">/</span><strong>{title}</strong></div>
          <span className="environment-badge"><span /> {activeWorkspace?.name ?? "Workspace"}</span>
        </header>
        <div className="workspace-content">{workspaceError && <div className="page-alert" role="alert">{workspaceError}</div>}{children}</div>
      </main>
    </div>
  );
}
