"""Runtime configuration, read from environment variables or a `.env` file.

`.env` is also loaded into the process environment, so that boto3 sees the `AWS_*` variables.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr = SecretStr("postgresql://kb:kb@localhost:5432/kb")
    sources_dir: Path = Path("./data/sources")
    provider: Literal["bedrock", "fake"] = "bedrock"
    freshness_slo_seconds: int = 900
    user_email: str | None = None
    embedding_model_id: str = "cohere.embed-multilingual-v3"
    chat_model_id: str = "eu.anthropic.claude-sonnet-5-5"
    rerank_model_id: str = "cohere.rerank-v3-5:0"
    log_format: Literal["text", "json"] = "text"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "WARNING"


@lru_cache
def get_settings() -> Settings:
    load_dotenv(".env")
    return Settings()
