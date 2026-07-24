from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ParentPal API"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "parentpal"
    postgres_password: str = "parentpal"
    postgres_db: str = "parentpal"
    postgres_ssl_mode: str | None = None

    jwt_secret_key: str = Field(
        default="change-me-in-production-use-a-long-random-secret",
        min_length=32,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 1536
    openai_input_cost_per_1m_tokens: float = 2.50
    openai_output_cost_per_1m_tokens: float = 10.00
    openai_embedding_cost_per_1m_tokens: float = 0.02
    rag_default_top_k: int = 5
    sos_default_top_k: int = 3
    sos_confidence_threshold: float = 0.55
    rag_answer_confidence_threshold: float = 0.50
    rag_generation_enabled: bool = True
    top_of_mind_top_k: int = 3
    top_of_mind_min_score: float | None = None
    top_of_mind_skills_top_k: int = 3
    initial_admin_email: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return str(
            PostgresDsn.build(
                scheme="postgresql+psycopg",
                username=self.postgres_user,
                password=self.postgres_password,
                host=self.postgres_host,
                port=self.postgres_port,
                path=self.postgres_db,
            )
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
