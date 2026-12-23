from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    agents,
    analytics,
    auth,
    audit,
    evaluations,
    health,
    intelligence,
    knowledge,
    organizations,
    support,
    voice,
)
from app.core.config import get_settings


settings = get_settings()
app = FastAPI(
    title="VoiceDesk API",
    description="Multi-tenant AI contact center API",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-Voice-Session-Token"],
)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(agents.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(analytics.usage_router, prefix="/api/v1")
app.include_router(organizations.router, prefix="/api/v1")
app.include_router(evaluations.router, prefix="/api/v1")
app.include_router(intelligence.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
app.include_router(knowledge.router, prefix="/api/v1")
app.include_router(support.router, prefix="/api/v1")
app.include_router(voice.router, prefix="/api/v1")
