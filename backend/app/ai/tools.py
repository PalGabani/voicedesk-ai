from typing import Any


TOOL_PARAMETERS: dict[str, dict[str, Any]] = {
    "search_knowledge_base": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The customer's business question"},
            "knowledge_base_id": {"type": "string", "description": "Optional knowledge base identifier"},
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    "get_customer": {
        "type": "object",
        "properties": {
            "email": {"type": "string", "description": "Customer email address"},
            "phone_last4": {"type": "string", "description": "Last four digits of the customer's phone"},
        },
        "required": ["email", "phone_last4"],
        "additionalProperties": False,
    },
    "get_order_status": {
        "type": "object",
        "properties": {"order_number": {"type": "string"}},
        "required": ["order_number"],
        "additionalProperties": False,
    },
    "create_support_ticket": {
        "type": "object",
        "properties": {
            "subject": {"type": "string"},
            "description": {"type": "string"},
            "category": {"type": "string"},
            "priority": {"type": "string", "enum": ["low", "normal", "high", "urgent"]},
        },
        "required": ["subject", "description", "category", "priority"],
        "additionalProperties": False,
    },
    "check_availability": {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    },
    "book_appointment": {
        "type": "object",
        "properties": {
            "starts_at": {"type": "string", "description": "Requested appointment start in ISO 8601"},
            "notes": {"type": "string"},
        },
        "required": ["starts_at", "notes"],
        "additionalProperties": False,
    },
    "send_email": {
        "type": "object",
        "properties": {
            "recipient": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        "required": ["recipient", "subject", "body"],
        "additionalProperties": False,
    },
    "transfer_to_human": {
        "type": "object",
        "properties": {"reason": {"type": "string"}},
        "required": ["reason"],
        "additionalProperties": False,
    },
    "end_call": {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    },
}

TOOL_DESCRIPTIONS = {
    "search_knowledge_base": "Find authorized organization information. Use only retrieved content as evidence.",
    "get_customer": "Verify a customer using their email and the last four phone digits.",
    "get_order_status": "Retrieve the verified customer's order status.",
    "create_support_ticket": "Prepare a support ticket. The customer must explicitly confirm before creation.",
    "check_availability": "Find available demo appointment slots.",
    "book_appointment": "Prepare an appointment booking. The customer must explicitly confirm before booking.",
    "send_email": "Send an email only when an email integration is configured and the customer confirms.",
    "transfer_to_human": "Create a callback request for a human support executive.",
    "end_call": "End this voice conversation.",
}


def build_realtime_tools(permitted_tools: list[str]) -> list[dict[str, Any]]:
    tools = []
    for name in permitted_tools:
        if name not in TOOL_PARAMETERS:
            continue
        tools.append(
            {
                "type": "function",
                "name": name,
                "description": TOOL_DESCRIPTIONS[name],
                "parameters": TOOL_PARAMETERS[name],
            }
        )
    return tools


def build_chat_tools(permitted_tools: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": TOOL_DESCRIPTIONS[name],
                "parameters": TOOL_PARAMETERS[name],
            },
        }
        for name in permitted_tools
        if name in TOOL_PARAMETERS
    ]
