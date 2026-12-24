from datetime import datetime, timedelta, timezone
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.dependencies import AuthContext, CurrentAuth, DbSession, require_roles
from app.models import (
    Appointment,
    Conversation,
    ConversationMessage,
    Customer,
    Ticket,
    TicketComment,
    ToolExecution,
)
from app.schemas_support import (
    AppointmentCreate,
    AppointmentRead,
    AppointmentStatusUpdate,
    ConversationDetail,
    ConversationMessageRead,
    ConversationRead,
    CustomerCreate,
    CustomerPatch,
    CustomerRead,
    TicketCommentCreate,
    TicketCommentRead,
    TicketCreate,
    TicketDetail,
    TicketPatch,
    TicketRead,
    ToolExecutionRead,
)
from app.services.ticketing import create_ticket, update_ticket
from app.api.audit import log_audit_event

router = APIRouter(tags=["support"])
SupportAuth = Annotated[
    AuthContext,
    Depends(require_roles("organization_admin", "support_manager", "support_executive")),
]


@router.get("/customers", response_model=list[CustomerRead])
def list_customers(
    auth: SupportAuth,
    db: DbSession,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Customer]:
    statement = select(Customer).where(Customer.organization_id == auth.organization_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            Customer.name.ilike(pattern)
            | Customer.email.ilike(pattern)
            | Customer.phone.ilike(pattern)
        )
    return list(
        db.scalars(
            statement.order_by(Customer.created_at.desc())
            .offset(max(offset, 0))
            .limit(min(max(limit, 1), 100))
        )
    )


