from collections.abc import Generator
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import OrganizationInvitation

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


def override_get_db() -> Generator[Session, None, None]:
    with TestSession() as session:
        yield session


app.dependency_overrides[get_db] = override_get_db


def setup_function() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)


def test_registration_creates_tenant_and_returns_bearer_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "admin@example.com",
                "full_name": "Avery Admin",
                "password": "a-very-long-password",
                "organization_name": "Acme Support",
            },
        )

    assert response.status_code == 201
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "admin@example.com"
    assert data["organization"]["slug"] == "acme-support"
    assert data["organization"]["role"] == "organization_admin"


def test_duplicate_registration_and_invalid_password_are_rejected() -> None:
    with TestClient(app) as client:
        payload = {
            "email": "admin@example.com",
            "full_name": "Avery Admin",
            "password": "a-very-long-password",
            "organization_name": "Acme Support",
        }
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        assert client.post("/api/v1/auth/register", json=payload).status_code == 409
        response = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": "wrong-password"},
        )

    assert response.status_code == 401


def test_organization_invitation_is_one_time_and_role_scoped() -> None:
    with TestClient(app) as client:
        admin = client.post(
            "/api/v1/auth/register",
            json={
                "email": "owner@example.com",
                "full_name": "Workspace Owner",
                "password": "a-very-long-password",
                "organization_name": "Invitation Workspace",
            },
        ).json()
        admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
        created = client.post(
            "/api/v1/organizations/invitations",
            headers=admin_headers,
            json={"email": "manager@example.com", "role": "support_manager"},
        )
        assert created.status_code == 201
        token = parse_qs(urlparse(created.json()["invitation_url"]).query)["token"][0]
        accepted = client.post(
            "/api/v1/auth/accept-invitation",
            json={
                "token": token,
                "full_name": "Support Manager",
                "password": "a-different-long-password",
            },
        )
        repeated = client.post(
            "/api/v1/auth/accept-invitation",
            json={
                "token": token,
                "full_name": "Support Manager",
                "password": "a-different-long-password",
            },
        )
        members = client.get("/api/v1/organizations/members", headers=admin_headers)
        manager_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}
        denied = client.get("/api/v1/organizations/members", headers=manager_headers)
        denied_usage_update = client.patch(
            "/api/v1/usage/alert-threshold",
            headers=manager_headers,
            json={"threshold_percent": 90},
        )

    assert accepted.status_code == 200
    assert accepted.json()["organization"]["role"] == "support_manager"
    assert repeated.status_code == 409
    assert len(members.json()) == 2
    assert denied.status_code == 403
    assert denied_usage_update.status_code == 403


def test_user_can_switch_only_between_workspaces_they_belong_to() -> None:
    with TestClient(app) as client:
        first = client.post(
            "/api/v1/auth/register",
            json={
                "email": "multi@example.com",
                "full_name": "Multi Workspace User",
                "password": "a-very-long-password",
                "organization_name": "First Workspace",
            },
        ).json()
        second = client.post(
            "/api/v1/auth/register",
            json={
                "email": "second-owner@example.com",
                "full_name": "Second Workspace Owner",
                "password": "another-long-password",
                "organization_name": "Second Workspace",
            },
        ).json()
        second_headers = {"Authorization": f"Bearer {second['access_token']}"}
        invitation = client.post(
            "/api/v1/organizations/invitations",
            headers=second_headers,
            json={"email": "multi@example.com", "role": "support_executive"},
        )
        token = parse_qs(urlparse(invitation.json()["invitation_url"]).query)["token"][0]
        accepted = client.post(
            "/api/v1/auth/accept-invitation",
            json={"token": token, "password": "a-very-long-password"},
        )
        first_headers = {"Authorization": f"Bearer {first['access_token']}"}
        workspaces = client.get("/api/v1/organizations/mine", headers=first_headers)
        switched = client.post(
            "/api/v1/auth/switch-organization",
            headers=first_headers,
            json={"organization_id": second["organization"]["id"]},
        )
        denied = client.post(
            "/api/v1/auth/switch-organization",
            headers=first_headers,
            json={"organization_id": "not-a-member-workspace"},
        )
        switched_headers = {"Authorization": f"Bearer {switched.json()['access_token']}"}
        switched_workspaces = client.get("/api/v1/organizations/mine", headers=switched_headers)

    assert invitation.status_code == 201
    assert accepted.status_code == 200
    assert workspaces.status_code == 200
    assert len(workspaces.json()) == 2
    assert sum(workspace["is_current"] for workspace in workspaces.json()) == 1
    assert switched.status_code == 200
    assert switched.json()["organization"]["id"] == second["organization"]["id"]
    assert switched.json()["organization"]["role"] == "support_executive"
    assert denied.status_code == 404
    current_workspace = next(item for item in switched_workspaces.json() if item["is_current"])
    assert current_workspace["id"] == second["organization"]["id"]
    assert current_workspace["role"] == "support_executive"


def test_google_login_verifies_identity_audience_and_email(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "voice-desk-test-client")
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.api.auth.httpx.get",
        lambda *_args, **_kwargs: httpx.Response(
            200,
            json={
                "aud": "voice-desk-test-client",
                "iss": "https://accounts.google.com",
                "email": "google-user@example.com",
                "email_verified": "true",
                "name": "Google User",
            },
        ),
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/google",
                json={"credential": "a-valid-looking-google-id-token-value"},
            )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "google-user@example.com"
    assert response.json()["organization"]["role"] == "organization_admin"
