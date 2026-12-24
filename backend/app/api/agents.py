from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from openai import OpenAI, OpenAIError
from sqlalchemy import func, select

from app.core.config import get_settings
from app.dependencies import AuthContext, CurrentAuth, DbSession, require_roles
from app.models import Agent, AgentVersion, KnowledgeBase, Organization, Subscription
from app.api.audit import log_audit_event
from app.schemas_agents import (
    AgentCreate,
    AgentPatch,
    AgentRead,
    AgentTestRequest,
    AgentTestResponse,
    AgentVersionRead,
)

router = APIRouter(prefix="/agents", tags=["agents"])
ManagerAuth = Annotated[
    AuthContext,
    Depends(require_roles("organization_admin", "support_manager")),
]


def _get_agent(db: DbSession, agent_id: str, organization_id: str) -> Agent:
    agent = db.scalar(
        select(Agent).where(
            Agent.id == agent_id,
            Agent.organization_id == organization_id,
        )
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def _configuration(agent: Agent) -> dict:
    fields = (
        "name",
        "description",
        "language",
        "voice",
        "speaking_rate",
        "greeting",
        "system_prompt",
        "fallback_text",
        "business_hours",
        "escalation_rules",
        "permitted_tools",
        "max_call_duration",
        "knowledge_base_ids",
    )
    return {field: getattr(agent, field) for field in fields}


def _validate_agent_knowledge_bases(
    db: DbSession,
    organization_id: str,
    knowledge_base_ids: list[str] | None,
) -> None:
    if not knowledge_base_ids:
        return
    available = set(
        db.scalars(
            select(KnowledgeBase.id).where(
                KnowledgeBase.organization_id == organization_id,
                KnowledgeBase.id.in_(knowledge_base_ids),
            )
        )
    )
    if available != set(knowledge_base_ids):
        raise HTTPException(
            status_code=422,
            detail="Every selected knowledge base must belong to this workspace",
        )


@router.get("", response_model=list[AgentRead])
def list_agents(auth: CurrentAuth, db: DbSession) -> list[Agent]:
    return list(
        db.scalars(
            select(Agent)
            .where(Agent.organization_id == auth.organization_id)
            .order_by(Agent.updated_at.desc())
        )
    )


@router.post("", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, auth: ManagerAuth, db: DbSession) -> Agent:
    db.execute(
        select(Organization.id)
        .where(Organization.id == auth.organization_id)
        .with_for_update()
    ).scalar_one()
    subscription = db.scalar(
        select(Subscription).where(Subscription.organization_id == auth.organization_id)
    )
    if subscription is None:
        raise HTTPException(status_code=503, detail="Workspace plan configuration is unavailable")
    active_agents = db.scalar(
        select(func.count()).select_from(Agent).where(
            Agent.organization_id == auth.organization_id,
            Agent.status != "archived",
        )
    ) or 0
    if active_agents >= subscription.max_agents:
        raise HTTPException(status_code=429, detail="The workspace agent limit has been reached")
    _validate_agent_knowledge_bases(db, auth.organization_id, payload.knowledge_base_ids)
    agent = Agent(organization_id=auth.organization_id, **payload.model_dump())
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


@router.get("/{agent_id}", response_model=AgentRead)
def get_agent(agent_id: str, auth: CurrentAuth, db: DbSession) -> Agent:
    return _get_agent(db, agent_id, auth.organization_id)


@router.patch("/{agent_id}", response_model=AgentRead)
def update_agent(
    agent_id: str,
    payload: AgentPatch,
    auth: ManagerAuth,
    db: DbSession,
) -> Agent:
    agent = _get_agent(db, agent_id, auth.organization_id)
    if agent.status == "archived":
        raise HTTPException(status_code=409, detail="Archived agents cannot be edited")
    changes = payload.model_dump(exclude_unset=True)
    if "knowledge_base_ids" in changes:
        _validate_agent_knowledge_bases(db, auth.organization_id, changes["knowledge_base_ids"])
    for field, value in changes.items():
        if value is not None:
            setattr(agent, field, value)
    agent.status = "draft"
    db.commit()
    db.refresh(agent)
    return agent


@router.get("/{agent_id}/versions", response_model=list[AgentVersionRead])
def list_versions(agent_id: str, auth: CurrentAuth, db: DbSession) -> list[AgentVersion]:
    _get_agent(db, agent_id, auth.organization_id)
    return list(
        db.scalars(
            select(AgentVersion)
            .where(
                AgentVersion.agent_id == agent_id,
                AgentVersion.organization_id == auth.organization_id,
            )
            .order_by(AgentVersion.version.desc())
        )
    )


@router.post("/{agent_id}/publish", response_model=AgentVersionRead)
def publish_agent(agent_id: str, auth: ManagerAuth, db: DbSession) -> AgentVersion:
    agent = _get_agent(db, agent_id, auth.organization_id)
    if agent.status == "archived":
        raise HTTPException(status_code=409, detail="Archived agents cannot be published")
    version_number = (
        db.scalar(select(func.max(AgentVersion.version)).where(AgentVersion.agent_id == agent.id)) or 0
    ) + 1
    version = AgentVersion(
        organization_id=auth.organization_id,
        agent_id=agent.id,
        version=version_number,
        configuration=_configuration(agent),
        created_by=auth.user.id,
    )
    db.add(version)
    db.flush()
    agent.active_version_id = version.id
    agent.status = "published"
    db.commit()
    db.refresh(version)
    log_audit_event(
        db,
        organization_id=agent.organization_id,
        user_id=auth.user.id,
        action="agent.published",
        resource_type="agent",
        resource_id=agent.id,
        details={"agent_name": agent.name, "version": version.version},
    )
    return version


@router.post("/{agent_id}/versions/{version_id}/rollback", response_model=AgentRead)
def rollback_agent(
    agent_id: str,
    version_id: str,
    auth: ManagerAuth,
    db: DbSession,
) -> Agent:
    agent = _get_agent(db, agent_id, auth.organization_id)
    version = db.scalar(
        select(AgentVersion).where(
            AgentVersion.id == version_id,
            AgentVersion.agent_id == agent.id,
            AgentVersion.organization_id == auth.organization_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Agent version not found")
    agent.active_version_id = version.id
    for field, value in version.configuration.items():
        setattr(agent, field, value)
    agent.status = "published"
    db.commit()
    db.refresh(agent)
    return agent


@router.post("/{agent_id}/pause", response_model=AgentRead)
def pause_agent(agent_id: str, auth: ManagerAuth, db: DbSession) -> Agent:
    agent = _get_agent(db, agent_id, auth.organization_id)
    if agent.status == "archived":
        raise HTTPException(status_code=409, detail="Archived agents cannot be paused")
    agent.status = "paused"
    db.commit()
    db.refresh(agent)
    log_audit_event(
        db,
        organization_id=agent.organization_id,
        user_id=auth.user.id,
        action="agent.paused",
        resource_type="agent",
        resource_id=agent.id,
        details={"agent_name": agent.name},
    )
    return agent


@router.post("/{agent_id}/archive", response_model=AgentRead)
def archive_agent(agent_id: str, auth: ManagerAuth, db: DbSession) -> Agent:
    agent = _get_agent(db, agent_id, auth.organization_id)
    agent.status = "archived"
    db.commit()
    db.refresh(agent)
    log_audit_event(
        db,
        organization_id=agent.organization_id,
        user_id=auth.user.id,
        action="agent.archived",
        resource_type="agent",
        resource_id=agent.id,
        details={"agent_name": agent.name},
    )
    return agent


@router.post("/{agent_id}/test", response_model=AgentTestResponse)
def test_agent(
    agent_id: str,
    payload: AgentTestRequest,
    auth: CurrentAuth,
    db: DbSession,
) -> AgentTestResponse:
    agent = _get_agent(db, agent_id, auth.organization_id)
    settings = get_settings()
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="Configure OPENAI_API_KEY to test the agent")
    messages = [{"role": "system", "content": agent.system_prompt}]
    messages.extend(message.model_dump() for message in payload.messages)
    try:
        response = OpenAI(api_key=settings.openai_api_key).chat.completions.create(
            model=settings.openai_chat_model,
            messages=messages,
            temperature=0.2,
        )
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail="The AI provider could not complete the test") from exc
    reply = response.choices[0].message.content
    if not reply:
        raise HTTPException(status_code=502, detail="The AI provider returned an empty response")
    return AgentTestResponse(reply=reply, model=response.model)
