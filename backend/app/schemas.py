from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    organization_name: str = Field(min_length=2, max_length=160)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str


class OrganizationRead(BaseModel):
    id: str
    name: str
    slug: str
    role: str


class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class OrganizationSwitchRequest(BaseModel):
    organization_id: str = Field(min_length=1, max_length=36)


class WorkspaceRead(BaseModel):
    id: str
    name: str
    slug: str
    role: str
    is_current: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
    organization: OrganizationRead


class GoogleLoginRequest(BaseModel):
    credential: str = Field(min_length=30, max_length=12000)


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=20, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    full_name: str | None = Field(default=None, min_length=1, max_length=160)


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["support_manager", "support_executive"]


class InvitationRead(BaseModel):
    id: str
    email: EmailStr
    role: str
    expires_at: datetime
    accepted_at: datetime | None


class InvitationCreated(InvitationRead):
    invitation_url: str


class OrganizationMemberRead(BaseModel):
    id: str
    user_id: str
    email: EmailStr
    full_name: str
    role: str


class MemberRoleUpdate(BaseModel):
    role: Literal["organization_admin", "support_manager", "support_executive"]


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    user_id: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    details: dict
    ip_address: str | None
    created_at: datetime
