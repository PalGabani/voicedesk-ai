from datetime import datetime, timezone
import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status
import httpx
from sqlalchemy import func, select

from app.ai.realtime import create_live_session
from app.core.config import get_settings
from app.dependencies import DbSession
from app.models import (
    Agent,
    AgentVersion,
    Conversation,
    ConversationMessage,
    Organization,
    Subscription,
    UsageLog,
)
from app.schemas_support import ConversationMessageRead, ConversationRead
from app.schemas_voice import (
    ConversationEnd,
    ConversationMessageCreate,
    ConversationStart,
    ConversationStartResponse,
    DelegationRequest,
    DelegationResponse,
    ToolConfirmationRequest,
    ToolConfirmationResponse,
    VoiceConnectRequest,
    VoiceConnectResponse,
)
from app.services.conversations import finish_conversation
from app.services.agent_schedule import is_within_business_hours
from app.services.orchestration import run_delegation
from app.services.tool_execution import confirm_pending_tool

router = APIRouter(prefix="/voice", tags=["voice"])
VoiceToken = Annotated[str | None, Header(alias="X-Voice-Session-Token")]


def _get_voice_conversation(
    db: DbSession,
    conversation_id: str,
    token: str | None,
    allow_ended: bool = False,
) -> Conversation:
    if not token:
        raise HTTPException(status_code=401, detail="A voice session token is required")
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Voice session not found")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(token_hash, conversation.capability_hash):
        raise HTTPException(status_code=401, detail="Voice session token is invalid")
    if conversation.ended_at is not None and not allow_ended:
        raise HTTPException(status_code=409, detail="Voice session has ended")
    if conversation.ended_at is None and conversation.started_at:
        started_at = conversation.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        agent = db.get(Agent, conversation.agent_id)
        if agent and (datetime.now(timezone.utc) - started_at).total_seconds() > agent.max_call_duration:
            finish_conversation(db, conversation, "completed")
            db.commit()
            raise HTTPException(status_code=410, detail="Voice session capability has expired")
    return conversation


