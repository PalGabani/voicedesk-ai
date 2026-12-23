from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import APIRouter, HTTPException, status
import httpx
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.dependencies import CurrentAuth, DbSession
from app.models import (
    Customer,
    Order,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    User,
)
from app.schemas import (
    GoogleLoginRequest,
    InvitationAcceptRequest,
    LoginRequest,
    OrganizationRead,
    OrganizationSwitchRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)
from app.security import create_access_token, hash_password, slugify, verify_password
from app.services.subscriptions import create_default_subscription
from app.api.audit import log_audit_event

router = APIRouter(prefix="/auth", tags=["authentication"])


def _token_response(user: User, organization: Organization, role: str) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, organization.id),
        user=UserRead.model_validate(user),
        organization=OrganizationRead(
            id=organization.id,
            name=organization.name,
            slug=organization.slug,
            role=role,
        ),
    )


def _unique_slug(db: Session, name: str) -> str:
    base = slugify(name)
    candidate = base
    suffix = 2
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)) is not None:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    email = payload.email.lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    organization = Organization(
        name=payload.organization_name.strip(),
        slug=_unique_slug(db, payload.organization_name),
    )
    try:
        db.add_all([user, organization])
        db.flush()
        db.add(create_default_subscription(organization.id))
        db.add(
            OrganizationMember(
                user_id=user.id,
                organization_id=organization.id,
                role="organization_admin",
            )
        )
        demo_customer = Customer(
            organization_id=organization.id,
            name="Jordan Davis",
            email="demo@example.com",
            phone="+1-555-0104",
            tags=["demo"],
        )
        db.add(demo_customer)
        db.flush()
        db.add(
            Order(
                organization_id=organization.id,
                customer_id=demo_customer.id,
                order_number="DEMO-1042",
                status="in_transit",
                estimated_delivery=datetime.now(timezone.utc) + timedelta(days=2),
                items=[{"name": "Everyday headphones", "quantity": 1}],
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Account could not be created") from exc
    log_audit_event(
        db,
        organization_id=organization.id,
        user_id=user.id,
        action="organization.registered",
        resource_type="organization",
        resource_id=organization.id,
        details={"name": organization.name, "slug": organization.slug},
    )
    db.refresh(user)
    db.refresh(organization)
    return _token_response(user, organization, "organization_admin")


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    membership = db.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.id)
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="User is not a member of an organization")
    organization = db.get(Organization, membership.organization_id)
    if organization is None:
        raise HTTPException(status_code=403, detail="Organization is unavailable")
    log_audit_event(
        db,
        organization_id=organization.id,
        user_id=user.id,
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        details={"organization": organization.name},
    )
    return _token_response(user, organization, membership.role)


@router.post("/switch-organization", response_model=TokenResponse)
def switch_organization(
    payload: OrganizationSwitchRequest,
    auth: CurrentAuth,
    db: DbSession,
) -> TokenResponse:
    membership = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == payload.organization_id,
            OrganizationMember.user_id == auth.user.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    organization = db.get(Organization, membership.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return _token_response(auth.user, organization, membership.role)


@router.post("/accept-invitation", response_model=TokenResponse)
def accept_invitation(payload: InvitationAcceptRequest, db: DbSession) -> TokenResponse:
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    invitation = db.scalar(
        select(OrganizationInvitation).where(OrganizationInvitation.token_hash == token_hash)
    )
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation is invalid or unavailable")
    if invitation.accepted_at is not None:
        raise HTTPException(status_code=409, detail="Invitation has already been accepted")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Invitation has expired")

    user = db.scalar(select(User).where(User.email == invitation.email))
    if user is not None:
        if not user.is_active or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Incorrect email or password")
        if db.scalar(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == invitation.organization_id,
                OrganizationMember.user_id == user.id,
            )
        ):
            raise HTTPException(status_code=409, detail="User is already a workspace member")
    else:
        if not payload.full_name:
            raise HTTPException(status_code=422, detail="Full name is required for a new account")
        user = User(
            email=invitation.email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
        )
        db.add(user)
        db.flush()

    organization = db.get(Organization, invitation.organization_id)
    if organization is None:
        raise HTTPException(status_code=409, detail="Invitation workspace is unavailable")
    db.add(
        OrganizationMember(
            organization_id=organization.id,
            user_id=user.id,
            role=invitation.role,
        )
    )
    invitation.accepted_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Invitation could not be accepted") from exc
    db.refresh(user)
    return _token_response(user, organization, invitation.role)


@router.post("/google", response_model=TokenResponse)
def login_with_google(payload: GoogleLoginRequest, db: DbSession) -> TokenResponse:
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")
    try:
        response = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": payload.credential},
            timeout=10,
        )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Google identity could not be verified") from exc
    if response.status_code != 200:
        raise HTTPException(status_code=401, detail="Google credential is invalid or expired")
    try:
        identity = response.json()
        email = TypeAdapter(EmailStr).validate_python(identity.get("email"))
    except (ValueError, ValidationError, AttributeError) as exc:
        raise HTTPException(status_code=401, detail="Google identity response is invalid") from exc
    if (
        not isinstance(identity, dict)
        or identity.get("aud") != settings.google_client_id
        or identity.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}
        or identity.get("email_verified") != "true"
    ):
        raise HTTPException(status_code=401, detail="Google account could not be verified")

    user = db.scalar(select(User).where(User.email == str(email).lower()))
    if user is not None and not user.is_active:
        raise HTTPException(status_code=401, detail="This account is disabled")
    if user is None:
        full_name = str(identity.get("name") or str(email).split("@")[0]).strip()[:160]
        user = User(
            email=str(email).lower(),
            full_name=full_name,
            password_hash=hash_password(secrets.token_urlsafe(40)),
        )
        organization = Organization(
            name=f"{full_name}'s workspace",
            slug=_unique_slug(db, f"{full_name} workspace"),
        )
        db.add_all([user, organization])
        db.flush()
        db.add(create_default_subscription(organization.id))
        membership = OrganizationMember(
            user_id=user.id,
            organization_id=organization.id,
            role="organization_admin",
        )
        db.add(membership)
        db.commit()
        db.refresh(user)
        db.refresh(organization)
        return _token_response(user, organization, membership.role)

    membership = db.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.id)
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="User is not a member of a workspace")
    organization = db.get(Organization, membership.organization_id)
    if organization is None:
        raise HTTPException(status_code=403, detail="Workspace is unavailable")
    return _token_response(user, organization, membership.role)
