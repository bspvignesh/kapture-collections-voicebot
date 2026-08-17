from datetime import datetime, timezone
from typing import Any, Dict, Optional
import logging
import os
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("kapture-maya")

app = FastAPI(
    title="Kapture Finance - Maya Collections Webhook",
    version="1.0.0",
    description="Mock FastAPI backend for Vapi collections voicebot tools.",
)

# ---------------------------------------------------------------------------
# Mock customer/account data
# ---------------------------------------------------------------------------

CUSTOMERS: Dict[str, Dict[str, Any]] = {
    "ACC-88392": {
        "customer_name": "Rahul Sharma",
        "verification_codes": {"1234", "1995"},
        "loan_type": "Personal Loan",
        "overdue_amount": 8499,
        "days_past_due": 12,
        "currency": "INR",
        "status": "ACTIVE",
    }
}

# In-memory stores are intentional for this take-home assignment.
PTP_RECORDS: Dict[str, Dict[str, Any]] = {}
DISPOSITIONS: list[Dict[str, Any]] = []
PAYMENT_LINK_EVENTS: list[Dict[str, Any]] = []

# Keep verification state server-side so the model cannot simply claim
# authentication succeeded without a successful verification tool result.
VERIFIED_ACCOUNTS: set[str] = set()


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class VerifyCustomerArgs(BaseModel):
    account_id: str = Field(..., description="Customer account ID")
    verification_code: str = Field(
        ...,
        description="Last 4 digits of PAN or approved verification value",
    )


class PTPArgs(BaseModel):
    account_id: str
    ptp_date: str
    amount: float


class PaymentLinkArgs(BaseModel):
    account_id: str
    channel: str


class EscalateArgs(BaseModel):
    account_id: str
    reason: str


class DispositionArgs(BaseModel):
    account_id: str
    status: str
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def mask_name(name: str) -> str:
    """Basic PII masking for logs."""
    parts = name.split()
    if not parts:
        return "***"
    return f"{parts[0]} S****" if len(parts) > 1 else f"{parts[0][0]}****"


