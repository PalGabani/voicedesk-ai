from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "sqlite:///./voicedesk.db"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "local-development-secret-change-before-deployment"
    jwt_expire_minutes: int = 60
    frontend_origin: str = "http://localhost:3000"
    google_client_id: str | None = None
    openai_api_key: str | None = None
    openai_live_model: str = "gpt-live-1.1"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4.1-mini"
    upload_dir: str = "./uploads"
    max_upload_bytes: int = 15 * 1024 * 1024
    voice_minutes_monthly_limit: int = 100
    max_concurrent_voice_sessions: int = 20
    max_agents_per_organization: int = 10
    usage_alert_threshold_percent: int = Field(default=80, ge=50, le=100)
    estimated_voice_cost_per_minute_usd: float = 0.08


@lru_cache
def get_settings() -> Settings:
    return Settings()
