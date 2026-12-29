"""Runtime settings, read from environment variables (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SECEV_", extra="ignore")

    database_url: str | None = None          # None: in-memory store (tests, local demo)
    model_provider: str = "offline"          # "offline" or "bedrock"
    evidence_source: str = "stub"            # "stub" (synthetic) or "aws" (read-only boto3 calls)
    bedrock_model_id: str = "anthropic.claude-3-5-haiku-20241022-v1:0"
    aws_region: str = "us-east-1"
    aws_timeout_seconds: float = 5.0         # bounded timeouts for every AWS read
    aws_max_attempts: int = 3                # bounded retries for every AWS read


@lru_cache
def get_settings() -> Settings:
    return Settings()
