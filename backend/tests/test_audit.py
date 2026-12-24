from fastapi.testclient import TestClient

from app.database import Base
from app.main import app
from test_auth import TestSession, test_engine


def _register(client: TestClient, email: str, organization_name: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Workspace Admin",
            "password": "a-very-long-password",
            "organization_name": organization_name,
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def setup_function() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)


def test_organization_can_update_its_name_and_slug() -> None:
    with TestClient(app) as client:
        token = _register(client, "org-settings@example.com", "Original Name")
        headers = {"Authorization": f"Bearer {token}"}

        updated = client.patch(
            "/api/v1/organizations",
            headers=headers,
            json={"name": "Renamed Workspace"},
        )
        assert updated.status_code == 200
        data = updated.json()
        assert data["name"] == "Renamed Workspace"
        assert data["slug"] == "renamed-workspace"


def test_organization_update_preserves_slug_when_name_unchanged() -> None:
    with TestClient(app) as client:
        token = _register(client, "org-same-name@example.com", "Keep Slug")
        headers = {"Authorization": f"Bearer {token}"}

        current = client.get("/api/v1/organizations/mine", headers=headers)
        original_slug = current.json()[0]["slug"]

        updated = client.patch(
            "/api/v1/organizations",
            headers=headers,
            json={"name": "Keep Slug"},
        )
        assert updated.status_code == 200
        assert updated.json()["slug"] == original_slug


def test_organization_update_is_rejected_for_non_admin() -> None:
    with TestClient(app) as client:
        owner_token = _register(client, "owner@example.com", "Owner Workspace")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}

        # Invite a support executive
        invited = client.post(
            "/api/v1/organizations/invitations",
            headers=owner_headers,
            json={"email": "exec@example.com", "role": "support_executive"},
        )
        assert invited.status_code == 201

        from urllib.parse import parse_qs, urlparse
        token = parse_qs(urlparse(invited.json()["invitation_url"]).query)["token"][0]
        accepted = client.post(
            "/api/v1/auth/accept-invitation",
            json={
                "token": token,
                "full_name": "Support Exec",
                "password": "a-very-long-password",
            },
        )
        assert accepted.status_code == 200
        exec_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}

        rejected = client.patch(
            "/api/v1/organizations",
            headers=exec_headers,
            json={"name": "Hacked Name"},
        )
        assert rejected.status_code == 403


def test_audit_logs_record_register_and_login() -> None:
    with TestClient(app) as client:
        token = _register(client, "audit@example.com", "Audit Workspace")
        headers = {"Authorization": f"Bearer {token}"}

        # Login generates another audit event
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "audit@example.com", "password": "a-very-long-password"},
        )
        assert login_response.status_code == 200

        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "organization.registered" in actions
        assert "user.login" in actions
        # All logs belong to the same organization
        for entry in logs.json():
            assert entry["organization_id"] == login_response.json()["organization"]["id"]


def test_audit_logs_record_organization_update() -> None:
    with TestClient(app) as client:
        token = _register(client, "audit-org@example.com", "Audit Org")
        headers = {"Authorization": f"Bearer {token}"}

        client.patch(
            "/api/v1/organizations",
            headers=headers,
            json={"name": "Updated Audit Org"},
        )

        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "organization.updated" in actions


def test_audit_logs_are_tenant_scoped() -> None:
    with TestClient(app) as client:
        first_token = _register(client, "first-audit@example.com", "First Audit")
        first_headers = {"Authorization": f"Bearer {first_token}"}

        second_token = _register(client, "second-audit@example.com", "Second Audit")
        second_headers = {"Authorization": f"Bearer {second_token}"}

        # Each org creates its own registration audit log
        first_logs = client.get("/api/v1/audit-logs", headers=first_headers)
        second_logs = client.get("/api/v1/audit-logs", headers=second_headers)

        assert first_logs.status_code == 200
        assert second_logs.status_code == 200
        assert len(first_logs.json()) >= 1
        assert len(second_logs.json()) >= 1

        # First org cannot see second org's logs
        first_org_id = first_logs.json()[0]["organization_id"]
        second_org_id = second_logs.json()[0]["organization_id"]
        assert first_org_id != second_org_id


def test_audit_logs_record_ticket_update() -> None:
    with TestClient(app) as client:
        token = _register(client, "ticket-audit@example.com", "Ticket Audit Workspace")
        headers = {"Authorization": f"Bearer {token}"}

        created = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "subject": "Test ticket",
                "description": "A test ticket for audit logging.",
                "category": "general",
                "priority": "normal",
            },
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]

        updated = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=headers,
            json={"status": "in_progress"},
        )
        assert updated.status_code == 200

        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "ticket.created" in actions
        assert "ticket.updated" in actions


def test_audit_logs_record_ticket_comment() -> None:
    with TestClient(app) as client:
        token = _register(client, "comment-audit@example.com", "Comment Audit Workspace")
        headers = {"Authorization": f"Bearer {token}"}

        created = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "subject": "Test ticket",
                "description": "A test ticket.",
                "category": "general",
                "priority": "normal",
            },
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]

        commented = client.post(
            f"/api/v1/tickets/{ticket_id}/comments",
            headers=headers,
            json={"body": "Looking into this.", "is_internal": True},
        )
        assert commented.status_code == 201

        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "ticket.commented" in actions


def test_audit_logs_record_agent_pause_and_archive() -> None:
    with TestClient(app) as client:
        token = _register(client, "agent-audit@example.com", "Agent Audit Workspace")
        headers = {"Authorization": f"Bearer {token}"}

        created = client.post(
            "/api/v1/agents",
            headers=headers,
            json={"name": "Audit Agent"},
        )
        assert created.status_code == 201
        agent_id = created.json()["id"]

        assert client.post(f"/api/v1/agents/{agent_id}/publish", headers=headers).status_code == 200

        paused = client.post(f"/api/v1/agents/{agent_id}/pause", headers=headers)
        assert paused.status_code == 200

        archived = client.post(f"/api/v1/agents/{agent_id}/archive", headers=headers)
        assert archived.status_code == 200

        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "agent.published" in actions
        assert "agent.paused" in actions
        assert "agent.archived" in actions