@router.get("/customers/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: str, auth: SupportAuth, db: DbSession) -> Customer:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == auth.organization_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.post(
    "/customers",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
)
def create_customer(payload: CustomerCreate, auth: SupportAuth, db: DbSession) -> Customer:
    email = str(payload.email).lower()
    existing = db.scalar(
        select(Customer.id).where(
            Customer.organization_id == auth.organization_id,
            Customer.email == email,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="A customer with this email already exists")
    customer = Customer(
        organization_id=auth.organization_id,
        name=payload.name.strip(),
        email=email,
        phone=payload.phone.strip(),
        tags=[tag.strip() for tag in payload.tags if tag.strip()],
        external_id=payload.external_id,
    )
    db.add(customer)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A customer with this email already exists") from exc
    db.refresh(customer)
    return customer


@router.patch("/customers/{customer_id}", response_model=CustomerRead)
def patch_customer(
    customer_id: str,
    payload: CustomerPatch,
    auth: SupportAuth,
    db: DbSession,
) -> Customer:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == auth.organization_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one customer field to update")
    if "email" in changes and changes["email"] is not None:
        normalized_email = str(changes["email"]).lower()
        duplicate = db.scalar(
            select(Customer.id).where(
                Customer.organization_id == auth.organization_id,
                Customer.email == normalized_email,
                Customer.id != customer.id,
            )
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="A customer with this email already exists")
        changes["email"] = normalized_email
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip()
    if "phone" in changes and changes["phone"] is not None:
        changes["phone"] = changes["phone"].strip()
    if "tags" in changes and changes["tags"] is not None:
        changes["tags"] = [tag.strip() for tag in changes["tags"] if tag.strip()]
    for field, value in changes.items():
        setattr(customer, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Customer update conflicts with an existing record") from exc
    db.refresh(customer)
    return customer


@router.get("/appointments", response_model=list[AppointmentRead])
def list_appointments(
    auth: SupportAuth,
    db: DbSession,
    customer_id: str | None = None,
    status_filter: Literal["booked", "cancelled", "completed"] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Appointment]:
    statement = select(Appointment).where(
        Appointment.organization_id == auth.organization_id
    )
    if customer_id:
        statement = statement.where(Appointment.customer_id == customer_id)
    if status_filter:
        statement = statement.where(Appointment.status == status_filter)
    return list(
        db.scalars(
            statement.order_by(Appointment.starts_at.desc())
            .offset(max(offset, 0))
            .limit(min(max(limit, 1), 100))
        )
    )


@router.post(
    "/appointments",
    response_model=AppointmentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment(
    payload: AppointmentCreate,
    auth: SupportAuth,
    db: DbSession,
) -> Appointment:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == payload.customer_id,
            Customer.organization_id == auth.organization_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    starts_at = payload.starts_at.astimezone(timezone.utc)
    ends_at = starts_at + timedelta(minutes=payload.duration_minutes)
    possibly_overlapping = list(
        db.scalars(
            select(Appointment).where(
                Appointment.organization_id == auth.organization_id,
                Appointment.status == "booked",
                Appointment.starts_at < ends_at,
                Appointment.starts_at >= starts_at - timedelta(minutes=240),
            )
        )
    )
    for appointment in possibly_overlapping:
        existing_start = appointment.starts_at
        if existing_start.tzinfo is None:
            existing_start = existing_start.replace(tzinfo=timezone.utc)
        existing_end = existing_start + timedelta(minutes=appointment.duration_minutes)
        if existing_start < ends_at and existing_end > starts_at:
            raise HTTPException(status_code=409, detail="Appointment time overlaps an existing booking")
    appointment = Appointment(
        organization_id=auth.organization_id,
        customer_id=customer.id,
        idempotency_key=secrets.token_urlsafe(24),
        starts_at=starts_at,
        duration_minutes=payload.duration_minutes,
        notes=payload.notes.strip(),
    )
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return appointment


@router.patch("/appointments/{appointment_id}", response_model=AppointmentRead)
def update_appointment(
    appointment_id: str,
    payload: AppointmentStatusUpdate,
    auth: SupportAuth,
    db: DbSession,
) -> Appointment:
    appointment = db.scalar(
        select(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.organization_id == auth.organization_id,
        )
    )
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.status != "booked" and appointment.status != payload.status:
        raise HTTPException(status_code=409, detail="A completed or cancelled appointment cannot be reopened")
    appointment.status = payload.status
    db.commit()
    db.refresh(appointment)
    return appointment


@router.get("/tickets", response_model=list[TicketRead])
def list_tickets(
    auth: SupportAuth,
    db: DbSession,
    status_filter: Literal["open", "assigned", "in_progress", "resolved", "closed"] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Ticket]:
    statement = select(Ticket).where(Ticket.organization_id == auth.organization_id)
    if status_filter:
        statement = statement.where(Ticket.status == status_filter)
    return list(
        db.scalars(
            statement.order_by(Ticket.updated_at.desc())
            .offset(max(offset, 0))
            .limit(min(max(limit, 1), 100))
        )
    )


@router.post("/tickets", response_model=TicketRead, status_code=status.HTTP_201_CREATED)
def create_manual_ticket(payload: TicketCreate, auth: SupportAuth, db: DbSession) -> Ticket:
    ticket = create_ticket(db, auth.organization_id, payload, source="manual")
    db.commit()
    db.refresh(ticket)
    log_audit_event(
        db,
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        action="ticket.created",
        resource_type="ticket",
        resource_id=ticket.id,
        details={"ticket_number": ticket.ticket_number, "subject": ticket.subject},
    )
    return ticket


@router.get("/tickets/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: str, auth: SupportAuth, db: DbSession) -> TicketDetail:
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.organization_id == auth.organization_id,
        )
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    comments = list(
        db.scalars(
            select(TicketComment)
            .where(
                TicketComment.ticket_id == ticket.id,
                TicketComment.organization_id == auth.organization_id,
            )
            .order_by(TicketComment.created_at.asc())
        )
    )
    return TicketDetail(
        **TicketRead.model_validate(ticket).model_dump(),
        comments=[TicketCommentRead.model_validate(comment) for comment in comments],
    )


@router.patch("/tickets/{ticket_id}", response_model=TicketRead)
def patch_ticket(
    ticket_id: str,
    payload: TicketPatch,
    auth: SupportAuth,
    db: DbSession,
) -> Ticket:
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.organization_id == auth.organization_id,
        )
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    update_ticket(db, ticket, auth.organization_id, payload)
    db.commit()
    db.refresh(ticket)
    log_audit_event(
        db,
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        action="ticket.updated",
        resource_type="ticket",
        resource_id=ticket.id,
        details={
            "ticket_number": ticket.ticket_number,
            "changes": payload.model_dump(exclude_unset=True),
        },
    )
    return ticket


@router.post(
    "/tickets/{ticket_id}/comments",
    response_model=TicketCommentRead,
    status_code=status.HTTP_201_CREATED,
)
def add_ticket_comment(
    ticket_id: str,
    payload: TicketCommentCreate,
    auth: SupportAuth,
    db: DbSession,
) -> TicketComment:
    ticket = db.scalar(
        select(Ticket.id).where(
            Ticket.id == ticket_id,
            Ticket.organization_id == auth.organization_id,
        )
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    comment = TicketComment(
        organization_id=auth.organization_id,
        ticket_id=ticket_id,
        author_id=auth.user.id,
        body=payload.body,
        is_internal=payload.is_internal,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    log_audit_event(
        db,
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        action="ticket.commented",
        resource_type="ticket",
        resource_id=ticket_id,
        details={"comment_id": comment.id, "is_internal": payload.is_internal},
    )
    return comment


@router.get("/conversations", response_model=list[ConversationRead])
def list_conversations(
    auth: SupportAuth,
    db: DbSession,
    status_filter: Literal[
        "initiated",
        "connecting",
        "in_progress",
        "completed",
        "failed",
        "abandoned",
        "escalated",
    ] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Conversation]:
    statement = select(Conversation).where(
        Conversation.organization_id == auth.organization_id
    )
    if status_filter:
        statement = statement.where(Conversation.status == status_filter)
    return list(
        db.scalars(
            statement.order_by(Conversation.started_at.desc())
            .offset(max(offset, 0))
            .limit(min(max(limit, 1), 100))
        )
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    auth: SupportAuth,
    db: DbSession,
) -> ConversationDetail:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == auth.organization_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = list(
        db.scalars(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.organization_id == auth.organization_id,
            )
            .order_by(ConversationMessage.created_at.asc())
        )
    )
    tool_executions = list(
        db.scalars(
            select(ToolExecution)
            .where(
                ToolExecution.conversation_id == conversation.id,
                ToolExecution.organization_id == auth.organization_id,
            )
            .order_by(ToolExecution.created_at.asc())
        )
    )
    return ConversationDetail(
        **ConversationRead.model_validate(conversation).model_dump(),
        messages=[ConversationMessageRead.model_validate(item) for item in messages],
        tool_executions=[ToolExecutionRead.model_validate(item) for item in tool_executions],
    )
