import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import Base
from app.main import app
from app.models import (
    Conversation,
    Customer,
    EvaluationRun,
    Subscription,
    Ticket,
    ToolExecution,
    UsageLog,
)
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


def test_analytics_and_usage_are_scoped_to_the_current_organization() -> None:
    with TestClient(app) as client:
        first_token = _register(client, "metrics@example.com", "Metrics Workspace")
        first_agent = _create_published_agent(client, first_token, [])
        first_session = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": first_agent, "consent_given": True},
        ).json()
        second_token = _register(client, "other-metrics@example.com", "Other Metrics")
        second_agent = _create_published_agent(client, second_token, [])
        second_session = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": second_agent, "consent_given": True},
        ).json()

        with TestSession() as db:
            conversation = db.get(Conversation, first_session["conversation_id"])
            assert conversation is not None
            conversation.started_at = datetime.now(timezone.utc) - timedelta(minutes=6)
            conversation.ended_at = datetime.now(timezone.utc) - timedelta(minutes=2)
            conversation.status = "completed"
            conversation.duration_seconds = 240
            conversation.first_response_latency_ms = 900
            conversation.resolution_status = "resolved"
            conversation.estimated_cost_usd = 0.32
            subscription = db.scalar(
                select(Subscription).where(
                    Subscription.organization_id == conversation.organization_id
                )
            )
            assert subscription is not None
            subscription.voice_minutes_limit = 4
            db.add(
                UsageLog(
                    organization_id=conversation.organization_id,
                    conversation_id=conversation.id,
                    model="gpt-live-1.1",
                    voice_seconds=240,
                    estimated_cost_usd=0.32,
                )
            )
            db.add(
                ToolExecution(
                    organization_id=conversation.organization_id,
                    conversation_id=conversation.id,
                    tool_name="search_knowledge_base",
                    idempotency_key="metrics-tool",
                    status="succeeded",
                    arguments={},
                    result={"success": True},
                )
            )
            db.commit()

        headers = {"Authorization": f"Bearer {first_token}"}
        overview = client.get("/api/v1/analytics/overview?days=7", headers=headers)
        alert_settings = client.patch(
            "/api/v1/usage/alert-threshold",
            headers=headers,
            json={"threshold_percent": 60},
        )
        invalid_alert_settings = client.patch(
            "/api/v1/usage/alert-threshold",
            headers=headers,
            json={"threshold_percent": 40},
        )
        usage = client.get("/api/v1/usage", headers=headers)
        other_overview = client.get(
            "/api/v1/analytics/overview",
            headers={"Authorization": f"Bearer {second_token}"},
        )

    assert overview.status_code == usage.status_code == other_overview.status_code == 200
    assert overview.json()["total_conversations"] == 1
    assert overview.json()["completed_conversations"] == 1
    assert overview.json()["average_duration_seconds"] == 240
    assert overview.json()["ai_resolution_rate_percent"] == 100
    assert overview.json()["successful_tool_executions"] == 1
    assert usage.json()["voice_seconds"] == 240
    assert usage.json()["estimated_cost_usd"] == 0.32
    assert alert_settings.json()["threshold_percent"] == 60
    assert invalid_alert_settings.status_code == 422
    assert usage.json()["plan_name"] == "starter"
    assert usage.json()["voice_limit_seconds"] == 240
    assert usage.json()["alert_state"] == "limit_reached"
    assert usage.json()["alert_threshold_percent"] == 60
    assert other_overview.json()["total_conversations"] == 1
    assert other_overview.json()["completed_conversations"] == 0


def test_workspace_quotas_limit_agents_and_voice_sessions() -> None:
    with TestClient(app) as client:
        token = _register(client, "quota@example.com", "Quota Workspace")
        headers = {"Authorization": f"Bearer {token}"}
        with TestSession() as db:
            subscription = db.scalar(select(Subscription))
            assert subscription is not None
            subscription.max_agents = 1
            subscription.voice_minutes_limit = 1
            db.commit()

        agent = client.post(
            "/api/v1/agents",
            headers=headers,
            json={"name": "First agent"},
        )
        second_agent = client.post(
            "/api/v1/agents",
            headers=headers,
            json={"name": "Second agent"},
        )
        assert agent.status_code == 201
        assert second_agent.status_code == 429
        assert client.post(
            f"/api/v1/agents/{agent.json()['id']}/publish",
            headers=headers,
        ).status_code == 200
        voice_session = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent.json()["id"], "consent_given": True},
        )

    assert voice_session.status_code == 429


