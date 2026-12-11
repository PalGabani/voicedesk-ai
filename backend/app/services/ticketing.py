from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, OrganizationMember, Ticket, User
from app.schemas_support import TicketCreate, TicketPatch

ALLOWED_STATUS_TRANSITIONS = {
    "open": {"assigned", "in_progress", "resolved"},
    "assigned": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}


def create_ticket(
    db: Session,
    organization_id: str,
    payload: TicketCreate,
    source: str,
    customer_id: str | None = None,
    conversation_id: str | None = None,
) -> Ticket:
    chosen_customer_id = customer_id or payload.customer_id
    chosen_conversation_id = conversation_id or payload.conversation_id
    if chosen_customer_id:
        from app.models import Customer

        customer = db.scalar(
            select(Customer.id).where(
                Customer.id == chosen_customer_id,
                Customer.organization_id == organization_id,
            )
        )
        if customer is None:
            raise HTTPException(status_code=404, detail="Customer not found")
    if chosen_conversation_id:
        conversation = db.scalar(
            select(Conversation.id).where(
                Conversation.id == chosen_conversation_id,
                Conversation.organization_id == organization_id,
            )
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

    ticket = Ticket(
        organization_id=organization_id,
        customer_id=chosen_customer_id,
        conversation_id=chosen_conversation_id,
        subject=payload.subject,
        category=payload.category,
        priority=payload.priority,
        source=source,
        description=payload.description,
        ticket_number="",
    )
    db.add(ticket)
    db.flush()
    ticket.ticket_number = f"TKT-{ticket.id[:8].upper()}"
    db.flush()
    return ticket


def update_ticket(
    db: Session,
    ticket: Ticket,
    organization_id: str,
    payload: TicketPatch,
) -> Ticket:
    changes = payload.model_dump(exclude_unset=True)
    next_status = changes.get("status")
    if next_status is not None and next_status != ticket.status:
        if next_status not in ALLOWED_STATUS_TRANSITIONS[ticket.status]:
            raise HTTPException(
                status_code=409,
                detail=f"Ticket cannot move from {ticket.status} to {next_status}",
            )
    assignee_id = changes.get("assignee_id")
    if assignee_id is not None:
        member = db.scalar(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == assignee_id,
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="Assignee is not in this organization")
    for field, value in changes.items():
        setattr(ticket, field, value)
    if assignee_id and ticket.status == "open" and next_status is None:
        ticket.status = "assigned"
    return ticket
