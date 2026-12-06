from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    app_name: str = "NeuroRoute"
    app_env: str = "development"
    log_level: str = "INFO"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "neuro_route"

    # Groq
    groq_api_key: str = ""
    groq_fast_model: str = "llama-3.1-8b-instant"
    groq_advanced_model: str = "llama-3.3-70b-versatile"
    groq_verification_model: str = "llama-3.3-70b-versatile"

    # Security & Limits
    max_upload_size_mb: int = 10
    request_timeout_seconds: int = 60
    rate_limit_per_minute: int = 60
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(env_file=str(_ENV_PATH), env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_groq(self) -> bool:
        return bool(self.groq_api_key and not self.groq_api_key.startswith("your_"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