def tool_result(tool_call_id: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Vapi tool-call response shape.
    The result is serialized because the assignment's example expects
    JSON.stringify(result).
    """
    import json

    return {
        "results": [
            {
                "toolCallId": tool_call_id,
                "result": json.dumps(result, ensure_ascii=False),
            }
        ]
    }


# ---------------------------------------------------------------------------
# Health / root endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {
        "service": "Kapture Finance - Maya Collections Webhook",
        "status": "running",
        "framework": "FastAPI",
        "webhook": "/webhook",
        "health": "/health",
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "kapture-maya",
        "timestamp": now_iso(),
    }


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def verify_customer(args: VerifyCustomerArgs) -> Dict[str, Any]:
    account = CUSTOMERS.get(args.account_id)

    if not account:
        return {
            "verified": False,
            "message": "Account not found.",
        }

    verified = args.verification_code.strip() in account["verification_codes"]

    if verified:
        VERIFIED_ACCOUNTS.add(args.account_id)

        logger.info(
            "Customer verified: account=%s name=%s",
            args.account_id,
            mask_name(account["customer_name"]),
        )

        return {
            "verified": True,
            "message": "Identity verified successfully.",
            "customer_name": account["customer_name"],
        }

    logger.warning(
        "Verification failed: account=%s",
        args.account_id,
    )

    return {
        "verified": False,
        "message": "Verification failed. Incorrect verification code.",
    }


def log_promise_to_pay(args: PTPArgs) -> Dict[str, Any]:
    # Server-side auth gate: never accept a PTP for an unverified account.
    if args.account_id not in VERIFIED_ACCOUNTS:
        return {
            "success": False,
            "error": "AUTH_REQUIRED",
            "message": "Customer must be successfully verified before logging a PTP.",
        }

    if args.amount <= 0:
        return {
            "success": False,
            "error": "INVALID_AMOUNT",
            "message": "PTP amount must be greater than zero.",
        }

    ptp_id = f"PTP-{uuid.uuid4().hex[:8].upper()}"

    record = {
        "ptp_id": ptp_id,
        "account_id": args.account_id,
        "ptp_date": args.ptp_date,
        "amount": args.amount,
        "created_at": now_iso(),
    }

    PTP_RECORDS[ptp_id] = record

    logger.info(
        "PTP logged: account=%s ptp_id=%s amount=%s date=%s",
        args.account_id,
        ptp_id,
        args.amount,
        args.ptp_date,
    )

    return {
        "success": True,
        "ptp_id": ptp_id,
        "confirmed_date": args.ptp_date,
        "amount": args.amount,
    }


def send_payment_link(args: PaymentLinkArgs) -> Dict[str, Any]:
    # Server-side auth gate.
    if args.account_id not in VERIFIED_ACCOUNTS:
        return {
            "success": False,
            "error": "AUTH_REQUIRED",
            "message": "Customer must be verified before sending a payment link.",
        }

    channel = args.channel.upper()

    if channel not in {"SMS", "WHATSAPP", "BOTH"}:
        return {
            "success": False,
            "error": "INVALID_CHANNEL",
            "message": "Channel must be SMS, WHATSAPP, or BOTH.",
        }

    event = {
        "event_id": f"PAY-{uuid.uuid4().hex[:8].upper()}",
        "account_id": args.account_id,
        "channel": channel,
        "created_at": now_iso(),
    }

    PAYMENT_LINK_EVENTS.append(event)

    logger.info(
        "Payment link event: account=%s channel=%s",
        args.account_id,
        channel,
    )

    return {
        "success": True,
        "message": (
            f"Payment link sent successfully via {channel} "
            "to the registered mobile number."
        ),
        "event_id": event["event_id"],
    }


def escalate_to_agent(args: EscalateArgs) -> Dict[str, Any]:
    ticket_id = f"ESC-{uuid.uuid4().hex[:8].upper()}"

    event = {
        "ticket_id": ticket_id,
        "account_id": args.account_id,
        "reason": args.reason,
        "created_at": now_iso(),
    }

    logger.info(
        "Escalation created: account=%s reason=%s ticket=%s",
        args.account_id,
        args.reason,
        ticket_id,
    )

    return {
        "success": True,
        "ticket_id": ticket_id,
        "status": "ESCALATED",
        "reason": args.reason,
    }


def mark_disposition(args: DispositionArgs) -> Dict[str, Any]:
    allowed_statuses = {
        "PTP_AGREED",
        "ALREADY_PAID",
        "DISPUTED",
        "HARDSHIP_ESCALATED",
        "WRONG_PERSON",
        "DO_NOT_CALL",
        "NO_RESPONSE",
    }

    if args.status not in allowed_statuses:
        return {
            "success": False,
            "error": "INVALID_DISPOSITION",
            "message": f"Unsupported status: {args.status}",
        }

    event = {
        "disposition_id": f"DISP-{uuid.uuid4().hex[:8].upper()}",
        "account_id": args.account_id,
        "status": args.status,
        "notes": args.notes,
        "timestamp": now_iso(),
    }

    DISPOSITIONS.append(event)

    logger.info(
        "Disposition logged: account=%s status=%s",
        args.account_id,
        args.status,
    )

    # Once a DNC request is recorded, clear the auth state for this
    # in-memory session representation.
    if args.status == "DO_NOT_CALL":
        VERIFIED_ACCOUNTS.discard(args.account_id)

    return {
        "success": True,
        "disposition_logged": args.status,
        "disposition_id": event["disposition_id"],
        "timestamp": event["timestamp"],
    }


# ---------------------------------------------------------------------------
# Vapi webhook
# ---------------------------------------------------------------------------

@app.post("/webhook")
async def vapi_webhook(request: Request):
    """
    Handles Vapi tool-calls messages.

    Expected shape based on the assignment:
    {
      "message": {
        "type": "tool-calls",
        "toolCalls": [
          {
            "id": "...",
            "function": {
              "name": "verify_customer",
              "arguments": {
                "account_id": "ACC-88392",
                "verification_code": "1234"
              }
            }
          }
        ]
      }
    }
    """

    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON body") from exc

    message = body.get("message", {})

    if message.get("type") != "tool-calls":
        # Acknowledge other Vapi event notifications.
        return JSONResponse({"status": "acknowledged"})

    tool_calls = message.get("toolCalls") or []

    if not tool_calls:
        return JSONResponse(
            {
                "results": [],
                "status": "no_tool_calls",
            }
        )

    results = []

    for call in tool_calls:
        tool_call_id = call.get("id", "")
        function = call.get("function", {})
        name = function.get("name")
        args = function.get("arguments") or {}

        logger.info(
            "Tool call received: name=%s account=%s",
            name,
            args.get("account_id"),
        )

        try:
            if name == "verify_customer":
                result = verify_customer(VerifyCustomerArgs(**args))

            elif name == "log_promise_to_pay":
                result = log_promise_to_pay(PTPArgs(**args))

            elif name == "send_payment_link":
                result = send_payment_link(PaymentLinkArgs(**args))

            elif name == "escalate_to_agent":
                result = escalate_to_agent(EscalateArgs(**args))

            elif name == "mark_disposition":
                result = mark_disposition(DispositionArgs(**args))

            else:
                result = {
                    "success": False,
                    "error": "UNKNOWN_TOOL",
                    "message": f"Unknown function call: {name}",
                }

        except Exception as exc:
            logger.exception("Tool execution failed: %s", name)
            result = {
                "success": False,
                "error": "TOOL_EXECUTION_ERROR",
                "message": str(exc),
            }

        results.append(
            {
                "toolCallId": tool_call_id,
                "result": __import__("json").dumps(
                    result,
                    ensure_ascii=False,
                ),
            }
        )

    return JSONResponse({"results": results})


# ---------------------------------------------------------------------------
# Optional local debugging endpoint
# ---------------------------------------------------------------------------

@app.get("/debug/state")
async def debug_state():
    """
    Local-development-only endpoint.
    Do not expose this endpoint publicly in production because it returns
    mock operational state.
    """
    if os.getenv("ENABLE_DEBUG", "false").lower() != "true":
        raise HTTPException(status_code=404, detail="Not found")

    return {
        "verified_accounts": list(VERIFIED_ACCOUNTS),
        "ptp_records": PTP_RECORDS,
        "payment_link_events": PAYMENT_LINK_EVENTS,
        "dispositions": DISPOSITIONS,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "3000")),
        reload=True,
    )


"""
Kapture Finance - Maya Collections Voicebot
FastAPI mock webhook backend for Vapi tool calls.

Run:
    pip install -r requirements.txt
    uvicorn app:app --host 0.0.0.0 --port 3000

Expose locally for Vapi:
    ngrok http 3000

Vapi webhook URL:
    https://<your-ngrok-domain>/webhook
"""