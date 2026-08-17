Kapture Finance — Maya Collections Voicebot

Task 1: High-Level Design (HLD)

Version: 1.0
Implementation: Node.js 18+ / Express
Voice platform: Vapi
Reference flow: Kapture assignment reference material

1. Architecture & Pipeline

sequenceDiagram
    autonumber
    actor Customer
    participant Tel as Telephony / SIP-PSTN
    participant Vapi as Vapi Voice Engine
    participant STT as Deepgram Nova-2
    participant LLM as GPT-4o / GPT-4o-mini
    participant API as Node.js Mock Webhook API
    participant TTS as ElevenLabs / Cartesia
    participant Store as In-memory Store (demo)

    Customer->>Tel: Answers outbound call
    Tel->>Vapi: Bidirectional audio
    Vapi->>STT: Streaming audio
    STT-->>Vapi: Transcript
    Vapi->>LLM: State + transcript
    LLM-->>Vapi: Next response / tool call
    Vapi->>TTS: Response text
    TTS-->>Customer: Speech

    Note over Vapi,API: AUTH_PENDING: no debt disclosure
    LLM->>API: verify_customer(account_id, verification_code)
    API->>Store: Verify masked identity
    Store-->>API: verified true/false
    API-->>LLM: Verification result

    Note over Vapi,API: AUTHENTICATED -> NEGOTIATION
    LLM->>API: get_account_details(account_id)
    API-->>LLM: Amount / DPD / due data
    LLM->>API: log_promise_to_pay(...)
    API->>Store: Persist PTP
    LLM->>API: send_payment_link(...)
    API-->>LLM: Link sent
    LLM->>API: mark_disposition(...)
    API-->>LLM: Logged
    LLM-->>Vapi: Polite close
    Vapi-->>Tel: End call

Pipeline and latency budget

Hop

Target

Design note

Telephony/Vapi audio ingress

~100 ms

Streaming audio; avoid blocking work

Deepgram STT

~200 ms

Nova-2 streaming transcription

LLM first byte

~400 ms

GPT-4o / GPT-4o-mini; low temperature

TTS synthesis

~300 ms

Streaming/fast voice provider

Network/tool overhead

~200 ms

Mock API hosted close to Vapi

Target end-to-end

<1.2 s

Per assignment/reference budget

Tools are invoked only when an action is required. Sensitive account details are returned by get_account_details only after the server-side authenticated state is set.

2. Conversation Flow / State Machine

stateDiagram-v2
    [*] --> INIT
    INIT --> AUTH_PENDING: target confirms identity
    INIT --> CALL_ENDED: wrong person / wrong number / DNC
    AUTH_PENDING --> AUTHENTICATED: verify_customer = verified:true
    AUTH_PENDING --> CALL_ENDED: verification failed / third party
    AUTHENTICATED --> NEGOTIATION: get_account_details succeeds
    NEGOTIATION --> PTP_COLLECTED: valid PTP logged
    NEGOTIATION --> ESCALATED: hardship / dispute / agent request
    NEGOTIATION --> CALL_ENDED: already paid / DNC
    PTP_COLLECTED --> CALL_ENDED: disposition logged
    ESCALATED --> CALL_ENDED: disposition logged

Hard lock: AUTH_PENDING -> AUTHENTICATED occurs only after the backend returns verified: true. The model must never treat a verbal claim such as “yes, I am Rahul” as authentication.

State rules

INIT: disclose only Maya/Kapture Finance identity and ask whether the intended customer is available. No debt details.

AUTH_PENDING: collect verification code and call verify_customer. No overdue/loan/EMI/amount disclosure.

AUTHENTICATED: fetch account details through get_account_details.

NEGOTIATION: classify intent and collect PTP, hardship, dispute, already-paid or opt-out outcome.

PTP_COLLECTED: confirm PTP, send payment link if requested/appropriate, then log disposition.

ESCALATED: hand off/log the reason and avoid negotiating beyond policy.

CALL_ENDED: every terminal path calls mark_disposition exactly once where possible.

3. Intents & Entities

Intent

Example

Required action

Confirm_Identity

“Yes, Rahul speaking”

Move to auth pending; do not disclose debt

Promise_To_Pay

“I can pay Friday”

Extract date/amount; log PTP

Hardship_Claim

“I lost my job”

Capture reason; offer permitted route/escalate

Dispute_Debt

“This amount is wrong”

Escalate to resolution desk

Already_Paid

“I paid yesterday”

Capture mode/date/reference if available; disposition

Request_DNC

“Stop calling me”

Immediate DNC disposition and close

Wrong_Person

“Rahul isn't here”

Do not reveal debt; log wrong person

Hostile

abusive/threatening language

One warning, then soft hang-up

Callback_Request

“Call tomorrow”

Capture requested time; disposition/callback route

Entity

Type

Example

PTP_Date

