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
