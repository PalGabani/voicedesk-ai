"use client";

import Link from "next/link";
import { type ReactNode } from "react";

const links = [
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
  return (
    <div className="workspace-shell">
      <aside className="workspace-sidebar">
        <Link className="brand" href="/"><span className="brand-mark">v</span><span>voicedesk<span className="brand-ai">.ai</span></span></Link>
        <div className="workspace-switcher">
          <span className="workspace-avatar">A</span>
          <span className="workspace-copy"><strong>My workspace</strong><small>Support team</small></span>
          <span className="chevron">⌄</span>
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
          <Link href="/login">Sign in to another workspace</Link>
        </div>
      </aside>
      <main className="workspace-main">
        <header className="workspace-topbar">
          <div className="breadcrumbs"><Link href="/">Workspace</Link><span className="crumb-slash">/</span><strong>{title}</strong></div>
          <span className="environment-badge"><span /> Demo workspace</span>
        </header>
        <div className="workspace-content">{children}</div>
      </main>
    </div>
  );
}
