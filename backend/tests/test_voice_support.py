import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import Base
from app.main import app
from app.models import Conversation, Customer, Ticket, ToolExecution, UsageLog
from app.services.tool_execution import confirm_pending_tool, execute_tool
from test_auth import TestSession, test_engine


def _register(client: TestClient, email: str, organization_name: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Support Admin",
            "password": "a-very-long-password",
            "organization_name": organization_name,
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _create_published_agent(client: TestClient, token: str, tools: list[str]) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post(
        "/api/v1/agents",
        headers=headers,
        json={"name": "Voice support", "permitted_tools": tools},
    )
    assert response.status_code == 201
    agent_id = response.json()["id"]
    assert client.post(f"/api/v1/agents/{agent_id}/publish", headers=headers).status_code == 200
    return agent_id


def setup_function() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)


def test_voice_consent_capability_transcript_and_end_are_enforced(monkeypatch) -> None:
    monkeypatch.setattr("app.api.voice.create_live_session", lambda _config, _sdp: ("provider-1", "answer-sdp"))
    with TestClient(app) as client:
        token = _register(client, "voice@example.com", "Voice Workspace")
        agent_id = _create_published_agent(client, token, ["search_knowledge_base"])

        rejected = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent_id, "consent_given": False},
        )
        assert rejected.status_code == 400

        started = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent_id, "consent_given": True},
        )
        assert started.status_code == 201
        session = started.json()
        headers = {"X-Voice-Session-Token": session["session_token"]}
        wrong_headers = {"X-Voice-Session-Token": "invalid"}

        unauthorized = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/connect",
            headers=wrong_headers,
            json={"sdp": "v=0\r\n" * 30},
        )
        assert unauthorized.status_code == 401

        connected = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/connect",
            headers=headers,
            json={"sdp": "v=0\r\n" * 30},
        )
        assert connected.status_code == 200
        assert connected.json()["provider_session_id"] == "provider-1"

        message_payload = {
            "role": "user",
            "content": "Can you help me?",
            "provider_event_id": "input-event-1",
        }
        first_message = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/messages",
            headers=headers,
            json=message_payload,
        )
        duplicate_message = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/messages",
            headers=headers,
            json=message_payload,
        )
        assert first_message.status_code == duplicate_message.status_code == 201
        assert first_message.json()["id"] == duplicate_message.json()["id"]

        ended = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/end",
            headers=headers,
            json={"outcome": "completed", "first_response_latency_ms": 850},
        )
        assert ended.status_code == 200
        assert ended.json()["status"] == "completed"
        assert ended.json()["first_response_latency_ms"] == 850
        assert client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/end",
            headers=headers,
            json={"outcome": "completed"},
        ).status_code == 200

    with TestSession() as db:
        usage_count = db.scalar(select(func.count()).select_from(UsageLog))
        assert usage_count == 1


def test_voice_cors_allows_session_capability_header() -> None:
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/voice/sessions/test/connect",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-voice-session-token",
            },
        )

    assert response.status_code == 200
    assert "x-voice-session-token" in response.headers["access-control-allow-headers"].lower()


def test_identity_gates_order_data_and_ticket_creation_requires_confirmation() -> None:
    with TestClient(app) as client:
        token = _register(client, "tools@example.com", "Tools Workspace")
        agent_id = _create_published_agent(
            client,
            token,
            ["get_customer", "get_order_status", "create_support_ticket"],
        )
        session = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent_id, "consent_given": True},
        ).json()

    with TestSession() as db:
        conversation = db.get(Conversation, session["conversation_id"])
        assert conversation is not None
        order_key = hashlib.sha256(b"order-delegation:get_order_status").hexdigest()
        before_verification, _ = execute_tool(
            db,
            conversation,
            "get_order_status",
            {"order_number": "DEMO-1042"},
            order_key,
            "order-delegation",
        )
        assert before_verification["success"] is False
        assert "Verify" in before_verification["error"]

        verify_key = hashlib.sha256(b"verify-delegation:get_customer").hexdigest()
        verified, _ = execute_tool(
            db,
            conversation,
            "get_customer",
            {"email": "demo@example.com", "phone_last4": "0104"},
            verify_key,
            "verify-delegation",
        )
        assert verified["verified"] is True
        assert conversation.identity_verified is True

        order_result, _ = execute_tool(
            db,
            conversation,
            "get_order_status",
            {"order_number": "DEMO-1042"},
            order_key,
            "order-delegation",
        )
        assert order_result["success"] is False

        distinct_order_result, _ = execute_tool(
            db,
            conversation,
            "get_order_status",
            {"order_number": "DEMO-1042"},
            hashlib.sha256(b"verified-order-delegation:get_order_status").hexdigest(),
            "verified-order-delegation",
        )
        assert distinct_order_result["success"] is True
        assert distinct_order_result["order_number"] == "DEMO-1042"

        ticket_key = hashlib.sha256(b"ticket-delegation:create_support_ticket").hexdigest()
        pending, action = execute_tool(
            db,
            conversation,
            "create_support_ticket",
            {
                "subject": "Delayed package",
                "description": "The package has not arrived.",
                "category": "delivery",
                "priority": "high",
            },
            ticket_key,
            "ticket-delegation",
        )
        assert pending["requires_confirmation"] is True
        assert action is not None
        assert db.scalar(select(func.count()).select_from(Ticket)) == 0

        delegation_id, result = confirm_pending_tool(
            db,
            conversation,
            action["action_token"],
        )
        assert delegation_id == "ticket-delegation"
        assert result["success"] is True
        assert result["ticket_id"].startswith("TKT-")
        assert db.scalar(select(func.count()).select_from(Ticket)) == 1
        assert db.scalar(select(func.count()).select_from(ToolExecution)) == 4
