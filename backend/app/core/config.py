"""Application settings. Every secret comes from the environment; nothing is hardcoded."""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "GreenHire AI"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    # The interactive API docs are on in development and off in production unless this is true
    api_docs_in_production: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database / cache
    database_url: str = "postgresql+psycopg://greenhire:greenhire@localhost:5432/greenhire"
    redis_url: str = "redis://localhost:6379/0"
    # Public address of the web app, used for links in emails
    frontend_url: str = "http://localhost:3000"

    # Auth (built-in JWT auth; Supabase is optional and replaces it when configured)
    jwt_secret: SecretStr = SecretStr("dev-only-insecure-secret-change-me-in-env")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24
    auth_cookie_name: str = "gh_session"
    # Emails that are given the admin role when they register (comma separated in env as JSON list)
    admin_emails: list[str] = Field(default_factory=list)
    auth_rate_limit_per_minute: int = 10
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None

    # AI
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_fast_model: str = "claude-haiku-5-5"
    embedding_provider: Literal["local", "voyage"] = "local"
    voyage_api_key: SecretStr | None = None

    # Search providers
    tavily_api_key: SecretStr | None = None
    serpapi_api_key: SecretStr | None = None
    himalayas_api_key: SecretStr | None = None  # optional: raises Himalayas' anonymous rate limit
    reliefweb_appname: str | None = None  # ReliefWeb requires a pre-approved appname
    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None

    # Email notifications
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    resend_api_key: SecretStr | None = None

    # Files
    upload_dir: str = "./storage/uploads"
    max_upload_mb: int = 10
    # Fernet key used to encrypt integration secrets stored in the DB
    secrets_encryption_key: SecretStr | None = None

    # Crawling etiquette
    http_user_agent: str = "GreenHireBot/0.1 (+https://github.com/greenhire; respectful job discovery)"
    http_timeout_seconds: float = 20.0
    default_source_rate_limit_per_minute: int = 30

    def model_post_init(self, context, /) -> None:
        if self.environment == "production" and self.jwt_secret.get_secret_value() in ("", "dev-only-insecure-secret-change-me-in-env",
                                                                                        "change-me"):
            raise ValueError("JWT_SECRET must be set to a strong random value in production")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
