from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./voicedesk.db"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "local-development-secret-change-before-deployment"
    jwt_expire_minutes: int = 60
    frontend_origin: str = "http://localhost:3000"
    openai_api_key: str | None = None
    openai_realtime_model: str = "gpt-realtime"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4.1-mini"
    upload_dir: str = "./uploads"
    max_upload_bytes: int = 15 * 1024 * 1024
    voice_minutes_monthly_limit: int = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
