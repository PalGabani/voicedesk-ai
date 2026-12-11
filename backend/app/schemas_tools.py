from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchKnowledgeArguments(ToolArguments):
    query: str = Field(min_length=2, max_length=2000)
    knowledge_base_id: str | None = None


class VerifyCustomerArguments(ToolArguments):
    email: EmailStr
    phone_last4: str = Field(pattern=r"^\d{4}$")


class GetOrderStatusArguments(ToolArguments):
    order_number: str = Field(min_length=3, max_length=40)


class CreateTicketArguments(ToolArguments):
    subject: str = Field(min_length=3, max_length=240)
    description: str = Field(min_length=3, max_length=10000)
    category: str = Field(min_length=2, max_length=80)
    priority: Literal["low", "normal", "high", "urgent"]


class CheckAvailabilityArguments(ToolArguments):
    pass


class BookAppointmentArguments(ToolArguments):
    starts_at: datetime
    notes: str = Field(default="", max_length=2000)

    @field_validator("starts_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")
        return value


class SendEmailArguments(ToolArguments):
    recipient: EmailStr
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=1, max_length=6000)


class TransferToHumanArguments(ToolArguments):
    reason: str = Field(min_length=3, max_length=2000)
