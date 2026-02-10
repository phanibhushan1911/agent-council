from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT_ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    openrouter_api_key: str = Field(alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL")
    openrouter_app_url: str = Field(default="http://localhost:5173", alias="OPENROUTER_APP_URL")
    openrouter_app_name: str = Field(default="AgentCouncil", alias="OPENROUTER_APP_NAME")
    council_default_models: str = Field(
        default="tngtech/deepseek-r1t2-chimera:free,mistralai/mistral-small-3.1-24b-instruct,google/gemma-3-12b-it:free",
        alias="COUNCIL_DEFAULT_MODELS",
    )
    council_synth_model: Optional[str] = Field(default=None, alias="COUNCIL_SYNTH_MODEL")
    max_models: int = Field(default=5, alias="COUNCIL_MAX_MODELS")
    request_timeout_seconds: float = Field(default=120.0, alias="COUNCIL_REQUEST_TIMEOUT_SECONDS")
    allow_origins: str = Field(default="http://localhost:5173", alias="ALLOW_ORIGINS")
    searxng_base_url: Optional[str] = Field(default=None, alias="SEARXNG_BASE_URL")
    source_fetch_timeout_seconds: float = Field(default=10.0, alias="SOURCE_FETCH_TIMEOUT_SECONDS")
    max_source_chars: int = Field(default=2200, alias="MAX_SOURCE_CHARS")

    @property
    def default_models(self) -> list[str]:
        return [model.strip() for model in self.council_default_models.split(",") if model.strip()]

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allow_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
