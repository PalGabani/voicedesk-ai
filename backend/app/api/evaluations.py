from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from openai import OpenAI, OpenAIError
from sqlalchemy import select

from app.ai.tools import TOOL_PARAMETERS, build_chat_tools
from app.core.config import get_settings
from app.dependencies import AuthContext, DbSession, require_roles
from app.models import Agent, AgentVersion, EvaluationCase, EvaluationRun
from app.schemas_evaluations import (
    EvaluationCaseCreate,
    EvaluationCaseRead,
    EvaluationRunRead,
    EvaluationRunRequest,
)

router = APIRouter(prefix="/evaluations", tags=["evaluations"])
EvaluationAuth = Annotated[
    AuthContext,
    Depends(require_roles("organization_admin", "support_manager")),
]


@router.get("/cases", response_model=list[EvaluationCaseRead])
def list_evaluation_cases(auth: EvaluationAuth, db: DbSession) -> list[EvaluationCase]:
    return list(
        db.scalars(
            select(EvaluationCase)
            .where(EvaluationCase.organization_id == auth.organization_id)
            .order_by(EvaluationCase.created_at.desc())
        )
    )


@router.post("/cases", response_model=EvaluationCaseRead, status_code=status.HTTP_201_CREATED)
def create_evaluation_case(
    payload: EvaluationCaseCreate,
    auth: EvaluationAuth,
    db: DbSession,
) -> EvaluationCase:
    agent = db.scalar(
        select(Agent).where(
            Agent.id == payload.agent_id,
            Agent.organization_id == auth.organization_id,
        )
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    all_tools = payload.expected_tool_names + payload.forbidden_tool_names
    unknown_tools = sorted(set(all_tools) - TOOL_PARAMETERS.keys())
    if unknown_tools:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported evaluation tools: {', '.join(unknown_tools)}",
        )
    if set(payload.expected_tool_names) - set(agent.permitted_tools):
        raise HTTPException(status_code=422, detail="Expected tools must be enabled for this agent")
    if set(payload.expected_tool_names) & set(payload.forbidden_tool_names):
        raise HTTPException(status_code=422, detail="A tool cannot be both expected and forbidden")
    case = EvaluationCase(
        organization_id=auth.organization_id,
        agent_id=agent.id,
        name=payload.name.strip(),
        prompt=payload.prompt.strip(),
        expected_answer_contains=[item.strip() for item in payload.expected_answer_contains if item.strip()],
        expected_tool_names=payload.expected_tool_names,
        forbidden_tool_names=payload.forbidden_tool_names,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.get("/runs", response_model=list[EvaluationRunRead])
def list_evaluation_runs(
    auth: EvaluationAuth,
    db: DbSession,
    case_id: str | None = Query(default=None),
) -> list[EvaluationRun]:
    statement = select(EvaluationRun).where(
        EvaluationRun.organization_id == auth.organization_id
    )
    if case_id:
        statement = statement.where(EvaluationRun.case_id == case_id)
    return list(db.scalars(statement.order_by(EvaluationRun.created_at.desc()).limit(100)))


@router.post("/run", response_model=EvaluationRunRead, status_code=status.HTTP_201_CREATED)
def run_evaluation(
    payload: EvaluationRunRequest,
    auth: EvaluationAuth,
    db: DbSession,
) -> EvaluationRun:
    case = db.scalar(
        select(EvaluationCase).where(
            EvaluationCase.id == payload.case_id,
            EvaluationCase.organization_id == auth.organization_id,
        )
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Evaluation case not found")
    agent = db.scalar(
        select(Agent).where(
            Agent.id == case.agent_id,
            Agent.organization_id == auth.organization_id,
        )
    )
    if agent is None or agent.status != "published" or not agent.active_version_id:
        raise HTTPException(status_code=409, detail="Publish this agent before running evaluations")
    version = db.scalar(
        select(AgentVersion).where(
            AgentVersion.id == agent.active_version_id,
            AgentVersion.agent_id == agent.id,
            AgentVersion.organization_id == auth.organization_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=409, detail="Published agent version is unavailable")
    settings = get_settings()
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="Configure OPENAI_API_KEY to run evaluations")

    tools = build_chat_tools(version.configuration.get("permitted_tools", []))
    client = OpenAI(api_key=settings.openai_api_key, max_retries=0)
    started = perf_counter()
    try:
        response = client.chat.completions.create(
            model=settings.openai_chat_model,
            messages=[
                {"role": "system", "content": version.configuration["system_prompt"]},
                {"role": "user", "content": case.prompt},
            ],
            tools=tools or None,
            tool_choice="auto" if tools else None,
            parallel_tool_calls=False,
            max_completion_tokens=500,
            temperature=0,
        )
    except OpenAIError as exc:
        raise HTTPException(status_code=502, detail="The AI backend could not run this evaluation") from exc

    if not response.choices:
        raise HTTPException(status_code=502, detail="The AI backend returned no evaluation result")
    message = response.choices[0].message
    actual_answer = message.content or ""
    actual_tools = [call.function.name for call in message.tool_calls or []]
    failures: list[str] = []
    if not actual_answer.strip() and not actual_tools:
        failures.append("No answer or tool call was generated")
    missing_tools = sorted(set(case.expected_tool_names) - set(actual_tools))
    forbidden_tools = sorted(set(case.forbidden_tool_names) & set(actual_tools))
    if missing_tools:
        failures.append(f"Expected tool not called: {', '.join(missing_tools)}")
    if forbidden_tools:
        failures.append(f"Forbidden tool called: {', '.join(forbidden_tools)}")
    for phrase in case.expected_answer_contains:
        if phrase.casefold() not in actual_answer.casefold():
            failures.append(f"Expected answer text not found: {phrase}")

    run = EvaluationRun(
        organization_id=auth.organization_id,
        case_id=case.id,
        agent_version_id=version.id,
        passed=not failures,
        actual_answer=actual_answer,
        actual_tool_names=actual_tools,
        failures=failures,
        duration_ms=int((perf_counter() - started) * 1000),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