@router.post("/sessions", response_model=ConversationStartResponse, status_code=status.HTTP_201_CREATED)
def create_voice_session(
    payload: ConversationStart,
    db: DbSession,
) -> ConversationStartResponse:
    if not payload.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Consent to AI voice processing is required before starting a session",
        )
    agent = db.scalar(
        select(Agent).where(
            Agent.id == payload.agent_id,
            Agent.status == "published",
        )
    )
    if agent is None or not agent.active_version_id:
        raise HTTPException(status_code=404, detail="Published agent not found")
    if not is_within_business_hours(agent.business_hours):
        raise HTTPException(status_code=403, detail="This agent is currently outside business hours")

    version = db.scalar(
        select(AgentVersion).where(
            AgentVersion.id == agent.active_version_id,
            AgentVersion.agent_id == agent.id,
            AgentVersion.organization_id == agent.organization_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=409, detail="Published agent version is unavailable")

    subscription = db.scalar(
        select(Subscription).where(Subscription.organization_id == agent.organization_id)
    )
    if subscription is None:
        raise HTTPException(status_code=503, detail="Workspace plan configuration is unavailable")
    if subscription.status != "active":
        raise HTTPException(status_code=403, detail="The workspace subscription is not active")

    settings = get_settings()
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    db.execute(
        select(Organization.id)
        .where(Organization.id == agent.organization_id)
        .with_for_update()
    ).scalar_one()
    used_seconds = db.scalar(
        select(func.coalesce(func.sum(UsageLog.voice_seconds), 0)).where(
            UsageLog.organization_id == agent.organization_id,
            UsageLog.created_at >= month_start,
        )
    ) or 0
    active_sessions = list(
        db.scalars(
            select(Conversation).where(
                Conversation.organization_id == agent.organization_id,
                Conversation.ended_at.is_(None),
                Conversation.status.in_(("initiated", "connecting", "in_progress")),
            )
        )
    )
    if len(active_sessions) >= subscription.max_concurrent_sessions:
        raise HTTPException(status_code=429, detail="Concurrent voice-session limit has been reached")
    reserved_seconds = 0
    for session in active_sessions:
        reserved_agent = db.get(Agent, session.agent_id)
        if reserved_agent is not None:
            reserved_seconds += reserved_agent.max_call_duration
    if (
        used_seconds + reserved_seconds + agent.max_call_duration
        > subscription.voice_minutes_limit * 60
    ):
        raise HTTPException(status_code=429, detail="Monthly voice-minute limit has been reached")

    session_token = secrets.token_urlsafe(32)
    conversation = Conversation(
        organization_id=agent.organization_id,
        agent_id=agent.id,
        agent_version_id=version.id,
        status="initiated",
        consent_given=True,
        capability_hash=hashlib.sha256(session_token.encode("utf-8")).hexdigest(),
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return ConversationStartResponse(
        conversation_id=conversation.id,
        session_token=session_token,
        max_call_duration=agent.max_call_duration,
    )


@router.post("/sessions/{conversation_id}/connect", response_model=VoiceConnectResponse)
def connect_voice_session(
    conversation_id: str,
    payload: VoiceConnectRequest,
    db: DbSession,
    token: VoiceToken,
) -> VoiceConnectResponse:
    conversation = _get_voice_conversation(db, conversation_id, token)
    if conversation.status != "initiated" or conversation.provider_session_id:
        raise HTTPException(status_code=409, detail="Voice session is not ready to connect")
    version = db.get(AgentVersion, conversation.agent_version_id) if conversation.agent_version_id else None
    if version is None:
        raise HTTPException(status_code=409, detail="Published agent version is unavailable")

    conversation.status = "connecting"
    db.commit()
    try:
        provider_session_id, answer_sdp = create_live_session(version.configuration, payload.sdp)
    except RuntimeError as exc:
        conversation.status = "failed"
        conversation.ended_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (httpx.HTTPError, ValueError) as exc:
        conversation.status = "failed"
        conversation.ended_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=502, detail="The voice provider could not start this session") from exc

    conversation.provider_session_id = provider_session_id
    conversation.status = "in_progress"
    db.commit()
    return VoiceConnectResponse(
        provider_session_id=provider_session_id,
        answer_sdp=answer_sdp,
        model=get_settings().openai_live_model,
    )


@router.post(
    "/sessions/{conversation_id}/messages",
    response_model=ConversationMessageRead,
    status_code=status.HTTP_201_CREATED,
)
def add_voice_message(
    conversation_id: str,
    payload: ConversationMessageCreate,
    db: DbSession,
    token: VoiceToken,
) -> ConversationMessage:
    conversation = _get_voice_conversation(db, conversation_id, token)
    if conversation.status not in {"connecting", "in_progress", "escalated"}:
        raise HTTPException(status_code=409, detail="Voice session is not active")
    if payload.provider_event_id:
        existing = db.scalar(
            select(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.provider_event_id == payload.provider_event_id,
            )
        )
        if existing:
            return existing
    message = ConversationMessage(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        role=payload.role,
        content=payload.content.strip(),
        provider_event_id=payload.provider_event_id,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


@router.post("/sessions/{conversation_id}/delegations", response_model=DelegationResponse)
def delegate_voice_request(
    conversation_id: str,
    payload: DelegationRequest,
    db: DbSession,
    token: VoiceToken,
) -> DelegationResponse:
    conversation = _get_voice_conversation(db, conversation_id, token)
    if conversation.status != "in_progress":
        raise HTTPException(status_code=409, detail="Voice session is not active")
    content, pending_action, end_session = run_delegation(
        db,
        conversation,
        payload.delegation_id,
        payload.latest_utterance.strip(),
    )
    return DelegationResponse(
        delegation_id=payload.delegation_id,
        content=content,
        pending_action=pending_action,
        end_session=end_session,
    )


@router.post(
    "/sessions/{conversation_id}/confirm",
    response_model=ToolConfirmationResponse,
)
def confirm_voice_action(
    conversation_id: str,
    payload: ToolConfirmationRequest,
    db: DbSession,
    token: VoiceToken,
) -> ToolConfirmationResponse:
    conversation = _get_voice_conversation(db, conversation_id, token)
    try:
        delegation_id, result = confirm_pending_tool(db, conversation, payload.action_token)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    content = (
        f"Confirmed. {result.get('ticket_id', '')} {result.get('status', '')}".strip()
        if result.get("ticket_id")
        else f"Confirmed. Appointment {result.get('starts_at', '')}".strip()
    )
    return ToolConfirmationResponse(
        delegation_id=delegation_id,
        content=content,
        result=result,
    )


@router.post("/sessions/{conversation_id}/end", response_model=ConversationRead)
def end_voice_session(
    conversation_id: str,
    payload: ConversationEnd,
    db: DbSession,
    token: VoiceToken,
) -> Conversation:
    conversation = _get_voice_conversation(db, conversation_id, token, allow_ended=True)
    if conversation.ended_at is None:
        finish_conversation(
            db,
            conversation,
            payload.outcome,
            payload.first_response_latency_ms,
        )
        if payload.escalation_reason:
            conversation.escalation_reason = payload.escalation_reason
        db.commit()
        db.refresh(conversation)
    return conversation
