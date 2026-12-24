"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  apiRequest,
  type InvitationCreated,
  type OrganizationInvitation,
  type OrganizationMember,
  type OrganizationRead,
  type UsageSummary,
} from "@/lib/api";
import { WorkspaceFrame } from "@/components/WorkspaceFrame";

export default function SettingsPage() {
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [invitations, setInvitations] = useState<OrganizationInvitation[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [alertThreshold, setAlertThreshold] = useState("80");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("support_executive");
  const [invitationUrl, setInvitationUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [organization, setOrganization] = useState<OrganizationRead | null>(null);
  const [orgName, setOrgName] = useState("");

  const load = useCallback(async () => {
    try {
      const [memberList, invitationList, usageSummary, organization] =
        await Promise.all([
          apiRequest<OrganizationMember[]>("/organizations/members"),
          apiRequest<OrganizationInvitation[]>("/organizations/invitations"),
          apiRequest<UsageSummary>("/usage"),
          apiRequest<OrganizationRead>("/organizations"),
        ]);
      setMembers(memberList);
      setInvitations(invitationList);
      setUsage(usageSummary);
      setOrganization(organization);
      setOrgName(organization.name);
      setAlertThreshold(String(usageSummary.alert_threshold_percent));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load workspace settings.");
    }
  }, []);

  useEffect(() => {
    let active = true;
    load();
    return () => { active = false; };
  }, []);

  async function inviteMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const invitation = await apiRequest<InvitationCreated>("/organizations/invitations", {
        method: "POST",
        body: { email, role },
      });
      setInvitationUrl(invitation.invitation_url);
      setEmail("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create the invitation.");
    } finally {
      setBusy(false);
    }
  }

  async function updateRole(userId: string, nextRole: string) {
    setBusy(true);
    try {
      await apiRequest(`/organizations/members/${userId}/role`, {
        method: "PATCH",
        body: { role: nextRole },
      });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update member role.");
    } finally {
      setBusy(false);
    }
  }

  async function removeMember(userId: string) {
    if (!window.confirm("Remove this member from the workspace?")) return;
    setBusy(true);
    try {
      await apiRequest(`/organizations/members/${userId}`, { method: "DELETE" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not remove this member.");
    } finally {
      setBusy(false);
    }
  }

  async function copyInvitation() {
    try {
      await navigator.clipboard.writeText(invitationUrl);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not copy invitation link.");
    }
  }

  async function saveAlertThreshold(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await apiRequest<{ threshold_percent: number }>("/usage/alert-threshold", {
        method: "PATCH",
        body: { threshold_percent: Number(alertThreshold) },
      });
      setAlertThreshold(String(result.threshold_percent));
      setError("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update usage alerts.");
    } finally {
      setBusy(false);
    }
  }

  async function updateOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const updated = await apiRequest<OrganizationRead>("/organizations", {
        method: "PATCH",
        body: { name: orgName },
      });
      setOrganization(updated);
      setOrgName(updated.name);
      setError("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update workspace name.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceFrame title="Settings">
      <div className="page-heading-row"><div><div className="eyebrow">WORKSPACE ACCESS</div><h1>Settings</h1><p>Manage workspace roles and share expiring member invitations.</p></div></div>
      {error && <div className="page-alert" role="alert">{error}</div>}
      {organization && (
        <section className="panel settings-panel">
          <div className="panel-heading">
            <div>
              <h2>Workspace name</h2>
              <p>Change the display name of this workspace.</p>
            </div>
          </div>
          <form className="invite-form" onSubmit={updateOrganization}>
            <label>
              Workspace name
              <input
                type="text"
                required
                minLength={2}
                maxLength={160}
                value={orgName}
                onChange={(event) => setOrgName(event.target.value)}
                placeholder="Workspace name"
              />
            </label>
            <button className="button button-primary" disabled={busy}>
              {busy ? "Updating…" : "Update name"}
              <span> → </span>
            </button>
          </form>
        </section>
      )}
      {invitationUrl && <section className="invitation-created"><div><strong>Invitation link created</strong><span>Share this one-time link with the invited member. It expires in seven days.</span><code>{invitationUrl}</code></div><button className="button button-secondary" onClick={() => void copyInvitation()}>Copy link</button></section>}
      <section className="panel settings-panel"><div className="panel-heading"><div><h2>Invite a teammate</h2><p>Invitation links are created here; send them through your approved channel.</p></div></div>
        <form className="invite-form" onSubmit={inviteMember}><label>Email address<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="teammate@company.com" /></label><label>Workspace role<select value={role} onChange={(event) => setRole(event.target.value)}><option value="support_executive">Support executive</option><option value="support_manager">Support manager</option></select></label><button className="button button-primary" disabled={busy}>Create invitation <span>→</span></button></form>
      </section>
      <section className="panel settings-panel"><div className="panel-heading"><div><h2>Workspace members</h2><p>Organization administrators retain full workspace access.</p></div></div>
        {members.length === 0 ? <div className="empty-inline">No members found.</div> : <div className="table-scroll"><table><thead><tr><th>MEMBER</th><th>EMAIL</th><th>ROLE</th><th /></tr></thead><tbody>
          {members.map((member) => <tr key={member.id}><td>{member.full_name}</td><td>{member.email}</td><td><select className="role-select" value={member.role} disabled={busy} onChange={(event) => void updateRole(member.user_id, event.target.value)}><option value="organization_admin">Organization admin</option><option value="support_manager">Support manager</option><option value="support_executive">Support executive</option></select></td><td><button className="text-link remove-member" disabled={busy} onClick={() => void removeMember(member.user_id)}>Remove</button></td></tr>)}
        </tbody></table></div>}
      </section>
      <section className="panel settings-panel"><div className="panel-heading"><div><h2>Plan and usage alerts</h2><p>Usage caps are enforced for voice sessions and agent creation.</p></div><Link className="text-link" href="/analytics">View usage →</Link></div>
        {usage ? <><div className="usage-plan-summary"><div><span>PLAN</span><strong>{usage.plan_name}</strong></div><div><span>VOICE MINUTES / MONTH</span><strong>{Math.floor(usage.voice_limit_seconds / 60)}</strong></div><div><span>ACTIVE AGENTS</span><strong>{usage.agent_count} / {usage.agent_limit}</strong></div><div><span>CONCURRENT SESSIONS</span><strong>{usage.concurrent_session_limit}</strong></div><div><span>BILLING</span><strong>Payment provider not connected</strong></div></div><form className="usage-alert-form" onSubmit={saveAlertThreshold}><label>Alert me at<select value={alertThreshold} onChange={(event) => setAlertThreshold(event.target.value)}><option value="50">50% of voice quota</option><option value="70">70% of voice quota</option><option value="80">80% of voice quota</option><option value="90">90% of voice quota</option><option value="100">100% of voice quota</option></select></label><button className="button button-primary" disabled={busy}>Save alert</button></form></> : <div className="loading-card">Loading plan and usage…</div>}
      </section>
      <section className="panel settings-panel"><div className="panel-heading"><div><h2>Invitations</h2><p>Active and previously accepted invitations</p></div></div>
        {invitations.length === 0 ? <div className="empty-inline">No invitations have been created.</div> : <div className="simple-list">{invitations.map((invitation) => <div className="simple-list-row" key={invitation.id}><span><strong>{invitation.email}</strong><small>{invitation.role.replace("_", " ")} · expires {new Date(invitation.expires_at).toLocaleDateString()}</small></span><span className={`status-pill ${invitation.accepted_at ? "green" : "amber"}`}>{invitation.accepted_at ? "accepted" : "sent"}</span></div>)}</div>}
      </section>
      <section className="settings-note"><strong>Google sign-in</strong><span>Enable Google Identity Services by configuring GOOGLE_CLIENT_ID and NEXT_PUBLIC_GOOGLE_CLIENT_ID.</span><Link href="/login">Sign-in options →</Link></section>
    </WorkspaceFrame>
  );
}