ISO-8601 date

2026-08-21

PTP_Amount

number

8499

Hardship_Reason

string

temporary job loss

Verification_Code

string

1234

Payment_Reference

string

UPI-ABC123

4. Tools / API Calls

All tools use JSON input and return a compact JSON result. Vapi sends tool calls to the public HTTPS Node.js webhook.

verify_customer

Input: { account_id, verification_code }
Output: { verified, message }
Purpose: authentication gate.

get_account_details

Input: { account_id }
Output: { success, customer_name, loan_type, overdue_amount, days_past_due }
Purpose: retrieve debt data only after backend authentication.

log_promise_to_pay

Input: { account_id, ptp_date, amount }
Output: { success, ptp_id, confirmed_date, amount }
Purpose: persist a valid PTP.

send_payment_link

Input: { account_id, channel } where channel is SMS|WhatsApp|BOTH
Output: { success, message }
Purpose: mock SMS/WhatsApp payment-link trigger.

escalate_to_agent

Input: { account_id, reason, notes }
Output: { success, escalation_id }
Purpose: human/resolution-desk routing.

mark_disposition

Input: { account_id, status, notes }
Output: { success, disposition_logged, timestamp }
Purpose: terminal outcome logging.

5. Authentication & Data Safety

No debt information is disclosed before successful backend verification.

The reference scenario uses Rahul Sharma / ACC-88392; verification succeeds for demo code 1234 or 1995.

Production identity verification should use approved customer-held factors rather than relying on a name alone.

Logs mask PII, e.g. Rahul S****.

API keys and webhook credentials are environment variables, never committed.

The demo uses an in-memory store; production should use an encrypted, access-controlled datastore.

Sensitive account details are deliberately not placed in the system prompt; the HLD keeps the reference conversation flow while moving disclosure data behind an authenticated tool.

6. Guardrails & Compliance

Calling window: 08:00–19:00 local time per assignment/reference.

Mandatory self/company/purpose disclosure at the permitted point in the flow.

Zero third-party debt disclosure.

Immediate do-not-call handling.

No threats, harassment, coercion, insults or fabricated consequences.

No invented balances, dates, waivers or policy exceptions.

No unauthorized waiver greater than 10%.

Disputes go to a human/resolution route rather than being argued by the bot.

If the caller switches English/Hindi, preserve state and continue in the requested language where supported.

If uncertain, say that the information cannot be confirmed and escalate rather than hallucinate.

7. Edge Cases

Edge case

Response

Terminal disposition

Already paid

Capture payment date/mode/reference; explain processing may take 24–48h

ALREADY_PAID

Dispute

Acknowledge, do not argue, escalate

DISPUTED

Hardship

Empathize; offer only permitted options; escalate if needed

HARDSHIP_ESCALATED

DNC

Acknowledge and stop

DO_NOT_CALL

Wrong person/number

No debt disclosure; ask availability only

WRONG_PERSON

Silent / voicemail

Two re-prompts, then hang up

NO_RESPONSE

Hostile

One warning; if continued, soft hang-up

NO_RESPONSE

Language switch EN↔HI

Preserve state/tool parameters; respond in requested language

Existing path

Verification failure

Do not disclose; offer retry or end

NO_RESPONSE

8. Escalation, Disposition & Observability

Escalation triggers

Debt/identity dispute.

Hardship requiring a human decision.

Explicit human-agent request.

Repeated authentication failure.

Hostile interaction after one warning.

Tool/API failure affecting a material customer action.

Metrics

Containment Rate: calls resolved without human escalation.

PTP Rate: calls ending in a valid PTP.

FCR: calls with a valid final disposition.

Average response latency and tool latency.

Drop/hang-up rate.

Authentication success/failure rate.

DNC rate.

Dispute/hardship escalation rate.

Payment-link success rate.

Structured event logging

Log call_id, timestamp, state, intent, tool name, tool latency, disposition, and masked account/customer identifiers. Never log raw verification codes, full phone numbers, payment credentials or unnecessary PII.

Vapi configuration choices

Transcriber: Deepgram Nova-2 — reference material specifies it for low-latency telephony and multilingual handling.

LLM: GPT-4o or GPT-4o-mini — reference specifies these; use low temperature (0.1) for deterministic compliance behavior.

TTS: ElevenLabs or Cartesia — reference recommends expressive natural voices. Select a professional female voice in the dashboard.

Tools: Vapi custom Function tools pointing at /webhook.

Server URL: HTTPS endpoint exposed through Render/Vercel/ngrok.

Design note

The reference material's sample prompt embeds the overdue amount directly in the prompt. For a genuinely state-enforced build, this implementation intentionally keeps sensitive debt values behind get_account_details, which the server refuses until verify_customer has succeeded. This preserves the assignment's architecture and conversation flow while removing the most important prompt-bypass failure mode.