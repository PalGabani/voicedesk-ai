from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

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
