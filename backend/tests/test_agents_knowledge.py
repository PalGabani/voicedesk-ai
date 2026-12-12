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


def test_agent_versions_are_immutable_and_tenant_scoped() -> None:
    with TestClient(app) as client:
        token = _register(client, "admin@example.com", "First Workspace")
        headers = {"Authorization": f"Bearer {token}"}
        created = client.post(
            "/api/v1/agents",
            headers=headers,
            json={"name": "Support Agent"},
        )
        assert created.status_code == 201
        agent = created.json()

        published = client.post(f"/api/v1/agents/{agent['id']}/publish", headers=headers)
        assert published.status_code == 200
        version = published.json()
        assert version["version"] == 1
        assert version["configuration"]["name"] == "Support Agent"

        updated = client.patch(
            f"/api/v1/agents/{agent['id']}",
            headers=headers,
            json={"greeting": "Welcome back"},
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "draft"

        rollback = client.post(
            f"/api/v1/agents/{agent['id']}/versions/{version['id']}/rollback",
            headers=headers,
        )
        assert rollback.status_code == 200
        assert rollback.json()["greeting"] == version["configuration"]["greeting"]
        assert rollback.json()["status"] == "published"

        other_token = _register(client, "other@example.com", "Other Workspace")
        missing = client.get(
            f"/api/v1/agents/{agent['id']}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert missing.status_code == 404


def test_document_upload_and_search_are_tenant_scoped(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            token = _register(client, "knowledge@example.com", "Knowledge Workspace")
            headers = {"Authorization": f"Bearer {token}"}
            base_response = client.post(
                "/api/v1/knowledge/bases",
                headers=headers,
                json={"name": "Product help"},
            )
            assert base_response.status_code == 201
            base_id = base_response.json()["id"]

            upload = client.post(
                "/api/v1/knowledge/documents",
                headers=headers,
                params={"knowledge_base_id": base_id},
                files={
                    "file": (
                        "returns.md",
                        b"Returns are accepted within thirty days when the item is unused.",
                        "text/markdown",
                    )
                },
            )
            assert upload.status_code == 201
            document = upload.json()
            assert document["status"] == "ready"
            assert document["chunk_count"] == 1

            results = client.post(
                "/api/v1/knowledge/search",
                headers=headers,
                json={"query": "How long for returns?", "knowledge_base_id": base_id},
            )
            assert results.status_code == 200
            assert "thirty days" in results.json()[0]["content"]

            assert client.delete(
                f"/api/v1/knowledge/documents/{document['id']}",
                headers=headers,
            ).status_code == 204
            assert not list(tmp_path.iterdir())
    finally:
        get_settings.cache_clear()


def test_agent_configuration_persists_and_rejects_foreign_knowledge_bases() -> None:
    with TestClient(app) as client:
        token = _register(client, "agent-config@example.com", "Agent Config Workspace")
        headers = {"Authorization": f"Bearer {token}"}
        base = client.post(
            "/api/v1/knowledge/bases",
            headers=headers,
            json={"name": "Returns policy"},
        ).json()
        other_token = _register(client, "other-config@example.com", "Other Agent Config")
        other_base = client.post(
            "/api/v1/knowledge/bases",
            headers={"Authorization": f"Bearer {other_token}"},
            json={"name": "Private base"},
        ).json()

        rejected = client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Cross-tenant agent",
                "knowledge_base_ids": [other_base["id"]],
            },
        )
        created = client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Configured agent",
                "language": "en",
                "speaking_rate": 1.4,
                "fallback_text": "I will arrange a callback.",
                "business_hours": {
                    "timezone": "UTC",
                    "days": {"monday": {"open": "09:00", "close": "17:00"}},
                },
                "escalation_rules": {
                    "max_tool_failures": 3,
                    "escalate_on_low_confidence": True,
                    "sensitive_keywords": ["legal advice"],
                },
                "knowledge_base_ids": [base["id"]],
                "permitted_tools": ["search_knowledge_base", "transfer_to_human"],
            },
        )

    assert rejected.status_code == 422
    assert created.status_code == 201
    assert created.json()["knowledge_base_ids"] == [base["id"]]
    assert created.json()["business_hours"]["timezone"] == "UTC"
    assert created.json()["speaking_rate"] == 1.4
    assert created.json()["permitted_tools"] == ["search_knowledge_base", "transfer_to_human"]


def test_business_hour_policy_rejects_invalid_schedules_and_out_of_hours_calls() -> None:
    from app.services.agent_schedule import is_within_business_hours
    from datetime import datetime, timezone

    within_hours = is_within_business_hours(
        {
            "timezone": "UTC",
            "days": {"monday": {"open": "09:00", "close": "17:00"}},
        },
        datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc),
    )
    outside_hours = is_within_business_hours(
        {
            "timezone": "UTC",
            "days": {"monday": {"open": "09:00", "close": "17:00"}},
        },
        datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc),
    )
    assert within_hours is True
    assert outside_hours is False

    with TestClient(app) as client:
        token = _register(client, "closed-agent@example.com", "Closed Agent Workspace")
        headers = {"Authorization": f"Bearer {token}"}
        created = client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Closed agent",
                "business_hours": {
                    "timezone": "UTC",
                    "days": {"monday": {"closed": True}},
                },
            },
        )
        agent_id = created.json()["id"]
        client.post(f"/api/v1/agents/{agent_id}/publish", headers=headers)
        denied = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent_id, "consent_given": True},
        )
        malformed = client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Invalid schedule",
                "business_hours": {
                    "timezone": "UTC",
                    "days": {"monday": {"open": "17:00", "close": "09:00"}},
                },
            },
        )

    assert created.status_code == 201
    assert denied.status_code == 403
    assert malformed.status_code == 422
