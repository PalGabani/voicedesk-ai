from datetime import datetime, time, timedelta, timezone
import secrets
import time as time_module
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AgentVersion, Appointment, Conversation, Customer, Order, ToolExecution
from app.schemas_support import TicketCreate
from app.schemas_tools import (
    BookAppointmentArguments,
    CheckAvailabilityArguments,
    CreateTicketArguments,
    GetOrderStatusArguments,
    SearchKnowledgeArguments,
    SendEmailArguments,
    TransferToHumanArguments,
    VerifyCustomerArguments,
)
from app.services.conversations import finish_conversation
from app.services.retrieval import search_tenant_knowledge
from app.services.ticketing import create_ticket

ARGUMENT_MODELS = {
    "search_knowledge_base": SearchKnowledgeArguments,
    "get_customer": VerifyCustomerArguments,
    "get_order_status": GetOrderStatusArguments,
    "create_support_ticket": CreateTicketArguments,
    "check_availability": CheckAvailabilityArguments,
    "book_appointment": BookAppointmentArguments,
    "send_email": SendEmailArguments,
    "transfer_to_human": TransferToHumanArguments,
    "end_call": CheckAvailabilityArguments,
}


def _record_execution(
    db: Session,
    conversation: Conversation,
    tool_name: str,
    idempotency_key: str,
    arguments: dict[str, Any],
    result: dict[str, Any],
    status: str,
    latency_ms: int,
) -> ToolExecution:
    execution = ToolExecution(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        tool_name=tool_name,
        idempotency_key=idempotency_key,
        status=status,
        arguments=arguments,
        result=result,
        latency_ms=latency_ms,
    )
    db.add(execution)
    return execution


def _available_slots(db: Session, conversation: Conversation) -> list[str]:
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=14)
    existing = list(
        db.scalars(
            select(Appointment).where(
                Appointment.organization_id == conversation.organization_id,
                Appointment.status == "booked",
                Appointment.starts_at >= now,
                Appointment.starts_at < end,
            )
        )
    )
    taken = {appointment.starts_at for appointment in existing}
    slots: list[str] = []
    for day_offset in range(1, 15):
        day = (now + timedelta(days=day_offset)).date()
        if day.weekday() >= 5:
            continue
        for hour in range(9, 17):
            slot = datetime.combine(day, time(hour=hour), tzinfo=timezone.utc)
            if slot not in taken:
                slots.append(slot.isoformat())
            if len(slots) == 5:
                return slots
    return slots


def _execute_confirmed_action(
    db: Session,
    conversation: Conversation,
    tool_execution: ToolExecution,
) -> dict[str, Any]:
    arguments = tool_execution.arguments
    if tool_execution.tool_name == "create_support_ticket":
        payload = CreateTicketArguments.model_validate(arguments)
        ticket = create_ticket(
            db,
            conversation.organization_id,
            TicketCreate(**payload.model_dump()),
            source="ai_tool",
            customer_id=conversation.customer_id,
            conversation_id=conversation.id,
        )
        return {
            "success": True,
            "ticket_id": ticket.ticket_number,
            "status": ticket.status,
        }
    if tool_execution.tool_name == "book_appointment":
        payload = BookAppointmentArguments.model_validate(arguments)
        starts_at = payload.starts_at.astimezone(timezone.utc)
        if starts_at not in {
            datetime.fromisoformat(slot) for slot in _available_slots(db, conversation)
        }:
            raise ValueError("That time is no longer available. Check availability again.")
        if conversation.customer_id is None or not conversation.identity_verified:
            raise ValueError("Verify the customer before booking an appointment")
        appointment = Appointment(
            organization_id=conversation.organization_id,
            customer_id=conversation.customer_id,
            conversation_id=conversation.id,
            idempotency_key=tool_execution.idempotency_key,
            starts_at=starts_at,
            duration_minutes=30,
            notes=payload.notes,
        )
        db.add(appointment)
        db.flush()
        return {
            "success": True,
            "appointment_id": appointment.id,
            "starts_at": appointment.starts_at.isoformat(),
            "status": appointment.status,
        }
    raise ValueError("This action cannot be confirmed")