def test_ticket_workflow_enforces_tenant_scope_and_valid_transitions() -> None:
    with TestClient(app) as client:
        first_token = _register(client, "tickets@example.com", "Ticket Workspace")
        first_headers = {"Authorization": f"Bearer {first_token}"}
        second_token = _register(client, "other-tickets@example.com", "Other Ticket Workspace")
        second_headers = {"Authorization": f"Bearer {second_token}"}

        created = client.post(
            "/api/v1/tickets",
            headers=first_headers,
            json={
                "subject": "Package is delayed",
                "description": "The package has not arrived by the expected date.",
                "category": "delivery",
                "priority": "high",
                "customer_id": "invalid-customer-id",
            },
        )
        assert created.status_code == 404

        created = client.post(
            "/api/v1/tickets",
            headers=first_headers,
            json={
                "subject": "Package is delayed",
                "description": "The package has not arrived by the expected date.",
                "category": "delivery",
                "priority": "high",
            },
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]

        hidden = client.get(f"/api/v1/tickets/{ticket_id}", headers=second_headers)
        comment = client.post(
            f"/api/v1/tickets/{ticket_id}/comments",
            headers=first_headers,
            json={"body": "Checked carrier tracking.", "is_internal": True},
        )
        assigned = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=first_headers,
            json={"status": "in_progress"},
        )
        invalid_transition = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=first_headers,
            json={"status": "closed"},
        )

    assert hidden.status_code == 404
    assert comment.status_code == 201
    assert comment.json()["is_internal"] is True
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "in_progress"
    assert invalid_transition.status_code == 409


def test_evaluation_records_expected_tools_without_executing_them(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
    get_settings.cache_clear()

    class FakeOpenAI:
        def __init__(self, **_kwargs) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create_completion)
            )

        @staticmethod
        def create_completion(**_kwargs):
            message = SimpleNamespace(
                content="The return period is thirty days.",
                tool_calls=[
                    SimpleNamespace(
                        function=SimpleNamespace(name="search_knowledge_base")
                    )
                ],
            )
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr("app.api.evaluations.OpenAI", FakeOpenAI)
    try:
        with TestClient(app) as client:
            token = _register(client, "evaluation@example.com", "Evaluation Workspace")
            headers = {"Authorization": f"Bearer {token}"}
            agent_id = _create_published_agent(client, token, ["search_knowledge_base"])
            case = client.post(
                "/api/v1/evaluations/cases",
                headers=headers,
                json={
                    "agent_id": agent_id,
                    "name": "Return policy",
                    "prompt": "Can I return an unused item?",
                    "expected_answer_contains": ["thirty days"],
                    "expected_tool_names": ["search_knowledge_base"],
                    "forbidden_tool_names": ["create_support_ticket"],
                },
            )
            run = client.post(
                "/api/v1/evaluations/run",
                headers=headers,
                json={"case_id": case.json()["id"]},
            )
    finally:
        get_settings.cache_clear()

    assert case.status_code == 201
    assert run.status_code == 201
    assert run.json()["passed"] is True
    assert run.json()["actual_tool_names"] == ["search_knowledge_base"]
    with TestSession() as db:
        assert db.scalar(select(func.count()).select_from(EvaluationRun)) == 1
        assert db.scalar(select(func.count()).select_from(ToolExecution)) == 0


def test_ended_conversation_can_be_summarized_and_saved(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
    get_settings.cache_clear()

    class FakeOpenAI:
        def __init__(self, **_kwargs) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create_completion)
            )

        @staticmethod
        def create_completion(**_kwargs):
            summary = {
                "summary": "The customer asked about a delayed order.",
                "intent": "order_status",
                "sentiment": "negative",
                "resolution_status": "partially_resolved",
                "escalation_required": True,
                "escalation_reason": "Customer requested follow-up.",
                "action_items": ["Check the shipment status"],
            }
            message = SimpleNamespace(content=json.dumps(summary))
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr("app.api.intelligence.OpenAI", FakeOpenAI)
    try:
        with TestClient(app) as client:
            token = _register(client, "summary@example.com", "Summary Workspace")
            agent_id = _create_published_agent(client, token, [])
            monkeypatch.setattr(
                "app.api.voice.create_live_session",
                lambda _configuration, _sdp: ("summary-provider-session", "answer-sdp"),
            )
            session = client.post(
                "/api/v1/voice/sessions",
                json={"agent_id": agent_id, "consent_given": True},
            ).json()
            headers = {"X-Voice-Session-Token": session["session_token"]}
            connected = client.post(
                f"/api/v1/voice/sessions/{session['conversation_id']}/connect",
                headers=headers,
                json={"sdp": "v=0\r\n" * 30},
            )
            assert connected.status_code == 200
            client.post(
                f"/api/v1/voice/sessions/{session['conversation_id']}/messages",
                headers=headers,
                json={"role": "user", "content": "My order is delayed"},
            )
            client.post(
                f"/api/v1/voice/sessions/{session['conversation_id']}/end",
                headers=headers,
                json={"outcome": "completed"},
            )
            auth_headers = {"Authorization": f"Bearer {token}"}
            response = client.post(
                f"/api/v1/conversations/{session['conversation_id']}/summarize",
                headers=auth_headers,
            )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json()["intent"] == "order_status"
    with TestSession() as db:
        conversation = db.get(Conversation, session["conversation_id"])
        assert conversation is not None
        assert conversation.summary == "The customer asked about a delayed order."
        assert conversation.sentiment == "negative"
        assert conversation.escalation_required is True
        assert conversation.action_items == ["Check the shipment status"]


