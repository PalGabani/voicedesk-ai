from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.core.config import get_settings
from app.dependencies import AuthContext, CurrentAuth, DbSession, require_roles
from app.models import Organization, OrganizationInvitation, OrganizationMember, User
from app.security import slugify
from app.api.audit import log_audit_event
from app.schemas import (
    InvitationCreate,
    InvitationCreated,
    InvitationRead,
    MemberRoleUpdate,
    OrganizationMemberRead,
    OrganizationRead,
    OrganizationUpdate,
    WorkspaceRead,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])
AdminAuth = Annotated[AuthContext, Depends(require_roles("organization_admin"))]


@router.get("/mine", response_model=list[WorkspaceRead])
def list_my_workspaces(auth: CurrentAuth, db: DbSession) -> list[WorkspaceRead]:
    memberships = db.execute(
        select(OrganizationMember, Organization)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(OrganizationMember.user_id == auth.user.id)
        .order_by(Organization.name)
    ).all()
    return [
        WorkspaceRead(
            id=organization.id,
            name=organization.name,
            slug=organization.slug,
            role=membership.role,
            is_current=organization.id == auth.organization_id,
        )
        for membership, organization in memberships
    ]


@router.get("", response_model=OrganizationRead)
def get_current_organization(auth: CurrentAuth, db: DbSession) -> OrganizationRead:
    organization = db.scalar(
        select(Organization).where(Organization.id == auth.organization_id)
    )
    if organization is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return OrganizationRead(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        role=auth.role,
    )


@router.patch("", response_model=OrganizationRead)
def update_organization(
    payload: OrganizationUpdate,
    auth: AdminAuth,
    db: DbSession,
) -> OrganizationRead:
    organization = db.scalar(
        select(Organization).where(Organization.id == auth.organization_id)
    )
    if organization is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    if organization.name != payload.name.strip():
        base = slugify(payload.name.strip())
        candidate = base
        suffix = 2
        while (
            db.scalar(select(Organization.id).where(Organization.slug == candidate))
            is not None
        ):
            candidate = f"{base}-{suffix}"
            suffix += 1
        organization.slug = candidate
    organization.name = payload.name.strip()
    db.commit()
    db.refresh(organization)
    log_audit_event(
        db,
        organization_id=organization.id,
        user_id=auth.user.id,
        action="organization.updated",
        resource_type="organization",
        resource_id=organization.id,
        details={"name": organization.name, "slug": organization.slug},
    )
    return OrganizationRead(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        role=auth.role,
    )


@router.get("/members", response_model=list[OrganizationMemberRead])
def list_members(auth: AdminAuth, db: DbSession) -> list[OrganizationMemberRead]:
    rows = db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == auth.organization_id)
        .order_by(User.full_name)
    ).all()
    return [
        OrganizationMemberRead(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,
        )
        for member, user in rows
    ]


@router.get("/invitations", response_model=list[InvitationRead])
def list_invitations(auth: AdminAuth, db: DbSession) -> list[OrganizationInvitation]:
    return list(
        db.scalars(
            select(OrganizationInvitation)
            .where(OrganizationInvitation.organization_id == auth.organization_id)
            .order_by(OrganizationInvitation.created_at.desc())
        )
    )


@router.post(
    "/invitations",
    response_model=InvitationCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    payload: InvitationCreate,
    auth: AdminAuth,
    db: DbSession,
) -> InvitationCreated:
    email = str(payload.email).lower()
    existing_member = db.scalar(
        select(OrganizationMember.id)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.organization_id == auth.organization_id,
            User.email == email,
        )
    )
    if existing_member:
        raise HTTPException(status_code=409, detail="This user is already a workspace member")
    now = datetime.now(timezone.utc)
    existing_invitation = db.scalar(
        select(OrganizationInvitation.id).where(
            OrganizationInvitation.organization_id == auth.organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.expires_at > now,
        )
    )
    if existing_invitation:
        raise HTTPException(status_code=409, detail="An active invitation already exists for this email")

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(
        organization_id=auth.organization_id,
        email=email,
        role=payload.role,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        invited_by=auth.user.id,
        expires_at=now + timedelta(days=7),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return InvitationCreated(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        invitation_url=f"{get_settings().frontend_origin}/accept-invitation?token={quote(token)}",
    )


@router.patch("/members/{user_id}/role", response_model=OrganizationMemberRead)
def update_member_role(
    user_id: str,
    payload: MemberRoleUpdate,
    auth: AdminAuth,
    db: DbSession,
) -> OrganizationMemberRead:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == auth.organization_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if member.role == "organization_admin" and payload.role != "organization_admin":
        admin_count = db.scalar(
            select(func.count()).select_from(OrganizationMember).where(
                OrganizationMember.organization_id == auth.organization_id,
                OrganizationMember.role == "organization_admin",
            )
        ) or 0
        if admin_count <= 1:
            raise HTTPException(status_code=409, detail="A workspace must keep at least one administrator")
    member.role = payload.role
    db.commit()
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    return OrganizationMemberRead(
        id=member.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=member.role,
    )


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(user_id: str, auth: AdminAuth, db: DbSession) -> None:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == auth.organization_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if member.role == "organization_admin":
        admin_count = db.scalar(
            select(func.count()).select_from(OrganizationMember).where(
                OrganizationMember.organization_id == auth.organization_id,
                OrganizationMember.role == "organization_admin",
            )
        ) or 0
        if admin_count <= 1:
            raise HTTPException(status_code=409, detail="A workspace must keep at least one administrator")
    db.delete(member)
    db.commit()
