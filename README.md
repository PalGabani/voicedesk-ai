# VoiceDesk AI

VoiceDesk is a multi-tenant AI contact-center application. This repository is being
delivered in stages from the requirements in [VoiceDesk_PRD.md](./VoiceDesk_PRD.md).
The dashboard labels sample metrics as demo data; they are not production measurements.

## Local development

Prerequisites: Node.js 24+, Python 3.11+, Docker Desktop with Compose.

1. Copy `.env.example` to `.env` and set a random `JWT_SECRET`. Add an OpenAI API key
   to enable provider-backed voice and AI features. Google sign-in is optional; set
   `GOOGLE_CLIENT_ID` and `NEXT_PUBLIC_GOOGLE_CLIENT_ID` to the same web client ID.
2. Start the data services with `docker compose up -d db redis`.
3. In `backend`, create and activate a virtual environment, then install
   `requirements.txt`. Run `alembic upgrade head`, then `fastapi dev app/main.py`
   from that directory.
4. In `frontend`, run `npm install` once, then `npm run dev`.
5. Open `http://localhost:3000`; the API is at `http://localhost:8000` and its
   OpenAPI docs are at `http://localhost:8000/docs`.

To run the entire stack in containers, run `docker compose up --build` after creating
`.env`. The API applies Alembic migrations before starting. Production deployments
should provide managed PostgreSQL/pgvector, Redis, TLS,
secret management, storage, and monitoring.

## Project layout

- `frontend/`: Next.js dashboard and browser voice experience.
- `backend/app/`: FastAPI API, tenant-scoped business modules, AI providers, and workers.
- `backend/tests/`: focused API and business-rule tests.
- `infrastructure/`: deployment configuration and operational assets.

External providers and integrations are opt-in through environment variables. Never put
provider keys in the browser, source control, or agent prompts.

Workspace invitations create single-use links that administrators share through an
approved channel; email delivery is not configured. Analytics use persisted workspace
records, and provider cost is an estimate controlled by
`ESTIMATED_VOICE_COST_PER_MINUTE_USD`, not a billing statement.

Conversation summaries and evaluation runs use the configured OpenAI chat model and
require `OPENAI_API_KEY`. Evaluation checks answer phrases and tool selection without
executing business tools. Generated summaries analyze transcript content and are stored
with the conversation.

Each workspace receives a starter subscription with configurable voice-minute,
concurrent-session, and agent limits. Administrators can set an in-product usage alert
threshold in Settings. Payment processing is not configured; displayed costs are
estimates and no payment method is collected.
