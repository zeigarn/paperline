"""Configuration from environment variables. No secret has a usable default."""

import socket
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAPERLINE_", env_file=".env", extra="ignore")

    database_url: SecretStr
    storage_dir: Path = Path("var/documents")

    # Browser access. Changing requests must come from one of these origins.
    allowed_origins: Annotated[tuple[str, ...], NoDecode] = ("http://localhost:8088",)
    cookie_secure: bool = True
    session_hours: int = Field(default=12, ge=1, le=720)

    # Uploads
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_document_pages: int = Field(default=50, ge=1)
    max_document_characters: int = Field(default=200_000, ge=1000)
    max_active_runs_per_user: int = Field(default=100, ge=1)

    # Worker. The name appears in the execution history, the default is the host name.
    worker_name: str = Field(default_factory=socket.gethostname, min_length=1, max_length=100)
    lease_seconds: int = Field(default=30, ge=2)
    heartbeat_seconds: float = Field(default=10, gt=0)
    poll_seconds: float = Field(default=1, gt=0)
    recovery_seconds: float = Field(default=5, gt=0)
    timeout_grace_seconds: float = Field(default=15, ge=0)

    # AI
    ai_provider: Literal["ollama", "mock"] = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    ollama_context_tokens: int = Field(default=16_384, ge=2048)

    # Webhooks. The exception is for the demo receiver only and is empty by default.
    webhook_allowed_private_hosts: Annotated[tuple[str, ...], NoDecode] = ()

    # Only for `paperline seed-demo`
    demo_password: SecretStr | None = None

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("allowed_origins", "webhook_allowed_private_hosts", mode="before")
    @classmethod
    def split_commas(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(part.strip().rstrip("/") for part in value.split(",") if part.strip())
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
