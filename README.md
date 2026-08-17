# Kapture Collections Voicebot — Maya

This repository implements the supplied assignment using Vapi plus a Python/Flask webhook backend.

## Structure
```text
kapture-collections-voicebot/
├── README.md
├── docs/
│   ├── HLD_Document.md
│   ├── System_Architecture.mmd
│   └── System_Architecture.svg
├── vapi/
│   ├── system_prompt.txt
│   └── tool_definitions.json
├── mock-server/
│   ├── app.py
│   ├── requirements.txt
│   ├── Procfile
│   └── .env.example
└── tests/
    └── test_cases.json
```

## Run the Project Folder with the FOllowing Commands
```bash
cd mock-server
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Health: `http://localhost:3000/health`

Expose locally:
```bash
ngrok http 3000
```
Use the resulting HTTPS `/webhook` URL in Vapi.

## Vapi configuration
Create a blank assistant:
- Deepgram Nova-2 STT
- GPT-4o (or gpt-4o-mini)
- Temperature 0.1
- ElevenLabs or Cartesia voice
- System prompt: `vapi/system_prompt.txt`
- Five tools from `vapi/tool_definitions.json`
- Tool server URL: public `/webhook`

## Happy-path demo
Use Rahul Sharma / ACC-88392. Mock verification values are `1234` and `1995`.
After successful authentication, say: "I will pay 8499 on 2026-08-21."
Expected: verify → PTP → payment link → PTP_AGREED → close.

## Edge-case demo
After authentication say: "I already paid yesterday via UPI."
Expected: ALREADY_PAID → close.

DNC alternative: "Stop calling me. Put me on your do-not-call list."
Expected: DO_NOT_CALL → immediate close.


## Important corrections
- Server-side authentication state is enforced; prompt-only auth is not trusted.
- Escalation is implemented as a tool.
- Sensitive account data is kept in the mock backend instead of relying on prompt-embedded production data.
- PTP date must be explicitly confirmed instead of using the illustrative reference date.
- Tool failures never become fabricated success messages.

## Production improvements
PostgreSQL/Redis, signed webhook authentication, idempotency keys, PII redaction, real SMS/WhatsApp, human transfer, centralized metrics/tracing, policy engine, and automated red-team/evaluation suites.