def test_sensitive_topic_rule_creates_callback_ticket_without_model_call(monkeypatch) -> None:
    with TestClient(app) as client:
        token = _register(client, "sensitive@example.com", "Sensitive Workspace")
        agent = client.post(
            "/api/v1/agents",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "name": "Sensitive support",
                "permitted_tools": ["transfer_to_human"],
                "escalation_rules": {
                    "sensitive_keywords": ["legal advice"],
                    "max_tool_failures": 2,
                },
            },
        )
        assert agent.status_code == 201
        agent_id = agent.json()["id"]
        headers = {"Authorization": f"Bearer {token}"}
        assert client.post(f"/api/v1/agents/{agent_id}/publish", headers=headers).status_code == 200
        monkeypatch.setattr(
            "app.api.voice.create_live_session",
            lambda _configuration, _sdp: ("sensitive-provider-session", "answer-sdp"),
        )
        session = client.post(
            "/api/v1/voice/sessions",
            json={"agent_id": agent_id, "consent_given": True},
        ).json()
        capability = {"X-Voice-Session-Token": session["session_token"]}
        connected = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/connect",
            headers=capability,
            json={"sdp": "v=0\r\n" * 30},
        )
        assert connected.status_code == 200

        class UnexpectedOpenAI:
            def __init__(self, **_kwargs) -> None:
                raise AssertionError("Sensitive-topic rules should escalate before model invocation")

        monkeypatch.setattr("app.services.orchestration.OpenAI", UnexpectedOpenAI)
        delegation = client.post(
            f"/api/v1/voice/sessions/{session['conversation_id']}/delegations",
            headers=capability,
            json={
                "delegation_id": "sensitive-delegation",
                "latest_utterance": "I need legal advice about this issue.",
            },
        )
        tickets = client.get("/api/v1/tickets", headers=headers)

    assert delegation.status_code == 200
    assert "human support follow-up" in delegation.json()["content"]
    assert tickets.status_code == 200
    assert len(tickets.json()) == 1
    assert tickets.json()[0]["source"] == "escalation"


def test_customer_crm_and_appointment_workflows_are_tenant_scoped_and_conflict_safe() -> None:
    starts_at = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
        hour=15,
        minute=0,
        second=0,
        microsecond=0,
    )
    with TestClient(app) as client:
        token = _register(client, "crm@example.com", "CRM Workspace")
        headers = {"Authorization": f"Bearer {token}"}
        customer = client.post(
            "/api/v1/customers",
            headers=headers,
            json={
                "name": "Taylor Customer",
                "email": "taylor@example.com",
                "phone": "+1-555-0119",
                "tags": ["priority", " retail "],
                "external_id": "CRM-019",
            },
        )
        customer_id = customer.json()["id"]
        duplicate = client.post(
            "/api/v1/customers",
            headers=headers,
            json={"name": "Duplicate", "email": "TAYLOR@example.com"},
        )
        updated = client.patch(
            f"/api/v1/customers/{customer_id}",
            headers=headers,
            json={"tags": ["vip", "returning"]},
        )
        appointment_payload = {
            "customer_id": customer_id,
            "starts_at": starts_at.isoformat(),
            "duration_minutes": 60,
            "notes": "Review replacement options",
        }
        appointment = client.post(
            "/api/v1/appointments",
            headers=headers,
            json=appointment_payload,
        )
        overlap = client.post(
            "/api/v1/appointments",
            headers=headers,
            json={
                **appointment_payload,
                "starts_at": (starts_at + timedelta(minutes=30)).isoformat(),
            },
        )
        naive_datetime = client.post(
            "/api/v1/appointments",
            headers=headers,
            json={**appointment_payload, "starts_at": starts_at.replace(tzinfo=None).isoformat()},
        )
        past_datetime = client.post(
            "/api/v1/appointments",
            headers=headers,
            json={
                **appointment_payload,
                "starts_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            },
        )
        cancelled = client.patch(
            f"/api/v1/appointments/{appointment.json()['id']}",
            headers=headers,
            json={"status": "cancelled"},
        )

        other_token = _register(client, "crm-other@example.com", "Other CRM")
        other_headers = {"Authorization": f"Bearer {other_token}"}
        hidden = client.get(f"/api/v1/customers/{customer_id}", headers=other_headers)

    assert customer.status_code == 201
    assert customer.json()["tags"] == ["priority", "retail"]
    assert customer.json()["external_id"] == "CRM-019"
    assert duplicate.status_code == 409
    assert updated.status_code == 200
    assert updated.json()["tags"] == ["vip", "returning"]
    assert appointment.status_code == 201
    assert appointment.json()["duration_minutes"] == 60
    assert overlap.status_code == 409
    assert naive_datetime.status_code == 422
    assert past_datetime.status_code == 422
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert hidden.status_code == 404
