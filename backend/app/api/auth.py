from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import DbSession
from app.models import Customer, Order, Organization, OrganizationMember, User
from app.schemas import LoginRequest, OrganizationRead, RegisterRequest, TokenResponse, UserRead
from app.security import create_access_token, hash_password, slugify, verify_password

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
    return _token_response(user, organization, membership.role)