def execute_tool(
    db: Session,
    conversation: Conversation,
    tool_name: str,
    arguments: dict[str, Any],
    idempotency_key: str,
    live_delegation_id: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    started = time_module.perf_counter()
    existing = db.scalar(
        select(ToolExecution).where(
            ToolExecution.conversation_id == conversation.id,
            ToolExecution.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.tool_name != tool_name:
            return {"success": False, "error": "Idempotency key was already used for another tool"}, None
        if existing.result is not None:
            pending = None
            if existing.status == "requires_confirmation" and conversation.pending_action:
                pending = {
                    "action_token": conversation.pending_action["action_token"],
                    "tool_name": existing.tool_name,
                    "summary": existing.result.get("summary", "Confirm this action"),
                    "delegation_id": conversation.pending_action["delegation_id"],
                }
            return existing.result, pending
        return {"success": False, "error": "This tool call is already being processed"}, None

    version = db.get(AgentVersion, conversation.agent_version_id) if conversation.agent_version_id else None
    allowed_tools = version.configuration.get("permitted_tools", []) if version else []
    if tool_name not in allowed_tools or tool_name not in ARGUMENT_MODELS:
        return {"success": False, "error": "This agent is not authorized to use that tool"}, None

    try:
        payload = ARGUMENT_MODELS[tool_name].model_validate(arguments)
        result: dict[str, Any]
        status = "succeeded"
        pending_action = None
        if tool_name == "search_knowledge_base":
            configured_bases = version.configuration.get("knowledge_base_ids", []) if version else []
            if (
                configured_bases
                and payload.knowledge_base_id is not None
                and payload.knowledge_base_id not in configured_bases
            ):
                result = {
                    "success": False,
                    "error": "This agent is not authorized to search that knowledge base",
                }
                latency_ms = int((time_module.perf_counter() - started) * 1000)
                _record_execution(
                    db,
                    conversation,
                    tool_name,
                    idempotency_key,
                    arguments,
                    result,
                    "failed",
                    latency_ms,
                )
                db.commit()
                return result, None
            found = search_tenant_knowledge(
                db,
                conversation.organization_id,
                payload.query,
                payload.knowledge_base_id or (configured_bases or None),
                5,
            )
            result = {
                "success": True,
                "matches": [
                    {
                        "content": item.content,
                        "source": item.document_name,
                        "url": item.source_url,
                        "score": item.score,
                    }
                    for item in found
                ],
                "grounding_available": bool(found),
            }
            if not found:
                result["message"] = "No authorized knowledge source provided sufficient evidence"
        elif tool_name == "get_customer":
            customer = db.scalar(
                select(Customer).where(
                    Customer.organization_id == conversation.organization_id,
                    Customer.email == str(payload.email).lower(),
                )
            )
            last_four = "".join(character for character in customer.phone if character.isdigit())[-4:] if customer else ""
            if customer is None or not secrets.compare_digest(last_four, payload.phone_last4):
                result = {"success": False, "error": "Customer could not be verified"}
            else:
                conversation.customer_id = customer.id
                conversation.identity_verified = True
                result = {
                    "success": True,
                    "verified": True,
                    "customer": {
                        "id": customer.id,
                        "name": customer.name,
                        "email": customer.email,
                        "phone": f"••••{last_four}",
                    },
                }
        elif tool_name == "get_order_status":
            if not conversation.identity_verified or not conversation.customer_id:
                result = {"success": False, "error": "Verify the customer's identity before looking up orders"}
            else:
                order = db.scalar(
                    select(Order).where(
                        Order.organization_id == conversation.organization_id,
                        Order.customer_id == conversation.customer_id,
                        Order.order_number == payload.order_number.strip().upper(),
                    )
                )
                if order is None:
                    result = {"success": False, "error": "No matching order was found for this customer"}
                else:
                    result = {
                        "success": True,
                        "order_number": order.order_number,
                        "status": order.status,
                        "estimated_delivery": order.estimated_delivery.isoformat() if order.estimated_delivery else None,
                        "items": order.items,
                    }
        elif tool_name == "check_availability":
            result = {"success": True, "timezone": "UTC", "available_slots": _available_slots(db, conversation)}
        elif tool_name in {"create_support_ticket", "book_appointment"}:
            if not conversation.identity_verified or not conversation.customer_id:
                result = {"success": False, "error": "Verify the customer's identity before this action"}
            elif conversation.pending_action is not None:
                result = {"success": False, "error": "Another action is already waiting for confirmation"}
            else:
                result = {
                    "success": False,
                    "requires_confirmation": True,
                    "summary": "Create a support ticket" if tool_name == "create_support_ticket" else "Book this appointment",
                    "message": "The customer must confirm before this action can be completed.",
                }
                status = "requires_confirmation"
                action_token = secrets.token_urlsafe(32)
                pending_action = {
                    "action_token": action_token,
                    "delegation_id": live_delegation_id,
                    "tool_name": tool_name,
                }
                conversation.pending_action = {
                    **pending_action,
                    "arguments": payload.model_dump(mode="json"),
                    "tool_call_id": idempotency_key,
                }
        elif tool_name == "send_email":
            email_payload = SendEmailArguments.model_validate(arguments)
            if not conversation.identity_verified or not conversation.customer_id:
                result = {"success": False, "error": "Verify the customer before sending an email"}
            else:
                customer = db.get(Customer, conversation.customer_id)
                if customer is None or customer.email.lower() != str(email_payload.recipient).lower():
                    result = {"success": False, "error": "Email recipient must match the verified customer"}
                else:
                    result = {
                        "success": False,
                        "error": "Email integration is not configured for this organization",
                    }
        elif tool_name == "transfer_to_human":
            escalation = TransferToHumanArguments.model_validate(arguments)
            ticket = create_ticket(
                db,
                conversation.organization_id,
                TicketCreate(
                    subject="Customer requested human follow-up",
                    description=escalation.reason,
                    category="escalation",
                    priority="high",
                ),
                source="escalation",
                customer_id=conversation.customer_id if conversation.identity_verified else None,
                conversation_id=conversation.id,
            )
            conversation.status = "escalated"
            conversation.escalation_reason = escalation.reason
            result = {
                "success": True,
                "ticket_id": ticket.ticket_number,
                "message": "A human support follow-up has been requested",
            }
        elif tool_name == "end_call":
            result = {"success": True, "message": "Conversation ended"}
            finish_conversation(db, conversation, "completed")
        else:
            result = {"success": False, "error": "Tool is not implemented"}

        latency_ms = int((time_module.perf_counter() - started) * 1000)
        _record_execution(
            db,
            conversation,
            tool_name,
            idempotency_key,
            arguments,
            result,
            status,
            latency_ms,
        )
        db.commit()
        return result, pending_action
    except (ValidationError, ValueError) as exc:
        db.rollback()
        result = {"success": False, "error": str(exc)}
        _record_execution(
            db,
            conversation,
            tool_name,
            idempotency_key,
            arguments,
            result,
            "failed",
            int((time_module.perf_counter() - started) * 1000),
        )
        db.commit()
        return result, None
    except IntegrityError:
        db.rollback()
        db.refresh(conversation)
        existing = db.scalar(
            select(ToolExecution).where(
                ToolExecution.conversation_id == conversation.id,
                ToolExecution.idempotency_key == idempotency_key,
            )
        )
        if existing and existing.result:
            pending = None
            if existing.status == "requires_confirmation" and conversation.pending_action:
                pending = {
                    "action_token": conversation.pending_action["action_token"],
                    "tool_name": existing.tool_name,
                    "summary": existing.result.get("summary", "Confirm this action"),
                    "delegation_id": conversation.pending_action["delegation_id"],
                }
            return existing.result, pending
        raise


def confirm_pending_tool(
    db: Session,
    conversation: Conversation,
    action_token: str,
) -> tuple[str, dict[str, Any]]:
    pending = conversation.pending_action
    if not pending or not secrets.compare_digest(pending["action_token"], action_token):
        raise ValueError("No matching action is waiting for confirmation")
    execution = db.scalar(
        select(ToolExecution).where(
            ToolExecution.conversation_id == conversation.id,
            ToolExecution.idempotency_key == pending["tool_call_id"],
            ToolExecution.status == "requires_confirmation",
        )
    )
    if execution is None:
        raise ValueError("The pending action has expired or already completed")

    result = _execute_confirmed_action(db, conversation, execution)
    execution.result = result
    execution.status = "succeeded"
    execution.latency_ms = execution.latency_ms or 0
    delegation_id = pending["delegation_id"]
    conversation.pending_action = None
    db.commit()
    return delegation_id, result
